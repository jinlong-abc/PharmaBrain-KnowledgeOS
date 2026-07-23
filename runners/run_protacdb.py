"""
PROTAC-DB 3.0 单独运行脚本

用法示例：
  python run_protacdb.py               # 完整运行（铜层 + 银层，幂等）
  python run_protacdb.py --bronze-only # 只下载 CSV 文件
  python run_protacdb.py --silver-only # 只解析（CSV 已存在）
  python run_protacdb.py --force       # 强制重建铜层 + 银层
  python run_protacdb.py --stats       # 查看银层行数统计
"""
import argparse
import sqlite3
import sys
import time
from pathlib import Path

_project_root = Path(__file__).resolve().parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

from config.settings import RAW_DIR, SILVER_DIR
from core.logger import get_logger
from adapters.protacdb.bronze import PRORACDBBronze
from adapters.protacdb.silver import PRORACDBSilver

_DEFAULT_VERSION = "2026_03"
_SILVER_DB = SILVER_DIR / "protacdb.db"
_TABLES = [
    "protacs", "protac_bioactivities",
    "warheads", "warhead_bioactivities",
    "e3_ligands", "e3_ligand_bioactivities",
    "linkers",
]


def cmd_stats():
    if not _SILVER_DB.exists():
        print(f"银层数据库不存在：{_SILVER_DB}")
        return
    conn = sqlite3.connect(_SILVER_DB)
    print(f"\n银层统计  [{_SILVER_DB.name}]\n")
    total = 0
    for tbl in _TABLES:
        try:
            n = conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
            total += n
            print(f"  {tbl:<30} {n:>8,} 行")
        except sqlite3.OperationalError:
            print(f"  {tbl:<30} （表不存在）")
    conn.close()
    print(f"\n  {'合计':<30} {total:>8,} 行")


def main():
    parser = argparse.ArgumentParser(description="PROTAC-DB 3.0 铜层 + 银层")
    parser.add_argument("--version", default=_DEFAULT_VERSION)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--bronze-only", action="store_true")
    mode.add_argument("--silver-only", action="store_true")
    mode.add_argument("--stats", action="store_true")
    parser.add_argument("--force", action="store_true", help="强制重建铜层 + 银层")
    args = parser.parse_args()

    if args.stats:
        cmd_stats()
        return

    log = get_logger("protacdb")
    t0 = time.time()

    if not args.silver_only:
        log.info("[PROTAC-DB] ▶ 铜层")
        bronze = PRORACDBBronze(RAW_DIR, log)
        files = bronze.run(args.version, force=args.force)
    else:
        bronze_dir = RAW_DIR / "protacdb" / args.version
        if not bronze_dir.exists():
            log.error(f"铜层目录不存在：{bronze_dir}")
            sys.exit(1)
        files = [bronze_dir]

    if not args.bronze_only:
        log.info("[PROTAC-DB] ▶ 银层")
        silver = PRORACDBSilver(_SILVER_DB, log)
        try:
            silver.run(files, args.version, force=args.force)
        finally:
            silver.close()

    log.info(f"PROTAC-DB 完成，耗时 {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
