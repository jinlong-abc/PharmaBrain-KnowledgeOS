"""
ADCdb 单独运行脚本

在开发/调试 ADCdb Adapter 时，直接运行此脚本即可，无需触发完整流水线。
支持铜层和银层的独立运行、强制重抓、单实体类型调试等功能。

用法示例：
  # 完整运行（铜层 + 银层，幂等）
  python run_adcdb.py

  # 指定版本标签
  python run_adcdb.py --version 2026_03

  # 只运行铜层（抓取 HTML，不写 SQLite）
  python run_adcdb.py --bronze-only

  # 只运行银层（假设铜层文件已存在）
  python run_adcdb.py --silver-only

  # 强制重抓所有页面（忽略已有 HTML 文件）
  python run_adcdb.py --force-bronze

  # 强制重建银层（清空表后重新解析）
  python run_adcdb.py --force-silver

  # 两层都强制重跑
  python run_adcdb.py --force

  # 只抓取/解析特定实体类型（调试用）
  python run_adcdb.py --entity adc
  python run_adcdb.py --entity payload --silver-only

  # 查看当前铜层抓取进度
  python run_adcdb.py --status

  # 打印银层各表行数
  python run_adcdb.py --stats
"""
import argparse
import json
import sqlite3
import sys
import time
from pathlib import Path

# 将项目根目录加入 sys.path（适配从任意目录执行的场景）
_project_root = Path(__file__).resolve().parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

from config.settings import RAW_DIR, SILVER_DIR
from core.logger import get_logger
from adapters.adcdb.bronze import ADCdbBronze, _FETCH_DELAY
from adapters.adcdb.silver import ADCdbSilver

# ── 常量 ──────────────────────────────────────────────────────────────────────
_DEFAULT_VERSION = "2026_03"
_SILVER_DB       = SILVER_DIR / "adcdb.db"

_ENTITY_TYPES = ["adc", "antibody", "antigen", "payload", "linker", "payload_target"]

_SILVER_TABLES = [
    "adcs",
    "antibodies",
    "payloads",
    "linkers",
    "antigens",
    "payload_targets",
    "adc_indications",
    "adc_bioactivities",
]

# 实体类型 → ID 前缀（用于按文件名过滤）
_ENTITY_PREFIX = {
    "adc":            "DRG0",
    "antibody":       "ANI0",
    "antigen":        "TAR0",
    "payload":        "PAY0",
    "linker":         "LIN0",
    "payload_target": "PATR0",
}


# ──────────────────────────────────────────────────────────────────────────────
# 状态查询（不运行任何 Adapter）
# ──────────────────────────────────────────────────────────────────────────────

def cmd_status(version_tag: str):
    """打印铜层抓取进度（读取 manifest.json）。"""
    manifest_path = RAW_DIR / "adcdb" / version_tag / "manifest.json"
    if not manifest_path.exists():
        print(f"manifest 不存在：{manifest_path}")
        print("（铜层尚未运行，或版本标签有误）")
        return

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    print(f"\n铜层抓取进度  [version={version_tag}]")
    print(f"  manifest 更新时间：{manifest.get('updated', '未知')}")
    print()

    total_entities = 0
    total_pending  = 0

    for etype in _ENTITY_TYPES:
        entries = manifest.get(etype, {})
        done    = sum(1 for v in entries.values() if v is not None)
        pending = len(entries) - done
        total_entities += len(entries)
        total_pending  += pending

        bar_done = min(done, 40)
        bar = "█" * bar_done + "░" * (40 - bar_done)
        print(f"  {etype:<18} {done:>5}/{len(entries):<5}  [{bar}]  待抓 {pending}")

    print()
    print(f"  合计：{total_entities} 个实体，待抓 {total_pending} 个")
    if total_pending == 0:
        print("  ✓ 全部实体已抓取完成")
    else:
        print("  ⚠ 可执行 `python run_adcdb.py` 继续补抓")


def cmd_stats():
    """打印银层各表行数。"""
    if not _SILVER_DB.exists():
        print(f"银层数据库不存在：{_SILVER_DB}")
        print("（银层尚未运行）")
        return

    conn = sqlite3.connect(_SILVER_DB)
    print(f"\n银层统计  [{_SILVER_DB.name}]")
    print()
    total = 0
    for tbl in _SILVER_TABLES:
        try:
            n = conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
            total += n
            print(f"  {tbl:<25} {n:>8,} 行")
        except sqlite3.OperationalError:
            print(f"  {tbl:<25} （表不存在）")
    conn.close()
    print()
    print(f"  {'合计':<25} {total:>8,} 行")


# ──────────────────────────────────────────────────────────────────────────────
# 铜层运行
# ──────────────────────────────────────────────────────────────────────────────

def run_bronze(
    version_tag: str,
    force: bool = False,
    entity: str | None = None,
) -> list[Path]:
    """
    运行 ADCdb 铜层，返回已保存文件列表。

    entity 参数用于调试：只补抓 manifest 中该类型的 pending 实体，
    不触发完整图遍历，适合在网络中断后续抓单类型。
    """
    log = get_logger("adcdb.bronze")

    if entity:
        if entity not in _ENTITY_TYPES:
            log.error(f"无效的实体类型：{entity}，可用：{_ENTITY_TYPES}")
            sys.exit(1)
        return _bronze_single_entity(version_tag, entity, force, log)

    log.info(f"ADCdb 铜层  version={version_tag}  force={force}")
    t0 = time.time()
    bronze = ADCdbBronze(RAW_DIR, log)
    files  = bronze.run(version_tag, force=force)
    log.info(f"铜层完成，耗时 {time.time()-t0:.1f}s，共 {len(files)} 个文件")
    return files


def _bronze_single_entity(
    version_tag: str,
    entity: str,
    force: bool,
    log,
) -> list[Path]:
    """
    仅抓取 manifest 中指定类型的 pending 实体。
    调用 ADCdbBronze 内部方法，绕过完整图遍历，适合补抓和调试。
    每处理 20 个实体保存一次 manifest，防止异常丢失进度。
    """
    folder        = RAW_DIR / "adcdb" / version_tag
    manifest_path = folder / "manifest.json"

    if not manifest_path.exists():
        log.error("manifest.json 不存在，请先完整运行铜层（不带 --entity 参数）以初始化")
        sys.exit(1)

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    entries  = manifest.get(entity, {})
    pending  = [eid for eid, ts in entries.items() if ts is None or force]

    log.info(f"ADCdb 铜层  version={version_tag}  entity={entity}  "
             f"总计 {len(entries)} 个，待抓 {len(pending)} 个")

    if not pending:
        log.info("  无待抓实体，跳过")
        return []

    bronze = ADCdbBronze(RAW_DIR, log)
    bronze._session = bronze._make_session()
    saved: list[Path] = []

    for i, eid in enumerate(pending, 1):
        path = bronze._fetch_entity(folder, entity, eid, force)
        if path:
            saved.append(path)
            manifest[entity][eid] = bronze._now_iso()
        if i % 20 == 0:
            log.info(f"  进度：{i}/{len(pending)}")
            bronze._save_manifest(manifest_path, manifest)
        time.sleep(_FETCH_DELAY)

    # 最终保存 manifest
    bronze._save_manifest(manifest_path, manifest)
    log.info(f"  entity={entity} 完成，保存 {len(saved)}/{len(pending)} 个文件")
    return saved


# ──────────────────────────────────────────────────────────────────────────────
# 银层运行
# ──────────────────────────────────────────────────────────────────────────────

def run_silver(
    version_tag: str,
    files: list[Path] | None = None,
    force: bool = False,
    entity: str | None = None,
):
    """
    运行 ADCdb 银层。

    files=None   → 自动从铜层目录扫描 HTML 文件（--silver-only 场景）
    entity 参数 → 只解析该类型的 HTML 文件（调试用，仅在 files 为文件列表时生效）
    """
    log = get_logger("adcdb.silver")

    # --silver-only 场景：files=None，直接传铜层根目录给 silver.run()
    if files is None:
        bronze_dir = RAW_DIR / "adcdb" / version_tag
        if not bronze_dir.exists():
            log.error(f"铜层目录不存在：{bronze_dir}")
            log.error("请先运行铜层（不带 --silver-only 参数）")
            sys.exit(1)
        files = [bronze_dir]

    # 单实体类型过滤（仅在传入文件列表时有意义）
    if entity and len(files) > 0 and files[0].is_file():
        prefix = _ENTITY_PREFIX.get(entity, "")
        files  = [f for f in files if f.stem.startswith(prefix)]
        log.info(f"  过滤为 entity={entity}，文件数：{len(files)}")

    log.info(f"ADCdb 银层  version={version_tag}  force={force}  db={_SILVER_DB.name}")
    t0     = time.time()
    silver = ADCdbSilver(_SILVER_DB, log)
    try:
        silver.run(files, version_tag, force=force)
    finally:
        silver.close()
    log.info(f"银层完成，耗时 {time.time()-t0:.1f}s")


# ──────────────────────────────────────────────────────────────────────────────
# CLI 入口
# ──────────────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="ADCdb 铜层 + 银层单独运行脚本",
        formatter_class=argparse.RawTextHelpFormatter,
    )
    parser.add_argument(
        "--version", default=_DEFAULT_VERSION,
        help=f"版本标签（默认：{_DEFAULT_VERSION}）",
    )

    # ── 运行模式（互斥） ──────────────────────────────────────────────────
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--bronze-only", action="store_true",
        help="只运行铜层（抓取 HTML 页面，不写 SQLite）",
    )
    mode.add_argument(
        "--silver-only", action="store_true",
        help="只运行银层（假设铜层文件已存在）",
    )
    mode.add_argument(
        "--status", action="store_true",
        help="查看铜层抓取进度，不运行任何 Adapter",
    )
    mode.add_argument(
        "--stats", action="store_true",
        help="打印银层各表行数，不运行任何 Adapter",
    )

    # ── Force 选项（可与运行模式组合） ───────────────────────────────────
    force_group = parser.add_argument_group("强制重跑选项")
    force_group.add_argument(
        "--force", action="store_true",
        help="铜层 + 银层都强制重跑（等同于 --force-bronze --force-silver）",
    )
    force_group.add_argument(
        "--force-bronze", action="store_true",
        help="强制重抓所有 HTML 页面（忽略已有文件）",
    )
    force_group.add_argument(
        "--force-silver", action="store_true",
        help="强制重建银层（清空表后重新解析所有文件）",
    )

    # ── 调试选项 ──────────────────────────────────────────────────────────
    parser.add_argument(
        "--entity",
        choices=_ENTITY_TYPES,
        default=None,
        metavar="ENTITY_TYPE",
        help=(
            "只处理指定实体类型（调试用）。\n"
            f"可用值：{', '.join(_ENTITY_TYPES)}\n"
            "配合 --bronze-only：只补抓该类型的 pending 实体\n"
            "配合 --silver-only：只解析该类型的 HTML 文件"
        ),
    )

    args = parser.parse_args()

    version_tag  = args.version
    force_bronze = args.force or args.force_bronze
    force_silver = args.force or args.force_silver

    # ── 只查询，不运行 ────────────────────────────────────────────────────
    if args.status:
        cmd_status(version_tag)
        return

    if args.stats:
        cmd_stats()
        return

    # ── 只运行银层 ────────────────────────────────────────────────────────
    if args.silver_only:
        run_silver(version_tag, files=None, force=force_silver, entity=args.entity)
        return

    # ── 只运行铜层 ────────────────────────────────────────────────────────
    if args.bronze_only:
        run_bronze(version_tag, force=force_bronze, entity=args.entity)
        return

    # ── 默认：铜层 → 银层 ─────────────────────────────────────────────────
    files = run_bronze(version_tag, force=force_bronze, entity=args.entity)
    run_silver(version_tag, files=files, force=force_silver, entity=args.entity)


if __name__ == "__main__":
    main()
