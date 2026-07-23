#!/data/miniconda3/bin/python
"""
main.py  —  PharmaBrain KnowledgeOS 知识图谱查询 CLI

命令:
  build     构建知识图谱（从银层 SQLite 数据）
  query     查询并生成报告
  search    模糊搜索实体
  examples  运行内置示例查询

用法示例:
  python main.py build --quick
  python main.py build

  python main.py query compound imatinib
  python main.py query compound "CHEMBL941"
  python main.py query protein EGFR
  python main.py query protein P00533
  python main.py query disease "breast cancer"
  python main.py query compound imatinib --pdf

  python main.py search aspirin
  python main.py examples
"""
import argparse
import pickle
import sys
import os
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from config import KG_PICKLE


def _load_graph():
    """加载已构建的知识图谱"""
    if not Path(KG_PICKLE).exists():
        print(f"错误：图谱文件不存在：{KG_PICKLE}")
        print("请先运行：python main.py build")
        sys.exit(1)
    print(f"加载图谱 {KG_PICKLE} ...")
    with open(KG_PICKLE, "rb") as f:
        G = pickle.load(f)
    n = G.number_of_nodes()
    e = G.number_of_edges()
    print(f"图谱已加载：{n:,} 节点，{e:,} 边\n")
    return G


def cmd_build(args):
    from build_kg import build
    build(quick=args.quick)


def cmd_query(args):
    from queries import query_compound, query_protein, query_disease
    from report import render_md, save_md, save_pdf

    G = _load_graph()
    etype = args.entity_type.lower()
    identifier = args.identifier

    print(f"查询 {etype}：{identifier}")
    if etype in ("compound", "化合物", "c"):
        data = query_compound(identifier, G)
    elif etype in ("protein", "蛋白质", "p"):
        data = query_protein(identifier, G)
    elif etype in ("disease", "疾病", "d"):
        data = query_disease(identifier, G)
    else:
        print(f"未知实体类型：{etype}（支持：compound / protein / disease）")
        sys.exit(1)

    if "error" in data:
        print(f"错误：{data['error']}")
        sys.exit(1)

    md = render_md(data)
    path = save_md(data, md)

    if args.pdf:
        save_pdf(path)
    else:
        # 打印摘要
        meta = data.get("meta", {})
        print(f"\n{'─'*50}")
        print(f"实体类型: {data['entity_type']}")
        for k, v in meta.items():
            if k not in ("smiles", "description", "xrefs", "subcellular_locations"):
                print(f"  {k}: {v}")

        # 打印各部分数量
        count_keys = {
            "targets": "靶点",
            "indications": "适应症",
            "side_effects": "副作用",
            "clinical_trials": "临床试验",
            "go_annotations": "GO注释",
            "pathways": "通路",
            "ppi_neighbors": "PPI邻居",
            "targeting_compounds": "靶向化合物",
            "disease_associations": "疾病关联",
            "variants": "变异",
            "pdb_structures": "PDB结构",
            "drugs": "相关药物",
            "associated_proteins": "关联靶点",
        }
        print()
        for key, label in count_keys.items():
            val = data.get(key)
            if val is not None:
                print(f"  {label}: {len(val)}")
        print(f"{'─'*50}")
        print(f"\n完整报告：{path}")


def cmd_search(args):
    from queries import search

    G = _load_graph()
    hits = search(args.query, G)

    if not hits:
        print("未找到匹配结果。")
        return

    print(f"找到 {len(hits)} 个结果（前 20 个）:\n")
    for i, h in enumerate(hits, 1):
        score_label = {0: "精确", 1: "前缀", 2: "包含"}.get(h["score"], "?")
        print(f"  {i:>2}. [{h['type']:8}] {h['name']:<40}  ({score_label}) ID: {h['id']}")

    print(f"\n提示：使用 'python main.py query <类型> <ID或名称>' 获取完整档案")


def cmd_examples(args):
    from examples import run_examples
    run_examples(quick=getattr(args, "quick", False))


def main():
    parser = argparse.ArgumentParser(
        description="PharmaBrain KnowledgeOS 知识图谱 CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__
    )
    subparsers = parser.add_subparsers(dest="command", help="子命令")

    # build
    p_build = subparsers.add_parser("build", help="构建知识图谱")
    p_build.add_argument("--quick", action="store_true",
                         help="快速模式（小规模，适合测试）")
    p_build.set_defaults(func=cmd_build)

    # query
    p_query = subparsers.add_parser("query", help="查询实体并生成报告")
    p_query.add_argument("entity_type", choices=["compound", "protein", "disease"],
                         help="实体类型")
    p_query.add_argument("identifier", help="查询标识符（名称/ID/InChIKey）")
    p_query.add_argument("--pdf", action="store_true",
                         help="同时生成 PDF（需要 pandoc）")
    p_query.set_defaults(func=cmd_query)

    # search
    p_search = subparsers.add_parser("search", help="模糊搜索实体名称")
    p_search.add_argument("query", help="搜索关键词")
    p_search.set_defaults(func=cmd_search)

    # examples
    p_ex = subparsers.add_parser("examples", help="运行内置示例查询")
    p_ex.add_argument("--quick", action="store_true",
                      help="仅运行前 3 个示例")
    p_ex.set_defaults(func=cmd_examples)

    args = parser.parse_args()
    if args.command is None:
        parser.print_help()
        sys.exit(0)

    args.func(args)


if __name__ == "__main__":
    main()
