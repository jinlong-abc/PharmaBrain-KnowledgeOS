"""
GO 铜层 Adapter

下载两个文件：
  go-basic.obo     — GO 术语本体（层级树、父子关系）
  goa_human.gaf.gz — 人类蛋白与 GO 术语的注释关联

两个文件独立下载，各自有 MD5 记录，支持单文件断点续下。
"""
import logging
from pathlib import Path

from core.base_bronze import BaseBronze

_SOURCES = [
    {
        "filename": "go-basic.obo",
        "url": "https://purl.obolibrary.org/obo/go/go-basic.obo",
        "desc": "GO 本体术语树",
    },
    {
        "filename": "goa_human.gaf.gz",
        "url": "https://ftp.ebi.ac.uk/pub/databases/GO/goa/HUMAN/goa_human.gaf.gz",
        "desc": "人类蛋白 GO 注释",
    },
]


class GOBronze(BaseBronze):

    def __init__(self, raw_dir: Path, logger: logging.Logger):
        super().__init__(raw_dir, logger)

    def run(self, version_tag: str) -> list[Path]:
        folder = self.raw_dir / "go" / version_tag
        folder.mkdir(parents=True, exist_ok=True)
        meta_path = folder / "meta.json"
        meta = self._read_meta(meta_path)

        downloaded: list[Path] = []
        meta_updated = False

        for src in _SOURCES:
            dest = folder / src["filename"]

            # 幂等检查：文件存在且 meta 有 md5
            if dest.exists() and dest.stat().st_size > 0 and meta.get(src["filename"], {}).get("md5"):
                self.log.info(f"铜层 [GO] {src['filename']} 已存在，跳过。")
                downloaded.append(dest)
                continue

            self.log.info(f"铜层 [GO] 下载 {src['desc']}...")
            self._curl_download(src["url"], dest)

            md5 = self._md5(dest)
            meta[src["filename"]] = {
                "url": src["url"],
                "md5": md5,
                "size_bytes": dest.stat().st_size,
            }
            meta_updated = True
            self.log.info(f"铜层 [GO] {src['filename']} 完成：{dest.stat().st_size / 1e6:.1f} MB")
            downloaded.append(dest)

        if meta_updated:
            meta["version_tag"] = version_tag
            meta["download_date"] = self._now_iso()
            self._write_meta(meta_path, meta)

        return downloaded
