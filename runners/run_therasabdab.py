"""
单独构建 Thera-SAbDab 铜层 + 银层。

用法：
  python run_therasabdab.py                 # 幂等，已有数据则跳过
  python run_therasabdab.py --force         # 强制重建银层
  python run_therasabdab.py --version 202603
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import argparse
import time

from config.settings import RAW_DIR, SILVER_DIR
from core.logger import get_logger
from adapters.therasabdab.bronze import TheraSAbDabBronze
from adapters.therasabdab.silver import TheraSAbDabSilver


def main():
    parser = argparse.ArgumentParser(description="Thera-SAbDab 铜层 + 银层")
    parser.add_argument("--version", default="202603", help="版本标签（默认：202603）")
    parser.add_argument("--force", action="store_true", help="强制重建银层")
    args = parser.parse_args()

    log = get_logger("therasabdab")
    t0 = time.time()

    log.info("[TheraSAbDab] ▶ 铜层")
    bronze = TheraSAbDabBronze(RAW_DIR, log)
    files = bronze.run(args.version)

    if not files:
        log.error("[TheraSAbDab] 铜层无文件，终止。")
        return

    log.info("[TheraSAbDab] ▶ 银层")
    silver = TheraSAbDabSilver(SILVER_DIR / "therasabdab.db", log)
    try:
        silver.run(files, args.version, force=args.force)
    finally:
        silver.close()

    log.info(f"TheraSAbDab 完成，耗时 {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
