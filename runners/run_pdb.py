"""
单独构建 PDB 铜层 + 银层（不影响其他已完成的数据库）。

用法：
  python run_pdb.py               # 有数据则跳过（幂等）
  python run_pdb.py --force       # 强制重建 pdb.db（清空重来）
  python run_pdb.py --version 202603

注意：components.cif.gz 约 180MB，下载较慢；银层解析约需 5-10 分钟。
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import argparse
import time

from config.settings import RAW_DIR, SILVER_DIR
from core.logger import get_logger
from adapters.pdb.bronze import PDBBronze
from adapters.pdb.silver import PDBSilver


def main():
    parser = argparse.ArgumentParser(description="单独运行 PDB 铜层 + 银层")
    parser.add_argument("--version", default="202603", help="版本标签（默认：202603）")
    parser.add_argument("--force", action="store_true", help="强制重建银层（清空已有数据）")
    args = parser.parse_args()

    log = get_logger("pdb")
    t0 = time.time()

    log.info("[PDB] ▶ 铜层")
    bronze = PDBBronze(RAW_DIR, log)
    files = bronze.run(args.version)

    log.info("[PDB] ▶ 银层")
    silver = PDBSilver(SILVER_DIR / "pdb.db", log)
    try:
        silver.run(files, args.version, force=args.force)
    finally:
        silver.close()

    log.info(f"PDB 完成，耗时 {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
