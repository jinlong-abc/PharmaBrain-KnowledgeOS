#!/data/miniconda3/bin/python
"""
build_kg.py  —  从银层 SQLite 数据库构建 NetworkX 知识图谱并序列化为 pickle。

节点类型（node attr: type）:
  Protein   主键: uniprot_id
  Compound  主键: inchi_key
  Disease   主键: disease_id  (opentargets disease_id)
  GOTerm    主键: go_id
  Pathway   主键: pathway_id  (Reactome)

边类型（edge attr: rel）:
  TARGETS           Compound → Protein      (ChEMBL + BindingDB)
  INTERACTS_WITH    Protein  ↔ Protein      (STRING)
  ANNOTATED_WITH    Protein  → GOTerm       (GO)
  PARTICIPATES_IN   Protein  → Pathway      (Reactome)
  HAS_INDICATION    Compound → Disease      (ChEMBL drug_indications)
  ASSOCIATED_WITH   Protein  → Disease      (Open Targets)

用法:
  python build_kg.py [--quick]
  --quick: 仅加载前 5000 个化合物 + STRING score>=900，适合快速测试
"""
import sqlite3, pickle, sys, time, argparse
from pathlib import Path

import networkx as nx

sys.path.insert(0, str(Path(__file__).parent))
from config import (
    silver, KG_PICKLE, STRING_SCORE_MIN, CHEMBL_CONFIDENCE_MIN,
    CHEMBL_ACTIVITY_TYPES, OT_SCORE_MIN, MAX_COMPOUNDS, MAX_PPI_EDGES,
)

# ── 工具函数 ───────────────────────────────────────────────────────────────────

def db(name):
    conn = sqlite3.connect(silver(name))
    conn.row_factory = sqlite3.Row
    return conn

def progress(msg, t0=None):
    elapsed = f"  [{time.time()-t0:.1f}s]" if t0 else ""
    print(f"  {msg}{elapsed}")

# ── 各层加载函数 ───────────────────────────────────────────────────────────────

def load_proteins(G: nx.MultiDiGraph):
    """UniProt → Protein 节点"""
    print("[1/6] 加载蛋白质节点 (UniProt)...")
    t = time.time()
    with db("uniprot") as conn:
        rows = conn.execute("""
            SELECT accession, gene_name, protein_name, organism,
                   seq_length, mass_dalton, ec_number
            FROM proteins
        """).fetchall()
    for r in rows:
        G.add_node(
            r["accession"],
            type="Protein",
            uniprot_id=r["accession"],
            gene_name=r["gene_name"] or "",
            protein_name=r["protein_name"] or "",
            organism=r["organism"] or "",
            seq_length=r["seq_length"],
            mass_da=r["mass_dalton"],
            ec_number=r["ec_number"] or "",
        )
    progress(f"蛋白质节点: {len(rows):,} 个", t)


def load_compounds(G: nx.MultiDiGraph, limit=None):
    """ChEMBL → Compound 节点（只加载有活性数据或 max_phase>0 的化合物）"""
    print("[2/6] 加载化合物节点 (ChEMBL)...")
    t = time.time()
    lim_sql = f"LIMIT {limit}" if limit else ""
    with db("chembl") as conn:
        rows = conn.execute(f"""
            SELECT DISTINCT c.chembl_id, c.pref_name, c.max_phase,
                            c.molecule_type, c.canonical_smiles, c.standard_inchi_key
            FROM compounds c
            WHERE c.standard_inchi_key IS NOT NULL
              AND c.standard_inchi_key != ''
              AND (
                    c.max_phase > 0
                    OR EXISTS (
                        SELECT 1 FROM activities a
                        WHERE a.molecule_chembl_id = c.chembl_id
                          AND a.confidence_score >= {CHEMBL_CONFIDENCE_MIN}
                    )
              )
            ORDER BY c.max_phase DESC NULLS LAST
            {lim_sql}
        """).fetchall()
    for r in rows:
        G.add_node(
            r["standard_inchi_key"],
            type="Compound",
            inchi_key=r["standard_inchi_key"],
            chembl_id=r["chembl_id"] or "",
            pref_name=r["pref_name"] or "",
            max_phase=r["max_phase"] or 0,
            molecule_type=r["molecule_type"] or "",
            smiles=r["canonical_smiles"] or "",
        )
    progress(f"化合物节点: {len(rows):,} 个", t)


def load_diseases(G: nx.MultiDiGraph):
    """Open Targets → Disease 节点"""
    print("[3/6] 加载疾病节点 (Open Targets)...")
    t = time.time()
    with db("opentargets") as conn:
        rows = conn.execute("""
            SELECT disease_id, name, description, therapeutic_areas
            FROM diseases
        """).fetchall()
    for r in rows:
        G.add_node(
            f"D:{r['disease_id']}",
            type="Disease",
            disease_id=r["disease_id"],
            name=r["name"] or "",
            description=(r["description"] or "")[:200],
            therapeutic_areas=r["therapeutic_areas"] or "",
        )
    progress(f"疾病节点: {len(rows):,} 个", t)


def load_go_terms(G: nx.MultiDiGraph):
    """GO → GOTerm 节点"""
    print("[4/6] 加载 GO 术语节点...")
    t = time.time()
    with db("go") as conn:
        rows = conn.execute("""
            SELECT go_id, name, namespace, definition
            FROM terms
            WHERE is_obsolete = 0
        """).fetchall()
    for r in rows:
        G.add_node(
            r["go_id"],
            type="GOTerm",
            go_id=r["go_id"],
            name=r["name"] or "",
            namespace=r["namespace"] or "",
        )
    progress(f"GO 术语节点: {len(rows):,} 个", t)


def load_pathways(G: nx.MultiDiGraph):
    """Reactome → Pathway 节点"""
    print("[5/6] 加载通路节点 (Reactome)...")
    t = time.time()
    with db("reactome") as conn:
        rows = conn.execute("""
            SELECT pathway_id, name, is_disease
            FROM pathways
        """).fetchall()
    for r in rows:
        G.add_node(
            r["pathway_id"],
            type="Pathway",
            pathway_id=r["pathway_id"],
            name=r["name"] or "",
            is_disease=bool(r["is_disease"]),
        )
    progress(f"通路节点: {len(rows):,} 个", t)


# ── 边加载 ─────────────────────────────────────────────────────────────────────

def load_edges(G: nx.MultiDiGraph, string_score_min, max_ppi):
    print("[6/6] 加载边...")

    # 建立快速查找集合
    protein_nodes  = {n for n, d in G.nodes(data=True) if d.get("type") == "Protein"}
    compound_nodes = {n for n, d in G.nodes(data=True) if d.get("type") == "Compound"}
    disease_nodes  = {n for n, d in G.nodes(data=True) if d.get("type") == "Disease"}
    go_nodes       = {n for n, d in G.nodes(data=True) if d.get("type") == "GOTerm"}
    pathway_nodes  = {n for n, d in G.nodes(data=True) if d.get("type") == "Pathway"}

    # ── TARGETS: Compound → Protein (ChEMBL) ──────────────────────────────────
    print("  6.1 TARGETS 边 (ChEMBL activities)...")
    t = time.time()
    act_types_sql = "','".join(CHEMBL_ACTIVITY_TYPES)
    with db("chembl") as conn:
        rows = conn.execute(f"""
            SELECT a.molecule_chembl_id, tu.uniprot_accession,
                   a.standard_type, a.standard_relation,
                   a.standard_value, a.standard_units,
                   a.confidence_score
            FROM activities a
            JOIN target_uniprot tu ON tu.target_chembl_id = a.target_chembl_id
            JOIN compounds c ON c.chembl_id = a.molecule_chembl_id
            WHERE a.confidence_score >= {CHEMBL_CONFIDENCE_MIN}
              AND a.standard_type IN ('{act_types_sql}')
              AND c.standard_inchi_key IS NOT NULL
              AND a.standard_value IS NOT NULL
        """).fetchall()

    # chembl_id → inchi_key 映射
    with db("chembl") as conn:
        cid2ik = dict(conn.execute(
            "SELECT chembl_id, standard_inchi_key FROM compounds "
            "WHERE standard_inchi_key IS NOT NULL"
        ).fetchall())

    cnt = 0
    for r in rows:
        ik = cid2ik.get(r["molecule_chembl_id"])
        up = r["uniprot_accession"]
        if ik in compound_nodes and up in protein_nodes:
            G.add_edge(ik, up, rel="TARGETS",
                       activity_type=r["standard_type"],
                       relation=r["standard_relation"] or "",
                       value_nm=r["standard_value"],
                       units=r["standard_units"] or "",
                       confidence=r["confidence_score"],
                       source_db="ChEMBL")
            cnt += 1
    progress(f"TARGETS 边: {cnt:,} 条", t)

    # ── TARGETS: Compound → Protein (BindingDB) ────────────────────────────────
    print("  6.2 TARGETS 边补充 (BindingDB)...")
    t = time.time()
    with db("bindingdb") as conn:
        rows = conn.execute("""
            SELECT m.ligand_inchi_key, m.target_uniprot,
                   m.assay_type, m.value_nm
            FROM measurements m
            WHERE m.ligand_inchi_key IS NOT NULL
              AND m.target_uniprot IS NOT NULL
              AND m.value_nm IS NOT NULL
        """).fetchall()
    cnt = 0
    for r in rows:
        ik = r["ligand_inchi_key"]
        up = r["target_uniprot"]
        if ik in compound_nodes and up in protein_nodes:
            if not G.has_edge(ik, up):   # 避免与 ChEMBL 完全重复
                G.add_edge(ik, up, rel="TARGETS",
                           activity_type=r["assay_type"] or "",
                           value_nm=r["value_nm"],
                           source_db="BindingDB")
                cnt += 1
    progress(f"BindingDB 补充 TARGETS 边: {cnt:,} 条", t)

    # ── INTERACTS_WITH: Protein ↔ Protein (STRING) ────────────────────────────
    print(f"  6.3 INTERACTS_WITH 边 (STRING, score≥{string_score_min})...")
    t = time.time()
    # UniProt → STRING ENSP 映射（从 uniprot xrefs）
    with db("uniprot") as conn:
        xref_rows = conn.execute("""
            SELECT accession, external_id FROM xrefs
            WHERE db_name = 'STRING'
        """).fetchall()
    ensp2uni = {r["external_id"]: r["accession"] for r in xref_rows}

    lim_sql = f"LIMIT {max_ppi}" if max_ppi else ""
    with db("string") as conn:
        rows = conn.execute(f"""
            SELECT protein_a, protein_b, combined_score,
                   score_experiments, score_experiments_tr,
                   score_database, score_database_tr,
                   score_textmining, score_textmining_tr,
                   score_coexpression
            FROM interactions
            WHERE combined_score >= {string_score_min}
            {lim_sql}
        """).fetchall()
    cnt = 0
    for r in rows:
        u1 = ensp2uni.get(r["protein_a"])
        u2 = ensp2uni.get(r["protein_b"])
        if u1 and u2 and u1 in protein_nodes and u2 in protein_nodes and u1 != u2:
            G.add_edge(u1, u2, rel="INTERACTS_WITH",
                       combined_score=r["combined_score"],
                       exp_score=r["score_experiments"] or 0,
                       db_score=r["score_database"] or 0,
                       textmining_score=r["score_textmining"] or 0,
                       coexp_score=r["score_coexpression"] or 0,
                       source_db="STRING")
            cnt += 1
    progress(f"INTERACTS_WITH 边: {cnt:,} 条", t)

    # ── ANNOTATED_WITH: Protein → GOTerm ──────────────────────────────────────
    print("  6.4 ANNOTATED_WITH 边 (GO)...")
    t = time.time()
    with db("go") as conn:
        rows = conn.execute("""
            SELECT uniprot_acc, go_id, evidence_code, aspect, qualifier
            FROM protein_annotations
            WHERE is_not = 0
        """).fetchall()
    cnt = 0
    for r in rows:
        up = r["uniprot_acc"]
        gid = r["go_id"]
        if up in protein_nodes and gid in go_nodes:
            G.add_edge(up, gid, rel="ANNOTATED_WITH",
                       evidence_code=r["evidence_code"] or "",
                       aspect=r["aspect"] or "",
                       qualifier=r["qualifier"] or "",
                       source_db="GO")
            cnt += 1
    progress(f"ANNOTATED_WITH 边: {cnt:,} 条", t)

    # ── PARTICIPATES_IN: Protein → Pathway (Reactome) ─────────────────────────
    print("  6.5 PARTICIPATES_IN 边 (Reactome)...")
    t = time.time()
    with db("reactome") as conn:
        rows = conn.execute("""
            SELECT uniprot_acc, pathway_id, evidence_code
            FROM protein_pathways
        """).fetchall()
    cnt = 0
    for r in rows:
        up = r["uniprot_acc"]
        pid = r["pathway_id"]
        if up in protein_nodes and pid in pathway_nodes:
            G.add_edge(up, pid, rel="PARTICIPATES_IN",
                       evidence_code=r["evidence_code"] or "",
                       source_db="Reactome")
            cnt += 1
    progress(f"PARTICIPATES_IN 边: {cnt:,} 条", t)

    # ── HAS_INDICATION: Compound → Disease (ChEMBL) ───────────────────────────
    print("  6.6 HAS_INDICATION 边 (ChEMBL drug_indications)...")
    t = time.time()
    with db("chembl") as conn:
        rows = conn.execute("""
            SELECT c.standard_inchi_key, di.efo_id, di.max_phase_for_ind,
                   di.mesh_heading, di.efo_term
            FROM drug_indications di
            JOIN compounds c ON c.chembl_id = di.molecule_chembl_id
            WHERE c.standard_inchi_key IS NOT NULL
              AND di.efo_id IS NOT NULL
        """).fetchall()
    cnt = 0
    for r in rows:
        ik = r["standard_inchi_key"]
        # ChEMBL 用 "EFO:0000404"，OT 用 "EFO_0000404"  → 统一转换
        efo_normalized = r["efo_id"].replace(":", "_")
        did = f"D:{efo_normalized}"
        if ik in compound_nodes and did in disease_nodes:
            G.add_edge(ik, did, rel="HAS_INDICATION",
                       max_phase=r["max_phase_for_ind"] or 0,
                       mesh_heading=r["mesh_heading"] or "",
                       efo_term=r["efo_term"] or "",
                       source_db="ChEMBL")
            cnt += 1
    progress(f"HAS_INDICATION 边: {cnt:,} 条", t)

    # ── ASSOCIATED_WITH: Protein → Disease (Open Targets) ────────────────────
    print("  6.7 ASSOCIATED_WITH 边 (Open Targets)...")
    t = time.time()
    # UniProt 有 OpenTargets xref → external_id 就是 ENSG ID，与 OT associations.target_id 一致
    with db("uniprot") as conn:
        ensg2uni = dict(conn.execute("""
            SELECT external_id, accession FROM xrefs
            WHERE db_name = 'OpenTargets'
        """).fetchall())
    with db("opentargets") as conn:
        rows = conn.execute(f"""
            SELECT target_id, disease_id, overall_score,
                   genetic_score, drug_score, literature_score
            FROM associations
            WHERE overall_score >= {OT_SCORE_MIN}
        """).fetchall()
    cnt = 0
    for r in rows:
        uni = ensg2uni.get(r["target_id"])
        did = f"D:{r['disease_id']}"
        if uni and uni in protein_nodes and did in disease_nodes:
            G.add_edge(uni, did, rel="ASSOCIATED_WITH",
                       overall_score=r["overall_score"],
                       genetic_score=r["genetic_score"] or 0.0,
                       drug_score=r["drug_score"] or 0.0,
                       literature_score=r["literature_score"] or 0.0,
                       source_db="OpenTargets")
            cnt += 1
    progress(f"ASSOCIATED_WITH 边: {cnt:,} 条", t)


# ── 主流程 ─────────────────────────────────────────────────────────────────────

def build(quick=False):
    t_total = time.time()
    G = nx.MultiDiGraph()
    G.graph["version"] = "kg_test1"
    G.graph["description"] = "PharmaBrain KnowledgeOS 测试知识图谱"

    string_score = 900 if quick else STRING_SCORE_MIN
    max_ppi      = 300_000 if quick else MAX_PPI_EDGES
    max_cpd      = 5_000   if quick else MAX_COMPOUNDS

    print(f"\n{'='*60}")
    print(f"  构建知识图谱 ({'快速模式' if quick else '完整模式'})")
    print(f"  STRING score ≥ {string_score}  |  化合物上限: {max_cpd or '不限'}")
    print(f"{'='*60}\n")

    load_proteins(G)
    load_compounds(G, limit=max_cpd)
    load_diseases(G)
    load_go_terms(G)
    load_pathways(G)
    load_edges(G, string_score_min=string_score, max_ppi=max_ppi)

    # 统计
    type_cnt = {}
    for _, d in G.nodes(data=True):
        t = d.get("type", "?")
        type_cnt[t] = type_cnt.get(t, 0) + 1
    rel_cnt = {}
    for _, _, d in G.edges(data=True):
        r = d.get("rel", "?")
        rel_cnt[r] = rel_cnt.get(r, 0) + 1

    print(f"\n{'─'*40}")
    print("节点统计:")
    for k, v in sorted(type_cnt.items()):
        print(f"  {k:<20} {v:>10,}")
    print(f"  {'合计':<20} {G.number_of_nodes():>10,}")
    print("边统计:")
    for k, v in sorted(rel_cnt.items()):
        print(f"  {k:<25} {v:>10,}")
    print(f"  {'合计':<25} {G.number_of_edges():>10,}")
    print(f"{'─'*40}")

    # 保存
    print(f"\n保存图谱到 {KG_PICKLE} ...")
    with open(KG_PICKLE, "wb") as f:
        pickle.dump(G, f, protocol=pickle.HIGHEST_PROTOCOL)
    size_mb = Path(KG_PICKLE).stat().st_size / 1024 / 1024
    print(f"完成！文件大小: {size_mb:.1f} MB，总耗时: {time.time()-t_total:.1f}s")
    return G


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="构建 PharmaBrain 知识图谱")
    parser.add_argument("--quick", action="store_true", help="快速模式（小规模测试）")
    args = parser.parse_args()
    build(quick=args.quick)
