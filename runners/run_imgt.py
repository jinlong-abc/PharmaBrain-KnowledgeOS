"""
单独构建 IMGT 铜层 + 银层。

用法：
  python run_imgt.py                  # 幂等，已有数据则跳过
  python run_imgt.py --force          # 强制重建银层
  python run_imgt.py --version 202603
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import argparse
import time

from config.settings import RAW_DIR, SILVER_DIR
from core.logger import get_logger
from adapters.imgt.bronze import IMGTBronze
from adapters.imgt.silver import IMGTSilver


def main():
    parser = argparse.ArgumentParser(description="IMGT 铜层 + 银层")
    parser.add_argument("--version", default="202603", help="版本标签（默认：202603）")
    parser.add_argument("--force", action="store_true", help="强制重建银层")
    args = parser.parse_args()

    log = get_logger("imgt")
    t0  = time.time()

    log.info("[IMGT] ▶ 铜层")
    bronze = IMGTBronze(RAW_DIR, log)
    files  = bronze.run(args.version)

    if not files:
        log.error("[IMGT] 铜层无文件，终止。")
        return

    log.info(f"[IMGT] ▶ 银层（{len(files)} 个 FASTA 文件）")
    silver = IMGTSilver(SILVER_DIR / "imgt.db", log)
    try:
        silver.run(files, args.version, force=args.force)
    finally:
        silver.close()

    log.info(f"IMGT 完成，耗时 {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
