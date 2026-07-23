"""
单独构建 Open Targets 铜层 + 银层。

用法：
  python run_opentargets.py                  # 幂等，已有数据则跳过
  python run_opentargets.py --force          # 强制重建银层
  python run_opentargets.py --version 2026_03
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import argparse
import time

from config.settings import RAW_DIR, SILVER_DIR
from core.logger import get_logger
from adapters.opentargets.bronze import OpenTargetsBronze
from adapters.opentargets.silver import OpenTargetsSilver


def main():
    parser = argparse.ArgumentParser(description="Open Targets 铜层 + 银层")
    parser.add_argument("--version", default="2026_03", help="版本标签（默认：2026_03）")
    parser.add_argument("--force", action="store_true", help="强制重建银层")
    args = parser.parse_args()

    log = get_logger("opentargets")
    t0  = time.time()

    log.info("[OpenTargets] ▶ 铜层")
    bronze = OpenTargetsBronze(RAW_DIR, log)
    files  = bronze.run(args.version)

    log.info("[OpenTargets] ▶ 银层")
    silver = OpenTargetsSilver(SILVER_DIR / "opentargets.db", log)
    try:
        silver.run(files, args.version, force=args.force)
    finally:
        silver.close()

    log.info(f"Open Targets 完成，耗时 {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
