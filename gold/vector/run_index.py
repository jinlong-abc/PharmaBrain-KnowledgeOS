"""
向量库索引构建主入口。

用法：
  python -m gold.vector.run_index                          # 全量索引所有集合
  python -m gold.vector.run_index --only proteins          # 只索引指定集合
  python -m gold.vector.run_index --only compounds diseases
  python -m gold.vector.run_index --force --only proteins  # 强制重建
  python -m gold.vector.run_index --dry-run --only proteins --limit 10
"""
import argparse
import logging
import time

from sentence_transformers import SentenceTransformer
from qdrant_client import QdrantClient

from gold.vector.config import (
    QDRANT_HOST, QDRANT_PORT, QDRANT_TIMEOUT,
    EMBED_MODEL_NAME, COLLECTION_NAMES,
)

# ── 集合注册表 ─────────────────────────────────────────────────────────────

def _build_registry():
    from gold.vector.indexer.proteins       import ProteinIndexer
    from gold.vector.indexer.compounds      import CompoundsIndexer
    from gold.vector.indexer.diseases       import DiseasesIndexer
    from gold.vector.indexer.go_terms       import GoTermsIndexer
    from gold.vector.indexer.pathways       import PathwaysIndexer
    from gold.vector.indexer.side_effects   import SideEffectsIndexer
    from gold.vector.indexer.antibodies     import AntibodiesIndexer
    from gold.vector.indexer.clinical_trials import ClinicalTrialsIndexer
    from gold.vector.indexer.variants       import VariantsIndexer
    from gold.vector.indexer.adcs           import AdcsIndexer

    return {
        "proteins":        ProteinIndexer,
        "compounds":       CompoundsIndexer,
        "diseases":        DiseasesIndexer,
        "go_terms":        GoTermsIndexer,
        "pathways":        PathwaysIndexer,
        "side_effects":    SideEffectsIndexer,
        "antibodies":      AntibodiesIndexer,
        "clinical_trials": ClinicalTrialsIndexer,
        "variants":        VariantsIndexer,
        "adcs":            AdcsIndexer,
    }


# ── 主逻辑 ─────────────────────────────────────────────────────────────────

def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    log = logging.getLogger("vector.run_index")

    parser = argparse.ArgumentParser(description="PharmaBrain 向量库索引构建")
    parser.add_argument(
        "--only", nargs="+", metavar="COLLECTION",
        help=f"只索引指定集合，可选：{', '.join(COLLECTION_NAMES)}"
    )
    parser.add_argument("--force", action="store_true", help="强制重建（删除旧集合）")
    parser.add_argument("--dry-run", action="store_true", help="只打印文本，不 embed 不入库")
    parser.add_argument("--limit", type=int, default=0, help="每集合只处理前 N 条（调试）")
    parser.add_argument("--batch-size", type=int, default=256, help="每批 upsert 条目数")
    args = parser.parse_args()

    # 确定目标集合
    targets = args.only if args.only else COLLECTION_NAMES
    unknown = [t for t in targets if t not in COLLECTION_NAMES]
    if unknown:
        parser.error(f"未知集合：{unknown}，可选：{COLLECTION_NAMES}")

    # 共享 Qdrant 客户端和 Embedding 模型（避免重复初始化）
    if not args.dry_run:
        log.info(f"连接 Qdrant {QDRANT_HOST}:{QDRANT_PORT}...")
        qdrant = QdrantClient(host=QDRANT_HOST, port=QDRANT_PORT, timeout=QDRANT_TIMEOUT)
        log.info(f"加载 Embedding 模型：{EMBED_MODEL_NAME}...")
        model = SentenceTransformer(EMBED_MODEL_NAME)
    else:
        qdrant = None
        model = None

    registry = _build_registry()
    t_total = time.time()
    results = {}

    for name in targets:
        log.info(f"\n{'='*60}")
        log.info(f"▶ 开始索引：{name}")
        t0 = time.time()

        IndexerClass = registry[name]
        kwargs = {}
        if qdrant: kwargs["qdrant"] = qdrant
        if model:  kwargs["model"] = model

        indexer = IndexerClass(**kwargs)
        try:
            count = indexer.run(
                force=args.force,
                batch_size=args.batch_size,
                limit=args.limit,
                dry_run=args.dry_run,
            )
            results[name] = count
        except Exception as e:
            log.error(f"✗ {name} 失败：{e}", exc_info=True)
            results[name] = -1
        finally:
            indexer.builder.close()

    # 汇总
    log.info(f"\n{'='*60}")
    log.info(f"索引完成，总耗时 {time.time() - t_total:.1f}s")
    for name, count in results.items():
        status = f"{count:,} 条" if count >= 0 else "失败"
        log.info(f"  {name:<20} {status}")


if __name__ == "__main__":
    main()
