"""
单独重建 DrugCentral 银层（不影响其他已完成的数据）。

用法：
  python run_drugcentral.py             # 有数据则跳过（幂等）
  python run_drugcentral.py --force     # 强制重建 drugcentral.db（含 adverse_events）

使用场景：
  - adverse_events 补填（加了 subgroup 列后的首次修复运行）
  - DrugCentral 数据更新后只重建这一个库
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import argparse
import time

from config.settings import RAW_DIR, SILVER_DIR
from core.logger import get_logger
from adapters.drugcentral.bronze import DrugCentralBronze
from adapters.drugcentral.silver import DrugCentralSilver


def main():
    parser = argparse.ArgumentParser(description="单独运行 DrugCentral 铜层 + 银层")
    parser.add_argument("--version", default="202603", help="版本标签（默认：202603）")
    parser.add_argument("--force", action="store_true", help="强制重建银层（清空已有数据）")
    args = parser.parse_args()

    log = get_logger("drugcentral")
    t0 = time.time()

    log.info("[DrugCentral] ▶ 铜层")
    bronze = DrugCentralBronze(RAW_DIR, log)
    files = bronze.run(args.version)

    log.info("[DrugCentral] ▶ 银层")
    silver = DrugCentralSilver(SILVER_DIR / "drugcentral.db", log)
    try:
        silver.run(files, args.version, force=args.force)
    finally:
        silver.close()

    log.info(f"DrugCentral 完成，耗时 {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
