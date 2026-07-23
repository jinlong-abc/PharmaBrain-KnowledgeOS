#!/usr/bin/env python3
"""
Silver Layer 统计 - 维度1: 基础规模
输出：实体数量、关系类型、度分布、跨实体连接矩阵
"""

import sqlite3
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import matplotlib.ticker as ticker
import seaborn as sns
from pathlib import Path
from collections import defaultdict
import warnings
warnings.filterwarnings("ignore")

# ─── 路径配置 ─────────────────────────────────────────────────────────────────
BASE_DIR = Path(__file__).parent.parent
SILVER_DIR = BASE_DIR / "data" / "silver"
OUTPUT_DIR = Path(__file__).parent / "output" / "dim1_scale"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# ─── 样式 ─────────────────────────────────────────────────────────────────────
plt.rcParams.update({
    "font.family": ["DejaVu Sans", "sans-serif"],
    "figure.dpi": 150,
    "savefig.dpi": 200,
    "savefig.bbox": "tight",
    "axes.spines.top": False,
    "axes.spines.right": False,
})

ENTITY_COLORS = {
    "Protein":        "#4C72B0",
    "Gene":           "#55A868",
    "Disease":        "#C44E52",
    "Compound":       "#8172B2",
    "Drug":           "#CCB974",
    "Pathway":        "#64B5CD",
    "Variant":        "#E57C3A",
    "Structure":      "#76B7B2",
    "GO Term":        "#B07AA1",
    "Antibody":       "#FF9DA7",
    "AMP":            "#9C755F",
    "PROTAC/TPD":     "#BAB0AC",
    "ADC":            "#F28E2B",
    "Cell Line":      "#59A14F",
    "Covalent Binder":"#EDC948",
    "Pathogen":       "#B07AA1",
}

# ─── 工具函数 ─────────────────────────────────────────────────────────────────
def query_db(db_name, sql):
    db_path = SILVER_DIR / db_name
    if not db_path.exists():
        return None
    try:
        with sqlite3.connect(db_path) as con:
            return pd.read_sql_query(sql, con)
    except Exception as e:
        print(f"  [WARN] {db_name}: {e}")
        return None

def scalar_db(db_name, sql):
    db_path = SILVER_DIR / db_name
    if not db_path.exists():
        return 0
    try:
        with sqlite3.connect(db_path) as con:
            result = con.execute(sql).fetchone()
            return result[0] if result and result[0] is not None else 0
    except Exception as e:
        print(f"  [WARN] {db_name}: {e}")
        return 0

# ─── 1. 实体定义 ──────────────────────────────────────────────────────────────
ENTITY_QUERIES = [
    # (entity_type, db_name, sql, source_label)
    ("Protein",   "uniprot.db",       "SELECT COUNT(DISTINCT accession) FROM proteins",                                    "UniProt"),
    ("Protein",   "string.db",        "SELECT COUNT(DISTINCT string_id) FROM proteins",                                    "STRING"),
    ("Protein",   "bindingdb.db",     "SELECT COUNT(DISTINCT uniprot_id) FROM targets",                                    "BindingDB"),
    ("Protein",   "chembl.db",        "SELECT COUNT(DISTINCT chembl_id) FROM targets WHERE target_type='SINGLE PROTEIN'",  "ChEMBL"),
    ("Gene",      "kegg.db",          "SELECT COUNT(DISTINCT kegg_gene_id) FROM genes",                                    "KEGG"),
    ("Gene",      "depmap.db",        "SELECT COUNT(DISTINCT gene_symbol) FROM gene_effect",                               "DepMap"),
    ("Gene",      "clinvar.db",       "SELECT COUNT(DISTINCT gene_symbol) FROM variants WHERE gene_symbol!=''",            "ClinVar"),
    ("Disease",   "opentargets.db",   "SELECT COUNT(DISTINCT disease_id) FROM diseases",                                   "OpenTargets"),
    ("Disease",   "gwas.db",          "SELECT COUNT(DISTINCT efo_id) FROM traits",                                        "GWAS"),
    ("Disease",   "clinvar.db",       "SELECT COUNT(DISTINCT condition_name) FROM variant_conditions",                     "ClinVar"),
    ("Compound",  "chembl.db",        "SELECT COUNT(DISTINCT chembl_id) FROM compounds",                                   "ChEMBL"),
    ("Compound",  "pubchem.db",       "SELECT COUNT(DISTINCT cid) FROM compounds",                                         "PubChem"),
    ("Compound",  "bindingdb.db",     "SELECT COUNT(DISTINCT inchi_key) FROM ligands",                                     "BindingDB"),
    ("Drug",      "drugcentral.db",   "SELECT COUNT(DISTINCT struct_id) FROM drugs",                                       "DrugCentral"),
    ("Drug",      "sider.db",         "SELECT COUNT(DISTINCT cid) FROM drugs",                                             "SIDER"),
    ("Pathway",   "kegg.db",          "SELECT COUNT(DISTINCT kegg_id) FROM pathways",                                      "KEGG"),
    ("Pathway",   "reactome.db",      "SELECT COUNT(DISTINCT pathway_id) FROM pathways",                                   "Reactome"),
    ("Variant",   "clinvar.db",       "SELECT COUNT(DISTINCT variation_id) FROM variants",                                 "ClinVar"),
    ("Variant",   "gwas.db",          "SELECT COUNT(DISTINCT assoc_id) FROM associations",                                 "GWAS"),
    ("Structure", "pdb.db",           "SELECT COUNT(DISTINCT pdb_id) FROM entries",                                        "PDB"),
    ("Structure", "sabdab.db",        "SELECT COUNT(DISTINCT pdb_id) FROM structures",                                     "SAbDab"),
    ("Structure", "covbinderinpdb.db","SELECT COUNT(DISTINCT pdb_id) FROM cov_structures",                                 "CovBinderInPDB"),
    ("GO Term",   "go.db",            "SELECT COUNT(DISTINCT go_id) FROM terms WHERE is_obsolete=0",                       "GO"),
    ("Antibody",  "therasabdab.db",   "SELECT COUNT(DISTINCT id) FROM antibodies",                                         "TherapeuticAbDB"),
    ("Antibody",  "adcdb.db",         "SELECT COUNT(DISTINCT antibody_id) FROM antibodies",                                "ADCdb"),
    ("AMP",       "camp.db",          "SELECT COUNT(DISTINCT camp_id) FROM amp_sequences",                                 "CAMP"),
    ("AMP",       "dramp.db",         "SELECT COUNT(DISTINCT dramp_id) FROM dramp_sequences",                              "DRAMP"),
    ("PROTAC/TPD","protacdb.db",      "SELECT COUNT(DISTINCT protac_id) FROM protacs",                                     "PROTACdb"),
    ("PROTAC/TPD","tpddb.db",         "SELECT COUNT(DISTINCT tpd_id) FROM tpd_compounds",                                  "TPDdb"),
    ("ADC",       "adcdb.db",         "SELECT COUNT(DISTINCT adc_id) FROM adcs",                                           "ADCdb"),
    ("Cell Line", "depmap.db",        "SELECT COUNT(DISTINCT model_id) FROM cell_lines",                                   "DepMap"),
    ("Covalent Binder","covbinderinpdb.db","SELECT COUNT(DISTINCT ccd_code) FROM cov_binders",                             "CovBinderInPDB"),
]

# ─── 2. 关系定义 ──────────────────────────────────────────────────────────────
# (relation, subject_type, object_type, db_name, count_sql, source_label)
RELATION_QUERIES = [
    ("binds",           "Compound",   "Protein",   "chembl.db",        "SELECT COUNT(*) FROM activities WHERE standard_value IS NOT NULL",                         "ChEMBL"),
    ("binds",           "Compound",   "Protein",   "bindingdb.db",     "SELECT COUNT(*) FROM measurements",                                                       "BindingDB"),
    ("targets",         "Drug",       "Protein",   "drugcentral.db",   "SELECT COUNT(*) FROM drug_target_interactions",                                           "DrugCentral"),
    ("treats",          "Drug",       "Disease",   "chembl.db",        "SELECT COUNT(*) FROM drug_indications",                                                   "ChEMBL"),
    ("treats",          "Drug",       "Disease",   "drugcentral.db",   "SELECT COUNT(*) FROM indications",                                                        "DrugCentral"),
    ("treats",          "ADC",        "Disease",   "adcdb.db",         "SELECT COUNT(*) FROM adc_indications",                                                    "ADCdb"),
    ("causes_AE",       "Drug",       "Disease",   "sider.db",         "SELECT COUNT(*) FROM side_effects",                                                       "SIDER"),
    ("causes_AE",       "Drug",       "Disease",   "drugcentral.db",   "SELECT COUNT(*) FROM adverse_events",                                                     "DrugCentral"),
    ("participates_in", "Protein",    "Pathway",   "reactome.db",      "SELECT COUNT(*) FROM protein_pathways",                                                   "Reactome"),
    ("participates_in", "Gene",       "Pathway",   "kegg.db",          "SELECT COUNT(*) FROM pathway_genes",                                                      "KEGG"),
    ("associated_with", "Protein",    "Disease",   "opentargets.db",   "SELECT COUNT(*) FROM associations",                                                       "OpenTargets"),
    ("associated_with", "Gene",       "Disease",   "gwas.db",          "SELECT COUNT(*) FROM associations",                                                       "GWAS"),
    ("causes",          "Variant",    "Disease",   "clinvar.db",       "SELECT COUNT(*) FROM variant_conditions",                                                 "ClinVar"),
    ("annotated_with",  "Protein",    "GO Term",   "go.db",            "SELECT COUNT(*) FROM protein_annotations",                                                "GO"),
    ("interacts_with",  "Protein",    "Protein",   "string.db",        "SELECT COUNT(*) FROM interactions WHERE combined_score>=400",                             "STRING(≥400)"),
    ("has_structure",   "Protein",    "Structure", "pdb.db",           "SELECT COUNT(*) FROM chain_uniprot",                                                      "PDB SIFTS"),
    ("degrades",        "PROTAC/TPD", "Protein",   "protacdb.db",      "SELECT COUNT(*) FROM protac_bioactivities WHERE dc50_nm IS NOT NULL OR dmax_pct IS NOT NULL","PROTACdb"),
    ("degrades",        "PROTAC/TPD", "Protein",   "tpddb.db",         "SELECT COUNT(*) FROM tpd_bioactivities",                                                  "TPDdb"),
    ("targets",         "Antibody",   "Protein",   "adcdb.db",         "SELECT COUNT(*) FROM antigens WHERE uniprot_id IS NOT NULL",                              "ADCdb"),
    ("kills",           "AMP",        "Pathogen",  "camp.db",          "SELECT COUNT(*) FROM amp_activities",                                                     "CAMP"),
    ("tested_in",       "Drug",       "Disease",   "clinicaltrials.db","SELECT COUNT(*) FROM conditions",                                                         "ClinicalTrials"),
    ("expressed_in",    "Gene",       "Cell Line", "depmap.db",        "SELECT COUNT(*) FROM gene_expression",                                                    "DepMap"),
    ("essential_in",    "Gene",       "Cell Line", "depmap.db",        "SELECT COUNT(DISTINCT gene_symbol||'_'||model_id) FROM gene_dependency WHERE probability>=0.5","DepMap"),
    ("covalently_binds","Covalent Binder","Protein","covbinderinpdb.db","SELECT COUNT(*) FROM cov_modifications WHERE target_uniprot IS NOT NULL",               "CovBinderInPDB"),
]

# ─── 3. 度分布查询 ────────────────────────────────────────────────────────────
DEGREE_QUERIES = [
    {
        "name": "Targets per Compound\n(ChEMBL DTI)",
        "db": "chembl.db",
        "sql": "SELECT COUNT(DISTINCT target_chembl_id) as deg FROM activities WHERE standard_value IS NOT NULL GROUP BY molecule_chembl_id",
        "subject": "Compound", "color": ENTITY_COLORS["Compound"],
    },
    {
        "name": "Compounds per Target\n(ChEMBL DTI)",
        "db": "chembl.db",
        "sql": "SELECT COUNT(DISTINCT molecule_chembl_id) as deg FROM activities WHERE standard_value IS NOT NULL GROUP BY target_chembl_id",
        "subject": "Protein", "color": ENTITY_COLORS["Protein"],
    },
    {
        "name": "Interaction Partners\nper Protein (STRING≥400)",
        "db": "string.db",
        "sql": """SELECT deg FROM (
                    SELECT protein_a as p, COUNT(*) as deg FROM interactions WHERE combined_score>=400 GROUP BY protein_a
                    UNION ALL
                    SELECT protein_b, COUNT(*) FROM interactions WHERE combined_score>=400 GROUP BY protein_b
                  )""",
        "subject": "Protein", "color": "#3A7DBF",
    },
    {
        "name": "GO Terms per Protein",
        "db": "go.db",
        "sql": "SELECT COUNT(DISTINCT go_id) as deg FROM protein_annotations GROUP BY uniprot_acc",
        "subject": "Protein", "color": ENTITY_COLORS["GO Term"],
    },
    {
        "name": "Pathways per Protein\n(Reactome)",
        "db": "reactome.db",
        "sql": "SELECT COUNT(DISTINCT pathway_id) as deg FROM protein_pathways GROUP BY uniprot_acc",
        "subject": "Protein", "color": ENTITY_COLORS["Pathway"],
    },
    {
        "name": "Diseases per Target\n(OpenTargets)",
        "db": "opentargets.db",
        "sql": "SELECT COUNT(DISTINCT disease_id) as deg FROM associations GROUP BY target_id",
        "subject": "Protein", "color": ENTITY_COLORS["Disease"],
    },
    {
        "name": "Genes per Cell Line\n(DepMap dependency)",
        "db": "depmap.db",
        "sql": "SELECT COUNT(DISTINCT gene_symbol) as deg FROM gene_dependency WHERE probability>=0.5 GROUP BY model_id",
        "subject": "Cell Line", "color": ENTITY_COLORS["Cell Line"],
    },
]


# ═══════════════════════════════════════════════════════════════════════════════
# 数据收集
# ═══════════════════════════════════════════════════════════════════════════════

def collect_entity_counts():
    print("收集实体数量...")
    rows = []
    for etype, db, sql, src in ENTITY_QUERIES:
        print(f"  {src}: {etype}...", end=" ", flush=True)
        n = scalar_db(db, sql)
        print(n)
        rows.append({"entity_type": etype, "source": src, "count": n, "db": db})
    return pd.DataFrame(rows)

def collect_relation_counts():
    print("收集关系数量...")
    rows = []
    for rel, subj, obj, db, sql, src in RELATION_QUERIES:
        print(f"  [{src}] {subj} --{rel}--> {obj}...", end=" ", flush=True)
        n = scalar_db(db, sql)
        print(n)
        rows.append({
            "relation": rel, "subject": subj, "object": obj,
            "source": src, "count": n, "db": db,
            "label": f"{subj} →[{rel}]→ {obj}"
        })
    return pd.DataFrame(rows)

def collect_degree_distributions():
    print("收集度分布...")
    results = []
    for q in DEGREE_QUERIES:
        print(f"  {q['name'].replace(chr(10),' ')}...", end=" ", flush=True)
        df = query_db(q["db"], q["sql"])
        if df is not None and len(df) > 0:
            vals = df.iloc[:, 0].dropna().values
            results.append({
                "name": q["name"],
                "subject": q["subject"],
                "color": q["color"],
                "values": vals,
                "n": len(vals),
                "mean": np.mean(vals),
                "median": np.median(vals),
                "max": np.max(vals),
                "min": np.min(vals),
                "p25": np.percentile(vals, 25),
                "p75": np.percentile(vals, 75),
            })
            print(f"n={len(vals)}, median={np.median(vals):.1f}, max={np.max(vals)}")
        else:
            print("no data")
    return results


# ═══════════════════════════════════════════════════════════════════════════════
# 图1: 实体数量总览
# ═══════════════════════════════════════════════════════════════════════════════

def plot_entity_counts(df: pd.DataFrame):
    print("\n绘制图1: 实体数量...")
    # 每种实体类型取最大值（去重后最权威来源）
    entity_max = df.groupby("entity_type")["count"].max().sort_values(ascending=True)
    entity_detail = df.copy()

    fig, axes = plt.subplots(1, 2, figsize=(16, 8))
    fig.suptitle("Silver Layer Entity Counts", fontsize=16, fontweight="bold", y=1.01)

    # ── 左: 各实体类型最大数量 (log scale) ────────────────────────────────────
    ax = axes[0]
    entity_types = entity_max.index.tolist()
    counts = entity_max.values
    colors = [ENTITY_COLORS.get(e, "#888888") for e in entity_types]

    bars = ax.barh(entity_types, counts, color=colors, height=0.65, edgecolor="white", linewidth=0.5)
    ax.set_xscale("log")
    ax.set_xlabel("Entity Count (log scale)", fontsize=11)
    ax.set_title("Max Unique Entities per Type\n(across all sources)", fontsize=12)
    ax.xaxis.set_major_formatter(ticker.FuncFormatter(
        lambda x, _: f"{int(x):,}" if x >= 1 else f"{x:.0e}"
    ))

    for bar, count in zip(bars, counts):
        ax.text(count * 1.1, bar.get_y() + bar.get_height() / 2,
                f"{count:,}", va="center", ha="left", fontsize=9)
    ax.set_xlim(left=1)
    ax.grid(axis="x", alpha=0.3, which="both")

    # ── 右: 各来源详细数量 (grouped) ──────────────────────────────────────────
    ax = axes[1]
    # 按实体类型排序，同类型下按count降序
    plot_df = entity_detail[entity_detail["count"] > 0].copy()
    plot_df = plot_df.sort_values(["entity_type", "count"], ascending=[True, False])
    plot_df["y_label"] = plot_df.apply(lambda r: f"{r['source']} ({r['entity_type']})", axis=1)

    bar_colors = [ENTITY_COLORS.get(e, "#888888") for e in plot_df["entity_type"]]
    bars = ax.barh(range(len(plot_df)), plot_df["count"], color=bar_colors, height=0.7,
                   edgecolor="white", linewidth=0.4, alpha=0.85)
    ax.set_yticks(range(len(plot_df)))
    ax.set_yticklabels(plot_df["y_label"], fontsize=8)
    ax.set_xscale("log")
    ax.set_xlabel("Entity Count (log scale)", fontsize=11)
    ax.set_title("Per-Source Entity Counts", fontsize=12)
    ax.xaxis.set_major_formatter(ticker.FuncFormatter(
        lambda x, _: f"{int(x):,}" if x >= 1 else f"{x:.0e}"
    ))
    for bar, count in zip(bars, plot_df["count"]):
        ax.text(count * 1.1, bar.get_y() + bar.get_height() / 2,
                f"{count:,}", va="center", ha="left", fontsize=7.5)
    ax.set_xlim(left=1)
    ax.grid(axis="x", alpha=0.3, which="both")

    # 图例
    legend_handles = [mpatches.Patch(color=ENTITY_COLORS.get(e, "#888"), label=e)
                      for e in sorted(ENTITY_COLORS.keys()) if e in df["entity_type"].values]
    fig.legend(handles=legend_handles, loc="lower center", ncol=5,
               fontsize=9, frameon=True, bbox_to_anchor=(0.5, -0.05))

    plt.tight_layout()
    out = OUTPUT_DIR / "fig1_entity_counts.png"
    plt.savefig(out)
    plt.close()
    print(f"  → 已保存: {out}")


# ═══════════════════════════════════════════════════════════════════════════════
# 图2: 关系类型概览
# ═══════════════════════════════════════════════════════════════════════════════

def plot_relation_counts(df: pd.DataFrame):
    print("\n绘制图2: 关系数量...")
    df_plot = df[df["count"] > 0].copy()
    df_plot["full_label"] = df_plot.apply(
        lambda r: f"{r['subject']} →[{r['relation']}]→ {r['object']}\n({r['source']})", axis=1
    )
    df_plot = df_plot.sort_values("count", ascending=True)

    # 颜色按 subject type
    colors = [ENTITY_COLORS.get(s, "#888888") for s in df_plot["subject"]]

    fig, ax = plt.subplots(figsize=(13, max(7, len(df_plot) * 0.45)))
    bars = ax.barh(df_plot["full_label"], df_plot["count"],
                   color=colors, height=0.7, edgecolor="white", linewidth=0.4, alpha=0.88)
    ax.set_xscale("log")
    ax.set_xlabel("Relationship Count (log scale)", fontsize=12)
    ax.set_title("Relationship Types across Silver Layer\n(row = one database source)", fontsize=13, fontweight="bold")
    ax.xaxis.set_major_formatter(ticker.FuncFormatter(
        lambda x, _: f"{int(x):,}" if x >= 1 else ""
    ))
    for bar, count in zip(bars, df_plot["count"]):
        ax.text(count * 1.05, bar.get_y() + bar.get_height() / 2,
                f"{count:,}", va="center", ha="left", fontsize=8.5)
    ax.set_xlim(left=1)
    ax.grid(axis="x", alpha=0.3, which="both")
    ax.tick_params(axis="y", labelsize=8.5)

    # 图例
    shown = set()
    legend_handles = []
    for s in df_plot["subject"]:
        if s not in shown:
            legend_handles.append(mpatches.Patch(color=ENTITY_COLORS.get(s, "#888"), label=s))
            shown.add(s)
    ax.legend(handles=legend_handles, title="Subject Entity", fontsize=9,
              loc="lower right", framealpha=0.9)

    plt.tight_layout()
    out = OUTPUT_DIR / "fig2_relation_counts.png"
    plt.savefig(out)
    plt.close()
    print(f"  → 已保存: {out}")


# ═══════════════════════════════════════════════════════════════════════════════
# 图3: 跨实体连接矩阵
# ═══════════════════════════════════════════════════════════════════════════════

def plot_connection_matrix(rel_df: pd.DataFrame, entity_df: pd.DataFrame):
    print("\n绘制图3: 跨实体连接矩阵...")

    # 汇总每对 (subject, object) 的所有关系标签和总数
    grouped = rel_df.groupby(["subject", "object"]).agg(
        relations=("relation", lambda x: " / ".join(sorted(set(x)))),
        total_count=("count", "sum"),
    ).reset_index()

    # 实体排序（按实体出现频率）
    entity_order = [
        "Protein", "Gene", "Disease", "Compound", "Drug",
        "Pathway", "Variant", "GO Term", "Structure",
        "Antibody", "PROTAC/TPD", "ADC", "AMP", "Cell Line",
        "Covalent Binder", "Pathogen"
    ]
    all_entities = set(grouped["subject"].tolist() + grouped["object"].tolist())
    ordered = [e for e in entity_order if e in all_entities]

    # 构建矩阵
    n = len(ordered)
    count_matrix = np.zeros((n, n))
    label_matrix = [["" for _ in range(n)] for _ in range(n)]
    idx = {e: i for i, e in enumerate(ordered)}

    for _, row in grouped.iterrows():
        if row["subject"] in idx and row["object"] in idx:
            i, j = idx[row["subject"]], idx[row["object"]]
            count_matrix[i, j] = row["total_count"]
            # 格式化关系标签
            rels = row["relations"].split(" / ")
            label_matrix[i][j] = "\n".join(rels)

    # 对称填充显示（双向关系）
    display_matrix = count_matrix + count_matrix.T
    np.fill_diagonal(display_matrix, 0)

    fig, ax = plt.subplots(figsize=(14, 12))
    log_matrix = np.log10(display_matrix + 1)

    im = ax.imshow(log_matrix, cmap="YlOrRd", aspect="auto")
    cbar = plt.colorbar(im, ax=ax, shrink=0.8)
    cbar.set_label("log₁₀(relationship count + 1)", fontsize=11)
    cbar.ax.yaxis.set_major_formatter(ticker.FuncFormatter(
        lambda x, _: f"{int(10**x - 1):,}" if x > 0 else "0"
    ))

    ax.set_xticks(range(n))
    ax.set_yticks(range(n))
    ax.set_xticklabels(ordered, rotation=40, ha="right", fontsize=10)
    ax.set_yticklabels(ordered, fontsize=10)

    # 格子内标注关系名
    for i in range(n):
        for j in range(n):
            label = label_matrix[i][j] or label_matrix[j][i]
            if label and (count_matrix[i, j] > 0 or count_matrix[j, i] > 0):
                rel_count = int(count_matrix[i, j] + count_matrix[j, i])
                text = f"{label}\n{rel_count:,}"
                fontsize = 6.5 if "\n" in label else 7
                bg_intensity = log_matrix[i][j] if log_matrix[i][j] > 0 else log_matrix[j][i]
                txt_color = "white" if bg_intensity > 3 else "black"
                ax.text(j, i, text, ha="center", va="center",
                        fontsize=fontsize, color=txt_color,
                        fontweight="bold" if bg_intensity > 4 else "normal")

    ax.set_title("Cross-Entity Connection Matrix\n(color = log₁₀ relationship count; text = relation type + count)",
                 fontsize=13, fontweight="bold", pad=15)
    ax.set_xlabel("Object Entity Type", fontsize=12)
    ax.set_ylabel("Subject Entity Type", fontsize=12)
    ax.grid(False)

    # 给对角线加灰色
    for i in range(n):
        ax.add_patch(plt.Rectangle((i - 0.5, i - 0.5), 1, 1,
                                   fill=True, color="#dddddd", zorder=0))

    plt.tight_layout()
    out = OUTPUT_DIR / "fig3_connection_matrix.png"
    plt.savefig(out)
    plt.close()
    print(f"  → 已保存: {out}")

    # 同时输出文字表格
    label_df = pd.DataFrame(label_matrix, index=ordered, columns=ordered)
    label_df.to_csv(OUTPUT_DIR / "fig3_connection_matrix.csv")


# ═══════════════════════════════════════════════════════════════════════════════
# 图4: 度分布
# ═══════════════════════════════════════════════════════════════════════════════

def plot_degree_distributions(degree_data: list):
    print("\n绘制图4: 度分布...")
    n_plots = len(degree_data)
    ncols = 3
    nrows = (n_plots + ncols - 1) // ncols

    fig, axes = plt.subplots(nrows, ncols, figsize=(ncols * 5, nrows * 4))
    axes = axes.flatten()
    fig.suptitle("Degree Distributions (log scale)\nKey for DL task feasibility",
                 fontsize=14, fontweight="bold", y=1.01)

    for idx, d in enumerate(degree_data):
        ax = axes[idx]
        vals = d["values"]
        color = d["color"]

        # log-binned histogram
        if np.max(vals) > 1:
            bins = np.logspace(np.log10(max(1, np.min(vals))),
                               np.log10(np.max(vals)), 40)
        else:
            bins = 20

        ax.hist(vals, bins=bins, color=color, edgecolor="white", linewidth=0.4, alpha=0.85)
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_title(d["name"], fontsize=10, fontweight="bold")
        ax.set_xlabel("Degree", fontsize=9)
        ax.set_ylabel("Count", fontsize=9)

        # 统计标注
        stats_text = (
            f"n={d['n']:,}\n"
            f"median={d['median']:.0f}\n"
            f"mean={d['mean']:.1f}\n"
            f"max={d['max']:,.0f}"
        )
        ax.text(0.97, 0.97, stats_text, transform=ax.transAxes,
                fontsize=8, va="top", ha="right",
                bbox=dict(boxstyle="round,pad=0.3", fc="white", alpha=0.8))

        # 中位数竖线
        ax.axvline(d["median"], color="red", linestyle="--", linewidth=1.5,
                   alpha=0.8, label=f"median={d['median']:.0f}")
        ax.axvline(d["mean"], color="orange", linestyle=":", linewidth=1.5,
                   alpha=0.8, label=f"mean={d['mean']:.1f}")
        ax.legend(fontsize=7.5, framealpha=0.7)
        ax.grid(True, alpha=0.3, which="both")

    # 隐藏多余的子图
    for idx in range(n_plots, len(axes)):
        axes[idx].set_visible(False)

    plt.tight_layout()
    out = OUTPUT_DIR / "fig4_degree_distributions.png"
    plt.savefig(out)
    plt.close()
    print(f"  → 已保存: {out}")

    # 输出统计表格
    stats_rows = [{
        "name": d["name"].replace("\n", " "),
        "subject": d["subject"],
        "n": d["n"],
        "min": int(d["min"]),
        "p25": int(d["p25"]),
        "median": int(d["median"]),
        "mean": round(d["mean"], 1),
        "p75": int(d["p75"]),
        "max": int(d["max"]),
    } for d in degree_data]
    pd.DataFrame(stats_rows).to_csv(OUTPUT_DIR / "fig4_degree_stats.csv", index=False)


# ═══════════════════════════════════════════════════════════════════════════════
# 汇总表格
# ═══════════════════════════════════════════════════════════════════════════════

def save_summary_tables(entity_df, rel_df):
    entity_df.to_csv(OUTPUT_DIR / "entity_counts.csv", index=False)
    rel_df.to_csv(OUTPUT_DIR / "relation_counts.csv", index=False)

    # 实体汇总（每种类型最大值）
    summary = entity_df.groupby("entity_type").agg(
        max_count=("count", "max"),
        sources=("source", lambda x: ", ".join(x)),
        source_counts=("count", lambda x: ", ".join(str(v) for v in x)),
    ).sort_values("max_count", ascending=False)
    summary.to_csv(OUTPUT_DIR / "entity_summary.csv")
    print(f"\n实体汇总:\n{summary.to_string()}")

    # 关系汇总
    rel_summary = rel_df.groupby(["subject", "relation", "object"])["count"].sum().reset_index()
    rel_summary = rel_summary.sort_values("count", ascending=False)
    rel_summary.to_csv(OUTPUT_DIR / "relation_summary.csv", index=False)
    print(f"\n关系汇总（前20）:\n{rel_summary.head(20).to_string(index=False)}")


# ═══════════════════════════════════════════════════════════════════════════════
# 主流程
# ═══════════════════════════════════════════════════════════════════════════════

def main():
    print("=" * 60)
    print("Silver Layer 统计 - 维度1: 基础规模")
    print(f"Silver 目录: {SILVER_DIR}")
    print(f"输出目录:   {OUTPUT_DIR}")
    print("=" * 60)

    # 1. 收集数据
    entity_df   = collect_entity_counts()
    rel_df      = collect_relation_counts()
    degree_data = collect_degree_distributions()

    # 2. 保存原始表格
    save_summary_tables(entity_df, rel_df)

    # 3. 绘图
    plot_entity_counts(entity_df)
    plot_relation_counts(rel_df)
    plot_connection_matrix(rel_df, entity_df)
    plot_degree_distributions(degree_data)

    print("\n" + "=" * 60)
    print(f"完成！所有输出已保存至: {OUTPUT_DIR}")
    print("=" * 60)


if __name__ == "__main__":
    main()
