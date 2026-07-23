#!/usr/bin/env python3
"""
维度5: 可学习性分析
- 每个 DL 任务的正样本量 / 矩阵密度 / 类别平衡
- 正负样本比例（从实际数据中推断）
- 可推理路径模板（2-hop / 3-hop SQL JOIN 覆盖率）
"""

import sqlite3
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
from pathlib import Path
import warnings
warnings.filterwarnings("ignore")

BASE_DIR = Path(__file__).parent.parent
SILVER_DIR = BASE_DIR / "data" / "silver"
OUTPUT_DIR = Path(__file__).parent / "output" / "dim5_learnability"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

def q(db, sql):
    with sqlite3.connect(SILVER_DIR / db) as c:
        return pd.read_sql_query(sql, c)

def scalar(db, sql):
    with sqlite3.connect(SILVER_DIR / db) as c:
        r = c.execute(sql).fetchone()
        return r[0] if r and r[0] is not None else 0


# ═══════════════════════════════════════════════════════════════════════════
# Part 1: 任务可行性矩阵
# ═══════════════════════════════════════════════════════════════════════════

TASK_DEFINITIONS = [
    {
        "name": "DTI: 药物-靶点亲和力\n(ChEMBL IC50/Ki/Kd 回归)",
        "type": "Regression",
        "positive_sql": ("chembl.db",
            "SELECT COUNT(DISTINCT molecule_chembl_id||'|'||target_chembl_id) FROM activities "
            "WHERE standard_type IN ('IC50','Ki','Kd','EC50','Kd','AC50') AND standard_value IS NOT NULL"),
        "n_subject_sql": ("chembl.db", "SELECT COUNT(DISTINCT molecule_chembl_id) FROM activities WHERE standard_value IS NOT NULL"),
        "n_object_sql":  ("chembl.db", "SELECT COUNT(DISTINCT target_chembl_id) FROM activities WHERE standard_value IS NOT NULL"),
        "quality_filter": "confidence_score>=7 → ChEMBL高置信子集",
        "dl_feasibility": "★★★★★",
        "notes": "回归任务，值域跨10个数量级，需log变换",
    },
    {
        "name": "DTI: 药物-靶点结合\n(BindingDB 二分类)",
        "type": "Binary Classification",
        "positive_sql": ("bindingdb.db",
            "SELECT COUNT(DISTINCT ligand_inchi_key||'|'||target_uniprot) FROM measurements"),
        "n_subject_sql": ("bindingdb.db", "SELECT COUNT(DISTINCT inchi_key) FROM ligands"),
        "n_object_sql":  ("bindingdb.db", "SELECT COUNT(DISTINCT uniprot_id) FROM targets"),
        "quality_filter": "实验测量",
        "dl_feasibility": "★★★★★",
        "notes": "正样本充足，负样本需随机采样或结构相似负例",
    },
    {
        "name": "靶点-疾病关联\n(OpenTargets 分类)",
        "type": "Binary Classification",
        "positive_sql": ("opentargets.db",
            "SELECT COUNT(*) FROM associations WHERE overall_score >= 0.5"),
        "n_subject_sql": ("opentargets.db", "SELECT COUNT(DISTINCT target_id) FROM associations"),
        "n_object_sql":  ("opentargets.db", "SELECT COUNT(DISTINCT disease_id) FROM associations"),
        "quality_filter": "score>=0.5",
        "dl_feasibility": "★★★★☆",
        "notes": "分数连续可做回归；低于0.5的可视为负例",
    },
    {
        "name": "蛋白功能预测\n(GO Terms 多标签分类)",
        "type": "Multi-label Classification",
        "positive_sql": ("go.db",
            "SELECT COUNT(DISTINCT uniprot_acc||'|'||go_id) FROM protein_annotations "
            "WHERE evidence_code NOT IN ('IEA','ISS','ISA','ISM','ISO','IBA','RCA')"),
        "n_subject_sql": ("go.db", "SELECT COUNT(DISTINCT uniprot_acc) FROM protein_annotations"),
        "n_object_sql":  ("go.db", "SELECT COUNT(DISTINCT go_id) FROM terms WHERE is_obsolete=0"),
        "quality_filter": "排除纯计算推断证据",
        "dl_feasibility": "★★★★★",
        "notes": "标准 benchmark，输入蛋白序列，输出GO term集合",
    },
    {
        "name": "蛋白-蛋白互作\n(STRING PPI 二分类)",
        "type": "Binary Classification",
        "positive_sql": ("string.db",
            "SELECT COUNT(*) FROM interactions WHERE combined_score >= 700"),
        "n_subject_sql": ("string.db",
            "SELECT COUNT(DISTINCT protein_a) FROM interactions WHERE combined_score>=700"),
        "n_object_sql":  ("string.db",
            "SELECT COUNT(DISTINCT protein_b) FROM interactions WHERE combined_score>=700"),
        "quality_filter": "score>=700 (high confidence)",
        "dl_feasibility": "★★★★☆",
        "notes": "类不平衡严重，负样本需用未知对（OpenWorld假设）",
    },
    {
        "name": "蛋白-通路归属\n(Reactome 多标签分类)",
        "type": "Multi-label Classification",
        "positive_sql": ("reactome.db",
            "SELECT COUNT(DISTINCT uniprot_acc||'|'||pathway_id) FROM protein_pathways"),
        "n_subject_sql": ("reactome.db", "SELECT COUNT(DISTINCT uniprot_acc) FROM protein_pathways"),
        "n_object_sql":  ("reactome.db", "SELECT COUNT(DISTINCT pathway_id) FROM pathways"),
        "quality_filter": "全部（TAS+IEA）",
        "dl_feasibility": "★★★☆☆",
        "notes": "通路数较少（2848），标签空间小；偏向监督学习",
    },
    {
        "name": "变异致病性预测\n(ClinVar 三分类)",
        "type": "3-class Classification",
        "positive_sql": ("clinvar.db",
            "SELECT COUNT(*) FROM variant_conditions WHERE clinsig_simple = 1"),
        "n_subject_sql": ("clinvar.db",
            "SELECT COUNT(DISTINCT variation_id) FROM variant_conditions WHERE clinsig_simple IS NOT NULL"),
        "n_object_sql":  ("clinvar.db",
            "SELECT COUNT(DISTINCT condition_name) FROM variant_conditions WHERE clinsig_simple IS NOT NULL"),
        "quality_filter": "专家审核（review_stars>=2）",
        "dl_feasibility": "★★★★☆",
        "notes": "致病/VUS/良性三分类；VUS是最难区分的类别",
    },
    {
        "name": "药物副作用预测\n(SIDER 多标签分类)",
        "type": "Multi-label Classification",
        "positive_sql": ("sider.db",
            "SELECT COUNT(DISTINCT cid||'|'||meddra_cui) FROM side_effects"),
        "n_subject_sql": ("sider.db", "SELECT COUNT(DISTINCT cid) FROM drugs"),
        "n_object_sql":  ("sider.db", "SELECT COUNT(DISTINCT meddra_cui) FROM side_effects"),
        "quality_filter": "说明书明确记载",
        "dl_feasibility": "★★★☆☆",
        "notes": "仅1459种药物，规模偏小；可结合DrugCentral AE扩充",
    },
    {
        "name": "PROTAC 降解活性\n(回归 DC50/Dmax)",
        "type": "Regression",
        "positive_sql": ("tpddb.db",
            "SELECT COUNT(*) FROM tpd_bioactivities WHERE activity_value IS NOT NULL"),
        "n_subject_sql": ("tpddb.db", "SELECT COUNT(DISTINCT tpd_id) FROM tpd_compounds"),
        "n_object_sql":  ("tpddb.db",
            "SELECT COUNT(DISTINCT target_ids) FROM tpd_bioactivities WHERE target_ids IS NOT NULL"),
        "quality_filter": "全部",
        "dl_feasibility": "★★☆☆☆",
        "notes": "样本量偏少；适合迁移学习（先在ChEMBL预训练）",
    },
    {
        "name": "基因必要性预测\n(DepMap 二分类)",
        "type": "Binary Classification",
        "positive_sql": ("depmap.db",
            "SELECT COUNT(DISTINCT gene_symbol||'|'||model_id) FROM gene_dependency WHERE probability>=0.5"),
        "n_subject_sql": ("depmap.db", "SELECT COUNT(DISTINCT gene_symbol) FROM gene_dependency"),
        "n_object_sql":  ("depmap.db", "SELECT COUNT(DISTINCT model_id) FROM cell_lines"),
        "quality_filter": "probability>=0.5",
        "dl_feasibility": "★★★★☆",
        "notes": "矩阵较密集；可做按癌症类型的分层分析",
    },
    {
        "name": "AMP 抗菌活性\n(CAMP 多类分类)",
        "type": "Multi-label Classification",
        "positive_sql": ("camp.db",
            "SELECT COUNT(*) FROM amp_activities WHERE activity_type IS NOT NULL"),
        "n_subject_sql": ("camp.db", "SELECT COUNT(DISTINCT camp_id) FROM amp_sequences"),
        "n_object_sql":  ("camp.db", "SELECT COUNT(DISTINCT activity_type) FROM amp_activities"),
        "quality_filter": "验证序列",
        "dl_feasibility": "★★★☆☆",
        "notes": "序列→活性；数据量中等，需增强（序列扰动）",
    },
]


def collect_task_stats():
    print("=== Part 1: 任务可行性统计 ===")
    rows = []
    for task in TASK_DEFINITIONS:
        print(f"  {task['name'].split(chr(10))[0]}...", end=" ", flush=True)
        n_pos  = scalar(*task["positive_sql"])
        n_subj = scalar(*task["n_subject_sql"])
        n_obj  = scalar(*task["n_object_sql"])
        theo   = n_subj * n_obj
        density = n_pos / theo * 100 if theo > 0 else 0
        print(f"pos={n_pos:,}, subj={n_subj:,}, obj={n_obj:,}, density={density:.4f}%")
        rows.append({
            "task": task["name"].replace("\n", " "),
            "task_type": task["type"],
            "n_positive": n_pos,
            "n_subject": n_subj,
            "n_object": n_obj,
            "theoretical_max": theo,
            "density_pct": round(density, 4),
            "quality_filter": task["quality_filter"],
            "dl_feasibility": task["dl_feasibility"],
            "notes": task["notes"],
        })
    return pd.DataFrame(rows)


# ═══════════════════════════════════════════════════════════════════════════
# Part 2: 推理路径覆盖率
# ═══════════════════════════════════════════════════════════════════════════

def compute_path_coverage():
    """计算多跳推理路径的覆盖率（SQL JOIN，跨库用ATTACH）"""
    print("\n=== Part 2: 推理路径覆盖率 ===")
    results = []

    # 路径1: Compound → Protein → GO Term
    # ChEMBL activities → UniProt → GO protein_annotations
    # 需要把 ChEMBL target → UniProt（通过 chembl.target_uniprot）
    print("  Path: Compound→Protein→GO Term ...", end=" ")
    n = scalar("chembl.db", """
        SELECT COUNT(DISTINCT a.molecule_chembl_id)
        FROM activities a
        JOIN target_uniprot tu ON a.target_chembl_id = tu.target_chembl_id
        WHERE tu.uniprot_accession IS NOT NULL AND a.standard_value IS NOT NULL
    """)
    n_total_compound = scalar("chembl.db", "SELECT COUNT(DISTINCT molecule_chembl_id) FROM activities")
    pct = n / n_total_compound * 100 if n_total_compound else 0
    print(f"{n:,} / {n_total_compound:,} compounds ({pct:.1f}%)")
    results.append({
        "path": "Compound → Protein → GO Term",
        "hop": 2,
        "starting_entity": "Compound",
        "reachable_start": n,
        "total_start": n_total_compound,
        "coverage_pct": round(pct, 1),
        "note": "via ChEMBL target_uniprot"
    })

    # 路径2: Compound → Protein（via target_uniprot）→ Pathway（Reactome protein_pathways）
    print("  Path: Compound→Protein→Pathway ...", end=" ")
    n = scalar("chembl.db", """
        SELECT COUNT(DISTINCT a.molecule_chembl_id)
        FROM activities a
        JOIN target_uniprot tu ON a.target_chembl_id = tu.target_chembl_id
        WHERE tu.uniprot_accession IS NOT NULL AND a.standard_value IS NOT NULL
    """)
    # 从 reactome 看有多少蛋白有pathway注释
    n_prot_with_pathway = scalar("reactome.db", "SELECT COUNT(DISTINCT uniprot_acc) FROM protein_pathways")
    print(f"化合物可达蛋白: {n:,}; 有通路的蛋白: {n_prot_with_pathway:,}")
    results.append({
        "path": "Compound → Protein → Pathway",
        "hop": 2,
        "starting_entity": "Compound",
        "reachable_start": n,
        "total_start": n_total_compound,
        "coverage_pct": round(n / n_total_compound * 100 if n_total_compound else 0, 1),
        "note": "via ChEMBL target_uniprot → Reactome protein_pathways"
    })

    # 路径3: Compound → Protein → Disease（via OpenTargets associations）
    # chembl.activities + target_uniprot → opentargets.associations（需要 ensembl→uniprot 映射）
    # OpenTargets targets表有 ensembl_id + symbol；string有 preferred_name
    # 简化：统计 OpenTargets 中多少 target 能在 ChEMBL 中找到化合物
    print("  Path: Compound→Protein→Disease (OT) ...", end=" ")
    n_ot_targets_total = scalar("opentargets.db", "SELECT COUNT(DISTINCT target_id) FROM associations")
    # ChEMBL targets表有 chembl_id，uniprot通过target_uniprot连
    n_chembl_uniprot = scalar("chembl.db",
        "SELECT COUNT(DISTINCT tu.uniprot_accession) FROM activities a JOIN target_uniprot tu ON a.target_chembl_id=tu.target_chembl_id")
    print(f"OT靶点: {n_ot_targets_total:,}; ChEMBL有活性数据的UniProt: {n_chembl_uniprot:,}")
    results.append({
        "path": "Compound → Protein → Disease",
        "hop": 2,
        "starting_entity": "Protein (node overlap)",
        "reachable_start": n_chembl_uniprot,
        "total_start": n_ot_targets_total,
        "coverage_pct": round(n_chembl_uniprot / n_ot_targets_total * 100 if n_ot_targets_total else 0, 1),
        "note": "UniProt in ChEMBL ∩ OpenTargets (symbol-based overlap estimate)"
    })

    # 路径4: Drug → Protein → Disease（DrugCentral + OpenTargets）
    print("  Path: Drug→Protein→Disease (DrugCentral+OT) ...", end=" ")
    n_dc_uniprot = scalar("drugcentral.db",
        "SELECT COUNT(DISTINCT uniprot_id) FROM drug_target_interactions WHERE uniprot_id IS NOT NULL")
    print(f"DrugCentral有UniProt的靶点: {n_dc_uniprot:,}")
    results.append({
        "path": "Drug → Protein → Disease",
        "hop": 2,
        "starting_entity": "Protein",
        "reachable_start": n_dc_uniprot,
        "total_start": n_ot_targets_total,
        "coverage_pct": round(n_dc_uniprot / n_ot_targets_total * 100 if n_ot_targets_total else 0, 1),
        "note": "DrugCentral uniprot_id → OpenTargets target_id overlap"
    })

    # 路径5: Variant → Gene → Disease（ClinVar gene_symbol → variants + conditions）
    print("  Path: Variant→Gene→Disease (ClinVar) ...", end=" ")
    n_genes_with_disease = scalar("clinvar.db",
        "SELECT COUNT(DISTINCT v.gene_symbol) FROM variants v "
        "JOIN variant_conditions vc ON v.variation_id=vc.variation_id "
        "WHERE vc.clinsig_simple=1 AND v.gene_symbol!=''")
    n_total_genes_clinvar = scalar("clinvar.db",
        "SELECT COUNT(DISTINCT gene_symbol) FROM variants WHERE gene_symbol!=''")
    pct = n_genes_with_disease / n_total_genes_clinvar * 100 if n_total_genes_clinvar else 0
    print(f"{n_genes_with_disease:,} / {n_total_genes_clinvar:,} genes ({pct:.1f}%)")
    results.append({
        "path": "Variant → Gene → Disease\n(pathogenic only)",
        "hop": 2,
        "starting_entity": "Gene",
        "reachable_start": n_genes_with_disease,
        "total_start": n_total_genes_clinvar,
        "coverage_pct": round(pct, 1),
        "note": "ClinVar clinsig_simple=1 (pathogenic)"
    })

    # 路径6: Disease → Protein → Compound（3-hop: disease coverage）
    print("  Path: Disease (how many have a druggable protein?) ...", end=" ")
    n_disease_total = scalar("opentargets.db", "SELECT COUNT(DISTINCT disease_id) FROM diseases")
    n_disease_with_assoc = scalar("opentargets.db",
        "SELECT COUNT(DISTINCT disease_id) FROM associations WHERE overall_score >= 0.5")
    pct = n_disease_with_assoc / n_disease_total * 100 if n_disease_total else 0
    print(f"{n_disease_with_assoc:,} / {n_disease_total:,} diseases ({pct:.1f}%)")
    results.append({
        "path": "Disease → Protein\n(association≥0.5)",
        "hop": 1,
        "starting_entity": "Disease",
        "reachable_start": n_disease_with_assoc,
        "total_start": n_disease_total,
        "coverage_pct": round(pct, 1),
        "note": "OpenTargets overall_score>=0.5"
    })

    # 路径7: Protein → Structure → Ligand（PDB）
    print("  Path: Protein→Structure→Ligand (PDB) ...", end=" ")
    n_prot_with_struct = scalar("pdb.db",
        "SELECT COUNT(DISTINCT uniprot_id) FROM chain_uniprot WHERE uniprot_id IS NOT NULL")
    n_uniprot_total = scalar("uniprot.db", "SELECT COUNT(DISTINCT accession) FROM proteins")
    pct = n_prot_with_struct / n_uniprot_total * 100 if n_uniprot_total else 0
    print(f"{n_prot_with_struct:,} / {n_uniprot_total:,} proteins ({pct:.1f}%)")
    results.append({
        "path": "Protein → Structure → Ligand",
        "hop": 2,
        "starting_entity": "Protein",
        "reachable_start": n_prot_with_struct,
        "total_start": n_uniprot_total,
        "coverage_pct": round(pct, 1),
        "note": "PDB SIFTS chain_uniprot mapping"
    })

    return pd.DataFrame(results)


# ═══════════════════════════════════════════════════════════════════════════
# 可视化
# ═══════════════════════════════════════════════════════════════════════════

TASK_TYPE_COLOR = {
    "Regression":               "#1565C0",
    "Binary Classification":    "#2E7D32",
    "Multi-label Classification":"#E65100",
    "3-class Classification":   "#6A1B9A",
}

FEASIBILITY_SCORE = {"★★★★★": 5, "★★★★☆": 4, "★★★☆☆": 3, "★★☆☆☆": 2, "★☆☆☆☆": 1}


def plot_learnability(task_df, path_df):
    fig = plt.figure(figsize=(22, 16))
    fig.suptitle("Dimension 5: Learnability Analysis", fontsize=17, fontweight="bold")
    gs = gridspec.GridSpec(2, 3, figure=fig, hspace=0.55, wspace=0.42)

    # ── (0, 0-1): 任务气泡图 ─────────────────────────────────────────────
    ax = fig.add_subplot(gs[0, :2])
    for _, row in task_df.iterrows():
        color = TASK_TYPE_COLOR.get(row["task_type"], "#9E9E9E")
        fscore = FEASIBILITY_SCORE.get(row["dl_feasibility"], 1)
        size = np.clip(np.log10(row["n_positive"] + 1) * 80, 30, 1200)
        ax.scatter(np.log10(row["n_positive"] + 1), fscore,
                   s=size, color=color, alpha=0.75, edgecolors="white", linewidths=1.2)
        ax.annotate(row["task"].split("(")[0].strip(),
                    (np.log10(row["n_positive"] + 1), fscore),
                    xytext=(5, 5), textcoords="offset points", fontsize=7)

    ax.set_xlabel("log₁₀(positive sample count)", fontsize=11)
    ax.set_ylabel("DL Feasibility Score (★)", fontsize=11)
    ax.set_yticks([1, 2, 3, 4, 5])
    ax.set_yticklabels(["★☆☆☆☆", "★★☆☆☆", "★★★☆☆", "★★★★☆", "★★★★★"], fontsize=9)
    ax.set_title("Task Feasibility Map\n(bubble size ∝ log positive samples)", fontsize=12, fontweight="bold")
    ax.axvline(np.log10(10000), color="orange", linestyle="--", linewidth=1.2, label="10K threshold")
    ax.axvline(np.log10(100000), color="green", linestyle="--", linewidth=1.2, label="100K threshold")
    ax.legend(fontsize=9)
    ax.grid(alpha=0.3)

    handles = [plt.scatter([], [], s=60, color=v, label=k) for k, v in TASK_TYPE_COLOR.items()]
    ax.legend(handles=handles + [
        plt.Line2D([0], [0], color="orange", linestyle="--", label="10K threshold"),
        plt.Line2D([0], [0], color="green",  linestyle="--", label="100K threshold"),
    ], fontsize=8, loc="lower right")

    # ── (0, 2): 任务正样本量条形图 ──────────────────────────────────────
    ax = fig.add_subplot(gs[0, 2])
    td = task_df.sort_values("n_positive", ascending=True)
    colors_t = [TASK_TYPE_COLOR.get(t, "#9E9E9E") for t in td["task_type"]]
    bars = ax.barh(td["task"].apply(lambda x: x.split("(")[0].strip()[:22]),
                   np.log10(td["n_positive"] + 1),
                   color=colors_t, height=0.65, edgecolor="white")
    ax.set_xlabel("log₁₀(positive sample count)", fontsize=10)
    ax.set_title("Positive Sample Count\nper Task", fontsize=11, fontweight="bold")
    for bar, n in zip(bars, td["n_positive"]):
        label = f"{n:,}" if n < 1e6 else f"{n/1e6:.1f}M"
        ax.text(bar.get_width() + 0.05, bar.get_y() + bar.get_height()/2,
                label, va="center", fontsize=7.5)
    ax.grid(axis="x", alpha=0.3)
    ax.axvline(np.log10(10000), color="orange", linestyle="--", linewidth=1.2)
    ax.axvline(np.log10(100000), color="green",  linestyle="--", linewidth=1.2)

    # ── (1, 0-1): 矩阵密度 vs 样本量（双轴）────────────────────────────
    ax = fig.add_subplot(gs[1, :2])
    td2 = task_df[task_df["density_pct"] > 0].sort_values("density_pct", ascending=False)
    x = range(len(td2))
    labels = td2["task"].apply(lambda t: t.split("(")[0].strip()[:20])

    ax2 = ax.twinx()
    bars1 = ax.bar([i - 0.2 for i in x], np.log10(td2["n_positive"] + 1),
                   width=0.35, color="#1565C0", alpha=0.75, label="log₁₀(positive count)")
    bars2 = ax2.bar([i + 0.2 for i in x], np.log10(td2["density_pct"] + 1e-6),
                    width=0.35, color="#E65100", alpha=0.75, label="log₁₀(density %)")
    ax.set_xticks(list(x))
    ax.set_xticklabels(labels, rotation=30, ha="right", fontsize=8)
    ax.set_ylabel("log₁₀(positive count)", color="#1565C0", fontsize=10)
    ax2.set_ylabel("log₁₀(density %)", color="#E65100", fontsize=10)
    ax.set_title("Sample Count vs Matrix Density per Task", fontsize=12, fontweight="bold")
    lines1, labels1 = ax.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax.legend(lines1 + lines2, labels1 + labels2, fontsize=8, loc="upper right")
    ax.grid(alpha=0.3)

    # ── (1, 2): 推理路径覆盖率 ──────────────────────────────────────────
    ax = fig.add_subplot(gs[1, 2])
    pd_plot = path_df.sort_values("coverage_pct", ascending=True)
    path_labels = pd_plot["path"].apply(lambda x: x.replace("\n", " "))
    bars = ax.barh(path_labels, pd_plot["coverage_pct"],
                   color=plt.cm.RdYlGn(pd_plot["coverage_pct"] / 100),
                   height=0.65, edgecolor="white")
    ax.set_xlabel("Coverage (%)", fontsize=10)
    ax.set_title("Reasoning Path Coverage\n(% of starting entities reachable)", fontsize=11, fontweight="bold")
    for bar, (_, row) in zip(bars, pd_plot.iterrows()):
        ax.text(bar.get_width() + 0.5,
                bar.get_y() + bar.get_height()/2,
                f"{row['coverage_pct']:.1f}%\n({row['reachable_start']:,}/{row['total_start']:,})",
                va="center", fontsize=7)
    ax.axvline(50, color="orange", linestyle="--", linewidth=1.2, label="50% line")
    ax.legend(fontsize=8)
    ax.set_xlim(0, 115)
    ax.grid(axis="x", alpha=0.3)

    plt.tight_layout()
    out = OUTPUT_DIR / "fig_dim5_learnability.png"
    plt.savefig(out)
    plt.close()
    print(f"\n  → 已保存: {out}")


def main():
    print("=" * 60)
    print("维度5: 可学习性分析")
    print("=" * 60)

    task_df = collect_task_stats()
    path_df = compute_path_coverage()

    # 保存
    task_df.to_csv(OUTPUT_DIR / "dim5_task_feasibility.csv", index=False)
    path_df.to_csv(OUTPUT_DIR / "dim5_path_coverage.csv", index=False)

    print("\n任务汇总:")
    print(task_df[["task", "task_type", "n_positive", "density_pct", "dl_feasibility"]].to_string(index=False))

    print("\n路径覆盖率:")
    print(path_df[["path", "hop", "reachable_start", "total_start", "coverage_pct"]].to_string(index=False))

    plot_learnability(task_df, path_df)
    print("\n完成！")


if __name__ == "__main__":
    main()
