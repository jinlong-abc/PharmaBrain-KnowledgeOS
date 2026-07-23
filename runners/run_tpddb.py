"""
TPDdb 数据管道运行脚本

用法：
    python run_tpddb.py [--version 2026Q1] [--force] [--silver-only]
"""
import argparse
import logging
import sys
from pathlib import Path

# 项目根目录加入 sys.path
sys.path.insert(0, str(Path(__file__).parent))

from config.settings import RAW_DIR, SILVER_DIR
from adapters.tpddb.bronze import TPDdbBronze
from adapters.tpddb.silver import TPDdbSilver

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("tpddb")

_SILVER_DB = SILVER_DIR / "tpddb.db"


def main():
    parser = argparse.ArgumentParser(description="TPDdb 数据管道")
    parser.add_argument("--version", default="2026Q1", help="版本标签（默认 2026Q1）")
    parser.add_argument("--force", action="store_true", help="强制重新下载/解析（覆盖已有数据）")
    parser.add_argument("--silver-only", action="store_true", help="跳过铜层下载，直接解析已有文件")
    args = parser.parse_args()

    raw_dir = RAW_DIR
    db_path = _SILVER_DB
    version = args.version

    # ── 铜层 ──────────────────────────────────────────────────────────── #
    if not args.silver_only:
        log.info(f"=== 铜层开始 [TPDdb {version}] ===")
        bronze = TPDdbBronze(raw_dir=raw_dir, logger=log)
        saved = bronze.run(version_tag=version, force=args.force)
        log.info(f"=== 铜层完成：{len(saved)} 个文件 ===\n")
    else:
        log.info("--silver-only：跳过铜层下载")

    # ── 银层 ──────────────────────────────────────────────────────────── #
    folder = raw_dir / "tpddb" / version
    if not folder.exists():
        log.error(f"铜层目录不存在：{folder}")
        sys.exit(1)

    log.info(f"=== 银层开始 [TPDdb {version}] ===")
    silver = TPDdbSilver(db_path=db_path, logger=log)
    stats = silver.run(folder=folder, version_tag=version, force=args.force)
    silver.close()

    log.info("=== 银层完成 ===")
    log.info(f"  化合物:  {stats['compounds']:,}")
    log.info(f"  活性数据: {stats['bioactivities']:,}")
    log.info(f"  疾病关联: {stats['diseases']:,}")
    log.info(f"  PDB 结构: {stats['pdb']:,}")
    log.info(f"  数据库路径: {db_path}")


if __name__ == "__main__":
    main()
