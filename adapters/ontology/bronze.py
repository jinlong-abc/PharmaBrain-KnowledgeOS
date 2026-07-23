"""
Disease Ontology 铜层 Adapter

下载三个疾病/表型本体数据源，合并为一个 adapter：

  EFO (Experimental Factor Ontology)
    — 疾病/表型/实验因子本体，Open Targets 使用 EFO ID 作为疾病节点主键
    — OBO 格式，内含 MeSH/DOID/MONDO/HP 的 xrefs（天然桥接中心）

  MONDO (Monarch Disease Ontology)
    — 统一疾病本体，整合 OMIM / Orphanet / DOID / ICD
    — OBO 格式，适合作为 EFO↔OMIM 的补充映射层

  MeSH (Medical Subject Headings, NLM)
    — PubMed / ClinVar / DrugCentral 使用 MeSH 树编号和 Descriptor UI
    — XML 格式，树编号（C18.452.394）隐含层级

铜层文件（data/raw/ontology/{version}/）：
  efo.obo           — EFO 本体（OBO，~80MB，含 xrefs 到 MeSH/MONDO/OMIM）
  mondo.obo         — MONDO 本体（OBO，~30MB，含 OMIM/Orphanet xrefs）
  desc{year}.xml    — MeSH 主题词描述符（XML，~200MB，含树号 + 同义词）
  qual{year}.xml    — MeSH 副主题词（XML，~2MB）
  supp{year}.xml    — MeSH 补充概念记录（XML，~50MB，化学物质/协议名）

不下载：
  efo.owl           — OWL/RDF 格式（~400MB），OBO 已含全部信息
  OMIM / Orphanet   — 访问受限，通过 MONDO xrefs 间接获取
"""
import logging
from pathlib import Path

from core.base_bronze import BaseBronze

_EFO_SOURCES = [
    {
        "filename": "efo.obo",
        "url": "https://github.com/EBISPOT/efo/releases/download/current/efo.obo",
        "desc": "EFO 本体（OBO 格式，含 disease/phenotype/anatomy 全术语）",
    },
]

_MONDO_SOURCES = [
    {
        "filename": "mondo.obo",
        "url": "https://purl.obolibrary.org/obo/mondo.obo",
        "desc": "MONDO 统一疾病本体（OBO 格式，含 OMIM/Orphanet/DOID xrefs）",
    },
]


def _mesh_sources(year: str) -> list[dict]:
    base = "https://nlmpubs.nlm.nih.gov/projects/mesh/MESH_FILES/xmlmesh"
    return [
        {
            "filename": f"desc{year}.xml",
            "url": f"{base}/desc{year}.xml",
            "desc": f"MeSH {year} 主题词描述符（含疾病 C 树 + 药物 D 树）",
        },
        {
            "filename": f"qual{year}.xml",
            "url": f"{base}/qual{year}.xml",
            "desc": f"MeSH {year} 副主题词（副主题词修饰符）",
        },
        {
            "filename": f"supp{year}.xml",
            "url": f"{base}/supp{year}.xml",
            "desc": f"MeSH {year} 补充概念记录（化学物质 / 协议名，铜层备用）",
        },
    ]


class OntologyBronze(BaseBronze):

    def __init__(self, raw_dir: Path, logger: logging.Logger):
        super().__init__(raw_dir, logger)

    def run(self, version_tag: str) -> list[Path]:
        folder = self.raw_dir / "ontology" / version_tag
        folder.mkdir(parents=True, exist_ok=True)
        meta_path = folder / "meta.json"
        meta = self._read_meta(meta_path)

        # MeSH 年份从 version_tag 推导（"2026_03" → "2026"）
        year = version_tag.split("_")[0]

        all_sources = _EFO_SOURCES + _MONDO_SOURCES + _mesh_sources(year)

        downloaded: list[Path] = []
        meta_updated = False

        for src in all_sources:
            dest = folder / src["filename"]

            if dest.exists() and dest.stat().st_size > 0 and meta.get(src["filename"], {}).get("md5"):
                self.log.info(f"铜层 [Ontology] {src['filename']} 已存在，跳过。")
                downloaded.append(dest)
                continue

            self.log.info(f"铜层 [Ontology] 下载 {src['desc']}...")
            try:
                self._download_stream(src["url"], dest)
            except Exception as e:
                self.log.warning(f"铜层 [Ontology] {src['filename']} 下载失败，尝试 curl: {e}")
                try:
                    self._curl_download(src["url"], dest)
                except Exception as e2:
                    self.log.error(f"铜层 [Ontology] {src['filename']} 下载失败，跳过: {e2}")
                    continue

            md5 = self._md5(dest)
            meta[src["filename"]] = {
                "url": src["url"],
                "md5": md5,
                "size_bytes": dest.stat().st_size,
            }
            meta_updated = True
            self.log.info(
                f"铜层 [Ontology] {src['filename']} 完成："
                f"{dest.stat().st_size / 1e6:.1f} MB"
            )
            downloaded.append(dest)

        if meta_updated:
            meta["version_tag"] = version_tag
            meta["download_date"] = self._now_iso()
            self._write_meta(meta_path, meta)

        return downloaded
