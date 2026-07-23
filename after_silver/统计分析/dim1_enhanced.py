#!/usr/bin/env python3
"""
Silver Layer 统计 - 增强版
新增功能:
  1. 实体去重: 跨库合并同类型实体, 统计真实去重规模并与 dim1 对比
  2. 多跳路径分析: 统计 3/4/5 跳链条的实体覆盖数量
      3跳: Disease-Gene-Protein, Disease-Gene-Pathway, Gene-Protein-Pathway,
            Compound-Protein-Pathway, Compound-Protein-Disease
      4跳: Disease-Gene-Protein-Pathway, Compound-Protein-Gene-Disease,
            Disease-Gene-Protein-GOTerm, Compound-Protein-Pathway-Protein2
      5跳: Disease-Gene-Protein-Compound-Disease2(药物重定向), Disease-Gene-Protein-Pathway-GOTerm
"""

import sqlite3
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.ticker as ticker
import matplotlib.patches as mpatches
import matplotlib.gridspec as gridspec
from pathlib import Path
import warnings
warnings.filterwarnings("ignore")

# ─── 路径 ─────────────────────────────────────────────────────────────────────
BASE_DIR  = Path(__file__).parent.parent
SILVER    = BASE_DIR / "data" / "silver"
OUTPUT_DIR = Path(__file__).parent / "output" / "dim1_enhanced"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
DIM1_DIR  = Path(__file__).parent / "output" / "dim1_scale"

ENTITY_COLORS = {
    "Protein":        "#4C72B0",
    "Gene":           "#55A868",
    "Disease":        "#C44E52",
    "Compound":       "#8172B2",
    "Drug":           "#CCB974",
    "Pathway":        "#64B5CD",
    "Variant":        "#E57C3A",
    "GO Term":        "#B07AA1",
    "Structure":      "#76B7B2",
    "Cell Line":      "#59A14F",
}

plt.rcParams.update({
    "font.family": ["DejaVu Sans", "sans-serif"],
    "figure.dpi": 150, "savefig.dpi": 200,
    "savefig.bbox": "tight",
    "axes.spines.top": False, "axes.spines.right": False,
})


# ═══════════════════════════════════════════════════════════════════════════════
# 工具: 打开多库连接
# ═══════════════════════════════════════════════════════════════════════════════

ALL_DBS = {
    "uniprot":     "uniprot.db",
    "gwas":        "gwas.db",
    "chembl":      "chembl.db",
    "reactome":    "reactome.db",
    "kegg":        "kegg.db",
    "string":      "string.db",
    "bindingdb":   "bindingdb.db",
    "opentargets": "opentargets.db",
    "go":          "go.db",
    "depmap":      "depmap.db",
    "clinvar":     "clinvar.db",
}


def make_conn(aliases: list):
    """创建内存连接并只挂载所需的库 (SQLite 最多 9 个 ATTACH)"""
    conn = sqlite3.connect(":memory:")
    conn.execute("PRAGMA journal_mode=MEMORY")
    for alias in aliases:
        fname = ALL_DBS.get(alias)
        if not fname:
            continue
        p = SILVER / fname
        if p.exists():
            conn.execute(f"ATTACH '{p}' AS {alias}")
        else:
            print(f"  [SKIP] {fname} not found")
    return conn


def scalar(conn, sql, label=""):
    try:
        r = conn.execute(sql).fetchone()
        return r[0] if r and r[0] is not None else 0
    except Exception as e:
        print(f"  [WARN] {label}: {e}")
        return -1


def query(conn, sql, label=""):
    try:
        return pd.read_sql_query(sql, conn)
    except Exception as e:
        print(f"  [WARN] {label}: {e}")
        return pd.DataFrame()


# ═══════════════════════════════════════════════════════════════════════════════
# 1. 实体去重
# ═══════════════════════════════════════════════════════════════════════════════

DEDUP_QUERIES = [
    # (label, entity_type, dbs_needed, sql)
    ("Protein\n(UniProt acc)", "Protein",
     ["uniprot", "bindingdb", "chembl", "string"],
     """
        SELECT COUNT(DISTINCT acc) FROM (
            SELECT accession         AS acc FROM uniprot.proteins
            UNION
            SELECT uniprot_id        AS acc FROM bindingdb.targets   WHERE uniprot_id IS NOT NULL
            UNION
            SELECT uniprot_accession AS acc FROM chembl.target_uniprot
            UNION
            SELECT alias             AS acc FROM string.protein_aliases WHERE source = 'UniProt_AC'
        )
     """),
    ("Gene\n(symbol, human)", "Gene",
     ["uniprot", "kegg", "gwas", "depmap", "opentargets"],
     """
        SELECT COUNT(DISTINCT g) FROM (
            SELECT gene_name   AS g FROM uniprot.proteins
                WHERE gene_name IS NOT NULL AND organism LIKE '%Homo sapiens%'
            UNION
            SELECT gene_symbol AS g FROM kegg.genes WHERE kegg_gene_id LIKE 'hsa:%'
            UNION
            SELECT mapped_gene AS g FROM gwas.associations WHERE mapped_gene IS NOT NULL AND mapped_gene != ''
            UNION
            SELECT gene_symbol AS g FROM depmap.gene_effect
            UNION
            SELECT symbol      AS g FROM opentargets.targets WHERE symbol IS NOT NULL
        )
     """),
    ("Disease\n(EFO ID)", "Disease",
     ["opentargets", "gwas"],
     """
        SELECT COUNT(DISTINCT efo) FROM (
            SELECT disease_id AS efo FROM opentargets.diseases
            UNION
            SELECT efo_id     AS efo FROM gwas.traits WHERE efo_id IS NOT NULL
        )
     """),
    ("Compound\n(InChIKey)", "Compound",
     ["chembl", "bindingdb"],
     """
        SELECT COUNT(DISTINCT ik) FROM (
            SELECT standard_inchi_key AS ik FROM chembl.compounds  WHERE standard_inchi_key IS NOT NULL
            UNION
            SELECT inchi_key          AS ik FROM bindingdb.ligands WHERE inchi_key IS NOT NULL
        )
     """),
    ("Pathway\n(Reactome)", "Pathway",
     ["reactome"],
     "SELECT COUNT(DISTINCT pathway_id) FROM reactome.pathways"),
    ("Pathway\n(KEGG)", "Pathway",
     ["kegg"],
     "SELECT COUNT(DISTINCT kegg_id) FROM kegg.pathways"),
    ("GO Term", "GO Term",
     ["go"],
     "SELECT COUNT(DISTINCT go_id) FROM go.terms WHERE is_obsolete=0"),
    ("Variant\n(ClinVar)", "Variant",
     ["clinvar"],
     "SELECT COUNT(DISTINCT variation_id) FROM clinvar.variants"),
]


def collect_dedup():
    print("\n── 1. 实体去重 ──────────────────────────────────────────")
    rows = []
    for label, etype, dbs, sql in DEDUP_QUERIES:
        print(f"  {label.replace(chr(10),' ')}...", end=" ", flush=True)
        conn = make_conn(dbs)
        n = scalar(conn, sql, label)
        conn.close()
        print(f"{n:,}")
        rows.append({"label": label, "entity_type": etype, "dedup_count": n})
    return pd.DataFrame(rows)


# ═══════════════════════════════════════════════════════════════════════════════
# 2. 多跳路径分析
# ═══════════════════════════════════════════════════════════════════════════════

CHAIN_DEFS = [
    # ── 3跳 ──────────────────────────────────────────────────────────────────
    {
        "name": "Disease → Gene → Protein",
        "hops": 3,
        "entities": ["Disease", "Gene", "Protein"],
        "sources": "GWAS + UniProt",
        "note": "GWAS gene-disease + UniProt gene_name",
        "dbs": ["gwas", "uniprot"],
        "sql": """
            SELECT
                COUNT(DISTINCT g.efo_id)    AS n_disease,
                COUNT(DISTINCT g.mapped_gene) AS n_gene,
                COUNT(DISTINCT u.accession) AS n_protein
            FROM gwas.associations g
            JOIN uniprot.proteins u ON u.gene_name = g.mapped_gene
            WHERE g.mapped_gene IS NOT NULL AND g.efo_id IS NOT NULL
              AND u.organism LIKE '%Homo sapiens%'
        """,
    },
    {
        "name": "Disease → Gene → Pathway",
        "hops": 3,
        "entities": ["Disease", "Gene", "Pathway"],
        "sources": "GWAS + KEGG",
        "note": "GWAS mapped_gene → KEGG gene → pathway",
        "sql": """
            SELECT
                COUNT(DISTINCT gw.efo_id)    AS n_disease,
                COUNT(DISTINCT gw.mapped_gene) AS n_gene,
                COUNT(DISTINCT pg.pathway_id) AS n_pathway
            FROM gwas.associations gw
            JOIN kegg.genes kg       ON kg.gene_symbol = gw.mapped_gene
            JOIN kegg.pathway_genes pg ON pg.gene_id   = kg.kegg_gene_id
            WHERE gw.mapped_gene IS NOT NULL AND gw.efo_id IS NOT NULL
        """,
    },
    {
        "name": "Gene → Protein → Pathway",
        "hops": 3,
        "entities": ["Gene", "Protein", "Pathway"],
        "sources": "UniProt + Reactome",
        "note": "UniProt gene_name → accession → Reactome pathway",
        "dbs": ["uniprot", "reactome"],
        "sql": """
            SELECT
                COUNT(DISTINCT u.gene_name)   AS n_gene,
                COUNT(DISTINCT u.accession)   AS n_protein,
                COUNT(DISTINCT pp.pathway_id) AS n_pathway
            FROM uniprot.proteins u
            JOIN reactome.protein_pathways pp ON pp.uniprot_acc = u.accession
            WHERE u.gene_name IS NOT NULL AND u.organism LIKE '%Homo sapiens%'
        """,
    },
    {
        "name": "Compound → Protein → Pathway",
        "hops": 3,
        "entities": ["Compound", "Protein", "Pathway"],
        "sources": "ChEMBL(conf≥7) + Reactome",
        "note": "ChEMBL activity → target_uniprot → Reactome",
        "dbs": ["chembl", "reactome"],
        "sql": """
            SELECT
                COUNT(DISTINCT a.molecule_chembl_id)  AS n_compound,
                COUNT(DISTINCT tu.uniprot_accession)  AS n_protein,
                COUNT(DISTINCT pp.pathway_id)         AS n_pathway
            FROM chembl.activities a
            JOIN chembl.target_uniprot tu ON tu.target_chembl_id = a.target_chembl_id
            JOIN reactome.protein_pathways pp ON pp.uniprot_acc  = tu.uniprot_accession
            WHERE a.standard_value IS NOT NULL AND a.confidence_score >= 7
        """,
    },
    {
        "name": "Compound → Protein → Disease",
        "hops": 3,
        "entities": ["Compound", "Protein", "Disease"],
        "sources": "ChEMBL + UniProt + OpenTargets",
        "note": "ChEMBL→UniProt(gene_name)→OT targets symbol→associations",
        "dbs": ["chembl", "uniprot", "opentargets"],
        "sql": """
            SELECT
                COUNT(DISTINCT a.molecule_chembl_id) AS n_compound,
                COUNT(DISTINCT tu.uniprot_accession) AS n_protein,
                COUNT(DISTINCT oa.disease_id)        AS n_disease
            FROM chembl.activities a
            JOIN chembl.target_uniprot tu ON tu.target_chembl_id = a.target_chembl_id
            JOIN uniprot.proteins u       ON u.accession = tu.uniprot_accession
            JOIN opentargets.targets ot   ON ot.symbol   = u.gene_name
            JOIN opentargets.associations oa ON oa.target_id = ot.ensembl_id
            WHERE a.standard_value IS NOT NULL AND a.confidence_score >= 7
              AND u.organism LIKE '%Homo sapiens%'
              AND oa.overall_score >= 0.2
        """,
    },
    # ── 4跳 ──────────────────────────────────────────────────────────────────
    {
        "name": "Disease → Gene → Protein → Pathway",
        "hops": 4,
        "entities": ["Disease", "Gene", "Protein", "Pathway"],
        "sources": "GWAS + UniProt + Reactome",
        "note": "Full GWAS→gene→protein→Reactome chain",
        "dbs": ["gwas", "uniprot", "reactome"],
        "sql": """
            SELECT
                COUNT(DISTINCT gw.efo_id)     AS n_disease,
                COUNT(DISTINCT gw.mapped_gene) AS n_gene,
                COUNT(DISTINCT u.accession)   AS n_protein,
                COUNT(DISTINCT pp.pathway_id) AS n_pathway
            FROM gwas.associations gw
            JOIN uniprot.proteins u           ON u.gene_name    = gw.mapped_gene
            JOIN reactome.protein_pathways pp ON pp.uniprot_acc = u.accession
            WHERE gw.mapped_gene IS NOT NULL AND gw.efo_id IS NOT NULL
              AND u.organism LIKE '%Homo sapiens%'
        """,
    },
    {
        "name": "Compound → Protein → Gene → Disease",
        "hops": 4,
        "entities": ["Compound", "Protein", "Gene", "Disease"],
        "sources": "ChEMBL(conf≥7) + UniProt + GWAS",
        "note": "ChEMBL→target_uniprot→UniProt gene_name→GWAS disease",
        "dbs": ["chembl", "uniprot", "gwas"],
        "sql": """
            SELECT
                COUNT(DISTINCT a.molecule_chembl_id) AS n_compound,
                COUNT(DISTINCT tu.uniprot_accession) AS n_protein,
                COUNT(DISTINCT u.gene_name)          AS n_gene,
                COUNT(DISTINCT gw.efo_id)            AS n_disease
            FROM chembl.activities a
            JOIN chembl.target_uniprot tu ON tu.target_chembl_id = a.target_chembl_id
            JOIN uniprot.proteins u       ON u.accession   = tu.uniprot_accession
            JOIN gwas.associations gw     ON gw.mapped_gene = u.gene_name
            WHERE a.standard_value IS NOT NULL AND a.confidence_score >= 7
              AND u.organism LIKE '%Homo sapiens%'
              AND gw.mapped_gene IS NOT NULL AND gw.efo_id IS NOT NULL
        """,
    },
    {
        "name": "Disease → Gene → Protein → GO Term",
        "hops": 4,
        "entities": ["Disease", "Gene", "Protein", "GO Term"],
        "sources": "GWAS + UniProt + GO",
        "note": "GWAS→gene→protein→GO annotation",
        "dbs": ["gwas", "uniprot", "go"],
        "sql": """
            SELECT
                COUNT(DISTINCT gw.efo_id)     AS n_disease,
                COUNT(DISTINCT gw.mapped_gene) AS n_gene,
                COUNT(DISTINCT u.accession)   AS n_protein,
                COUNT(DISTINCT ga.go_id)      AS n_go_term
            FROM gwas.associations gw
            JOIN uniprot.proteins u       ON u.gene_name    = gw.mapped_gene
            JOIN go.protein_annotations ga ON ga.uniprot_acc = u.accession
            WHERE gw.mapped_gene IS NOT NULL AND gw.efo_id IS NOT NULL
              AND u.organism LIKE '%Homo sapiens%'
        """,
    },
    {
        "name": "Compound → Protein₁ → Pathway → Protein₂",
        "hops": 4,
        "entities": ["Compound", "Protein₁", "Pathway", "Protein₂"],
        "sources": "ChEMBL(conf≥9) + Reactome",
        "note": "Finds proteins co-locating in same pathway as compound targets",
        "dbs": ["chembl", "reactome"],
        "sql": """
            SELECT
                COUNT(DISTINCT a.molecule_chembl_id) AS n_compound,
                COUNT(DISTINCT tu.uniprot_accession) AS n_protein1,
                COUNT(DISTINCT pp.pathway_id)        AS n_pathway,
                COUNT(DISTINCT pp2.uniprot_acc)      AS n_protein2
            FROM chembl.activities a
            JOIN chembl.target_uniprot tu  ON tu.target_chembl_id = a.target_chembl_id
            JOIN reactome.protein_pathways pp  ON pp.uniprot_acc  = tu.uniprot_accession
            JOIN reactome.protein_pathways pp2 ON pp2.pathway_id  = pp.pathway_id
            WHERE a.standard_value IS NOT NULL AND a.confidence_score >= 9
              AND pp2.uniprot_acc != tu.uniprot_accession
        """,
    },
    # ── 5跳 ──────────────────────────────────────────────────────────────────
    {
        "name": "Disease₁ → Gene → Protein → Compound → Disease₂\n(药物重定向链)",
        "hops": 5,
        "entities": ["Disease₁", "Gene", "Protein", "Compound", "Disease₂"],
        "sources": "GWAS + UniProt + ChEMBL + drug_indications",
        "note": "药物重定向: 疾病1相关蛋白→结合化合物→化合物适应症疾病2",
        "dbs": ["gwas", "uniprot", "chembl"],
        "sql": """
            WITH dgp AS (
                SELECT DISTINCT
                    gw.efo_id      AS d1,
                    gw.mapped_gene AS gene,
                    u.accession    AS prot
                FROM gwas.associations gw
                JOIN uniprot.proteins u ON u.gene_name = gw.mapped_gene
                WHERE gw.mapped_gene IS NOT NULL AND gw.efo_id IS NOT NULL
                  AND u.organism LIKE '%Homo sapiens%'
            ),
            dgpc AS (
                SELECT DISTINCT
                    dgp.d1, dgp.gene, dgp.prot,
                    a.molecule_chembl_id AS cpd
                FROM dgp
                JOIN chembl.target_uniprot tu ON tu.uniprot_accession = dgp.prot
                JOIN chembl.activities a      ON a.target_chembl_id   = tu.target_chembl_id
                WHERE a.standard_value IS NOT NULL AND a.confidence_score >= 7
            )
            SELECT
                COUNT(DISTINCT dgpc.d1)   AS n_disease1,
                COUNT(DISTINCT dgpc.gene) AS n_gene,
                COUNT(DISTINCT dgpc.prot) AS n_protein,
                COUNT(DISTINCT dgpc.cpd)  AS n_compound,
                COUNT(DISTINCT di.efo_id) AS n_disease2
            FROM dgpc
            JOIN chembl.drug_indications di ON di.molecule_chembl_id = dgpc.cpd
            WHERE di.efo_id IS NOT NULL AND di.efo_id != dgpc.d1
        """,
    },
    {
        "name": "Disease → Gene → Protein → Pathway → GO Term\n(功能注释链)",
        "hops": 5,
        "entities": ["Disease", "Gene", "Protein", "Pathway", "GO Term"],
        "sources": "GWAS + UniProt + Reactome + GO",
        "note": "从疾病出发经基因→蛋白→通路→GO功能注释的完整语义链",
        "dbs": ["gwas", "uniprot", "reactome", "go"],
        "sql": """
            SELECT
                COUNT(DISTINCT gw.efo_id)     AS n_disease,
                COUNT(DISTINCT gw.mapped_gene) AS n_gene,
                COUNT(DISTINCT u.accession)   AS n_protein,
                COUNT(DISTINCT pp.pathway_id) AS n_pathway,
                COUNT(DISTINCT ga.go_id)      AS n_go_term
            FROM gwas.associations gw
            JOIN uniprot.proteins u           ON u.gene_name    = gw.mapped_gene
            JOIN reactome.protein_pathways pp ON pp.uniprot_acc = u.accession
            JOIN go.protein_annotations ga    ON ga.uniprot_acc = u.accession
            WHERE gw.mapped_gene IS NOT NULL AND gw.efo_id IS NOT NULL
              AND u.organism LIKE '%Homo sapiens%'
        """,
    },
]


def collect_chains():
    print("\n── 2. 多跳路径分析 ─────────────────────────────────────")
    results = []
    for c in CHAIN_DEFS:
        print(f"  [{c['hops']}跳] {c['name'].replace(chr(10),' ')} ...", end=" ", flush=True)
        conn = make_conn(c["dbs"])
        df = query(conn, c["sql"], c["name"])
        conn.close()
        if df.empty:
            print("no data")
            continue
        row = df.iloc[0].to_dict()
        counts = list(row.values())
        labels = [f"n_{e.lower().split('₁')[0].split('₂')[0].replace(' ','_').replace('→','')}"
                  for e in c["entities"]]
        print(" | ".join(f"{e}={v:,}" for e, v in zip(c["entities"], counts)))
        results.append({
            "name": c["name"],
            "hops": c["hops"],
            "entities": c["entities"],
            "sources": c["sources"],
            "note": c["note"],
            "counts": counts,
            **{f"n_{i+1}": v for i, v in enumerate(counts)},
        })
    return results


# ═══════════════════════════════════════════════════════════════════════════════
# 图1: 去重对比
# ═══════════════════════════════════════════════════════════════════════════════

def plot_dedup(dedup_df):
    print("\n绘制图1: 实体去重对比...")

    # 读取 dim1 的 max 数
    dim1_summary = DIM1_DIR / "entity_summary.csv"
    if dim1_summary.exists():
        dim1 = pd.read_csv(dim1_summary).set_index("entity_type")["max_count"].to_dict()
    else:
        dim1 = {}

    fig, axes = plt.subplots(1, 2, figsize=(16, 7))
    fig.suptitle("Entity Deduplication: Raw Source Max vs Cross-DB Canonical Union",
                 fontsize=14, fontweight="bold")

    # ── 左: 去重后绝对数量 ───────────────────────────────────────────────────
    ax = axes[0]
    df = dedup_df[dedup_df["dedup_count"] > 0].copy()
    colors = [ENTITY_COLORS.get(e, "#888888") for e in df["entity_type"]]
    bars = ax.barh(df["label"], df["dedup_count"], color=colors, height=0.65,
                   edgecolor="white", linewidth=0.5, alpha=0.88)
    ax.set_xscale("log")
    ax.set_xlabel("Deduplicated Entity Count (log)", fontsize=11)
    ax.set_title("Canonical Unique Entities\n(union across all databases)", fontsize=11)
    ax.xaxis.set_major_formatter(ticker.FuncFormatter(
        lambda x, _: f"{int(x):,}" if x >= 1 else ""))
    for bar, n in zip(bars, df["dedup_count"]):
        ax.text(n * 1.08, bar.get_y() + bar.get_height() / 2,
                f"{n:,}", va="center", ha="left", fontsize=8.5)
    ax.set_xlim(left=1)
    ax.grid(axis="x", alpha=0.3, which="both")

    # ── 右: 去重率 (与 dim1 MAX 对比) ───────────────────────────────────────
    ax = axes[1]
    compare_rows = []
    for _, row in dedup_df.iterrows():
        etype = row["entity_type"]
        dedup = row["dedup_count"]
        raw = dim1.get(etype, 0)
        if raw > 0 and dedup > 0:
            overlap_pct = (raw - dedup) / raw * 100 if raw > dedup else 0
            compare_rows.append({
                "label": row["label"],
                "entity_type": etype,
                "dedup_count": dedup,
                "dim1_max": raw,
                "overlap_pct": max(0, overlap_pct),
            })

    if compare_rows:
        cmp_df = pd.DataFrame(compare_rows).sort_values("dedup_count", ascending=True)
        y = range(len(cmp_df))
        wd = 0.35
        colors2 = [ENTITY_COLORS.get(e, "#888888") for e in cmp_df["entity_type"]]
        colors2_dim1 = [c + "99" for c in colors2]  # transparent version

        ax.barh([i - wd/2 for i in y], cmp_df["dim1_max"], height=wd,
                color=colors2_dim1, edgecolor="white", linewidth=0.4, label="dim1 max (per-source)", alpha=0.6)
        ax.barh([i + wd/2 for i in y], cmp_df["dedup_count"], height=wd,
                color=colors2, edgecolor="white", linewidth=0.4, label="canonical union (dedup)")

        ax.set_yticks(list(y))
        ax.set_yticklabels(cmp_df["label"], fontsize=9)
        ax.set_xscale("log")
        ax.set_xlabel("Count (log)", fontsize=11)
        ax.set_title("Before vs After Deduplication\n(overlap % annotated)", fontsize=11)
        ax.xaxis.set_major_formatter(ticker.FuncFormatter(
            lambda x, _: f"{int(x):,}" if x >= 1 else ""))
        ax.legend(fontsize=8.5, loc="lower right")

        # 标注重叠率
        for i, (_, row) in enumerate(cmp_df.iterrows()):
            if row["overlap_pct"] > 0:
                ax.text(row["dim1_max"] * 1.05, i - wd/2,
                        f"↓{row['overlap_pct']:.0f}%", va="center",
                        fontsize=7.5, color="#555555")
        ax.grid(axis="x", alpha=0.3, which="both")

    plt.tight_layout()
    out = OUTPUT_DIR / "fig1_deduplication.png"
    plt.savefig(out)
    plt.close()
    print(f"  → 已保存: {out}")


# ═══════════════════════════════════════════════════════════════════════════════
# 图2: 多跳链条 - 各实体覆盖数量
# ═══════════════════════════════════════════════════════════════════════════════

def plot_chains_coverage(chain_results):
    print("\n绘制图2: 多跳链条覆盖...")
    if not chain_results:
        print("  no data"); return

    by_hop = {3: [], 4: [], 5: []}
    for r in chain_results:
        by_hop[r["hops"]].append(r)

    fig = plt.figure(figsize=(20, 14))
    gs = gridspec.GridSpec(3, 1, hspace=0.45, figure=fig)
    hop_labels = {3: "3跳链 (3 Entities)", 4: "4跳链 (4 Entities)", 5: "5跳链 (5 Entities)"}
    hop_colors = {3: "#5B8DB8", 4: "#D97B4B", 5: "#6BAE6E"}

    for row_idx, (hop, rows) in enumerate(by_hop.items()):
        if not rows:
            continue
        ax = fig.add_subplot(gs[row_idx])
        ax.set_title(f"  {hop_labels[hop]}", fontsize=12, fontweight="bold",
                     loc="left", color=hop_colors[hop])

        n_chains = len(rows)
        n_entities_per_chain = hop  # each chain has `hop` entities
        x_base = np.arange(n_chains)
        width = 0.8 / n_entities_per_chain

        for chain_i, chain in enumerate(rows):
            entities = chain["entities"]
            counts = chain["counts"]
            for pos_j, (ent, cnt) in enumerate(zip(entities, counts)):
                etype = ent.replace("₁", "").replace("₂", "").strip()
                color = ENTITY_COLORS.get(etype, "#AAAAAA")
                x = chain_i + (pos_j - n_entities_per_chain / 2 + 0.5) * width
                bar = ax.bar(x, cnt, width=width * 0.9, color=color,
                             edgecolor="white", linewidth=0.4, alpha=0.87)
                # 仅在第一条链上标标签（避免重复）
                if chain_i == 0:
                    ax.bar([], [], color=color, label=etype.replace("₁","").replace("₂",""))

        # x 轴: 链条名
        short_names = [r["name"].split("\n")[0] for r in rows]
        ax.set_xticks(range(n_chains))
        ax.set_xticklabels(short_names, fontsize=8.5, rotation=15, ha="right")
        ax.set_yscale("log")
        ax.set_ylabel("Unique Entity Count (log)", fontsize=9)
        ax.yaxis.set_major_formatter(ticker.FuncFormatter(
            lambda x, _: f"{int(x):,}" if x >= 1 else ""))
        ax.grid(axis="y", alpha=0.3, which="both")

        # 在每组 bar 上方标注数值
        for chain_i, chain in enumerate(rows):
            counts = chain["counts"]
            for pos_j, cnt in enumerate(counts):
                x = chain_i + (pos_j - n_entities_per_chain / 2 + 0.5) * width
                ax.text(x, cnt * 1.15, f"{cnt:,}", ha="center", va="bottom",
                        fontsize=6, rotation=90)

        # 数据源标注
        for chain_i, chain in enumerate(rows):
            ax.text(chain_i, ax.get_ylim()[0] * 0.5,
                    chain["sources"], ha="center", va="top", fontsize=6,
                    color="#777777", style="italic")

        ax.legend(title="Entity Type", fontsize=7.5, loc="upper right",
                  ncol=min(n_entities_per_chain, 5), framealpha=0.8)

    fig.suptitle("Multi-hop Chain Coverage\n每跳节点处的独立实体数量 (bars = each entity position in chain)",
                 fontsize=13, fontweight="bold", y=1.01)
    out = OUTPUT_DIR / "fig2_chain_coverage.png"
    plt.savefig(out)
    plt.close()
    print(f"  → 已保存: {out}")


# ═══════════════════════════════════════════════════════════════════════════════
# 图3: 链条漏斗图 (各跳实体数递减)
# ═══════════════════════════════════════════════════════════════════════════════

def plot_chain_funnels(chain_results):
    print("\n绘制图3: 链条漏斗图...")
    if not chain_results:
        print("  no data"); return

    n = len(chain_results)
    ncols = 3
    nrows = (n + ncols - 1) // ncols
    fig, axes = plt.subplots(nrows, ncols, figsize=(ncols * 5.5, nrows * 4.5))
    axes = np.array(axes).flatten()
    fig.suptitle("Chain Funnel: Entity Coverage at Each Hop\n(每跳节点独立实体数 → 展示覆盖率衰减)",
                 fontsize=13, fontweight="bold", y=1.01)

    hop_palette = {3: "#5B8DB8", 4: "#D97B4B", 5: "#6BAE6E"}

    for idx, chain in enumerate(chain_results):
        ax = axes[idx]
        entities = chain["entities"]
        counts = chain["counts"]
        hops = chain["hops"]
        color = hop_palette.get(hops, "#888888")

        x = range(len(entities))
        ax.plot(x, counts, "o-", color=color, linewidth=2.2, markersize=8,
                markerfacecolor="white", markeredgewidth=2.2)
        ax.fill_between(x, counts, alpha=0.12, color=color)

        for xi, (ent, cnt) in enumerate(zip(entities, counts)):
            ax.annotate(f"{cnt:,}", (xi, cnt), textcoords="offset points",
                        xytext=(0, 8), ha="center", fontsize=8.5,
                        fontweight="bold", color=color)

        ax.set_xticks(list(x))
        ax.set_xticklabels(entities, fontsize=8.5, rotation=15, ha="right")
        ax.set_title(chain["name"].split("\n")[0], fontsize=9, fontweight="bold")
        ax.set_ylabel("Unique Count", fontsize=8)
        ax.set_yscale("log")
        ax.yaxis.set_major_formatter(ticker.FuncFormatter(
            lambda v, _: f"{int(v):,}" if v >= 1 else ""))
        ax.grid(True, alpha=0.3, which="both")

        # 覆盖率 (相对第一个实体)
        if counts[0] > 0:
            ratio = f"{counts[-1]/counts[0]*100:.1f}%" if counts[-1] > 0 else "0%"
            ax.text(0.98, 0.04, f"end/start: {ratio}", transform=ax.transAxes,
                    fontsize=7.5, ha="right", color="#666666",
                    bbox=dict(fc="white", alpha=0.7, ec="none"))

        # 标注来源
        ax.text(0.02, 0.97, chain["sources"], transform=ax.transAxes,
                fontsize=6.5, va="top", color="#888888", style="italic")

        # 跳数标签
        ax.text(0.98, 0.97, f"{hops}跳", transform=ax.transAxes,
                fontsize=10, ha="right", va="top", fontweight="bold",
                color=color, alpha=0.7)

    for idx in range(n, len(axes)):
        axes[idx].set_visible(False)

    plt.tight_layout()
    out = OUTPUT_DIR / "fig3_chain_funnels.png"
    plt.savefig(out)
    plt.close()
    print(f"  → 已保存: {out}")


# ═══════════════════════════════════════════════════════════════════════════════
# 图4: 各链条汇总热力矩阵
# ═══════════════════════════════════════════════════════════════════════════════

def plot_chain_heatmap(chain_results):
    print("\n绘制图4: 链条汇总热力矩阵...")
    if not chain_results:
        print("  no data"); return

    # 构建矩阵: 行 = 链条, 列 = 实体位置
    max_hops = max(r["hops"] for r in chain_results)
    row_labels, matrix, position_labels = [], [], []

    for r in chain_results:
        padded = r["counts"] + [np.nan] * (max_hops - r["hops"])
        matrix.append(padded)
        row_labels.append(r["name"].replace("\n", " | "))

    matrix = np.array(matrix, dtype=float)
    log_matrix = np.log10(np.where(matrix > 0, matrix, np.nan))

    fig, ax = plt.subplots(figsize=(14, max(6, len(chain_results) * 0.7)))

    # mask NaN
    import matplotlib.colors as mcolors
    cmap = plt.cm.YlOrRd.copy()
    cmap.set_bad("#f0f0f0")

    im = ax.imshow(log_matrix, cmap=cmap, aspect="auto", vmin=2, vmax=8)
    cbar = plt.colorbar(im, ax=ax, shrink=0.7)
    cbar.set_label("log₁₀(unique entity count)", fontsize=10)

    # 格子内写数值
    for i in range(len(chain_results)):
        for j in range(max_hops):
            val = matrix[i, j]
            if not np.isnan(val) and val > 0:
                ent = chain_results[i]["entities"][j] if j < len(chain_results[i]["entities"]) else ""
                txt = f"{ent}\n{int(val):,}"
                lv = log_matrix[i, j]
                tc = "white" if (not np.isnan(lv) and lv > 5.5) else "black"
                ax.text(j, i, txt, ha="center", va="center",
                        fontsize=7.5, color=tc, fontweight="bold")

    ax.set_xticks(range(max_hops))
    ax.set_xticklabels([f"位置 {j+1}" for j in range(max_hops)], fontsize=10)
    ax.set_yticks(range(len(row_labels)))
    ax.set_yticklabels(row_labels, fontsize=8.5)
    ax.set_xlabel("Entity Position in Chain", fontsize=11)
    ax.set_title("Multi-hop Chain Entity Coverage Matrix\n(color = log₁₀ unique count; NaN = chain doesn't extend to this position)",
                 fontsize=12, fontweight="bold", pad=12)

    # 跳数分组线
    prev_hop = 0
    for i, r in enumerate(chain_results):
        if r["hops"] != prev_hop:
            if i > 0:
                ax.axhline(i - 0.5, color="steelblue", linewidth=1.5, linestyle="--", alpha=0.6)
            prev_hop = r["hops"]

    plt.tight_layout()
    out = OUTPUT_DIR / "fig4_chain_heatmap.png"
    plt.savefig(out)
    plt.close()
    print(f"  → 已保存: {out}")


# ═══════════════════════════════════════════════════════════════════════════════
# 保存 CSV
# ═══════════════════════════════════════════════════════════════════════════════

def save_tables(dedup_df, chain_results):
    dedup_df.to_csv(OUTPUT_DIR / "dedup_counts.csv", index=False)

    chain_rows = []
    for r in chain_results:
        for j, (ent, cnt) in enumerate(zip(r["entities"], r["counts"])):
            chain_rows.append({
                "chain_name": r["name"].replace("\n", " "),
                "hops": r["hops"],
                "position": j + 1,
                "entity_type": ent,
                "unique_count": cnt,
                "sources": r["sources"],
            })
    pd.DataFrame(chain_rows).to_csv(OUTPUT_DIR / "chain_coverage.csv", index=False)

    # 打印汇总
    print("\n── 去重实体汇总 ──────────────────────────────────────")
    print(dedup_df[["label", "dedup_count"]].to_string(index=False))

    print("\n── 多跳链条汇总 ──────────────────────────────────────")
    for r in chain_results:
        counts_str = " → ".join(f"{e}:{c:,}" for e, c in zip(r["entities"], r["counts"]))
        print(f"  [{r['hops']}跳] {r['name'].split(chr(10))[0]}: {counts_str}")


# ═══════════════════════════════════════════════════════════════════════════════
# 主流程
# ═══════════════════════════════════════════════════════════════════════════════

def main():
    print("=" * 60)
    print("Silver Layer 统计 - 增强版 (实体去重 + 多跳路径)")
    print(f"Silver: {SILVER}")
    print(f"输出:   {OUTPUT_DIR}")
    print("=" * 60)

    conn = open_multi_db()

    # 1. 实体去重
    dedup_df = collect_dedup(conn)

    # 2. 多跳链条
    chain_results = collect_chains(conn)

    conn.close()

    # 3. 保存表格
    save_tables(dedup_df, chain_results)

    # 4. 绘图
    plot_dedup(dedup_df)
    plot_chains_coverage(chain_results)
    plot_chain_funnels(chain_results)
    plot_chain_heatmap(chain_results)

    print("\n" + "=" * 60)
    print(f"完成! 输出: {OUTPUT_DIR}")
    print("=" * 60)


if __name__ == "__main__":
    main()
