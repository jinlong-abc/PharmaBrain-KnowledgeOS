"""
单独构建 PubChem 铜层 + 银层（不影响其他已完成的数据库）。

用法：
  python run_pubchem.py                # 有数据则跳过（幂等）
  python run_pubchem.py --force        # 强制重建银层
  python run_pubchem.py --version 202603
  python run_pubchem.py --no-unichem-filter  # 不用 UniChem 过滤（导入全量 CID，体积更大）

铜层：下载 PubChem Extras 文件
  CID-Synonym-filtered.gz  (~800 MB)
  CID-InChI-Key.gz         (~600 MB)
  CID-Title.gz             (~200 MB)
  CID-MeSH                 (~3 MB)

银层：compounds / synonyms / mesh_pharmacology
  默认使用 unichem.db src_id=22 CID 集合过滤（~500万 CID），大幅减小体积。
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import argparse
import time

from config.settings import RAW_DIR, SILVER_DIR
from core.logger import get_logger
from adapters.pubchem.bronze import PubChemBronze
from adapters.pubchem.silver import PubChemSilver


def main():
    parser = argparse.ArgumentParser(description="单独运行 PubChem 铜层 + 银层")
    parser.add_argument("--version", default="202603", help="版本标签（默认：202603）")
    parser.add_argument("--force", action="store_true", help="强制重建银层")
    parser.add_argument(
        "--no-unichem-filter",
        action="store_true",
        help="不使用 UniChem CID 过滤（导入全量 CID，体积约 3-4 GB）",
    )
    args = parser.parse_args()

    log = get_logger("pubchem")
    t0 = time.time()

    log.info("[PubChem] ▶ 铜层")
    bronze = PubChemBronze(RAW_DIR, log)
    files = bronze.run(args.version)

    if not files:
        log.error("[PubChem] 铜层无文件，终止。")
        return

    unichem_db = None
    if not args.no_unichem_filter:
        unichem_db = SILVER_DIR / "unichem.db"
        if not unichem_db.exists():
            log.warning(
                f"[PubChem] unichem.db 不存在（{unichem_db}），将导入全量 CID。"
            )
            unichem_db = None

    log.info("[PubChem] ▶ 银层")
    silver = PubChemSilver(SILVER_DIR / "pubchem.db", log, unichem_db=unichem_db)
    try:
        silver.run(files, args.version, force=args.force)
    finally:
        silver.close()

    log.info(f"PubChem 完成，耗时 {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
