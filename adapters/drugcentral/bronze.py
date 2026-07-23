"""
DrugCentral 铜层 Adapter

下载来源：https://unmtid-dbs.net/download/
下载页面：https://drugcentral.org/download（2026-03 核查）

文件结构：
  根目录 https://unmtid-dbs.net/download/
    drugcentral.dump.11012023.sql.gz  — 最新完整 PG dump（2023-11，1.4GB）
    drugcentral.dump.05102023.sql.gz  — 2023-05 版（备用）
    drugcentral.dump.08222022.sql.gz  — 2022-08 版（备用）

  DrugCentral/2021_09_01/
    drug.target.interaction.tsv.gz    — 药物-靶点互作（含 MoA）
    structures.smiles.tsv             — 药物结构（SMILES / InChI / InChIKey）

  注：FAERS 不良事件数据仅存在于 dump 内（无独立 TSV 下载）
  注：SDF 结构文件（structures.molV2/V3.sdf.gz）体积大，不下载

dump 更新：服务器发布新版时，在 _DUMP_CANDIDATES 头部追加新文件名即可。
"""
import logging
from pathlib import Path

from core.base_bronze import BaseBronze

_BASE     = "https://unmtid-dbs.net/download"
_TSV_BASE = f"{_BASE}/DrugCentral/2021_09_01"

# 稳定 TSV 文件
_TSV_SOURCES = [
    {
        "filename": "drug.target.interaction.tsv.gz",
        "url": f"{_TSV_BASE}/drug.target.interaction.tsv.gz",
        "desc": "药物-靶点互作 + MoA（核心事实，银层主来源）",
        "required": True,
    },
    {
        "filename": "structures.smiles.tsv",
        "url": f"{_TSV_BASE}/structures.smiles.tsv",
        "desc": "药物结构（SMILES / InChI / InChIKey / 分子量）",
        "required": True,
    },
]

# SQL dump 候选（从新到旧），发布新版时在头部追加
_DUMP_CANDIDATES = [
    "drugcentral.dump.11012023.sql.gz",   # 2023-11，当前最新（截至2026-03核查）
    "drugcentral.dump.05102023.sql.gz",   # 2023-05
    "drugcentral.dump.08222022.sql.gz",   # 2022-08
    "drugcentral.dump.07_22_2022.sql.gz", # 2022-07
]


class DrugCentralBronze(BaseBronze):

    def __init__(self, raw_dir: Path, logger: logging.Logger):
        super().__init__(raw_dir, logger)

    def run(self, version_tag: str) -> list[Path]:
        folder = self.raw_dir / "drugcentral" / version_tag
        folder.mkdir(parents=True, exist_ok=True)
        meta_path = folder / "meta.json"
        meta = self._read_meta(meta_path)

        downloaded: list[Path] = []
        meta_updated = False

        # ------------------------------------------------------------------ #
        # 1. 稳定 TSV 文件                                                    #
        # ------------------------------------------------------------------ #
        for src in _TSV_SOURCES:
            fname = src["filename"]
            dest = folder / fname

            if dest.exists() and dest.stat().st_size > 0 and meta.get(fname, {}).get("md5"):
                self.log.info(f"铜层 [DrugCentral] {fname} 已存在，跳过。")
                downloaded.append(dest)
                continue

            self.log.info(f"铜层 [DrugCentral] 下载 {src['desc']}...")
            try:
                self._download_stream(src["url"], dest)
            except Exception as e:
                self.log.warning(f"  [DrugCentral] requests 失败，尝试 curl: {e}")
                try:
                    self._curl_download(src["url"], dest)
                except Exception as e2:
                    msg = f"  [DrugCentral] {fname} 下载失败: {e2}"
                    if src["required"]:
                        self.log.error(msg + "（必要文件，银层将无法构建）")
                    else:
                        self.log.warning(msg + "（可选，跳过）")
                    if dest.exists():
                        dest.unlink()
                    continue

            # 防止 curl 把 404 HTML 当成功（真实数据文件至少几十 KB）
            size = dest.stat().st_size
            if size < 10_000:
                self.log.error(
                    f"  [DrugCentral] {fname} 下载结果疑似 HTML 错误页（{size} bytes），删除。"
                )
                dest.unlink()
                continue

            md5 = self._md5(dest)
            meta[fname] = {
                "url": src["url"],
                "md5": md5,
                "size_bytes": size,
            }
            meta_updated = True
            self.log.info(f"  完成：{size / 1e6:.1f} MB")
            downloaded.append(dest)

        # ------------------------------------------------------------------ #
        # 2. SQL dump（尝试候选文件名，成功即停）                              #
        # ------------------------------------------------------------------ #
        dump_dest = self._find_existing_dump(folder, meta)
        if dump_dest:
            self.log.info(f"铜层 [DrugCentral] {dump_dest.name} 已存在，跳过下载。")
            downloaded.append(dump_dest)
        else:
            dump_dest = self._try_download_dump(folder, meta)
            if dump_dest:
                meta_updated = True
                downloaded.append(dump_dest)
            else:
                self.log.warning(
                    "铜层 [DrugCentral] SQL dump 未能下载。\n"
                    "  银层将以纯 TSV 模式构建（indications / pharmacology 表留空）。\n"
                    "  如需完整数据，请从 https://drugcentral.org/download 手动下载 dump 文件\n"
                    f"  并放入目录：{folder}/"
                )

        if meta_updated:
            meta["version_tag"] = version_tag
            meta["download_date"] = self._now_iso()
            self._write_meta(meta_path, meta)

        self.log.info(f"铜层 [DrugCentral] 完成：{len(downloaded)} 个文件")
        return downloaded

    # ---------------------------------------------------------------------- #
    # 内部方法                                                                 #
    # ---------------------------------------------------------------------- #

    def _find_existing_dump(self, folder: Path, meta: dict) -> Path | None:
        """检查本地是否已有任意版本的 dump（通过 meta.json 或文件扫描）。"""
        # 先查 meta
        for fname in _DUMP_CANDIDATES:
            if meta.get(fname, {}).get("md5"):
                p = folder / fname
                if p.exists() and p.stat().st_size > 0:
                    return p
        # 再扫描目录（防止 meta 遗失）
        for fname in _DUMP_CANDIDATES:
            p = folder / fname
            if p.exists() and p.stat().st_size > 100_000:  # >100KB 认为有效
                return p
        return None

    def _try_download_dump(self, folder: Path, meta: dict) -> Path | None:
        """按候选列表从新到旧依次尝试下载 SQL dump，成功返回 Path，全部失败返回 None。"""
        for fname in _DUMP_CANDIDATES:
            url = f"{_BASE}/{fname}"
            dest = folder / fname
            self.log.info(f"铜层 [DrugCentral] 尝试下载 dump: {fname}...")
            try:
                self._download_stream(url, dest)
            except Exception as e:
                # 404 → 这个日期版本不存在，继续试下一个
                self.log.info(f"  {fname} 不可用 ({type(e).__name__})，尝试下一个...")
                if dest.exists():
                    dest.unlink()
                continue

            md5 = self._md5(dest)
            meta[fname] = {
                "url": url,
                "md5": md5,
                "size_bytes": dest.stat().st_size,
            }
            self.log.info(f"  dump 下载完成：{dest.stat().st_size / 1e6:.0f} MB → {fname}")
            return dest

        return None
