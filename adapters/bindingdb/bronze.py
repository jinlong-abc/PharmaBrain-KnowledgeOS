"""
BindingDB 铜层 Adapter

下载策略：
  BindingDB 文件名含版本日期（如 BindingDB_All_202603_tsv.zip），无固定 URL。
  Bronze 先抓取下载页面，用正则提取当前版本文件路径，再按需下载。
  本地统一保存为不含日期的稳定文件名，供银层按名查找。

铜层下载清单（按需，顺序=优先级）：
  BindingDB_All.tsv.zip    -- 核心，全量 TSV（银层主来源，含全部测量值+UniProt+文献）
  BindingDB_All_2D.sdf.zip -- 全量 2D SDF（铜层备用，金层分子相似性搜索用）
  BindingDB_All_3D.sdf.zip -- 全量 3D SDF（铜层备用，金层对接/构象分析用）

不下载：
  各子集文件（BindingDB-Curated / ChEMBL / Patents 等，全量 TSV 已包含）
  MySQL/Oracle dump（体积大，格式复杂）
"""
import logging
import re
from pathlib import Path

import requests

from core.base_bronze import BaseBronze

_DOWNLOAD_PAGE = "https://www.bindingdb.org/rwd/bind/chemsearch/marvin/Download.jsp"
_FILES_BASE    = "https://www.bindingdb.org/rwd/bind/downloads"

# 正则 → 本地文件名 → 描述
_TARGETS = [
    {
        "pattern": r"/rwd/bind/downloads/(BindingDB_All_\d+_tsv\.zip)",
        "local_name": "BindingDB_All.tsv.zip",
        "desc": "全量测量值 TSV（核心，银层主来源）",
    },
    {
        "pattern": r"/rwd/bind/downloads/(BindingDB_All_2D_\d+_sdf\.zip)",
        "local_name": "BindingDB_All_2D.sdf.zip",
        "desc": "全量 2D SDF 结构文件（铜层备用）",
    },
    {
        "pattern": r"/rwd/bind/downloads/(BindingDB_All_3D_\d+_sdf\.zip)",
        "local_name": "BindingDB_All_3D.sdf.zip",
        "desc": "全量 3D SDF 结构文件（铜层备用）",
    },
]


class BindingDBBronze(BaseBronze):

    def __init__(self, raw_dir: Path, logger: logging.Logger):
        super().__init__(raw_dir, logger)

    # ------------------------------------------------------------------ #
    # 主入口                                                               #
    # ------------------------------------------------------------------ #

    def run(self, version_tag: str) -> list[Path]:
        folder = self.raw_dir / "bindingdb" / version_tag
        folder.mkdir(parents=True, exist_ok=True)
        meta_path = folder / "meta.json"
        meta = self._read_meta(meta_path)

        # 抓取下载页面，解析当前版本的文件路径
        remote_paths = self._scrape_download_urls()
        if not remote_paths:
            self.log.error("[BindingDB] 无法从下载页面获取文件列表，跳过。")
            return []

        downloaded: list[Path] = []
        meta_updated = False

        for tgt in _TARGETS:
            local_name = tgt["local_name"]
            dest = folder / local_name

            # 幂等跳过
            if dest.exists() and dest.stat().st_size > 0 and meta.get(local_name, {}).get("md5"):
                self.log.info(f"铜层 [BindingDB] {local_name} 已存在，跳过。")
                downloaded.append(dest)
                continue

            # 从页面解析结果中找匹配的远端路径
            remote_file = remote_paths.get(tgt["pattern"])
            if not remote_file:
                self.log.warning(f"  [BindingDB] 未在下载页面找到匹配 {tgt['pattern']}，跳过。")
                continue

            # 直接访问文件路径（JSP 只返回 HTML，实际文件在此）
            url = f"{_FILES_BASE}/{remote_file}"
            self.log.info(f"铜层 [BindingDB] 下载 {tgt['desc']} → {local_name}...")
            try:
                self._download_stream(url, dest)
            except requests.exceptions.HTTPError as e:
                if e.response is not None and e.response.status_code == 404:
                    self.log.warning(f"  [BindingDB] {remote_file} 远端 404，跳过。")
                    continue
                raise

            md5 = self._md5(dest)
            size_mb = dest.stat().st_size / 1e6
            meta[local_name] = {
                "remote_file": remote_file,
                "url": url,
                "md5": md5,
                "size_bytes": dest.stat().st_size,
            }
            meta_updated = True
            self.log.info(f"  完成：{size_mb:.1f} MB")
            downloaded.append(dest)

        if meta_updated:
            meta["version_tag"] = version_tag
            meta["download_date"] = self._now_iso()
            self._write_meta(meta_path, meta)

        self.log.info(f"铜层 [BindingDB] 完成：{len(downloaded)} 个文件")
        return downloaded

    # ------------------------------------------------------------------ #
    # 页面解析                                                             #
    # ------------------------------------------------------------------ #

    def _scrape_download_urls(self) -> dict[str, str]:
        """
        抓取 BindingDB 下载页面，提取各目标文件的当前版本文件名。
        返回 {pattern_str: remote_filename}，例如：
          {".../BindingDB_All_\\d+_tsv\\.zip": "BindingDB_All_202603_tsv.zip"}
        """
        self.log.info(f"  抓取 BindingDB 下载页面：{_DOWNLOAD_PAGE}")
        try:
            resp = requests.get(_DOWNLOAD_PAGE, timeout=(15, 30))
            resp.raise_for_status()
            html = resp.text
        except Exception as e:
            self.log.error(f"  [BindingDB] 下载页面获取失败：{e}")
            return {}

        result: dict[str, str] = {}
        for tgt in _TARGETS:
            m = re.search(tgt["pattern"], html)
            if m:
                result[tgt["pattern"]] = m.group(1)
                self.log.info(f"  找到：{m.group(1)}")
            else:
                self.log.warning(f"  未找到匹配 {tgt['pattern']}")

        return result
