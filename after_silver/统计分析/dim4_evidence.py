#!/usr/bin/env python3
"""
维度4: 证据质量分析
- 每种关系的来源数据库分布
- 实验类型分类（实验 / 文本挖掘 / 计算预测 / 专家整理）
- 置信度分布（STRING score, ClinVar clinsig, ChEMBL confidence, OpenTargets score）
- 数据有效性标记（ChEMBL data_validity_comment）
"""

import sqlite3
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
import seaborn as sns
from pathlib import Path
import warnings
warnings.filterwarnings("ignore")

BASE_DIR = Path(__file__).parent.parent
SILVER_DIR = BASE_DIR / "data" / "silver"
OUTPUT_DIR = Path(__file__).parent / "output" / "dim4_evidence"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

def q(db, sql):
    with sqlite3.connect(SILVER_DIR / db) as c:
        return pd.read_sql_query(sql, c)


# ─── GO 证据代码分类 ──────────────────────────────────────────────────────────
GO_EVIDENCE_CATEGORY = {
    # 实验性
    "IDA": "Experimental", "IMP": "Experimental", "IGI": "Experimental",
    "IEP": "Experimental", "EXP": "Experimental", "IPI": "Experimental",
    "IKR": "Experimental",
    # 高通量
    "HDA": "High-throughput", "HTP": "High-throughput",
    "HMP": "High-throughput", "HEP": "High-throughput",
    # 序列相似性推断
    "ISS": "Predicted/Inferred", "ISA": "Predicted/Inferred",
    "ISM": "Predicted/Inferred", "ISO": "Predicted/Inferred",
    "IBA": "Predicted/Inferred", "RCA": "Predicted/Inferred",
    # 电子注释（完全自动）
    "IEA": "Electronic/Automated",
    # 专家整理
    "TAS": "Curated/Author", "NAS": "Curated/Author", "IC": "Curated/Author",
    "ND": "Curated/Author",
}

CHEMBL_ASSAY_CATEGORY = {
    "IC50": "Potency/Inhibition", "Ki": "Potency/Inhibition",
    "Kd": "Potency/Inhibition", "EC50": "Potency/Inhibition",
    "AC50": "Potency/Inhibition", "GI50": "Potency/Inhibition",
    "Potency": "Potency/Inhibition", "INHIBITION": "Potency/Inhibition",
    "Inhibition": "Potency/Inhibition", "Ratio IC50": "Potency/Inhibition",
    "MIC": "Antimicrobial", "CC50": "Cytotoxicity",
    "Activity": "Efficacy/Activity", "Percent Effect": "Efficacy/Activity",
    "Z score": "HTS Screen", "GI": "Cytotoxicity",
    "T1/2": "ADME/Pharmacokinetics", "ED50": "Efficacy/Activity",
}

CHEMBL_CONFIDENCE_LABEL = {
    0: "0: No confidence",
    1: "1: Homologous compound", 2: "2",
    3: "3: Approximate target",  4: "4",
    5: "5: Target/pathway mapped", 6: "6",
    7: "7: Correct target",       8: "8",
    9: "9: Direct single protein",
}

CLINVAR_LABEL = {
    1: "Pathogenic/Likely pathogenic",
    0: "Uncertain/VUS/Conflicting",
   -1: "Benign/Likely benign",
}


# ═══════════════════════════════════════════════════════════════════════════
# 数据采集
# ═══════════════════════════════════════════════════════════════════════════

def get_string_confidence():
    print("  STRING 置信度分布...")
    df = q("string.db", """
        SELECT
          CASE WHEN combined_score < 150 THEN '0-149'
               WHEN combined_score < 400 THEN '150-399'
               WHEN combined_score < 700 THEN '400-699 (medium)'
               WHEN combined_score < 900 THEN '700-899 (high)'
               ELSE '900-1000 (highest)'
          END as band,
          COUNT(*) as n
        FROM interactions
        GROUP BY 1
    """)
    # 也获取各评分维度统计
    channels = q("string.db", """
        SELECT
            AVG(score_experiments) as exp_mean,
            AVG(score_textmining) as tm_mean,
            AVG(score_database) as db_mean,
            AVG(score_coexpression) as coex_mean,
            AVG(score_homology) as hom_mean,
            AVG(score_cooccurrence) as cooc_mean,
            COUNT(*) as total
        FROM interactions WHERE combined_score >= 400
    """)
    return df, channels


def get_chembl_confidence():
    print("  ChEMBL 置信度 + 实验类型...")
    conf_df = q("chembl.db", """
        SELECT confidence_score, COUNT(*) as n
        FROM activities
        WHERE standard_value IS NOT NULL
        GROUP BY confidence_score ORDER BY confidence_score
    """)
    conf_df["label"] = conf_df["confidence_score"].map(CHEMBL_CONFIDENCE_LABEL)

    type_df = q("chembl.db", """
        SELECT standard_type, COUNT(*) as n
        FROM activities WHERE standard_value IS NOT NULL
        GROUP BY standard_type ORDER BY n DESC
        LIMIT 25
    """)
    type_df["category"] = type_df["standard_type"].map(
        lambda x: CHEMBL_ASSAY_CATEGORY.get(x, "Other")
    )

    validity_df = q("chembl.db", """
        SELECT COALESCE(data_validity_comment, 'Valid') as validity,
               COUNT(*) as n
        FROM activities GROUP BY 1 ORDER BY n DESC
    """)
    return conf_df, type_df, validity_df


def get_clinvar_confidence():
    print("  ClinVar 临床意义分布...")
    df = q("clinvar.db", """
        SELECT clinsig_simple, COUNT(*) as n
        FROM variant_conditions GROUP BY clinsig_simple ORDER BY clinsig_simple DESC
    """)
    df["label"] = df["clinsig_simple"].map(CLINVAR_LABEL)

    review_df = q("clinvar.db", """
        SELECT review_status, review_stars, COUNT(*) as n
        FROM variants GROUP BY 1, 2 ORDER BY review_stars DESC, n DESC LIMIT 15
    """)
    return df, review_df


def get_go_evidence():
    print("  GO 证据代码分布...")
    df = q("go.db", """
        SELECT evidence_code, COUNT(*) as n
        FROM protein_annotations GROUP BY evidence_code ORDER BY n DESC
    """)
    df["category"] = df["evidence_code"].map(
        lambda x: GO_EVIDENCE_CATEGORY.get(x, "Other")
    )
    return df


def get_opentargets_evidence():
    print("  OpenTargets 数据来源 + 分数分布...")
    src_df = q("opentargets.db", """
        SELECT datasource_id, COUNT(*) as n
        FROM evidence GROUP BY datasource_id ORDER BY n DESC
    """)
    score_df = q("opentargets.db", """
        SELECT
          CAST(overall_score * 10 AS INT) / 10.0 as score_bin,
          COUNT(*) as n
        FROM associations GROUP BY 1 ORDER BY 1
    """)
    return src_df, score_df


def get_reactome_evidence():
    print("  Reactome 证据代码...")
    df = q("reactome.db", """
        SELECT evidence_code, COUNT(*) as n
        FROM protein_pathways GROUP BY evidence_code ORDER BY n DESC
    """)
    return df


# ═══════════════════════════════════════════════════════════════════════════
# 可视化
# ═══════════════════════════════════════════════════════════════════════════

def plot_evidence(string_conf, string_channels,
                  chembl_conf, chembl_type, chembl_valid,
                  clinvar_df, clinvar_review,
                  go_df, ot_src, ot_score, reactome_df):

    PALETTE = {
        "Experimental":       "#2196F3",
        "High-throughput":    "#00BCD4",
        "Curated/Author":     "#4CAF50",
        "Predicted/Inferred": "#FF9800",
        "Electronic/Automated": "#9E9E9E",
        "Other": "#607D8B",
    }

    fig = plt.figure(figsize=(22, 18))
    fig.suptitle("Dimension 4: Evidence Quality Analysis", fontsize=17, fontweight="bold")
    gs = gridspec.GridSpec(3, 4, figure=fig, hspace=0.55, wspace=0.42)

    # ── (0,0): STRING 置信度分布 ─────────────────────────────────────────
    ax = fig.add_subplot(gs[0, 0])
    order = ["0-149", "150-399", "400-699 (medium)", "700-899 (high)", "900-1000 (highest)"]
    string_conf["band"] = pd.Categorical(string_conf["band"], categories=order, ordered=True)
    string_conf = string_conf.sort_values("band")
    colors_s = ["#d32f2f", "#ef9a9a", "#fff59d", "#a5d6a7", "#2e7d32"]
    bars = ax.bar(range(len(string_conf)), string_conf["n"],
                  color=colors_s[:len(string_conf)], edgecolor="white")
    ax.set_xticks(range(len(string_conf)))
    ax.set_xticklabels(string_conf["band"], rotation=30, ha="right", fontsize=7.5)
    ax.set_yscale("log")
    ax.set_title("STRING PPI\nCombined Score Bands", fontsize=10, fontweight="bold")
    ax.set_ylabel("Edge Count (log)", fontsize=9)
    for bar, n in zip(bars, string_conf["n"]):
        ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() * 1.1,
                f"{int(n):,}", ha="center", fontsize=7.5)
    ax.grid(axis="y", alpha=0.3)

    # ── (0,1): STRING 各通道均值（radar-like bar）─────────────────────────
    ax = fig.add_subplot(gs[0, 1])
    channels_data = string_channels.iloc[0]
    ch_labels = ["Experiment", "Text Mining", "Database", "Co-expression", "Homology", "Co-occurrence"]
    ch_vals = [channels_data.get("exp_mean", 0), channels_data.get("tm_mean", 0),
               channels_data.get("db_mean", 0),  channels_data.get("coex_mean", 0),
               channels_data.get("hom_mean", 0), channels_data.get("cooc_mean", 0)]
    colors_ch = ["#1565C0", "#00838F", "#2E7D32", "#F57F17", "#6A1B9A", "#BF360C"]
    bars2 = ax.barh(ch_labels, ch_vals, color=colors_ch, height=0.6, edgecolor="white")
    ax.set_xlabel("Mean Score (subset score≥400)", fontsize=9)
    ax.set_title("STRING Evidence Channel\nMean Scores (score≥400 edges)", fontsize=10, fontweight="bold")
    for bar, val in zip(bars2, ch_vals):
        ax.text(val + 0.5, bar.get_y() + bar.get_height()/2,
                f"{val:.1f}", va="center", fontsize=8)
    ax.grid(axis="x", alpha=0.3)

    # ── (0,2): ChEMBL confidence_score ────────────────────────────────────
    ax = fig.add_subplot(gs[0, 2])
    c_colors = plt.cm.RdYlGn(chembl_conf["confidence_score"] / 9)
    bars3 = ax.bar(chembl_conf["confidence_score"].astype(str),
                   chembl_conf["n"], color=c_colors, edgecolor="white")
    ax.set_yscale("log")
    ax.set_xlabel("Confidence Score", fontsize=9)
    ax.set_title("ChEMBL Target\nConfidence Score Distribution", fontsize=10, fontweight="bold")
    for bar, n in zip(bars3, chembl_conf["n"]):
        ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() * 1.1,
                f"{int(n/1e6):.1f}M" if n > 1e6 else f"{int(n/1e3):.0f}K",
                ha="center", fontsize=7.5)
    ax.grid(axis="y", alpha=0.3)
    note_text = "9=Direct single protein\n0=No confidence"
    ax.text(0.98, 0.98, note_text, transform=ax.transAxes,
            fontsize=7, va="top", ha="right",
            bbox=dict(boxstyle="round", fc="lightyellow", alpha=0.8))

    # ── (0,3): ChEMBL data validity ───────────────────────────────────────
    ax = fig.add_subplot(gs[0, 3])
    validity_colors = ["#4CAF50" if "Valid" in v else "#FF5722"
                       for v in chembl_valid["validity"]]
    wedges, texts, autotexts = ax.pie(
        chembl_valid["n"], labels=None,
        colors=validity_colors, autopct="%1.1f%%",
        startangle=90, pctdistance=0.75,
        wedgeprops=dict(edgecolor="white", linewidth=1.5)
    )
    ax.legend(wedges, chembl_valid["validity"], loc="lower center",
              fontsize=7, ncol=1, bbox_to_anchor=(0.5, -0.35))
    ax.set_title("ChEMBL Data\nValidity Comments", fontsize=10, fontweight="bold")

    # ── (1,0): ChEMBL standard_type 分类 ──────────────────────────────────
    ax = fig.add_subplot(gs[1, :2])
    ct = chembl_type.copy()
    cat_colors = {"Potency/Inhibition": "#1565C0", "Antimicrobial": "#2E7D32",
                  "Cytotoxicity": "#B71C1C", "Efficacy/Activity": "#F57F17",
                  "HTS Screen": "#6A1B9A", "ADME/Pharmacokinetics": "#00838F", "Other": "#9E9E9E"}
    bar_colors = [cat_colors.get(c, "#9E9E9E") for c in ct["category"]]
    bars4 = ax.barh(ct["standard_type"], ct["n"], color=bar_colors, height=0.65, edgecolor="white")
    ax.set_xscale("log")
    ax.set_xlabel("Count (log)", fontsize=9)
    ax.set_title("ChEMBL Assay Types Distribution (Top 25)", fontsize=10, fontweight="bold")
    for bar, n in zip(bars4, ct["n"]):
        ax.text(n * 1.05, bar.get_y() + bar.get_height()/2,
                f"{int(n):,}", va="center", fontsize=7.5)
    # 图例
    handles = [plt.Rectangle((0,0), 1, 1, color=v) for k, v in cat_colors.items()]
    ax.legend(handles, cat_colors.keys(), fontsize=7.5, loc="lower right", ncol=2)
    ax.grid(axis="x", alpha=0.3)

    # ── (1,2): GO 证据代码分类 ────────────────────────────────────────────
    ax = fig.add_subplot(gs[1, 2])
    go_cat = go_df.groupby("category")["n"].sum().sort_values(ascending=False)
    colors_go = [PALETTE.get(c, "#9E9E9E") for c in go_cat.index]
    wedges2, _, auto2 = ax.pie(
        go_cat.values, labels=None, colors=colors_go,
        autopct="%1.1f%%", startangle=90, pctdistance=0.75,
        wedgeprops=dict(edgecolor="white", linewidth=1.5)
    )
    ax.legend(wedges2, go_cat.index, loc="lower center",
              fontsize=7.5, ncol=1, bbox_to_anchor=(0.5, -0.45))
    ax.set_title("GO Evidence Type\nCategories", fontsize=10, fontweight="bold")

    # ── (1,3): ClinVar 临床意义 ────────────────────────────────────────────
    ax = fig.add_subplot(gs[1, 3])
    cv_colors = {"Pathogenic/Likely pathogenic": "#C62828",
                 "Uncertain/VUS/Conflicting": "#F9A825",
                 "Benign/Likely benign": "#2E7D32"}
    cv_plot = clinvar_df.dropna(subset=["label"])
    bar_colors_cv = [cv_colors.get(l, "#9E9E9E") for l in cv_plot["label"]]
    bars5 = ax.bar(range(len(cv_plot)), cv_plot["n"], color=bar_colors_cv, edgecolor="white")
    ax.set_xticks(range(len(cv_plot)))
    ax.set_xticklabels(cv_plot["label"], rotation=20, ha="right", fontsize=8)
    ax.set_yscale("log")
    ax.set_title("ClinVar Clinical\nSignificance Distribution", fontsize=10, fontweight="bold")
    ax.set_ylabel("Count (log)", fontsize=9)
    for bar, n in zip(bars5, cv_plot["n"]):
        ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() * 1.1,
                f"{int(n):,}", ha="center", fontsize=8)
    ax.grid(axis="y", alpha=0.3)

    # ── (2,0): OpenTargets 数据来源 ──────────────────────────────────────
    ax = fig.add_subplot(gs[2, 0])
    ot_colors = plt.cm.tab10(np.linspace(0, 1, len(ot_src)))
    bars6 = ax.barh(ot_src["datasource_id"], ot_src["n"],
                    color=ot_colors, height=0.65, edgecolor="white")
    ax.set_xscale("log")
    ax.set_xlabel("Evidence Count (log)", fontsize=9)
    ax.set_title("OpenTargets Evidence\nData Sources", fontsize=10, fontweight="bold")
    for bar, n in zip(bars6, ot_src["n"]):
        ax.text(n * 1.05, bar.get_y() + bar.get_height()/2,
                f"{int(n):,}", va="center", fontsize=7.5)
    ax.grid(axis="x", alpha=0.3)

    # ── (2,1): OpenTargets 关联分数分布 ─────────────────────────────────
    ax = fig.add_subplot(gs[2, 1])
    ot_score = ot_score.sort_values("score_bin")
    ax.bar(ot_score["score_bin"], ot_score["n"], width=0.09,
           color=plt.cm.RdYlGn(ot_score["score_bin"]),
           edgecolor="white", linewidth=0.3)
    ax.set_yscale("log")
    ax.set_xlabel("Overall Association Score", fontsize=9)
    ax.set_ylabel("Count (log)", fontsize=9)
    ax.set_title("OpenTargets Target-Disease\nAssociation Score Distribution", fontsize=10, fontweight="bold")
    ax.axvline(0.5, color="red", linestyle="--", linewidth=1.5, label="0.5 threshold")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)

    # ── (2,2): Reactome 证据代码 ─────────────────────────────────────────
    ax = fig.add_subplot(gs[2, 2])
    react_colors = ["#4CAF50" if c == "TAS" else "#9E9E9E" for c in reactome_df["evidence_code"]]
    bars7 = ax.bar(reactome_df["evidence_code"], reactome_df["n"],
                   color=react_colors, edgecolor="white")
    ax.set_yscale("log")
    ax.set_xlabel("Evidence Code", fontsize=9)
    ax.set_title("Reactome Protein-Pathway\nEvidence Codes", fontsize=10, fontweight="bold")
    for bar, n in zip(bars7, reactome_df["n"]):
        ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() * 1.1,
                f"{int(n):,}", ha="center", fontsize=9)
    ax.grid(axis="y", alpha=0.3)

    # ── (2,3): 汇总质量评级 ───────────────────────────────────────────────
    ax = fig.add_subplot(gs[2, 3])
    ax.axis("off")
    quality_table = [
        ["关系类型",             "最高质量来源",         "质量评级"],
        ["DTI (ChEMBL conf=9)",  "直接实验测量",         "★★★★★"],
        ["PPI (STRING≥700)",     "实验+数据库",           "★★★★☆"],
        ["Protein→Pathway",      "Reactome TAS整理",     "★★★★☆"],
        ["Protein→GO (IDA/EXP)", "实验",                 "★★★★★"],
        ["Protein→GO (IEA)",     "电子自动注释",          "★★★☆☆"],
        ["Target-Disease (OT)",  "GWAS+ClinVar",         "★★★★☆"],
        ["Variant→Disease (P/LP)","ClinVar 专家审核",    "★★★★★"],
        ["Drug→Disease",         "ChEMBL/DrugCentral",   "★★★★☆"],
        ["Drug→AE",              "SIDER/FAERS",           "★★★☆☆"],
        ["PROTAC→Protein",       "文献提取",              "★★★☆☆"],
    ]
    tbl = ax.table(cellText=quality_table[1:], colLabels=quality_table[0],
                   loc="center", cellLoc="center")
    tbl.auto_set_font_size(False)
    tbl.set_fontsize(7.5)
    tbl.scale(1, 1.35)
    for (r, c), cell in tbl.get_celld().items():
        if r == 0:
            cell.set_facecolor("#263238")
            cell.set_text_props(color="white", fontweight="bold")
        elif "★★★★★" in str(cell.get_text().get_text()):
            cell.set_facecolor("#E8F5E9")
        elif "★★★☆☆" in str(cell.get_text().get_text()):
            cell.set_facecolor("#FFF8E1")
        cell.set_edgecolor("#EEEEEE")
    ax.set_title("Evidence Quality Summary", fontsize=10, fontweight="bold", pad=10)

    plt.tight_layout()
    out = OUTPUT_DIR / "fig_dim4_evidence.png"
    plt.savefig(out)
    plt.close()
    print(f"  → 已保存: {out}")


def main():
    print("=" * 60)
    print("维度4: 证据质量分析")
    print("=" * 60)

    print("\n采集数据中...")
    string_conf, string_channels = get_string_confidence()
    chembl_conf, chembl_type, chembl_valid = get_chembl_confidence()
    clinvar_df, clinvar_review = get_clinvar_confidence()
    go_df = get_go_evidence()
    ot_src, ot_score = get_opentargets_evidence()
    reactome_df = get_reactome_evidence()

    # 保存表格
    string_conf.to_csv(OUTPUT_DIR / "dim4_string_confidence.csv", index=False)
    chembl_conf.to_csv(OUTPUT_DIR / "dim4_chembl_confidence.csv", index=False)
    chembl_type.to_csv(OUTPUT_DIR / "dim4_chembl_assay_types.csv", index=False)
    go_df.to_csv(OUTPUT_DIR / "dim4_go_evidence.csv", index=False)
    ot_src.to_csv(OUTPUT_DIR / "dim4_opentargets_sources.csv", index=False)
    clinvar_df.to_csv(OUTPUT_DIR / "dim4_clinvar_significance.csv", index=False)

    print("\n绘图中...")
    plot_evidence(string_conf, string_channels,
                  chembl_conf, chembl_type, chembl_valid,
                  clinvar_df, clinvar_review,
                  go_df, ot_src, ot_score, reactome_df)
    print("完成！")


if __name__ == "__main__":
    main()
