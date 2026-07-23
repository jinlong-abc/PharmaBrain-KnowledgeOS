"""
CovBinderInPDB 数据管道运行脚本

用法：
    python run_covbinderinpdb.py [--version 2022Q4] [--force] [--silver-only]

注意：
    铜层下载约 11MB，服务器带宽有限（NYU HPC），下载约 6-10 分钟。
    建议在 screen 里运行：screen -S covbinder python run_covbinderinpdb.py
"""
import argparse
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from config.settings import RAW_DIR, SILVER_DIR
from adapters.covbinderinpdb.bronze import CovBinderInPDBBronze
from adapters.covbinderinpdb.silver import CovBinderInPDBSilver

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-7s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("covbinderinpdb")

_SILVER_DB = SILVER_DIR / "covbinderinpdb.db"


def main():
    parser = argparse.ArgumentParser(description="CovBinderInPDB 数据管道")
    parser.add_argument("--version", default="2022Q4", help="版本标签（默认 2022Q4）")
    parser.add_argument("--force", action="store_true", help="强制重新下载/解析")
    parser.add_argument("--silver-only", action="store_true", help="跳过下载直接解析")
    args = parser.parse_args()

    version = args.version

    # ── 铜层 ──────────────────────────────────────────────────────────── #
    if not args.silver_only:
        log.info(f"=== 铜层开始 [CovBinderInPDB {version}] ===")
        bronze = CovBinderInPDBBronze(raw_dir=RAW_DIR, logger=log)
        saved = bronze.run(version_tag=version, force=args.force)
        log.info(f"=== 铜层完成：{len(saved)} 个文件 ===\n")
    else:
        log.info("--silver-only：跳过铜层下载")

    # ── 银层 ──────────────────────────────────────────────────────────── #
    folder = RAW_DIR / "covbinderinpdb" / version
    if not folder.exists():
        log.error(f"铜层目录不存在：{folder}")
        sys.exit(1)

    log.info(f"=== 银层开始 [CovBinderInPDB {version}] ===")
    silver = CovBinderInPDBSilver(db_path=_SILVER_DB, logger=log)
    stats = silver.run(folder=folder, version_tag=version, force=args.force)
    silver.close()

    log.info("=== 银层完成 ===")
    log.info(f"  PDB 结构:   {stats['structures']:,}")
    log.info(f"  修饰事件:   {stats['modifications']:,}")
    log.info(f"  共价配体:   {stats['binders']:,}")
    log.info(f"  数据库路径: {_SILVER_DB}")


if __name__ == "__main__":
    main()
