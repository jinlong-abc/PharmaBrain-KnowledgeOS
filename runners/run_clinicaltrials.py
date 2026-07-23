"""
单独构建 ClinicalTrials 铜层 + 银层（不影响其他已完成的数据库）。

用法：
  python run_clinicaltrials.py                # 有数据则跳过（幂等）
  python run_clinicaltrials.py --force        # 强制重建银层
  python run_clinicaltrials.py --version 202603

铜层：下载 AACT pipe-delimited-export.zip（~300-500MB），解压所需 .txt 文件
银层：studies / interventions / conditions / mesh_terms
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import argparse
import time

from config.settings import RAW_DIR, SILVER_DIR
from core.logger import get_logger
from adapters.clinicaltrials.bronze import ClinicalTrialsBronze
from adapters.clinicaltrials.silver import ClinicalTrialsSilver


def main():
    parser = argparse.ArgumentParser(description="单独运行 ClinicalTrials 铜层 + 银层")
    parser.add_argument("--version", default="202603", help="版本标签（默认：202603）")
    parser.add_argument("--force", action="store_true", help="强制重建银层")
    args = parser.parse_args()

    log = get_logger("clinicaltrials")
    t0 = time.time()

    log.info("[ClinicalTrials] ▶ 铜层")
    bronze = ClinicalTrialsBronze(RAW_DIR, log)
    files = bronze.run(args.version)

    if not files:
        log.error("[ClinicalTrials] 铜层无文件，终止。")
        return

    log.info("[ClinicalTrials] ▶ 银层")
    silver = ClinicalTrialsSilver(SILVER_DIR / "clinicaltrials.db", log)
    try:
        silver.run(files, args.version, force=args.force)
    finally:
        silver.close()

    log.info(f"ClinicalTrials 完成，耗时 {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
