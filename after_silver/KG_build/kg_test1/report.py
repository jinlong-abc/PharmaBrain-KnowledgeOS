"""
report.py  —  将 queries.py 返回的字典渲染为 Markdown（.md）报告

用法（代码）:
    from report import render_md, save_md, save_pdf
    data = query_compound("imatinib", G)
    md   = render_md(data)
    path = save_md(data, md)
    # save_pdf(path)   # 需要系统安装 pandoc

用法（命令行）: 见 main.py
"""
import os
import re
import subprocess
from datetime import datetime
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent))
from config import REPORTS_DIR


# ── 工具 ───────────────────────────────────────────────────────────────────────

def _phase_label(phase: int | None) -> str:
    labels = {0: "未上市/临床前", 1: "I期", 2: "II期", 3: "III期", 4: "已上市"}
    return labels.get(phase, str(phase) if phase is not None else "-")

def _fmt_val(val, unit="nM") -> str:
    if val is None:
        return "-"
    return f"{val:,.2f} {unit}" if isinstance(val, float) else f"{val} {unit}"

def _md_table(headers: list[str], rows: list[list]) -> str:
    if not rows:
        return "_无数据_\n"
    sep = "|".join(["---"] * len(headers))
    hdr = "| " + " | ".join(headers) + " |"
    divider = f"|{sep}|"
    lines = [hdr, divider]
    for row in rows:
        cells = [str(c) if c is not None else "-" for c in row]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"

def _section(title: str, level: int = 2) -> str:
    return f"\n{'#' * level} {title}\n\n"

def _timestamp() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


# ── 化合物报告 ─────────────────────────────────────────────────────────────────

def _render_compound(data: dict) -> str:
    m = data["meta"]
    name = m.get("pref_name") or data.get("node_id", "未知")
    parts = []

    # 标题
    parts.append(f"# 化合物档案：{name}\n")
    parts.append(f"> 生成时间：{_timestamp()} | 数据来源：PharmaBrain KnowledgeOS\n")

    # 基本信息
    parts.append(_section("基本信息"))
    info_rows = [
        ["首选名称",   name],
        ["ChEMBL ID",  m.get("chembl_id") or "-"],
        ["InChIKey",   m.get("inchi_key") or "-"],
        ["开发阶段",   _phase_label(m.get("max_phase"))],
        ["分子类型",   m.get("molecule_type") or "-"],
        ["SMILES",     m.get("smiles") or "-"],
    ]
    parts.append(_md_table(["字段", "值"], info_rows))

    # 交叉引用
    xrefs = data.get("meta", {}).get("xrefs", [])
    if xrefs:
        parts.append(_section("外部数据库 ID", 3))
        src_names = {1: "ChEMBL", 2: "DrugBank", 7: "ChEBI", 14: "FDA SRS",
                     22: "PubChem CID", 31: "DrugCentral"}
        xref_rows = [[src_names.get(r.get("src_id", 0), f"src={r.get('src_id')}"),
                      r.get("external_id", "-")] for r in xrefs]
        parts.append(_md_table(["数据库", "ID"], xref_rows))

    # 靶点
    targets = data.get("targets", [])
    parts.append(_section(f"已知靶点（{len(targets)} 个）"))
    if targets:
        rows = [[
            t["gene_name"] or t["uniprot_id"],
            t["uniprot_id"],
            t["organism"],
            t["activity_type"],
            t["relation"],
            _fmt_val(t["value_nm"]),
            t["source_db"],
        ] for t in targets[:50]]
        parts.append(_md_table(
            ["基因", "UniProt ID", "物种", "活性类型", "关系", "活性值", "来源"],
            rows))
        if len(targets) > 50:
            parts.append(f"\n> 仅显示前 50 个靶点，共 {len(targets)} 个。\n")
    else:
        parts.append("_暂无靶点数据_\n")

    # 适应症
    indications = data.get("indications", [])
    parts.append(_section(f"适应症（{len(indications)} 个）"))
    if indications:
        rows = [[i["name"] or i["disease_id"],
                 i["disease_id"],
                 _phase_label(i.get("max_phase")),
                 i.get("source_db", "")] for i in indications]
        parts.append(_md_table(["疾病名称", "疾病 ID", "最高临床期", "来源"], rows))
    else:
        parts.append("_暂无适应症数据_\n")

    # 副作用
    side_effects = data.get("side_effects", [])
    parts.append(_section(f"已知副作用（{len(side_effects)} 条）"))
    if side_effects:
        se_rows = [[se] for se in side_effects[:100]]
        parts.append(_md_table(["MedDRA 术语"], se_rows))
        if len(side_effects) > 100:
            parts.append(f"\n> 仅显示前 100 条，共 {len(side_effects)} 条。\n")
    else:
        parts.append("_暂无副作用数据（SIDER/DrugCentral）_\n")

    # 临床试验
    cts = data.get("clinical_trials", [])
    parts.append(_section(f"临床试验（{len(cts)} 项）"))
    if cts:
        ct_rows = [[c["nct_id"], c["title"][:60] + ("..." if len(c["title"]) > 60 else ""),
                    c["status"], c["phase"] or "-",
                    c["condition"][:40] if c.get("condition") else "-",
                    c.get("enrollment") or "-"] for c in cts[:30]]
        parts.append(_md_table(["NCT 号", "标题", "状态", "期别", "适应症", "入组人数"], ct_rows))
    else:
        parts.append("_暂无匹配的临床试验记录_\n")

    # PROTAC 信息
    protac = data.get("protac_info", [])
    if protac:
        parts.append(_section(f"降解剂（PROTAC）活性数据（{len(protac)} 条）"))
        rows = [[p.get("target_name", "-"), p.get("e3_ligase", "-"),
                 _fmt_val(p.get("dc50_nm")),
                 f"{p.get('dmax_pct', '-')}%",
                 p.get("article_doi", "-")[:40]] for p in protac]
        parts.append(_md_table(["靶蛋白", "E3 连接酶", "DC50", "Dmax", "DOI"], rows))

    # PDB 结构
    pdbs = data.get("pdb_structures", [])
    parts.append(_section(f"相关 PDB 结构（通过靶点蛋白，{len(pdbs)} 个）"))
    if pdbs:
        rows = [[p.get("pdb_id", "-"), p.get("uniprot_id", "-"),
                 p.get("resolution", "-"), p.get("method", "-"),
                 (p.get("title", "") or "")[:50]] for p in pdbs]
        parts.append(_md_table(["PDB ID", "UniProt", "分辨率 (Å)", "方法", "标题"], rows))
    else:
        parts.append("_暂无 PDB 结构数据_\n")

    # 靶点间 PPI
    ppi = data.get("ppi_among_targets", [])
    if ppi:
        parts.append(_section(f"靶点蛋白互作网络（STRING，{len(ppi)} 对）"))
        rows = [[p["gene_a"], p["gene_b"], p["score"]] for p in ppi]
        parts.append(_md_table(["蛋白 A", "蛋白 B", "STRING 综合评分"], rows))

    return "\n".join(parts)


# ── 蛋白质报告 ─────────────────────────────────────────────────────────────────

def _render_protein(data: dict) -> str:
    m = data["meta"]
    gene  = m.get("gene_name") or m.get("uniprot_id", "未知")
    uid   = m.get("uniprot_id", "")
    parts = []

    parts.append(f"# 蛋白质档案：{gene}（{uid}）\n")
    parts.append(f"> 生成时间：{_timestamp()} | 数据来源：PharmaBrain KnowledgeOS\n")

    # 基本信息
    parts.append(_section("基本信息"))
    info_rows = [
        ["UniProt ID",  uid],
        ["基因名",      gene],
        ["蛋白质名",    m.get("protein_name", "-")],
        ["物种",        m.get("organism", "-")],
        ["序列长度",    f"{m.get('seq_length', '-')} aa"],
        ["分子量",      f"{m.get('mass_da', '-')} Da"],
        ["EC 编号",     m.get("ec_number") or "-"],
        ["亚细胞定位",  " / ".join(m.get("subcellular_locations", [])) or "-"],
    ]
    parts.append(_md_table(["字段", "值"], info_rows))

    # GO 注释（分 namespace 分组）
    go_all = data.get("go_annotations", [])
    ns_map = {"biological_process": "生物学过程 (BP)",
              "molecular_function": "分子功能 (MF)",
              "cellular_component": "细胞组分 (CC)"}
    parts.append(_section(f"GO 功能注释（{len(go_all)} 条）"))
    for ns_key, ns_label in ns_map.items():
        ns_rows = [g for g in go_all if g.get("namespace") == ns_key]
        if ns_rows:
            parts.append(_section(f"{ns_label}（{len(ns_rows)} 条）", 3))
            rows = [[g["go_id"], g["name"], g["evidence_code"], g.get("qualifier", "")]
                    for g in ns_rows[:30]]
            parts.append(_md_table(["GO ID", "功能名称", "证据码", "限定词"], rows))

    # 通路
    pathways = data.get("pathways", [])
    parts.append(_section(f"参与通路（{len(pathways)} 条）"))
    if pathways:
        rows = [[p["pathway_id"], p["name"], p.get("source_db", "")] for p in pathways[:50]]
        parts.append(_md_table(["通路 ID", "通路名称", "来源"], rows))
    else:
        parts.append("_暂无通路数据_\n")

    # PPI 邻居
    ppi = data.get("ppi_neighbors", [])
    parts.append(_section(f"蛋白质互作伙伴（STRING，{len(ppi)} 个）"))
    if ppi:
        rows = [[p["gene_name"] or p["uniprot_id"], p["uniprot_id"],
                 p["combined_score"], p["exp_score"], p["db_score"]]
                for p in ppi]
        parts.append(_md_table(["基因名", "UniProt ID", "综合评分", "实验评分", "数据库评分"], rows))
    else:
        parts.append("_暂无高置信度 PPI 数据_\n")

    # 靶向化合物
    targeting = data.get("targeting_compounds", [])
    parts.append(_section(f"靶向该蛋白的化合物（{len(targeting)} 个）"))
    if targeting:
        rows = [[t["pref_name"] or t["chembl_id"] or t["inchi_key"][:12] + "...",
                 t["chembl_id"], _phase_label(t["max_phase"]),
                 t["activity_type"], _fmt_val(t["value_nm"]), t["source_db"]]
                for t in targeting[:50]]
        parts.append(_md_table(
            ["化合物名称", "ChEMBL ID", "开发阶段", "活性类型", "活性值", "来源"], rows))
        if len(targeting) > 50:
            parts.append(f"\n> 仅显示前 50 个，共 {len(targeting)} 个。\n")
    else:
        parts.append("_暂无靶向化合物数据_\n")

    # 疾病关联
    diseases = data.get("disease_associations", [])
    parts.append(_section(f"疾病关联（Open Targets，{len(diseases)} 条）"))
    if diseases:
        rows = [[d["name"] or d["disease_id"], d["disease_id"],
                 f"{d['overall_score']:.3f}", f"{d['genetic_score']:.3f}",
                 f"{d['drug_score']:.3f}", f"{d['literature_score']:.3f}"]
                for d in diseases]
        parts.append(_md_table(
            ["疾病名称", "疾病 ID", "总评分", "遗传证据", "药物证据", "文献证据"], rows))
    else:
        parts.append("_暂无 Open Targets 疾病关联数据_\n")

    # ClinVar 变异
    variants = data.get("variants", [])
    parts.append(_section(f"已知致病变异（ClinVar，{len(variants)} 条）"))
    if variants:
        rows = [[v.get("name", "-")[:50], v.get("variant_type", "-"),
                 v.get("condition_name", "-")[:40],
                 v.get("clinical_significance", "-"),
                 v.get("review_stars", "-")] for v in variants]
        parts.append(_md_table(
            ["变异名称", "变异类型", "相关疾病", "临床意义", "证据星级"], rows))
    else:
        parts.append("_暂无 ClinVar 致病变异数据_\n")

    # PDB 结构
    pdbs = data.get("pdb_structures", [])
    parts.append(_section(f"PDB 三维结构（{len(pdbs)} 个）"))
    if pdbs:
        rows = [[p.get("pdb_id", "-"), p.get("resolution", "-"),
                 p.get("method", "-"), p.get("deposited_date", "-"),
                 (p.get("title", "") or "")[:50]] for p in pdbs]
        parts.append(_md_table(["PDB ID", "分辨率 (Å)", "方法", "入库日期", "标题"], rows))
    else:
        parts.append("_暂无 PDB 结构_\n")

    # DepMap 依赖
    deps = data.get("depmap_dependencies", [])
    if deps:
        parts.append(_section(f"DepMap 癌细胞依赖性（前 {len(deps)} 个细胞系）"))
        rows = [[d.get("cell_line_name", "-"), d.get("primary_disease", "-"),
                 d.get("lineage", "-"), f"{d.get('probability', 0):.3f}"]
                for d in deps]
        parts.append(_md_table(["细胞系", "原发疾病", "谱系", "依赖概率"], rows))

    return "\n".join(parts)


# ── 疾病报告 ───────────────────────────────────────────────────────────────────

def _render_disease(data: dict) -> str:
    m = data["meta"]
    name = m.get("name") or m.get("disease_id", "未知")
    parts = []

    parts.append(f"# 疾病档案：{name}\n")
    parts.append(f"> 生成时间：{_timestamp()} | 数据来源：PharmaBrain KnowledgeOS\n")

    parts.append(_section("基本信息"))
    info_rows = [
        ["疾病 ID",      m.get("disease_id", "-")],
        ["疾病名称",     name],
        ["治疗领域",     m.get("therapeutic_areas", "-")],
        ["描述",         (m.get("description") or "-")[:300]],
    ]
    parts.append(_md_table(["字段", "值"], info_rows))

    # 相关靶点
    proteins = data.get("associated_proteins", [])
    parts.append(_section(f"关联靶点（Open Targets，{len(proteins)} 个）"))
    if proteins:
        rows = [[p["gene_name"] or p["uniprot_id"], p["uniprot_id"],
                 f"{p['overall_score']:.3f}", f"{p['genetic_score']:.3f}",
                 f"{p['drug_score']:.3f}"] for p in proteins]
        parts.append(_md_table(
            ["基因名", "UniProt ID", "总评分", "遗传证据", "药物证据"], rows))
    else:
        parts.append("_暂无关联靶点数据_\n")

    # 相关药物
    drugs = data.get("drugs", [])
    approved = [d for d in drugs if (d.get("max_phase") or 0) >= 4]
    clinical = [d for d in drugs if 0 < (d.get("max_phase") or 0) < 4]

    parts.append(_section(f"相关药物（共 {len(drugs)} 个）"))

    parts.append(_section(f"已上市药物（Phase 4，{len(approved)} 个）", 3))
    if approved:
        rows = [[d["pref_name"] or d["chembl_id"], d["chembl_id"],
                 d["inchi_key"][:15] + "..."] for d in approved]
        parts.append(_md_table(["药物名称", "ChEMBL ID", "InChIKey"], rows))
    else:
        parts.append("_暂无已上市药物_\n")

    parts.append(_section(f"临床阶段药物（{len(clinical)} 个）", 3))
    if clinical:
        rows = [[d["pref_name"] or d["chembl_id"], d["chembl_id"],
                 _phase_label(d.get("ind_phase") or d.get("max_phase"))]
                for d in clinical[:30]]
        parts.append(_md_table(["药物名称", "ChEMBL ID", "临床期"], rows))
    else:
        parts.append("_暂无临床阶段药物_\n")

    # 临床试验
    cts = data.get("clinical_trials", [])
    parts.append(_section(f"临床试验（{len(cts)} 项）"))
    if cts:
        rows = [[c.get("nct_id", "-"),
                 (c.get("brief_title") or "")[:60] + ("..." if len(c.get("brief_title") or "") > 60 else ""),
                 c.get("overall_status", "-"), c.get("phase", "-"),
                 c.get("enrollment") or "-"] for c in cts]
        parts.append(_md_table(["NCT 号", "标题", "状态", "期别", "入组人数"], rows))
    else:
        parts.append("_暂无临床试验数据_\n")

    # ClinVar 变异
    variants = data.get("variants", [])
    parts.append(_section(f"相关致病变异（ClinVar，{len(variants)} 条）"))
    if variants:
        rows = [[v.get("name", "-")[:50], v.get("gene_symbol", "-"),
                 v.get("variant_type", "-"), v.get("clinical_significance", "-"),
                 v.get("review_stars", "-")] for v in variants]
        parts.append(_md_table(["变异名称", "基因", "变异类型", "临床意义", "证据星级"], rows))
    else:
        parts.append("_暂无 ClinVar 数据_\n")

    return "\n".join(parts)


# ── 公共接口 ───────────────────────────────────────────────────────────────────

def render_md(data: dict) -> str:
    """将 query_* 返回的字典渲染为 Markdown 字符串"""
    if "error" in data:
        return f"# 查询错误\n\n> {data['error']}\n"

    etype = data.get("entity_type", "")
    if etype == "Compound":
        return _render_compound(data)
    elif etype == "Protein":
        return _render_protein(data)
    elif etype == "Disease":
        return _render_disease(data)
    else:
        return f"# 未知实体类型\n\n`{etype}`\n"


def _safe_filename(name: str) -> str:
    return re.sub(r'[\\/*?:"<>|]', "_", name)[:60]


def save_md(data: dict, md: str) -> Path:
    """保存 Markdown 文件，返回文件路径"""
    os.makedirs(REPORTS_DIR, exist_ok=True)
    etype = data.get("entity_type", "unknown")
    meta  = data.get("meta", {})
    label = (meta.get("pref_name") or meta.get("gene_name") or
             meta.get("name") or data.get("node_id", "report"))
    fname = f"{etype}_{_safe_filename(label)}.md"
    path  = Path(REPORTS_DIR) / fname
    path.write_text(md, encoding="utf-8")
    print(f"  报告已保存: {path}")
    return path


def save_pdf(md_path: Path) -> Path | None:
    """
    调用 pandoc 将 .md 转换为 .pdf（需系统安装 pandoc + xelatex/wkhtmltopdf）
    返回 PDF 路径，失败则返回 None
    """
    pdf_path = md_path.with_suffix(".pdf")
    try:
        result = subprocess.run(
            ["pandoc", str(md_path), "-o", str(pdf_path),
             "--pdf-engine=xelatex",
             "-V", "CJKmainfont=Noto Sans CJK SC",
             "-V", "geometry:margin=2cm",
             "--toc"],
            capture_output=True, text=True, timeout=60
        )
        if result.returncode == 0:
            print(f"  PDF 已生成: {pdf_path}")
            return pdf_path
        else:
            print(f"  pandoc 转换失败: {result.stderr[:200]}")
            # 尝试 wkhtmltopdf（通过 HTML 中转）
            html_path = md_path.with_suffix(".html")
            subprocess.run(
                ["pandoc", str(md_path), "-o", str(html_path),
                 "--standalone", "--metadata", "title=PharmaBrain KG Report"],
                capture_output=True, timeout=30
            )
            r2 = subprocess.run(
                ["wkhtmltopdf", str(html_path), str(pdf_path)],
                capture_output=True, timeout=60
            )
            if r2.returncode == 0:
                html_path.unlink(missing_ok=True)
                print(f"  PDF 已生成（via wkhtmltopdf）: {pdf_path}")
                return pdf_path
    except FileNotFoundError:
        print("  未找到 pandoc，跳过 PDF 生成（请安装：sudo apt install pandoc texlive-xetex）")
    except subprocess.TimeoutExpired:
        print("  PDF 生成超时")
    return None
