"""
DRAMP 3.0 数据管道运行脚本

用法：
    python run_dramp.py [--version 2026Q1] [--force] [--silver-only]
"""
import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from config.settings import RAW_DIR, SILVER_DIR
from adapters.dramp.bronze import DRAMPBronze
from adapters.dramp.silver import DRAMPSilver

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("dramp")

_SILVER_DB = SILVER_DIR / "dramp.db"


def main():
    parser = argparse.ArgumentParser(description="DRAMP 数据管道")
    parser.add_argument("--version", default="2026Q1", help="版本标签（默认 2026Q1）")
    parser.add_argument("--force", action="store_true", help="强制重新下载/解析")
    parser.add_argument("--silver-only", action="store_true", help="跳过下载直接解析")
    args = parser.parse_args()

    version = args.version

    # ── 铜层 ──────────────────────────────────────────────────────────── #
    if not args.silver_only:
        log.info(f"=== 铜层开始 [DRAMP {version}] ===")
        bronze = DRAMPBronze(raw_dir=RAW_DIR, logger=log)
        bronze.run(version_tag=version, force=args.force)
        log.info("=== 铜层完成 ===\n")
    else:
        log.info("--silver-only：跳过铜层下载")

    # ── 银层 ──────────────────────────────────────────────────────────── #
    folder = RAW_DIR / "dramp" / version
    if not folder.exists():
        log.error(f"铜层目录不存在：{folder}")
        sys.exit(1)

    log.info(f"=== 银层开始 [DRAMP {version}] ===")
    silver = DRAMPSilver(db_path=_SILVER_DB, logger=log)
    stats = silver.run(folder=folder, version_tag=version, force=args.force)
    silver.close()

    log.info("=== 银层完成 ===")
    log.info(f"  通用序列:  {stats['sequences']:,}")
    log.info(f"  专利记录:  {stats['patents']:,}")
    log.info(f"  稳定性:    {stats['stability']:,}")
    log.info(f"  数据库路径: {_SILVER_DB}")


if __name__ == "__main__":
    main()
