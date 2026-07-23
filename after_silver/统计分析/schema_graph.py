#!/usr/bin/env python3
"""
知识图谱 Schema 可视化
节点 = 实体类型 (大小 ∝ log 实体数量)
边   = 关系类型 (宽度 ∝ log 关系数量，同一节点对的多条关系用不同弧度分开)
"""

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
from matplotlib.patches import FancyArrowPatch, Circle, FancyBboxPatch
import matplotlib.patheffects as pe
from collections import defaultdict
from pathlib import Path

BASE_DIR    = Path(__file__).parent.parent
OUTPUT_ROOT = Path(__file__).parent / "output"
OUTPUT_DIR  = OUTPUT_ROOT / "schema_graph"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# ─── 样式 ─────────────────────────────────────────────────────────────────────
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
    "Pathogen":       "#D62728",
}

# 手动布局：蛋白居中，按生物学意义放射排布
POS = {
    "Protein":         ( 0.00,  0.00),
    "Gene":            ( 0.00,  2.60),
    "Disease":         ( 2.50,  0.60),
    "Compound":        (-2.50,  0.60),
    "Drug":            (-2.50, -0.80),
    "Pathway":         ( 1.20,  2.10),
    "Variant":         ( 2.50, -0.80),
    "GO Term":         (-1.20,  2.10),
    "Structure":       (-0.50, -2.40),
    "Cell Line":       ( 1.00, -2.40),
    "Antibody":        (-3.40,  0.10),
    "PROTAC/TPD":      (-1.80, -2.40),
    "ADC":             ( 3.40,  0.10),
    "AMP":             ( 0.00, -3.40),
    "Covalent Binder": (-3.40, -1.30),
    "Pathogen":        ( 1.50, -3.40),
}

# ─── 工具函数 ─────────────────────────────────────────────────────────────────
def count_label(n):
    if n >= 1e9:  return f"{n/1e9:.1f}B"
    if n >= 1e6:  return f"{n/1e6:.1f}M"
    if n >= 1e3:  return f"{n/1e3:.0f}K"
    return str(int(n))

def edge_width(count):
    return max(0.6, min(6.0, np.log10(count + 1) * 1.2))

def node_radius(count):
    return max(0.18, min(0.55, np.log10(count + 1) * 0.09))


# ─── 绘制工具 ─────────────────────────────────────────────────────────────────
def draw_node(ax, entity, count, pos):
    x, y = pos
    r     = node_radius(count)
    color = ENTITY_COLORS.get(entity, "#888888")

    # 圆形节点
    circle = Circle((x, y), r, facecolor=color, edgecolor="white",
                    linewidth=1.8, zorder=5, alpha=0.92)
    ax.add_patch(circle)

    # 实体名（两行：名称 + 数量）
    name_short = entity.replace("/", "/\n") if len(entity) > 9 else entity
    label = f"{name_short}\n{count_label(count)}"
    ax.text(x, y, label, ha="center", va="center", fontsize=7.0,
            fontweight="bold", zorder=6, color="white",
            path_effects=[pe.withStroke(linewidth=1.2, foreground=color)])


def draw_edge(ax, posA, posB, rel_label, count, rad=0.0,
              color="#555555", lw=None):
    """绘制带箭头的弧形边"""
    if lw is None:
        lw = edge_width(count)

    # 缩短箭头起止点（避免被节点圆盖住）
    rA = node_radius(1)   # 近似半径，用于偏移
    rB = node_radius(1)
    dx, dy = posB[0] - posA[0], posB[1] - posA[1]
    dist = max(np.hypot(dx, dy), 1e-6)
    shrinkA = rA / dist * 60   # points
    shrinkB = rB / dist * 60

    arrow = FancyArrowPatch(
        posA=posA, posB=posB,
        connectionstyle=f"arc3,rad={rad}",
        arrowstyle="-|>",
        mutation_scale=10,
        linewidth=lw,
        color=color,
        alpha=0.72,
        shrinkA=shrinkA,
        shrinkB=shrinkB,
        zorder=2,
    )
    ax.add_patch(arrow)

    # 边标签：放在弧中点附近
    mx = (posA[0] + posB[0]) / 2
    my = (posA[1] + posB[1]) / 2
    # 垂直偏移随 rad 弯曲方向
    nx, ny = -dy / dist, dx / dist   # 法向量
    offset = rad * dist * 0.55
    lx = mx + nx * offset
    ly = my + ny * offset

    txt = f"{rel_label}\n({count_label(count)})"
    ax.text(lx, ly, txt, ha="center", va="center",
            fontsize=6.2, color="#222222", zorder=7,
            bbox=dict(boxstyle="round,pad=0.18", fc="white",
                      ec=color, linewidth=0.5, alpha=0.82))


def draw_self_loop(ax, pos_center, rel_label, count, color="#555555"):
    """自环：小圆弧 + 标签"""
    cx, cy = pos_center[0] + 0.35, pos_center[1] + 0.50
    r = 0.22
    theta = np.linspace(0, 1.85 * np.pi, 200)
    xs = cx + r * np.cos(theta)
    ys = cy + r * np.sin(theta)
    lw = edge_width(count)
    ax.plot(xs, ys, color=color, linewidth=lw, alpha=0.72, zorder=2)
    # 箭头方向
    ax.annotate("", xy=(xs[-1], ys[-1] - 0.01),
                xytext=(xs[-1], ys[-1] + 0.01),
                arrowprops=dict(arrowstyle="-|>", color=color,
                                mutation_scale=10, lw=lw))
    ax.text(cx, cy + r + 0.18,
            f"{rel_label}\n({count_label(count)})",
            ha="center", va="bottom", fontsize=6.2, color="#222222", zorder=7,
            bbox=dict(boxstyle="round,pad=0.18", fc="white",
                      ec=color, linewidth=0.5, alpha=0.82))


# ═══════════════════════════════════════════════════════════════════════════
# 主绘图
# ═══════════════════════════════════════════════════════════════════════════

def main():
    # ── 加载数据 ─────────────────────────────────────────────────────────
    entity_df = pd.read_csv(OUTPUT_ROOT / "dim1_scale" / "entity_summary.csv")
    rel_df    = pd.read_csv(OUTPUT_ROOT / "dim1_scale" / "relation_summary.csv")

    entity_counts = dict(zip(entity_df["entity_type"], entity_df["max_count"]))

    # 把同 (subject, object) 的所有关系聚合，按 count 降序
    edge_groups = defaultdict(list)
    for _, row in rel_df.iterrows():
        if row["count"] > 0:
            edge_groups[(row["subject"], row["object"])].append(
                (row["relation"], int(row["count"]))
            )
    for k in edge_groups:
        edge_groups[k].sort(key=lambda x: -x[1])

    # ── 画布 ─────────────────────────────────────────────────────────────
    fig, ax = plt.subplots(figsize=(20, 18))
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_xlim(-4.5, 4.5)
    ax.set_ylim(-4.5, 4.0)

    fig.patch.set_facecolor("#F8F9FA")
    ax.set_facecolor("#F8F9FA")

    # 背景区域注释（治疗模态区）
    for label, xy, color, alpha in [
        ("核心知识图谱",    (0, 0),    "#4C72B0", 0.04),
        ("传统药物",        (-2.5, -0.1), "#CCB974", 0.05),
        ("新型治疗模态",    (-3.0, -1.8), "#BAB0AC", 0.05),
    ]:
        ax.text(xy[0], xy[1] - 3.2 if label == "新型治疗模态" else xy[1] - 2.0,
                label, ha="center", color=color, fontsize=8,
                alpha=0.5, style="italic")

    # ── 绘制边 ────────────────────────────────────────────────────────────
    # 先画边（在节点下方）
    RELATION_COLOR = {
        "binds":           "#8172B2",
        "targets":         "#CCB974",
        "treats":          "#55A868",
        "causes_AE":       "#C44E52",
        "participates_in": "#64B5CD",
        "associated_with": "#E57C3A",
        "causes":          "#D62728",
        "annotated_with":  "#B07AA1",
        "interacts_with":  "#4C72B0",
        "has_structure":   "#76B7B2",
        "degrades":        "#BAB0AC",
        "kills":           "#9C755F",
        "tested_in":       "#95A5A6",
        "expressed_in":    "#59A14F",
        "essential_in":    "#1E8449",
        "covalently_binds":"#EDC948",
    }

    for (src, dst), relations in edge_groups.items():
        if src not in POS or dst not in POS:
            continue

        posA = POS[src]
        posB = POS[dst]

        if src == dst:
            # 自环
            rel, cnt = relations[0]  # 只画最重要的一条
            draw_self_loop(ax, posA, rel, cnt,
                           color=RELATION_COLOR.get(rel, "#555555"))
            continue

        n = len(relations)
        # 弧度：1条=直线，多条对称分布
        if n == 1:
            rads = [0.0]
        elif n == 2:
            rads = [-0.22, 0.22]
        elif n == 3:
            rads = [-0.28, 0.0, 0.28]
        else:
            rads = list(np.linspace(-0.3, 0.3, n))

        for (rel, cnt), rad in zip(relations, rads):
            color = RELATION_COLOR.get(rel, "#777777")
            draw_edge(ax, posA, posB, rel, cnt, rad=rad, color=color)

    # ── 绘制节点 ──────────────────────────────────────────────────────────
    for entity, pos in POS.items():
        count = entity_counts.get(entity, 0)
        if count == 0:
            # 即使没有实体数据也画出（用灰色）
            count = 100
        draw_node(ax, entity, count, pos)

    # ── 标题 ─────────────────────────────────────────────────────────────
    ax.set_title(
        "PharmaBrain Knowledge Graph Schema\n"
        "节点大小 ∝ log(实体数量)   ·   边宽度 ∝ log(关系数量)   ·   弯曲边 = 同节点对多种关系",
        fontsize=14, fontweight="bold", pad=18, color="#1A1A2E"
    )

    # ── 图例（节点大小 + 边宽） ───────────────────────────────────────────
    legend_ax = fig.add_axes([0.01, 0.01, 0.18, 0.28])
    legend_ax.axis("off")
    legend_ax.set_facecolor("#F0F0F0")
    legend_ax.text(0.05, 0.97, "关系类型图例", fontsize=9, fontweight="bold",
                   transform=legend_ax.transAxes, va="top")

    # 关系颜色图例（只展示主要的）
    shown_rels = {
        "binds (化合物-蛋白结合)":         "binds",
        "treats (药物-疾病治疗)":           "treats",
        "causes_AE (副作用)":               "causes_AE",
        "associated_with (靶点-疾病)":      "associated_with",
        "interacts_with (蛋白互作 PPI)":    "interacts_with",
        "annotated_with (GO注释)":          "annotated_with",
        "participates_in (蛋白-通路)":      "participates_in",
        "causes (变异-疾病)":               "causes",
        "expressed_in (基因-细胞系)":       "expressed_in",
        "degrades (PROTAC降解)":            "degrades",
    }
    for i, (label, rel) in enumerate(shown_rels.items()):
        color = RELATION_COLOR.get(rel, "#777777")
        y = 0.88 - i * 0.085
        legend_ax.plot([0.03, 0.15], [y, y], color=color,
                       linewidth=2.5, transform=legend_ax.transAxes)
        legend_ax.text(0.18, y, label, fontsize=6.5, va="center",
                       transform=legend_ax.transAxes, color="#333333")

    # 节点大小图例
    size_ax = fig.add_axes([0.83, 0.01, 0.16, 0.22])
    size_ax.axis("off")
    size_ax.set_facecolor("#F0F0F0")
    size_ax.text(0.5, 0.97, "节点大小", fontsize=9, fontweight="bold",
                 transform=size_ax.transAxes, ha="center", va="top")
    for i, (label, count) in enumerate([
        ("100K+", 100000), ("1M+", 1000000), ("10M+", 10000000)
    ]):
        r = node_radius(count)
        cx, cy = 0.25, 0.72 - i * 0.28
        c = Circle((cx, cy), r * 0.09, facecolor="#4C72B0",
                   edgecolor="white", linewidth=1.2,
                   transform=size_ax.transAxes, zorder=5)
        size_ax.add_patch(c)
        size_ax.text(0.42, cy, label, fontsize=7.5, va="center",
                     transform=size_ax.transAxes)

    plt.tight_layout(rect=[0.0, 0.0, 1.0, 1.0])
    out = OUTPUT_DIR / "knowledge_graph_schema.png"
    plt.savefig(out, dpi=200, bbox_inches="tight", facecolor="#F8F9FA")
    plt.close()
    print(f"已保存: {out}")

    # ── 补充：统计总结图 ─────────────────────────────────────────────────
    plot_summary_stats(entity_counts, rel_df)


def plot_summary_stats(entity_counts, rel_df):
    """补充图：节点数 + 边数 + Top关系 的汇总视图"""
    fig, axes = plt.subplots(1, 3, figsize=(20, 7))
    fig.suptitle("Knowledge Graph: Node & Edge Statistics",
                 fontsize=14, fontweight="bold")
    fig.patch.set_facecolor("#F8F9FA")

    # ── (0): 节点数量 ────────────────────────────────────────────────────
    ax = axes[0]
    ec = {k: v for k, v in entity_counts.items() if v > 0}
    ec_sorted = sorted(ec.items(), key=lambda x: x[1], reverse=True)
    labels  = [x[0] for x in ec_sorted]
    values  = [x[1] for x in ec_sorted]
    colors  = [ENTITY_COLORS.get(l, "#888") for l in labels]

    bars = ax.barh(labels[::-1], [np.log10(v + 1) for v in values[::-1]],
                   color=colors[::-1], height=0.68, edgecolor="white", linewidth=0.5)
    for bar, val in zip(bars, values[::-1]):
        ax.text(bar.get_width() + 0.05, bar.get_y() + bar.get_height() / 2,
                count_label(val), va="center", fontsize=8.5)
    ax.set_xlabel("log₁₀(entity count)", fontsize=10)
    ax.set_title("Entity Type Counts", fontsize=12, fontweight="bold")
    ax.set_xlim(0, ax.get_xlim()[1] * 1.22)
    ax.grid(axis="x", alpha=0.3)
    ax.set_facecolor("#F8F9FA")

    # ── (1): 边数量（Top 关系） ──────────────────────────────────────────
    ax = axes[1]
    rel_sorted = rel_df.sort_values("count", ascending=True)
    rel_label  = rel_sorted.apply(
        lambda r: f"{r['subject'][:8]}→[{r['relation']}]→{r['object'][:8]}", axis=1
    )
    rel_colors = [ENTITY_COLORS.get(s, "#888") for s in rel_sorted["subject"]]
    bars2 = ax.barh(rel_label, np.log10(rel_sorted["count"] + 1),
                    color=rel_colors, height=0.68, edgecolor="white", linewidth=0.4)
    for bar, val in zip(bars2, rel_sorted["count"]):
        ax.text(bar.get_width() + 0.05, bar.get_y() + bar.get_height() / 2,
                count_label(val), va="center", fontsize=7.5)
    ax.set_xlabel("log₁₀(edge count)", fontsize=10)
    ax.set_title("Relation Type Counts", fontsize=12, fontweight="bold")
    ax.set_xlim(0, ax.get_xlim()[1] * 1.28)
    ax.grid(axis="x", alpha=0.3)
    ax.set_facecolor("#F8F9FA")

    # ── (2): 节点-边矩阵（热力图） ──────────────────────────────────────
    ax = axes[2]
    entity_order = ["Protein", "Gene", "Disease", "Compound", "Drug",
                    "Pathway", "Variant", "GO Term", "Structure",
                    "Cell Line", "PROTAC/TPD", "ADC", "AMP",
                    "Antibody", "Covalent Binder", "Pathogen"]
    entity_order = [e for e in entity_order if e in entity_counts]
    n = len(entity_order)
    idx = {e: i for i, e in enumerate(entity_order)}

    matrix = np.zeros((n, n))
    for _, row in rel_df.iterrows():
        if row["subject"] in idx and row["object"] in idx:
            i, j = idx[row["subject"]], idx[row["object"]]
            matrix[i, j] += row["count"]

    log_matrix = np.log10(matrix + 1)
    im = ax.imshow(log_matrix, cmap="YlOrRd", aspect="auto")
    plt.colorbar(im, ax=ax, shrink=0.8, label="log₁₀(edge count+1)")
    ax.set_xticks(range(n))
    ax.set_yticks(range(n))
    ax.set_xticklabels([e[:8] for e in entity_order], rotation=45, ha="right", fontsize=7.5)
    ax.set_yticklabels([e[:8] for e in entity_order], fontsize=7.5)
    ax.set_title("Entity-Relation Adjacency Matrix", fontsize=12, fontweight="bold")
    # 非零格子标注关系数
    for i in range(n):
        for j in range(n):
            if matrix[i, j] > 0:
                ax.text(j, i, count_label(int(matrix[i, j])),
                        ha="center", va="center", fontsize=5.5,
                        color="white" if log_matrix[i, j] > 5 else "black")
    ax.set_facecolor("#F8F9FA")

    plt.tight_layout()
    out2 = OUTPUT_DIR / "knowledge_graph_stats.png"
    plt.savefig(out2, dpi=200, bbox_inches="tight", facecolor="#F8F9FA")
    plt.close()
    print(f"已保存: {out2}")


if __name__ == "__main__":
    main()
