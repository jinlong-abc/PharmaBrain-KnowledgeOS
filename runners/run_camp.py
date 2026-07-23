"""
CAMP (CAMPR4) 数据管道运行脚本

用法：
    python run_camp.py [--version 2026Q1] [--force] [--silver-only]

注意：
    铜层爬取 ~12,475 条记录 + ~500 列表页，共约 13,000 次 HTTP 请求。
    服务器响应慢（~4 sec/req），5 并发约需 2-3 小时。
    建议在 screen 里运行：screen -S camp python run_camp.py
"""
import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from config.settings import RAW_DIR, SILVER_DIR
from adapters.camp.bronze import CAMPBronze
from adapters.camp.silver import CAMPSilver

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("camp")

_SILVER_DB = SILVER_DIR / "camp.db"


def main():
    parser = argparse.ArgumentParser(description="CAMP 数据管道")
    parser.add_argument("--version", default="2026Q1", help="版本标签（默认 2026Q1）")
    parser.add_argument("--force", action="store_true", help="强制重新爬取/解析")
    parser.add_argument("--silver-only", action="store_true", help="跳过爬取直接解析")
    args = parser.parse_args()

    version = args.version

    # ── 铜层 ──────────────────────────────────────────────────────────── #
    if not args.silver_only:
        log.info(f"=== 铜层开始 [CAMP {version}] ===")
        log.info("  服务器较慢，5 并发，约 2-3 小时")
        bronze = CAMPBronze(raw_dir=RAW_DIR, logger=log)
        bronze.run(version_tag=version, force=args.force)
        log.info("=== 铜层完成 ===\n")
    else:
        log.info("--silver-only：跳过铜层爬取")

    # ── 银层 ──────────────────────────────────────────────────────────── #
    folder = RAW_DIR / "camp" / version
    if not folder.exists():
        log.error(f"铜层目录不存在：{folder}")
        sys.exit(1)

    log.info(f"=== 银层开始 [CAMP {version}] ===")
    silver = CAMPSilver(db_path=_SILVER_DB, logger=log)
    stats = silver.run(folder=folder, version_tag=version, force=args.force)
    silver.close()

    log.info("=== 银层完成 ===")
    log.info(f"  AMP 序列:  {stats['sequences']:,}")
    log.info(f"  活性数据:  {stats['activities']:,}")
    log.info(f"  数据库路径: {_SILVER_DB}")


if __name__ == "__main__":
    main()
