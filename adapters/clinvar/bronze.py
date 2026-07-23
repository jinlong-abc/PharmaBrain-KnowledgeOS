"""
ClinVar 铜层 Adapter

下载策略：
  从 https://ftp.ncbi.nlm.nih.gov/pub/clinvar/tab_delimited/ 下载 7 个文件。
  铜层原则：全面保留，银层不解析的文件保留为将来升级原料。

铜层下载清单：
  variant_summary.txt.gz       — 核心，聚合后的变异×疾病表（银层主要来源）
  submission_summary.txt.gz    — 各提交者独立判断（铜层备用，银层不解析）
  variation_allele.txt.gz      — AlleleID↔VariationID 映射（铜层备用，银层不解析）
  gene_specific_summary.txt    — 每基因致病变异统计（小文件）
  conflicting_variants.txt     — 有争议变异列表（小文件，调试用）
  cross_references.txt         — 跨库 ID 映射（dbSNP/UniProtKB 等，预留）
  var_citation.txt             — 变异→PubMed 引用（银层建引用表）

不下载：
  VCF 文件（信息与 TSV 重复，格式复杂）
  XML 全量 dump（10 GB+，完全超出需求）
"""
import logging
from pathlib import Path

import requests

from core.base_bronze import BaseBronze

_BASE_URL = "https://ftp.ncbi.nlm.nih.gov/pub/clinvar/tab_delimited"

_SOURCES = [
    {
        "filename": "variant_summary.txt.gz",
        "desc": "变异汇总表（核心，银层主来源）",
    },
    {
        "filename": "submission_summary.txt.gz",
        "desc": "各提交者独立判断（铜层备用）",
    },
    {
        "filename": "variation_allele.txt.gz",
        "desc": "AlleleID↔VariationID 映射（铜层备用）",
    },
    {
        "filename": "gene_specific_summary.txt",
        "desc": "每基因致病变异统计",
    },
    {
        "filename": "conflicting_variants.txt",
        "desc": "有争议变异列表",
    },
    {
        "filename": "cross_references.txt",
        "desc": "跨库 ID 映射（dbSNP/UniProtKB 等）",
    },
    {
        "filename": "var_citation.txt",
        "desc": "变异→PubMed 引用",
    },
]


class ClinVarBronze(BaseBronze):

    def __init__(self, raw_dir: Path, logger: logging.Logger):
        super().__init__(raw_dir, logger)

    def run(self, version_tag: str) -> list[Path]:
        folder = self.raw_dir / "clinvar" / version_tag
        folder.mkdir(parents=True, exist_ok=True)
        meta_path = folder / "meta.json"
        meta = self._read_meta(meta_path)

        downloaded: list[Path] = []
        meta_updated = False

        for src in _SOURCES:
            fname = src["filename"]
            dest = folder / fname

            if dest.exists() and dest.stat().st_size > 0 and meta.get(fname, {}).get("md5"):
                self.log.info(f"铜层 [ClinVar] {fname} 已存在，跳过。")
                downloaded.append(dest)
                continue

            url = f"{_BASE_URL}/{fname}"
            self.log.info(f"铜层 [ClinVar] 下载 {src['desc']} ({fname})...")
            try:
                self._download_stream(url, dest)
            except requests.exceptions.HTTPError as e:
                if e.response is not None and e.response.status_code == 404:
                    self.log.warning(f"  [ClinVar] {fname} 远端 404，跳过。")
                    continue
                raise

            md5 = self._md5(dest)
            size_mb = dest.stat().st_size / 1e6
            meta[fname] = {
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

        self.log.info(f"铜层 [ClinVar] 完成：{len(downloaded)} 个文件")
        return downloaded
