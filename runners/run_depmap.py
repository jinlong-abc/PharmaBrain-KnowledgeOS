"""
单独构建 DepMap 铜层 + 银层（不影响其他已完成的数据库）。

用法：
  python run_depmap.py               # 有数据则跳过（幂等）
  python run_depmap.py --force       # 强制重建 depmap.db
  python run_depmap.py --version 24q2

注意：
  - CRISPRGeneEffect.csv 约 200MB，银层宽表→长表转换约需 5-10 分钟
  - 建议在 screen 或 tmux 中运行
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import argparse
import time

from config.settings import RAW_DIR, SILVER_DIR
from core.logger import get_logger
from adapters.depmap.bronze import DepMapBronze
from adapters.depmap.silver import DepMapSilver


def main():
    parser = argparse.ArgumentParser(description="单独运行 DepMap 铜层 + 银层")
    parser.add_argument("--version", default="24q2", help="版本标签（默认：24q2）")
    parser.add_argument("--force", action="store_true", help="强制重建银层")
    args = parser.parse_args()

    log = get_logger("depmap")
    t0  = time.time()

    log.info("[DepMap] ▶ 铜层")
    bronze = DepMapBronze(RAW_DIR, log)
    files  = bronze.run(args.version)

    if not files:
        log.error("[DepMap] 铜层无文件，终止。")
        return

    log.info("[DepMap] ▶ 银层")
    silver = DepMapSilver(SILVER_DIR / "depmap.db", log)
    try:
        silver.run(files, args.version, force=args.force)
    finally:
        silver.close()

    log.info(f"DepMap 完成，耗时 {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
