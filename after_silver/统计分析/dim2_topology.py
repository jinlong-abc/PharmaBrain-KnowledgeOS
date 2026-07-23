#!/usr/bin/env python3
"""
维度2: 网络拓扑形状
- 节点/边/关系种类总数（含实体标准化）
- 每种关系的密度（实际 vs 理论最大）
- 蛋白互作图的连通组件分析（STRING）
- DTI 二部图的连通组件分析（ChEMBL）
"""

import sqlite3
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.ticker as ticker
from pathlib import Path
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components
import warnings
warnings.filterwarnings("ignore")

BASE_DIR = Path(__file__).parent.parent
SILVER_DIR = BASE_DIR / "data" / "silver"
OUTPUT_DIR = Path(__file__).parent / "output" / "dim2_topology"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

def q(db, sql):
    with sqlite3.connect(SILVER_DIR / db) as c:
        return pd.read_sql_query(sql, c)

def scalar(db, sql):
    with sqlite3.connect(SILVER_DIR / db) as c:
        r = c.execute(sql).fetchone()
        return r[0] if r and r[0] is not None else 0


# ═══════════════════════════════════════════════════════════════════════════
# Part 1: 标准化实体数 + 总节点/边统计
# ═══════════════════════════════════════════════════════════════════════════

def compute_canonical_entity_counts():
    """使用规范 ID 去重后的实体数量"""
    print("=== Part 1: 标准化实体数 ===")
    stats = {}

    # Protein: UniProt accession（gold standard）
    n = scalar("uniprot.db", "SELECT COUNT(DISTINCT accession) FROM proteins")
    stats["Protein (UniProt)"] = n
    print(f"  Protein (UniProt canonical): {n:,}")

    # Gene: ClinVar gene_symbol 覆盖最广
    n = scalar("clinvar.db", "SELECT COUNT(DISTINCT gene_symbol) FROM variants WHERE gene_symbol != ''")
    stats["Gene (symbol)"] = n
    print(f"  Gene (symbol): {n:,}")

    # Disease: EFO ID（OpenTargets 最权威）
    n = scalar("opentargets.db", "SELECT COUNT(DISTINCT disease_id) FROM diseases")
    stats["Disease (EFO)"] = n
    print(f"  Disease (EFO): {n:,}")

    # Compound: InChIKey（结构唯一标识）
    n = scalar("chembl.db", """
        SELECT COUNT(DISTINCT standard_inchi_key) FROM compounds
        WHERE standard_inchi_key IS NOT NULL AND standard_inchi_key != ''
    """)
    stats["Compound (InChIKey)"] = n
    print(f"  Compound (InChIKey, ChEMBL): {n:,}")

    # Drug: DrugCentral（已批准）
    n = scalar("drugcentral.db", "SELECT COUNT(DISTINCT struct_id) FROM drugs")
    stats["Drug (DrugCentral)"] = n
    print(f"  Drug (DrugCentral approved): {n:,}")

    # Pathway: Reactome（更全）+ KEGG
    n_r = scalar("reactome.db", "SELECT COUNT(DISTINCT pathway_id) FROM pathways")
    n_k = scalar("kegg.db", "SELECT COUNT(DISTINCT kegg_id) FROM pathways")
    stats["Pathway (Reactome)"] = n_r
    stats["Pathway (KEGG)"] = n_k
    print(f"  Pathway (Reactome): {n_r:,},  (KEGG): {n_k:,}")

    # Variant: ClinVar variation_id
    n = scalar("clinvar.db", "SELECT COUNT(DISTINCT variation_id) FROM variants")
    stats["Variant (ClinVar)"] = n
    print(f"  Variant (ClinVar): {n:,}")

    # GO Term
    n = scalar("go.db", "SELECT COUNT(DISTINCT go_id) FROM terms WHERE is_obsolete=0")
    stats["GO Term"] = n
    print(f"  GO Term: {n:,}")

    # Structure: PDB
    n = scalar("pdb.db", "SELECT COUNT(DISTINCT pdb_id) FROM entries")
    stats["Structure (PDB)"] = n
    print(f"  Structure (PDB): {n:,}")

    # Cell Line: DepMap
    n = scalar("depmap.db", "SELECT COUNT(DISTINCT model_id) FROM cell_lines")
    stats["Cell Line (DepMap)"] = n
    print(f"  Cell Line: {n:,}")

    total = sum(stats.values())
    print(f"\n  总节点数（跨实体类型，含重叠）: {total:,}")
    return pd.Series(stats, name="canonical_count")


def compute_edge_counts():
    """每种关系的边数"""
    print("\n=== Part 1: 边/关系统计 ===")

    relations = [
        # (subject, relation, object, db, sql, canonical_note)
        ("Compound", "binds", "Protein",
         "chembl.db",
         "SELECT COUNT(DISTINCT molecule_chembl_id||'|'||target_chembl_id) FROM activities WHERE standard_value IS NOT NULL",
         "去重对"),
        ("Compound", "binds", "Protein",
         "bindingdb.db",
         "SELECT COUNT(DISTINCT ligand_inchi_key||'|'||target_uniprot) FROM measurements",
         "去重对"),
        ("Drug", "targets", "Protein",
         "drugcentral.db",
         "SELECT COUNT(DISTINCT struct_id||'|'||uniprot_id) FROM drug_target_interactions WHERE uniprot_id IS NOT NULL",
         "去重对"),
        ("Drug", "treats", "Disease",
         "chembl.db",
         "SELECT COUNT(DISTINCT molecule_chembl_id||'|'||efo_id) FROM drug_indications WHERE efo_id IS NOT NULL",
         "去重对"),
        ("Drug", "treats", "Disease",
         "drugcentral.db",
         "SELECT COUNT(DISTINCT struct_id||'|'||umls_cui) FROM indications",
         "去重对"),
        ("Drug", "causes_AE", "Disease",
         "sider.db",
         "SELECT COUNT(DISTINCT cid||'|'||meddra_cui) FROM side_effects",
         "去重对"),
        ("Drug", "causes_AE", "Disease",
         "drugcentral.db",
         "SELECT COUNT(DISTINCT struct_id||'|'||meddra_code) FROM adverse_events WHERE meddra_code IS NOT NULL",
         "去重对"),
        ("Protein", "participates_in", "Pathway",
         "reactome.db",
         "SELECT COUNT(DISTINCT uniprot_acc||'|'||pathway_id) FROM protein_pathways",
         "去重对"),
        ("Gene", "participates_in", "Pathway",
         "kegg.db",
         "SELECT COUNT(DISTINCT gene_id||'|'||pathway_id) FROM pathway_genes",
         "去重对"),
        ("Protein", "associated_with", "Disease",
         "opentargets.db",
         "SELECT COUNT(DISTINCT target_id||'|'||disease_id) FROM associations",
         "去重对"),
        ("Variant", "causes", "Disease",
         "clinvar.db",
         "SELECT COUNT(DISTINCT variation_id||'|'||condition_name) FROM variant_conditions",
         "去重对"),
        ("Protein", "annotated_with", "GO Term",
         "go.db",
         "SELECT COUNT(DISTINCT uniprot_acc||'|'||go_id) FROM protein_annotations",
         "去重对"),
        ("Protein", "interacts_with", "Protein",
         "string.db",
         "SELECT COUNT(*) FROM interactions WHERE combined_score >= 400",
         "score>=400"),
        ("Protein", "has_structure", "Structure",
         "pdb.db",
         "SELECT COUNT(DISTINCT uniprot_id||'|'||pdb_id) FROM chain_uniprot",
         "去重对"),
        ("Gene", "expressed_in", "Cell Line",
         "depmap.db",
         "SELECT COUNT(DISTINCT gene_symbol||'|'||model_id) FROM gene_expression",
         "去重对"),
        ("Gene", "essential_in", "Cell Line",
         "depmap.db",
         "SELECT COUNT(DISTINCT gene_symbol||'|'||model_id) FROM gene_dependency WHERE probability>=0.5",
         "prob>=0.5"),
        ("PROTAC/TPD", "degrades", "Protein",
         "tpddb.db",
         "SELECT COUNT(DISTINCT tpd_id||'|'||target_ids) FROM tpd_bioactivities WHERE target_ids IS NOT NULL",
         "去重对"),
        ("Covalent Binder", "covalently_binds", "Protein",
         "covbinderinpdb.db",
         "SELECT COUNT(DISTINCT ccd_code||'|'||target_uniprot) FROM cov_modifications WHERE target_uniprot IS NOT NULL",
         "去重对"),
    ]

    rows = []
    for subj, rel, obj, db, sql, note in relations:
        print(f"  {subj} --[{rel}]--> {obj} ({db}) ...", end=" ", flush=True)
        n = scalar(db, sql)
        print(f"{n:,}  [{note}]")
        rows.append({"subject": subj, "relation": rel, "object": obj,
                     "db": db, "unique_pairs": n, "note": note})
    return pd.DataFrame(rows)


# ═══════════════════════════════════════════════════════════════════════════
# Part 2: 关系密度（实际 vs 理论最大）
# ═══════════════════════════════════════════════════════════════════════════

def compute_density(edge_df, entity_counts):
    """计算每种关系的矩阵密度"""
    print("\n=== Part 2: 关系密度 ===")

    entity_map = {
        "Compound": "Compound (InChIKey)",
        "Drug":     "Drug (DrugCentral)",
        "Protein":  "Protein (UniProt)",
        "Gene":     "Gene (symbol)",
        "Disease":  "Disease (EFO)",
        "Pathway":  "Pathway (Reactome)",
        "Variant":  "Variant (ClinVar)",
        "GO Term":  "GO Term",
        "Structure":"Structure (PDB)",
        "Cell Line":"Cell Line (DepMap)",
    }

    # 每种关系合并同类型的对数
    grp = edge_df.groupby(["subject", "relation", "object"])["unique_pairs"].sum().reset_index()
    rows = []
    for _, row in grp.iterrows():
        s_key = entity_map.get(row["subject"])
        o_key = entity_map.get(row["object"])
        n_s = entity_counts.get(s_key, 0) if s_key else 0
        n_o = entity_counts.get(o_key, 0) if o_key else 0
        theoretical_max = n_s * n_o if row["subject"] != row["object"] else n_s * (n_s - 1) // 2
        density = row["unique_pairs"] / theoretical_max if theoretical_max > 0 else 0
        rows.append({
            "subject": row["subject"], "relation": row["relation"], "object": row["object"],
            "n_subject": n_s, "n_object": n_o,
            "theoretical_max": theoretical_max,
            "observed_pairs": int(row["unique_pairs"]),
            "density_pct": round(density * 100, 4),
        })
        print(f"  {row['subject']}×{row['object']} [{row['relation']}]: "
              f"{row['unique_pairs']:,} / {theoretical_max:,} = {density*100:.4f}%")

    return pd.DataFrame(rows)


# ═══════════════════════════════════════════════════════════════════════════
# Part 3: 连通组件分析
# ═══════════════════════════════════════════════════════════════════════════

def analyze_ppi_components():
    """STRING蛋白互作网络连通组件（score>=400）"""
    print("\n=== Part 3: STRING PPI 连通组件 (score>=400) ===")

    df = q("string.db", """
        SELECT protein_a, protein_b FROM interactions WHERE combined_score >= 400
    """)
    # 构建 id 映射
    all_nodes = pd.unique(pd.concat([df["protein_a"], df["protein_b"]]))
    node2id = {n: i for i, n in enumerate(all_nodes)}
    n_nodes = len(all_nodes)

    rows = df["protein_a"].map(node2id).values
    cols = df["protein_b"].map(node2id).values
    data = np.ones(len(rows), dtype=np.int8)
    # 对称
    adj = csr_matrix((np.concatenate([data, data]),
                      (np.concatenate([rows, cols]), np.concatenate([cols, rows]))),
                     shape=(n_nodes, n_nodes))

    n_components, labels = connected_components(adj, directed=False)
    comp_sizes = np.bincount(labels)
    comp_sizes_sorted = np.sort(comp_sizes)[::-1]

    print(f"  蛋白节点数: {n_nodes:,}")
    print(f"  边数: {len(df):,}")
    print(f"  连通组件数: {n_components:,}")
    print(f"  最大组件大小: {comp_sizes_sorted[0]:,} ({comp_sizes_sorted[0]/n_nodes*100:.1f}%)")
    print(f"  孤立节点数: {(comp_sizes == 1).sum():,}")

    return {
        "graph": "STRING PPI (score>=400)",
        "n_nodes": n_nodes,
        "n_edges": len(df),
        "n_components": n_components,
        "largest_component": int(comp_sizes_sorted[0]),
        "largest_pct": round(comp_sizes_sorted[0] / n_nodes * 100, 1),
        "isolated_nodes": int((comp_sizes == 1).sum()),
        "comp_sizes": comp_sizes_sorted,
    }


def analyze_dti_components():
    """ChEMBL DTI 二部图连通组件"""
    print("\n=== Part 3: ChEMBL DTI 二部图连通组件 ===")

    df = q("chembl.db", """
        SELECT DISTINCT molecule_chembl_id as compound, target_chembl_id as target
        FROM activities WHERE standard_value IS NOT NULL
    """)

    # 二部图：化合物节点编号 0..N_c-1, 靶点节点编号 N_c..N_c+N_t-1
    compounds = pd.unique(df["compound"])
    targets   = pd.unique(df["target"])
    n_c, n_t  = len(compounds), len(targets)
    c2id = {c: i for i, c in enumerate(compounds)}
    t2id = {t: i + n_c for i, t in enumerate(targets)}
    n_total = n_c + n_t

    rows = df["compound"].map(c2id).values
    cols = df["target"].map(t2id).values
    data = np.ones(len(rows), dtype=np.int8)
    adj = csr_matrix((np.concatenate([data, data]),
                      (np.concatenate([rows, cols]), np.concatenate([cols, rows]))),
                     shape=(n_total, n_total))

    n_components, labels = connected_components(adj, directed=False)
    comp_sizes = np.bincount(labels)
    comp_sizes_sorted = np.sort(comp_sizes)[::-1]

    print(f"  化合物节点: {n_c:,}, 靶点节点: {n_t:,}, 总: {n_total:,}")
    print(f"  边数（去重对）: {len(df):,}")
    print(f"  连通组件数: {n_components:,}")
    print(f"  最大组件大小: {comp_sizes_sorted[0]:,} ({comp_sizes_sorted[0]/n_total*100:.1f}%)")

    return {
        "graph": "ChEMBL DTI 二部图",
        "n_compounds": n_c, "n_targets": n_t, "n_nodes": n_total,
        "n_edges": len(df),
        "n_components": n_components,
        "largest_component": int(comp_sizes_sorted[0]),
        "largest_pct": round(comp_sizes_sorted[0] / n_total * 100, 1),
        "isolated_nodes": int((comp_sizes == 1).sum()),
        "comp_sizes": comp_sizes_sorted,
    }


# ═══════════════════════════════════════════════════════════════════════════
# 可视化
# ═══════════════════════════════════════════════════════════════════════════

def plot_all(entity_counts, density_df, ppi_stats, dti_stats):
    fig = plt.figure(figsize=(20, 14))
    fig.suptitle("Dimension 2: Network Topology", fontsize=16, fontweight="bold", y=1.0)

    gs = fig.add_gridspec(2, 3, hspace=0.45, wspace=0.38)

    # ── (0,0-1): 关系密度气泡图 ─────────────────────────────────────────
    ax0 = fig.add_subplot(gs[0, :2])
    dd = density_df.sort_values("density_pct")
    label = dd.apply(lambda r: f"{r['subject']}→{r['object']}\n[{r['relation']}]", axis=1)
    scatter = ax0.scatter(
        np.log10(dd["observed_pairs"] + 1),
        range(len(dd)),
        s=np.clip(dd["density_pct"] * 5000, 20, 3000),
        c=np.log10(dd["density_pct"] + 1e-6),
        cmap="RdYlGn", alpha=0.8, edgecolors="white", linewidths=0.5
    )
    ax0.set_yticks(range(len(dd)))
    ax0.set_yticklabels(label, fontsize=7.5)
    ax0.set_xlabel("log₁₀(observed pairs)", fontsize=10)
    ax0.set_title("Relation Density  (bubble size ∝ density%,  color = log₁₀ density%)", fontsize=11)
    plt.colorbar(scatter, ax=ax0, label="log₁₀(density %)")
    for i, row in dd.reset_index(drop=True).iterrows():
        ax0.text(np.log10(row["observed_pairs"] + 1) + 0.05, i,
                 f"{row['density_pct']:.4f}%", va="center", fontsize=7)
    ax0.grid(axis="x", alpha=0.3)

    # ── (0,2): 实体数量堆叠 ─────────────────────────────────────────────
    ax1 = fig.add_subplot(gs[0, 2])
    ec = entity_counts.sort_values(ascending=True)
    ax1.barh(ec.index, np.log10(ec.values + 1),
             color=plt.cm.Set2(np.linspace(0, 1, len(ec))), height=0.65, edgecolor="white")
    ax1.set_xlabel("log₁₀(count)", fontsize=10)
    ax1.set_title("Canonical Entity Counts\n(log₁₀ scale)", fontsize=11)
    for i, (name, val) in enumerate(zip(ec.index, ec.values)):
        ax1.text(np.log10(val + 1) + 0.05, i, f"{val:,}", va="center", fontsize=7.5)
    ax1.grid(axis="x", alpha=0.3)

    # ── (1,0): STRING 组件大小分布 ─────────────────────────────────────
    ax2 = fig.add_subplot(gs[1, 0])
    sizes = ppi_stats["comp_sizes"]
    ax2.hist(np.log10(sizes + 1), bins=40, color="#4C72B0", edgecolor="white", linewidth=0.4)
    ax2.set_xlabel("log₁₀(component size)", fontsize=10)
    ax2.set_ylabel("# Components", fontsize=10)
    ax2.set_title(f"STRING PPI Component Sizes\n"
                  f"n_comp={ppi_stats['n_components']:,}  "
                  f"largest={ppi_stats['largest_component']:,} ({ppi_stats['largest_pct']}%)",
                  fontsize=10)
    ax2.axvline(np.log10(ppi_stats["largest_component"]), color="red",
                linestyle="--", linewidth=1.5, label=f"largest={ppi_stats['largest_component']:,}")
    ax2.legend(fontsize=8)
    ax2.grid(alpha=0.3)

    # ── (1,1): DTI 组件大小分布 ─────────────────────────────────────────
    ax3 = fig.add_subplot(gs[1, 1])
    sizes2 = dti_stats["comp_sizes"]
    ax3.hist(np.log10(sizes2 + 1), bins=40, color="#C44E52", edgecolor="white", linewidth=0.4)
    ax3.set_xlabel("log₁₀(component size)", fontsize=10)
    ax3.set_ylabel("# Components", fontsize=10)
    ax3.set_title(f"ChEMBL DTI Bipartite Component Sizes\n"
                  f"n_comp={dti_stats['n_components']:,}  "
                  f"largest={dti_stats['largest_component']:,} ({dti_stats['largest_pct']}%)",
                  fontsize=10)
    ax3.axvline(np.log10(dti_stats["largest_component"]), color="darkred",
                linestyle="--", linewidth=1.5, label=f"largest={dti_stats['largest_component']:,}")
    ax3.legend(fontsize=8)
    ax3.grid(alpha=0.3)

    # ── (1,2): 密度对比条形图 ────────────────────────────────────────────
    ax4 = fig.add_subplot(gs[1, 2])
    dd2 = density_df.sort_values("density_pct", ascending=False).head(12)
    label2 = dd2.apply(lambda r: f"{r['subject'][:6]}→{r['object'][:6]}\n[{r['relation']}]", axis=1)
    bars = ax4.barh(range(len(dd2)), dd2["density_pct"],
                    color=plt.cm.RdYlGn(dd2["density_pct"] / dd2["density_pct"].max()),
                    height=0.65, edgecolor="white")
    ax4.set_yticks(range(len(dd2)))
    ax4.set_yticklabels(label2, fontsize=7)
    ax4.set_xlabel("Matrix Density (%)", fontsize=10)
    ax4.set_title("Top Relations by Density %", fontsize=11)
    for i, (bar, val) in enumerate(zip(bars, dd2["density_pct"])):
        ax4.text(val + 0.0001, i, f"{val:.4f}%", va="center", fontsize=7.5)
    ax4.grid(axis="x", alpha=0.3)

    plt.tight_layout()
    out = OUTPUT_DIR / "fig_dim2_topology.png"
    plt.savefig(out)
    plt.close()
    print(f"\n  → 已保存: {out}")


def main():
    print("=" * 60)
    print("维度2: 网络拓扑形状")
    print("=" * 60)

    entity_counts = compute_canonical_entity_counts()
    edge_df       = compute_edge_counts()
    density_df    = compute_density(edge_df, entity_counts)
    ppi_stats     = analyze_ppi_components()
    dti_stats     = analyze_dti_components()

    # 保存表格
    entity_counts.to_csv(OUTPUT_DIR / "dim2_entity_canonical.csv")
    edge_df.to_csv(OUTPUT_DIR / "dim2_edges.csv", index=False)
    density_df.to_csv(OUTPUT_DIR / "dim2_density.csv", index=False)

    pd.DataFrame([{k: v for k, v in ppi_stats.items() if k != "comp_sizes"},
                  {k: v for k, v in dti_stats.items() if k != "comp_sizes"}]
                 ).to_csv(OUTPUT_DIR / "dim2_components.csv", index=False)

    print(f"\n总边数（跨所有关系类型）: {edge_df['unique_pairs'].sum():,}")
    print(f"关系种类数: {edge_df[['subject','relation','object']].drop_duplicates().shape[0]}")

    plot_all(entity_counts, density_df, ppi_stats, dti_stats)
    print("\n完成！")


if __name__ == "__main__":
    main()
