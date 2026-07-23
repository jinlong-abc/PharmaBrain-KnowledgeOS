"""
单独构建 GWAS Catalog 铜层 + 银层。

用法：
  python run_gwas.py                  # 幂等，已有数据则跳过
  python run_gwas.py --force          # 强制重建银层
  python run_gwas.py --version 2026_03
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import argparse
import time

from config.settings import RAW_DIR, SILVER_DIR
from core.logger import get_logger
from adapters.gwas.bronze import GWASBronze
from adapters.gwas.silver import GWASSilver


def main():
    parser = argparse.ArgumentParser(description="GWAS Catalog 铜层 + 银层")
    parser.add_argument("--version", default="2026_03", help="版本标签（默认：2026_03）")
    parser.add_argument("--force", action="store_true", help="强制重建银层")
    args = parser.parse_args()

    log = get_logger("gwas")
    t0  = time.time()

    log.info("[GWAS] ▶ 铜层")
    bronze = GWASBronze(RAW_DIR, log)
    files  = bronze.run(args.version)

    log.info("[GWAS] ▶ 银层")
    silver = GWASSilver(SILVER_DIR / "gwas.db", log)
    try:
        silver.run(files, args.version, force=args.force)
    finally:
        silver.close()

    log.info(f"GWAS 完成，耗时 {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
