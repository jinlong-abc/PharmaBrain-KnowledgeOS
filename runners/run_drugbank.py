"""
DrugBank 铜层 + 银层构建脚本。

用法：
  python run_drugbank.py                    # 幂等，已有文件则跳过
  python run_drugbank.py --force            # 强制重建银层（保留原始 XML）
  python run_drugbank.py --version 2026_03

前提：
  - 已手动将 drugbank_all_full_database.xml.zip（或解压后的 .xml）
    放入 data/raw/drugbank/<version>/
  - 或设置环境变量 DRUGBANK_API_KEY=<your_key>

跨库连接键（供金层参考）：
  external_identifiers WHERE resource='ChEMBL'       → chembl.db compounds
  external_identifiers WHERE resource='PubChem Compound' → pubchem.db compounds
  drug_targets.uniprot_id                             → uniprot.db proteins
  drug_enzymes.uniprot_id                             → uniprot.db proteins
  drug_transporters.uniprot_id                        → uniprot.db proteins
  drugs.cas_number                                    → drugcentral.db drugs
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import argparse
import time

from config.settings import RAW_DIR, SILVER_DIR
from core.logger import get_logger
from adapters.drugbank.bronze import DrugBankBronze
from adapters.drugbank.silver import DrugBankSilver


def main():
    parser = argparse.ArgumentParser(description="DrugBank 铜层 + 银层")
    parser.add_argument("--version", default="2026_03", help="版本标签（默认：2026_03）")
    parser.add_argument("--force", action="store_true", help="强制重建银层")
    args = parser.parse_args()

    log = get_logger("drugbank")
    t0 = time.time()

    log.info("[DrugBank] ▶ 铜层")
    bronze = DrugBankBronze(RAW_DIR, log)
    files = bronze.run(args.version)

    log.info("[DrugBank] ▶ 银层")
    silver = DrugBankSilver(SILVER_DIR / "drugbank.db", log)
    try:
        silver.run(files, args.version, force=args.force)
    finally:
        silver.close()

    log.info(f"[DrugBank] 完成，耗时 {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
