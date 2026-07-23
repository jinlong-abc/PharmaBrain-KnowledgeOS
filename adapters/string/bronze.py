"""
STRING 铜层 Adapter

下载策略：
  STRING v12.0，只下载人类（taxon 9606）数据集，全物种版本体积过大（~15GB）。
  URL 格式：https://stringdb-downloads.org/download/<category>/<filename>

铜层下载清单：
  9606.protein.links.full.v12.0.txt.gz        -- 核心，全量 PPI + 7 类子评分（银层主来源）
  9606.protein.info.v12.0.txt.gz              -- 蛋白基本信息（STRING ID → 基因名 + 描述）
  9606.protein.aliases.v12.0.txt.gz           -- ID 映射（→ UniProt/Ensembl/HGNC，银层桥接用）
  9606.protein.physical.links.full.v12.0.txt.gz -- 物理直接互作子集（铜层备用，金层高置信网络）
  9606.protein.enrichment.terms.v12.0.txt.gz  -- GO/KEGG 富集注释（铜层备用，金层模块分析）

不下载：
  protein.links.full.v12.0.txt.gz（全物种，~15GB，无必要）
  clusters.proteins.v12.0.txt.gz（蛋白簇，全物种，体积大，按需时再加）
"""
import logging
from pathlib import Path

from core.base_bronze import BaseBronze

_BASE_URL = "https://stringdb-downloads.org/download"
_TAXON = "9606"
_VERSION = "v12.0"

_SOURCES = [
    {
        "category": f"protein.links.full.{_VERSION}",
        "filename": f"{_TAXON}.protein.links.full.{_VERSION}.txt.gz",
        "desc": "全量 PPI + 7 类子评分（核心，银层主来源）",
    },
    {
        "category": f"protein.info.{_VERSION}",
        "filename": f"{_TAXON}.protein.info.{_VERSION}.txt.gz",
        "desc": "蛋白基本信息（STRING ID → 基因名 + 描述）",
    },
    {
        "category": f"protein.aliases.{_VERSION}",
        "filename": f"{_TAXON}.protein.aliases.{_VERSION}.txt.gz",
        "desc": "ID 映射表（→ UniProt / Ensembl / HGNC，银层桥接关键）",
    },
    {
        "category": f"protein.physical.links.full.{_VERSION}",
        "filename": f"{_TAXON}.protein.physical.links.full.{_VERSION}.txt.gz",
        "desc": "物理直接互作子集（铜层备用，金层高置信网络用）",
    },
    {
        "category": f"protein.enrichment.terms.{_VERSION}",
        "filename": f"{_TAXON}.protein.enrichment.terms.{_VERSION}.txt.gz",
        "desc": "蛋白 GO/KEGG 富集注释（铜层备用，金层模块分析用）",
    },
]


class StringBronze(BaseBronze):

    def __init__(self, raw_dir: Path, logger: logging.Logger):
        super().__init__(raw_dir, logger)

    def run(self, version_tag: str) -> list[Path]:
        folder = self.raw_dir / "string" / version_tag
        folder.mkdir(parents=True, exist_ok=True)
        meta_path = folder / "meta.json"
        meta = self._read_meta(meta_path)

        downloaded: list[Path] = []
        meta_updated = False

        for src in _SOURCES:
            fname = src["filename"]
            dest = folder / fname

            if dest.exists() and dest.stat().st_size > 0 and meta.get(fname, {}).get("md5"):
                self.log.info(f"铜层 [STRING] {fname} 已存在，跳过。")
                downloaded.append(dest)
                continue

            url = f"{_BASE_URL}/{src['category']}/{fname}"
            self.log.info(f"铜层 [STRING] 下载 {src['desc']} ({fname})...")
            self._download_stream(url, dest)

            md5 = self._md5(dest)
            size_mb = dest.stat().st_size / 1e6
            meta[fname] = {"url": url, "md5": md5, "size_bytes": dest.stat().st_size}
            meta_updated = True
            self.log.info(f"  完成：{size_mb:.1f} MB")
            downloaded.append(dest)

        if meta_updated:
            meta["version_tag"] = version_tag
            meta["download_date"] = self._now_iso()
            self._write_meta(meta_path, meta)

        self.log.info(f"铜层 [STRING] 完成：{len(downloaded)} 个文件")
        return downloaded
