"""
单独构建 UniProt 铜层 + 银层。

用法：
  python run_uniprot.py                   # 幂等，已有数据则跳过（仅人源）
  python run_uniprot.py --mouse           # 追加下载鼠源（Mus musculus）
  python run_uniprot.py --force           # 强制重建银层
  python run_uniprot.py --version 2026_03
  python run_uniprot.py --all-proteins    # 包含 TrEMBL（默认只入 SwissProt reviewed）
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import argparse
import time

from config.settings import RAW_DIR, SILVER_DIR
from core.logger import get_logger
from adapters.uniprot.bronze import UniProtBronze
from adapters.uniprot.silver import UniProtSilver


def run_species(species: str, args, log):
    t0 = time.time()
    log.info(f"[UniProt/{species}] ▶ 铜层")
    bronze = UniProtBronze(RAW_DIR, log)
    files = bronze.run(args.version, species=species)

    log.info(f"[UniProt/{species}] ▶ 银层")
    silver = UniProtSilver(SILVER_DIR / "uniprot.db", log)
    try:
        silver.run(files, args.version, force=args.force, reviewed_only=not args.all_proteins)
    finally:
        silver.close()
    log.info(f"[UniProt/{species}] 完成，耗时 {time.time() - t0:.1f}s")


def main():
    parser = argparse.ArgumentParser(description="UniProt 铜层 + 银层")
    parser.add_argument("--version", default="2026_03", help="版本标签（默认：2026_03）")
    parser.add_argument("--force", action="store_true", help="强制重建银层")
    parser.add_argument("--all-proteins", action="store_true",
                        help="入库全部蛋白（SwissProt + TrEMBL），默认只入 reviewed SwissProt")
    parser.add_argument("--mouse", action="store_true",
                        help="追加下载鼠源（Mus musculus，proteome:UP000000589）")
    parser.add_argument("--human-only", action="store_true",
                        help="只处理人源（默认行为，与 --mouse 互斥时使用）")
    args = parser.parse_args()

    log = get_logger("uniprot")

    species_list = ["human"]
    if args.mouse:
        species_list.append("mouse")

    for sp in species_list:
        run_species(sp, args, log)


if __name__ == "__main__":
    main()
