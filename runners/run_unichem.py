"""
单独重建 UniChem 银层（不影响其他已完成的数据）。

用法：
  python run_unichem.py                # 有数据则跳过（幂等）
  python run_unichem.py --force        # 强制重建 unichem.db（清空 xrefs 重来）

使用场景：
  - 主流水线 UniChem 步骤被中断后，单独续建
  - UniChem 数据更新后只重建这一个库
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import argparse
import time

from config.settings import RAW_DIR, SILVER_DIR
from core.logger import get_logger
from adapters.unichem.bronze import UniChemBronze
from adapters.unichem.silver import UniChemSilver


def main():
    parser = argparse.ArgumentParser(description="单独运行 UniChem 铜层 + 银层")
    parser.add_argument("--version", default="2026_03", help="版本标签（默认：2026_03）")
    parser.add_argument("--force", action="store_true", help="强制重建银层（清空已有数据）")
    args = parser.parse_args()

    log = get_logger("unichem")
    t0 = time.time()

    log.info("[UniChem] ▶ 铜层")
    bronze = UniChemBronze(RAW_DIR, log)
    files = bronze.run(args.version)

    log.info("[UniChem] ▶ 银层")
    silver = UniChemSilver(SILVER_DIR / "unichem.db", log)
    try:
        silver.run(files, args.version, force=args.force)
    finally:
        silver.close()

    log.info(f"UniChem 完成，耗时 {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
