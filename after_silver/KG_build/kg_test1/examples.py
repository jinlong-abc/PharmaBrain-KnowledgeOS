"""
examples.py  —  内置示例查询，展示各查询类型的输出

运行方式:
  python examples.py
  python main.py examples
  python main.py examples --quick   (只运行前 3 个)
"""
import sys
import pickle
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from config import KG_PICKLE
from queries import query_compound, query_protein, query_disease, search
from report import render_md, save_md, save_pdf


# ── 示例列表 ───────────────────────────────────────────────────────────────────
EXAMPLES = [
    # (类型, 标识符, 说明)
    ("compound", "CHEMBL941",      "伊马替尼 (Imatinib)，Gleevec，BCR-ABL 抑制剂"),
    ("protein",  "EGFR",           "表皮生长因子受体，肿瘤驱动基因"),
    ("disease",  "breast carcinoma", "乳腺癌疾病档案"),
    ("compound", "CHEMBL1421",     "吉非替尼 (Gefitinib)，EGFR 抑制剂"),
    ("protein",  "P53_HUMAN",      "肿瘤抑制蛋白 p53（尝试多种写法）"),
    ("protein",  "TP53",           "肿瘤抑制蛋白 p53（基因符号）"),
    ("compound", "CHEMBL25",       "阿司匹林 (Aspirin)"),
    ("disease",  "lung carcinoma", "肺癌疾病档案"),
    ("compound", "CHEMBL1643",     "拉帕替尼 (Lapatinib)，双靶 EGFR/HER2 抑制剂"),
    ("protein",  "ABL1",           "BCR-ABL 激酶，慢性粒细胞白血病驱动基因"),
]


def _divider(char="═", width=60):
    print(char * width)


def run_examples(quick=False):
    if not Path(KG_PICKLE).exists():
        print("图谱文件不存在，请先运行：python main.py build")
        sys.exit(1)

    print("加载图谱...")
    with open(KG_PICKLE, "rb") as f:
        G = pickle.load(f)
    print(f"图谱加载完成：{G.number_of_nodes():,} 节点，{G.number_of_edges():,} 边\n")

    examples = EXAMPLES[:3] if quick else EXAMPLES
    success = 0

    for i, (etype, identifier, desc) in enumerate(examples, 1):
        _divider()
        print(f"示例 {i}/{len(examples)}: {desc}")
        print(f"  类型: {etype}  |  标识符: {identifier}")
        _divider(char="─")

        # 查询
        if etype == "compound":
            data = query_compound(identifier, G)
        elif etype == "protein":
            data = query_protein(identifier, G)
        elif etype == "disease":
            data = query_disease(identifier, G)
        else:
            print(f"  未知类型: {etype}")
            continue

        if "error" in data:
            print(f"  ⚠ {data['error']}")
            # 尝试搜索建议
            hits = search(identifier, G, entity_types=(
                "Compound" if etype == "compound" else
                "Protein"  if etype == "protein" else "Disease",
            ))
            if hits:
                print(f"  搜索建议（前 5 个）:")
                for h in hits[:5]:
                    print(f"    - [{h['type']}] {h['name']}  ID: {h['id']}")
            continue

        # 渲染并保存
        md   = render_md(data)
        path = save_md(data, md)
        success += 1

        # 打印摘要
        meta = data.get("meta", {})
        _print_summary(data, meta)
        print()

    # 最后：全局搜索示例
    _divider()
    print("全局搜索示例:")
    _divider(char="─")
    for kw in ["imatinib", "EGFR", "cancer", "kinase"]:
        hits = search(kw, G)
        print(f"  搜索 '{kw}': 找到 {len(hits)} 个结果")
        for h in hits[:3]:
            print(f"    [{h['type']:8}] {h['name']}")
    print()

    _divider()
    print(f"完成！成功生成 {success}/{len(examples)} 个报告")
    print(f"报告目录：{Path(KG_PICKLE).parent / 'reports'}")
    _divider()


def _print_summary(data: dict, meta: dict):
    """打印实体摘要"""
    etype = data.get("entity_type", "")

    if etype == "Compound":
        print(f"  名称:      {meta.get('pref_name', '-')}")
        print(f"  ChEMBL:    {meta.get('chembl_id', '-')}")
        print(f"  开发阶段:  Phase {meta.get('max_phase', '?')}")
        print(f"  靶点数:    {len(data.get('targets', []))}")
        print(f"  适应症数:  {len(data.get('indications', []))}")
        print(f"  副作用数:  {len(data.get('side_effects', []))}")
        print(f"  临床试验:  {len(data.get('clinical_trials', []))}")
        top_targets = data.get("targets", [])[:3]
        if top_targets:
            print(f"  主要靶点:  " + ", ".join(t["gene_name"] or t["uniprot_id"]
                                               for t in top_targets))

    elif etype == "Protein":
        print(f"  基因名:    {meta.get('gene_name', '-')}")
        print(f"  UniProt:   {meta.get('uniprot_id', '-')}")
        print(f"  蛋白质名:  {meta.get('protein_name', '-')[:60]}")
        print(f"  GO注释:    {len(data.get('go_annotations', []))}")
        print(f"  通路数:    {len(data.get('pathways', []))}")
        print(f"  PPI邻居:   {len(data.get('ppi_neighbors', []))}")
        print(f"  靶向化合物:{len(data.get('targeting_compounds', []))}")
        print(f"  疾病关联:  {len(data.get('disease_associations', []))}")
        print(f"  PDB结构:   {len(data.get('pdb_structures', []))}")

    elif etype == "Disease":
        print(f"  疾病名:    {meta.get('name', '-')}")
        print(f"  疾病ID:    {meta.get('disease_id', '-')}")
        print(f"  关联靶点:  {len(data.get('associated_proteins', []))}")
        print(f"  相关药物:  {len(data.get('drugs', []))}")
        print(f"  临床试验:  {len(data.get('clinical_trials', []))}")
        print(f"  相关变异:  {len(data.get('variants', []))}")


if __name__ == "__main__":
    run_examples(quick="--quick" in sys.argv)
