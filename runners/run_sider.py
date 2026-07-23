"""
单独构建 SIDER 铜层 + 银层（不影响其他已完成的数据库）。

用法：
  python run_sider.py               # 有数据则跳过（幂等）
  python run_sider.py --force       # 强制重建 sider.db（清空重来）
  python run_sider.py --version v4.1

使用场景：
  - 首次构建 SIDER
  - 单独重建（数据或逻辑更新后）
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import argparse
import time

from config.settings import RAW_DIR, SILVER_DIR
from core.logger import get_logger
from adapters.sider.bronze import SIDERBronze
from adapters.sider.silver import SIDERSilver


def main():
    parser = argparse.ArgumentParser(description="单独运行 SIDER 铜层 + 银层")
    parser.add_argument("--version", default="v4.1", help="版本标签（默认：v4.1）")
    parser.add_argument("--force", action="store_true", help="强制重建银层（清空已有数据）")
    args = parser.parse_args()

    log = get_logger("sider")
    t0 = time.time()

    log.info("[SIDER] ▶ 铜层")
    bronze = SIDERBronze(RAW_DIR, log)
    files = bronze.run(args.version)

    log.info("[SIDER] ▶ 银层")
    silver = SIDERSilver(SILVER_DIR / "sider.db", log)
    try:
        silver.run(files, args.version, force=args.force)
    finally:
        silver.close()

    log.info(f"SIDER 完成，耗时 {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
