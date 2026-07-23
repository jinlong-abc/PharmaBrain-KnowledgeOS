"""
queries.py  —  图谱查询接口

每个 query_* 函数返回一个字典，供 report.py 渲染为 Markdown。
图谱（NetworkX）用于遍历；银层 SQLite 用于获取详细属性。

支持的查询:
  query_compound(identifier, G)  —  化合物（名称/ChEMBL ID/InChIKey）
  query_protein(identifier, G)   —  蛋白质（UniProt ID/基因名）
  query_disease(identifier, G)   —  疾病（Open Targets ID/名称关键词）
"""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from config import silver, STRING_SCORE_MIN, OT_SCORE_MIN, CHEMBL_CONFIDENCE_MIN


# ── 工具 ───────────────────────────────────────────────────────────────────────

def _db(name):
    conn = sqlite3.connect(silver(name))
    conn.row_factory = sqlite3.Row
    return conn

def _rows(conn, sql, params=()):
    return [dict(r) for r in conn.execute(sql, params).fetchall()]

def _first(conn, sql, params=()):
    r = conn.execute(sql, params).fetchone()
    return dict(r) if r else None

def _node_attr(G, node_id):
    return G.nodes.get(node_id, {})

def _neighbors_by_rel(G, node_id, rel, direction="out"):
    """返回指定关系类型的邻居列表 [(neighbor_id, edge_data), ...]"""
    result = []
    if direction in ("out", "both"):
        for _, nbr, data in G.out_edges(node_id, data=True):
            if data.get("rel") == rel:
                result.append((nbr, data))
    if direction in ("in", "both"):
        for src, _, data in G.in_edges(node_id, data=True):
            if data.get("rel") == rel:
                result.append((src, data))
    return result


# ── 化合物查询 ─────────────────────────────────────────────────────────────────

def _find_compound_inchikey(identifier: str, G) -> str | None:
    """将名称/ChEMBL ID/InChIKey 解析为图谱中的 InChIKey 节点 ID"""
    ident = identifier.strip()

    # 直接命中 InChIKey（27位）
    if ident in G.nodes and G.nodes[ident].get("type") == "Compound":
        return ident

    # 遍历图谱节点（ChEMBL ID 或名称匹配）
    ident_lower = ident.lower()
    for nid, d in G.nodes(data=True):
        if d.get("type") != "Compound":
            continue
        if d.get("chembl_id", "").upper() == ident.upper():
            return nid
        if d.get("pref_name", "").lower() == ident_lower:
            return nid

    # 回退到 SQL 模糊搜索
    with _db("chembl") as conn:
        r = _first(conn, """
            SELECT standard_inchi_key FROM compounds
            WHERE upper(chembl_id) = upper(?)
               OR lower(pref_name) = lower(?)
            LIMIT 1
        """, (ident, ident))
        if r and r["standard_inchi_key"]:
            ik = r["standard_inchi_key"]
            if ik in G.nodes:
                return ik
    return None


def query_compound(identifier: str, G) -> dict:
    """
    返回化合物完整档案字典：
      meta / targets / indications / side_effects /
      clinical_trials / protac_info / pdb_structures /
      ppi_of_targets

    若化合物不在图中（被构建限制排除），则回退到纯 SQL 查询模式。
    """
    ik = _find_compound_inchikey(identifier, G)

    # 图中没找到 → 尝试纯 SQL 回退（从 chembl.db 直接查）
    if ik is None:
        with _db("chembl") as conn:
            row = _first(conn, """
                SELECT chembl_id, pref_name, max_phase, molecule_type,
                       canonical_smiles, standard_inchi_key
                FROM compounds
                WHERE upper(chembl_id) = upper(?)
                   OR lower(pref_name) = lower(?)
                LIMIT 1
            """, (identifier, identifier))
        if row and row.get("standard_inchi_key"):
            ik = row["standard_inchi_key"]
            # 动态注入节点（不写入图，只用于当次查询）
            G_has_node = False
        else:
            return {"error": f"未找到化合物：{identifier}"}
    else:
        G_has_node = True

    if ik is None:
        return {"error": f"未找到化合物：{identifier}"}

    node = _node_attr(G, ik) if G_has_node else {}

    # 若来自 SQL 回退，补充节点属性
    if not node:
        with _db("chembl") as conn:
            r = _first(conn,
                "SELECT chembl_id, pref_name, max_phase, molecule_type, "
                "       canonical_smiles, standard_inchi_key FROM compounds "
                "WHERE standard_inchi_key = ?", (ik,))
        if r:
            node = {"type": "Compound", "inchi_key": ik,
                    "chembl_id": r["chembl_id"] or "",
                    "pref_name": r["pref_name"] or "",
                    "max_phase": r["max_phase"] or 0,
                    "molecule_type": r["molecule_type"] or "",
                    "smiles": r["canonical_smiles"] or ""}

    chembl_id = node.get("chembl_id", "")

    result = {"entity_type": "Compound", "node_id": ik}

    # ── 基本信息 ──
    result["meta"] = {
        "pref_name": node.get("pref_name") or identifier,
        "inchi_key": ik,
        "chembl_id": chembl_id,
        "max_phase": node.get("max_phase", 0),
        "molecule_type": node.get("molecule_type", ""),
        "smiles": node.get("smiles", ""),
    }

    # 补充 PubChem/DrugBank ID
    with _db("unichem") as conn:
        xrefs = _rows(conn, "SELECT src_id, external_id FROM xrefs WHERE uci IN ("
                      "  SELECT uci FROM xrefs WHERE external_id = ?"
                      ")", (ik,))
    result["meta"]["xrefs"] = xrefs

    # ── 靶点（优先图谱 TARGETS 边，回退 SQL） ──
    target_edges = _neighbors_by_rel(G, ik, "TARGETS") if G_has_node else []
    targets = []
    if target_edges:
        for uniprot_id, edata in target_edges:
            nd = _node_attr(G, uniprot_id)
            targets.append({
                "uniprot_id":    uniprot_id,
                "gene_name":     nd.get("gene_name", ""),
                "protein_name":  nd.get("protein_name", ""),
                "organism":      nd.get("organism", ""),
                "activity_type": edata.get("activity_type", ""),
                "relation":      edata.get("relation", ""),
                "value_nm":      edata.get("value_nm"),
                "source_db":     edata.get("source_db", ""),
            })
    else:
        # SQL 回退：从 ChEMBL + UniProt 直接查靶点
        with _db("chembl") as conn:
            sql_targets = _rows(conn, """
                SELECT tu.uniprot_accession, a.standard_type,
                       a.standard_relation, a.standard_value, a.standard_units,
                       a.confidence_score
                FROM activities a
                JOIN target_uniprot tu ON tu.target_chembl_id = a.target_chembl_id
                JOIN compounds c ON c.chembl_id = a.molecule_chembl_id
                WHERE c.standard_inchi_key = ?
                  AND a.confidence_score >= ?
                  AND a.standard_type IN ('IC50','Ki','Kd','EC50','Inhibition','Potency')
                  AND a.standard_value IS NOT NULL
                ORDER BY a.standard_value
                LIMIT 200
            """, (ik, CHEMBL_CONFIDENCE_MIN))
        with _db("uniprot") as uconn:
            for t in sql_targets:
                pr = _first(uconn, "SELECT gene_name, protein_name, organism FROM proteins WHERE accession=?",
                            (t["uniprot_accession"],))
                targets.append({
                    "uniprot_id":    t["uniprot_accession"],
                    "gene_name":     (pr or {}).get("gene_name", ""),
                    "protein_name":  (pr or {}).get("protein_name", ""),
                    "organism":      (pr or {}).get("organism", ""),
                    "activity_type": t["standard_type"],
                    "relation":      t["standard_relation"] or "",
                    "value_nm":      t["standard_value"],
                    "source_db":     "ChEMBL",
                })
    targets.sort(key=lambda x: (x["value_nm"] or 1e9))
    result["targets"] = targets

    # ── 适应症（图谱 HAS_INDICATION 边，或 SQL 回退） ──
    indication_edges = _neighbors_by_rel(G, ik, "HAS_INDICATION") if G_has_node else []
    indications = []
    if indication_edges:
        for did, edata in indication_edges:
            nd = _node_attr(G, did)
            indications.append({
                "disease_id":   nd.get("disease_id", did),
                "name":         nd.get("name", ""),
                "max_phase":    edata.get("max_phase", 0),
                "efo_term":     edata.get("efo_term", ""),
                "source_db":    edata.get("source_db", ""),
            })
    else:
        with _db("chembl") as conn:
            ind_rows = _rows(conn, """
                SELECT di.efo_id, di.efo_term, di.max_phase_for_ind, di.mesh_heading
                FROM drug_indications di
                JOIN compounds c ON c.chembl_id = di.molecule_chembl_id
                WHERE c.standard_inchi_key = ? AND di.efo_id IS NOT NULL
            """, (ik,))
        for r in ind_rows:
            indications.append({
                "disease_id":   r["efo_id"],
                "name":         r["efo_term"] or r["mesh_heading"] or "",
                "max_phase":    r["max_phase_for_ind"] or 0,
                "efo_term":     r["efo_term"] or "",
                "source_db":    "ChEMBL",
            })
    indications.sort(key=lambda x: -x["max_phase"])
    result["indications"] = indications

    # ── 副作用（SIDER + DrugCentral，从 SQLite 直接查） ──
    side_effects = []
    with _db("sider") as conn:
        # SIDER 用 PubChem CID，需要先找 CID
        # 从 unichem 中找 PubChem CID
        cid_row = None
        with _db("unichem") as uc:
            cid_row = _first(uc,
                "SELECT external_id FROM xrefs WHERE uci IN "
                "(SELECT uci FROM xrefs WHERE external_id = ?) "
                "AND src_id = 22",   # src_id 22 = PubChem
                (ik,))
        if cid_row:
            se_rows = _rows(conn,
                "SELECT meddra_name FROM side_effects WHERE cid = ? LIMIT 200",
                (cid_row["external_id"],))
            side_effects = [r["meddra_name"] for r in se_rows]

    # DrugCentral 副作用（通过 inchikey 匹配）
    with _db("drugcentral") as conn:
        dc_drug = _first(conn,
            "SELECT struct_id FROM drugs WHERE inchikey = ?", (ik,))
        if dc_drug:
            ae_rows = _rows(conn,
                "SELECT meddra_term, llr FROM adverse_events "
                "WHERE struct_id = ? ORDER BY llr DESC LIMIT 100",
                (dc_drug["struct_id"],))
            dc_aes = [r["meddra_term"] for r in ae_rows]
            side_effects = list(dict.fromkeys(side_effects + dc_aes))  # 去重保序

    result["side_effects"] = side_effects

    # ── 临床试验 ──
    clinical_trials = []
    if chembl_id:
        with _db("chembl") as conn:
            ncts = _rows(conn,
                "SELECT DISTINCT nct_id, mesh_heading, efo_term FROM nct_to_chembl "
                "WHERE molecule_chembl_id = ?", (chembl_id,))
        if ncts:
            nct_ids = tuple(r["nct_id"] for r in ncts)
            nct_info_map = {}
            with _db("clinicaltrials") as conn:
                for nid in nct_ids:
                    info = _first(conn,
                        "SELECT nct_id, brief_title, overall_status, phase, enrollment "
                        "FROM studies WHERE nct_id = ?", (nid,))
                    if info:
                        nct_info_map[nid] = info
            for r in ncts:
                info = nct_info_map.get(r["nct_id"], {})
                clinical_trials.append({
                    "nct_id":    r["nct_id"],
                    "title":     info.get("brief_title", ""),
                    "status":    info.get("overall_status", ""),
                    "phase":     info.get("phase", ""),
                    "condition": r.get("mesh_heading") or r.get("efo_term", ""),
                    "enrollment": info.get("enrollment"),
                })
    result["clinical_trials"] = clinical_trials

    # ── PROTAC 信息（若为降解剂） ──
    protac_info = []
    with _db("protacdb") as conn:
        p_rows = _rows(conn,
            "SELECT pb.protac_id, pb.target_name, pb.e3_ligase, "
            "       pb.dc50_nm, pb.dmax_pct, pb.article_doi "
            "FROM protac_bioactivities pb "
            "JOIN protacs p ON p.protac_id = pb.protac_id "
            "WHERE p.inchikey = ?",
            (ik,))
        protac_info = p_rows
    result["protac_info"] = protac_info

    # ── PDB 结构（通过靶点蛋白查找） ──
    target_uniprots = [t["uniprot_id"] for t in targets[:10]]  # 前10个靶点
    pdb_structures = []
    if target_uniprots:
        with _db("pdb") as conn:
            for up in target_uniprots:
                pdb_rows = _rows(conn,
                    "SELECT e.pdb_id, e.resolution, e.method, e.title "
                    "FROM entries e "
                    "JOIN chain_uniprot cu ON cu.pdb_id = e.pdb_id "
                    "WHERE cu.uniprot_id = ? "
                    "ORDER BY e.resolution LIMIT 5",
                    (up,))
                for row in pdb_rows:
                    row["uniprot_id"] = up
                    pdb_structures.append(row)
    result["pdb_structures"] = pdb_structures[:30]

    # ── 靶点之间的 PPI（二阶邻居） ──
    target_ids = {t["uniprot_id"] for t in targets}
    ppi_among_targets = []
    # 图中查
    for u1 in target_ids:
        for nbr, edata in _neighbors_by_rel(G, u1, "INTERACTS_WITH"):
            if nbr in target_ids and nbr > u1:
                nd   = _node_attr(G, nbr)
                u1nd = _node_attr(G, u1)
                ppi_among_targets.append({
                    "gene_a": u1nd.get("gene_name", u1),
                    "gene_b": nd.get("gene_name", nbr),
                    "score":  edata.get("combined_score", 0),
                })
    # 若图中没有（SQL 回退模式）：从 STRING + UniProt xrefs 直查
    if not ppi_among_targets and len(target_ids) > 1:
        with _db("uniprot") as conn:
            ensp_map = {}
            for uid in target_ids:
                rows = _rows(conn, "SELECT external_id FROM xrefs WHERE accession=? AND db_name='STRING'", (uid,))
                if rows:
                    ensp_map[rows[0]["external_id"]] = uid
        if ensp_map:
            ensps = list(ensp_map.keys())
            placeholders = ",".join("?" * len(ensps))
            with _db("string") as conn:
                ppi_rows = _rows(conn, f"""
                    SELECT protein_a, protein_b, combined_score FROM interactions
                    WHERE protein_a IN ({placeholders}) AND protein_b IN ({placeholders})
                      AND combined_score >= 400
                    ORDER BY combined_score DESC LIMIT 50
                """, ensps + ensps)
            gene_map = {}
            with _db("uniprot") as conn:
                for uid in target_ids:
                    r = _first(conn, "SELECT gene_name FROM proteins WHERE accession=?", (uid,))
                    gene_map[uid] = (r or {}).get("gene_name", uid)
            for r in ppi_rows:
                u1 = ensp_map.get(r["protein_a"])
                u2 = ensp_map.get(r["protein_b"])
                if u1 and u2:
                    ppi_among_targets.append({
                        "gene_a": gene_map.get(u1, u1),
                        "gene_b": gene_map.get(u2, u2),
                        "score":  r["combined_score"],
                    })
    ppi_among_targets.sort(key=lambda x: -x["score"])
    result["ppi_among_targets"] = ppi_among_targets[:50]

    return result


# ── 蛋白质查询 ─────────────────────────────────────────────────────────────────

def _find_protein_id(identifier: str, G) -> str | None:
    ident = identifier.strip()

    # 直接命中 UniProt Accession
    if ident in G.nodes and G.nodes[ident].get("type") == "Protein":
        return ident

    # 基因名匹配（忽略大小写）
    ident_up = ident.upper()
    for nid, d in G.nodes(data=True):
        if d.get("type") == "Protein":
            if d.get("gene_name", "").upper() == ident_up:
                return nid
            if d.get("uniprot_id", "").upper() == ident_up:
                return nid
    return None


def query_protein(identifier: str, G) -> dict:
    """
    返回蛋白质完整档案字典：
      meta / go_annotations / pathways / ppi_neighbors /
      targeting_compounds / disease_associations /
      variants / pdb_structures / subcellular_locations
    """
    uid = _find_protein_id(identifier, G)
    if uid is None:
        return {"error": f"未找到蛋白质：{identifier}"}

    node = _node_attr(G, uid)
    result = {"entity_type": "Protein", "node_id": uid}

    # ── 基本信息 ──
    result["meta"] = {
        "uniprot_id":   uid,
        "gene_name":    node.get("gene_name", ""),
        "protein_name": node.get("protein_name", ""),
        "organism":     node.get("organism", ""),
        "seq_length":   node.get("seq_length"),
        "mass_da":      node.get("mass_da"),
        "ec_number":    node.get("ec_number", ""),
    }

    # 亚细胞定位（从 UniProt annotations）
    with _db("uniprot") as conn:
        loc_rows = _rows(conn,
            "SELECT value FROM annotations WHERE accession = ? AND type = 'LOCATION'",
            (uid,))
    result["meta"]["subcellular_locations"] = [r["value"] for r in loc_rows]

    # ── GO 注释 ──
    go_edges = _neighbors_by_rel(G, uid, "ANNOTATED_WITH")
    go_list = []
    for goid, edata in go_edges:
        nd = _node_attr(G, goid)
        go_list.append({
            "go_id":        goid,
            "name":         nd.get("name", ""),
            "namespace":    nd.get("namespace", ""),
            "evidence_code": edata.get("evidence_code", ""),
            "qualifier":    edata.get("qualifier", ""),
        })
    go_list.sort(key=lambda x: (x["namespace"], x["go_id"]))
    result["go_annotations"] = go_list

    # ── 通路 ──
    pathway_edges = _neighbors_by_rel(G, uid, "PARTICIPATES_IN")
    pathways = []
    for pid, edata in pathway_edges:
        nd = _node_attr(G, pid)
        pathways.append({
            "pathway_id":   pid,
            "name":         nd.get("name", ""),
            "evidence_code": edata.get("evidence_code", ""),
            "source_db":    edata.get("source_db", ""),
        })
    result["pathways"] = pathways

    # ── PPI 邻居（STRING） ──
    ppi_edges = _neighbors_by_rel(G, uid, "INTERACTS_WITH", direction="both")
    ppi_seen = {}
    for nbr, edata in ppi_edges:
        if nbr not in ppi_seen or edata.get("combined_score", 0) > ppi_seen[nbr].get("combined_score", 0):
            nd = _node_attr(G, nbr)
            ppi_seen[nbr] = {
                "uniprot_id":    nbr,
                "gene_name":     nd.get("gene_name", ""),
                "protein_name":  nd.get("protein_name", ""),
                "combined_score": edata.get("combined_score", 0),
                "exp_score":     edata.get("exp_score", 0),
                "db_score":      edata.get("db_score", 0),
            }
    ppi_list = sorted(ppi_seen.values(), key=lambda x: -x["combined_score"])
    result["ppi_neighbors"] = ppi_list[:50]

    # ── 靶向该蛋白的化合物（TARGETS 入边） ──
    in_target_edges = _neighbors_by_rel(G, uid, "TARGETS", direction="in")
    targeting = []
    for ik, edata in in_target_edges:
        nd = _node_attr(G, ik)
        targeting.append({
            "inchi_key":     ik,
            "chembl_id":     nd.get("chembl_id", ""),
            "pref_name":     nd.get("pref_name", ""),
            "max_phase":     nd.get("max_phase", 0),
            "activity_type": edata.get("activity_type", ""),
            "value_nm":      edata.get("value_nm"),
            "source_db":     edata.get("source_db", ""),
        })
    targeting.sort(key=lambda x: (-x["max_phase"], x["value_nm"] or 1e9))
    result["targeting_compounds"] = targeting

    # ── 疾病关联（Open Targets） ──
    disease_edges = _neighbors_by_rel(G, uid, "ASSOCIATED_WITH")
    disease_assoc = []
    for did, edata in disease_edges:
        nd = _node_attr(G, did)
        disease_assoc.append({
            "disease_id":       nd.get("disease_id", did),
            "name":             nd.get("name", ""),
            "overall_score":    edata.get("overall_score", 0),
            "genetic_score":    edata.get("genetic_score", 0),
            "drug_score":       edata.get("drug_score", 0),
            "literature_score": edata.get("literature_score", 0),
        })
    disease_assoc.sort(key=lambda x: -x["overall_score"])
    result["disease_associations"] = disease_assoc[:30]

    # ── ClinVar 变异 ──
    with _db("clinvar") as conn:
        gene_name = node.get("gene_name", "")
        var_rows = _rows(conn, """
            SELECT v.name, v.variant_type, v.chromosome,
                   v.pos_start, v.rs_id, v.review_stars,
                   vc.condition_name, vc.clinical_significance
            FROM variants v
            JOIN variant_conditions vc ON vc.variation_id = v.variation_id
            WHERE v.gene_symbol = ?
              AND vc.clinsig_simple IN ('Pathogenic','Likely pathogenic')
            ORDER BY v.review_stars DESC
            LIMIT 50
        """, (gene_name,))
    result["variants"] = [dict(r) for r in var_rows]

    # ── PDB 结构 ──
    with _db("pdb") as conn:
        pdb_rows = _rows(conn, """
            SELECT e.pdb_id, e.title, e.resolution, e.method,
                   e.deposited_date, cu.chain_id
            FROM entries e
            JOIN chain_uniprot cu ON cu.pdb_id = e.pdb_id
            WHERE cu.uniprot_id = ?
            ORDER BY e.resolution
            LIMIT 30
        """, (uid,))
    result["pdb_structures"] = pdb_rows

    # ── DepMap 依赖性（前 10 个高依赖细胞系） ──
    with _db("depmap") as conn:
        dep_rows = _rows(conn, """
            SELECT cl.cell_line_name, cl.primary_disease, cl.lineage,
                   gd.probability
            FROM gene_dependency gd
            JOIN cell_lines cl ON cl.model_id = gd.model_id
            WHERE gd.gene_symbol = ?
            ORDER BY gd.probability DESC
            LIMIT 10
        """, (gene_name,))
    result["depmap_dependencies"] = dep_rows

    return result


# ── 疾病查询 ───────────────────────────────────────────────────────────────────

def _find_disease_id(identifier: str, G) -> str | None:
    ident = identifier.strip()
    node_id = f"D:{ident}" if not ident.startswith("D:") else ident

    if node_id in G.nodes and G.nodes[node_id].get("type") == "Disease":
        return node_id

    # 名称关键词搜索
    ident_lower = ident.lower()
    best = None
    for nid, d in G.nodes(data=True):
        if d.get("type") == "Disease":
            if ident_lower in d.get("name", "").lower():
                if best is None:
                    best = nid  # 取第一个命中
    return best


def query_disease(identifier: str, G) -> dict:
    """
    返回疾病完整档案字典：
      meta / associated_proteins / approved_drugs /
      clinical_drugs / clinical_trials / variants
    """
    did = _find_disease_id(identifier, G)
    if did is None:
        return {"error": f"未找到疾病：{identifier}"}

    node = _node_attr(G, did)
    result = {"entity_type": "Disease", "node_id": did}

    result["meta"] = {
        "disease_id":        node.get("disease_id", did),
        "name":              node.get("name", ""),
        "description":       node.get("description", ""),
        "therapeutic_areas": node.get("therapeutic_areas", ""),
    }

    # ── 关联靶点（Open Targets 入边） ──
    assoc_edges = _neighbors_by_rel(G, did, "ASSOCIATED_WITH", direction="in")
    assoc_proteins = []
    for uid, edata in assoc_edges:
        nd = _node_attr(G, uid)
        assoc_proteins.append({
            "uniprot_id":    uid,
            "gene_name":     nd.get("gene_name", ""),
            "protein_name":  nd.get("protein_name", ""),
            "overall_score": edata.get("overall_score", 0),
            "genetic_score": edata.get("genetic_score", 0),
            "drug_score":    edata.get("drug_score", 0),
        })
    assoc_proteins.sort(key=lambda x: -x["overall_score"])
    result["associated_proteins"] = assoc_proteins[:30]

    # ── 相关药物（HAS_INDICATION 入边） ──
    drug_edges = _neighbors_by_rel(G, did, "HAS_INDICATION", direction="in")
    drugs = []
    for ik, edata in drug_edges:
        nd = _node_attr(G, ik)
        drugs.append({
            "inchi_key":  ik,
            "chembl_id":  nd.get("chembl_id", ""),
            "pref_name":  nd.get("pref_name", ""),
            "max_phase":  nd.get("max_phase", 0),
            "ind_phase":  edata.get("max_phase", 0),
        })
    drugs.sort(key=lambda x: -(x["max_phase"] or 0))
    result["drugs"] = drugs

    # ── 临床试验（按疾病名关键词搜索） ──
    disease_name = node.get("name", "")
    with _db("clinicaltrials") as conn:
        ct_rows = _rows(conn, """
            SELECT s.nct_id, s.brief_title, s.overall_status, s.phase, s.enrollment
            FROM studies s
            JOIN conditions c ON c.nct_id = s.nct_id
            WHERE lower(c.name) LIKE lower(?)
            ORDER BY s.enrollment DESC NULLS LAST
            LIMIT 30
        """, (f"%{disease_name}%",))
    result["clinical_trials"] = ct_rows

    # ── 相关变异（ClinVar） ──
    with _db("clinvar") as conn:
        # 用疾病名模糊匹配 condition_name
        var_rows = _rows(conn, """
            SELECT v.name, v.gene_symbol, v.variant_type,
                   vc.condition_name, vc.clinical_significance, v.review_stars
            FROM variants v
            JOIN variant_conditions vc ON vc.variation_id = v.variation_id
            WHERE lower(vc.condition_name) LIKE lower(?)
              AND vc.clinsig_simple IN ('Pathogenic','Likely pathogenic')
            ORDER BY v.review_stars DESC
            LIMIT 30
        """, (f"%{disease_name}%",))
    result["variants"] = var_rows

    return result


# ── 快捷搜索：模糊匹配入口 ────────────────────────────────────────────────────

def search(query: str, G, entity_types=("Compound", "Protein", "Disease")) -> list[dict]:
    """
    全局模糊搜索，返回命中列表 [{type, id, name, score}, ...]
    score: 0=完全匹配, 1=前缀匹配, 2=包含匹配
    """
    q = query.strip().lower()
    hits = []
    for nid, d in G.nodes(data=True):
        etype = d.get("type", "")
        if etype not in entity_types:
            continue
        name = (d.get("pref_name") or d.get("gene_name") or
                d.get("name") or "").lower()
        if name == q:
            hits.append({"type": etype, "id": nid, "name": name, "score": 0})
        elif name.startswith(q):
            hits.append({"type": etype, "id": nid, "name": name, "score": 1})
        elif q in name:
            hits.append({"type": etype, "id": nid, "name": name, "score": 2})
    hits.sort(key=lambda x: x["score"])
    return hits[:20]
