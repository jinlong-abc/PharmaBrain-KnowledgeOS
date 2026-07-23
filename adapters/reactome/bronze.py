"""
Reactome 铜层 Adapter

下载策略：
  从 https://reactome.org/download/current/ 下载 7 个纯文本文件。
  文件均为 TSV，无需解压，体量小（最大 ~1M 行），直接流式下载。

铜层下载清单：
  ReactomePathways.txt          — 全物种通路列表（ID、名称、物种）
  ReactomePathwaysRelation.txt  — 通路层级父子关系（全物种，两列）
  UniProt2Reactome.txt          — UniProt蛋白 → 通路（直接注释，全物种）
  Ensembl2Reactome.txt          — Ensembl基因 → 通路（全物种）
  Pathways2GoTerms_human.txt    — 通路 → GO Term（纯人类）
  HumanDiseasePathways.txt      — 疾病通路标记列表（纯人类，两列）
  ReactionPMIDS.txt             — 反应 → PubMed 文献 ID（备用，银层暂不建表）

物种过滤原则：
  铜层保留全物种原文（银层解析时过滤 Homo sapiens）。
  Pathways2GoTerms_human.txt 和 HumanDiseasePathways.txt 本身已是人类专属。

注意：不下载 *Reactions* 文件和 biopax/sbgn 复杂格式。
"""
import logging
from pathlib import Path

from core.base_bronze import BaseBronze

_BASE_URL = "https://reactome.org/download/current"

_SOURCES = [
    {
        "filename": "ReactomePathways.txt",
        "desc": "全物种通路列表",
    },
    {
        "filename": "ReactomePathwaysRelation.txt",
        "desc": "通路层级父子关系",
    },
    {
        "filename": "UniProt2Reactome.txt",
        "desc": "UniProt → 通路（全物种）",
    },
    {
        "filename": "Ensembl2Reactome.txt",
        "desc": "Ensembl基因 → 通路（全物种）",
    },
    {
        "filename": "Pathways2GoTerms_human.txt",
        "desc": "通路 → GO Term（人类）",
    },
    {
        "filename": "HumanDiseasePathways.txt",
        "desc": "疾病通路标记（人类）",
    },
    {
        "filename": "ReactionPMIDS.txt",
        "desc": "反应 → PubMed（备用，银层暂不建表）",
    },
    {
        "filename": "pathway2summation.txt",
        "desc": "通路文字摘要（含表头，人类+其他物种）",
    },
]


class ReactomeBronze(BaseBronze):

    def __init__(self, raw_dir: Path, logger: logging.Logger):
        super().__init__(raw_dir, logger)

    def run(self, version_tag: str) -> list[Path]:
        folder = self.raw_dir / "reactome" / version_tag
        folder.mkdir(parents=True, exist_ok=True)
        meta_path = folder / "meta.json"
        meta = self._read_meta(meta_path)

        downloaded: list[Path] = []
        meta_updated = False

        for src in _SOURCES:
            fname = src["filename"]
            dest = folder / fname

            if dest.exists() and dest.stat().st_size > 0 and meta.get(fname, {}).get("md5"):
                self.log.info(f"铜层 [Reactome] {fname} 已存在，跳过。")
                downloaded.append(dest)
                continue

            url = f"{_BASE_URL}/{fname}"
            self.log.info(f"铜层 [Reactome] 下载 {src['desc']} ({fname})...")
            self._download_stream(url, dest)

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

        self.log.info(f"铜层 [Reactome] 完成：{len(downloaded)} 个文件")
        return downloaded
