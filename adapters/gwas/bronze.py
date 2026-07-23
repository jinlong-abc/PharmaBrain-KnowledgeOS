"""
GWAS Catalog 铜层 Adapter

下载 NHGRI-EBI GWAS Catalog 数据文件：

  gwas-catalog-associations-full.zip
    — 核心：所有 GWAS 显著关联（SNP × 性状 × 研究），含 p-value / OR / β
    — 解压后为 gwas-catalog-associations_e[x]_r[y].tsv（~600 MB）

  gwas-catalog-studies.tsv
    — 研究元数据（GCST accession / PMID / 样本量 / 种族 / 平台）

  gwas-efo-trait-mappings.tsv
    — EFO 性状注释表（trait 名称 → EFO ID，接驳 ontology.db）

  gwas-catalog-ancestry.tsv
    — 样本种族分布（欧洲/亚洲/非洲人群比例，用于人群特异性过滤）

铜层来源：https://ftp.ebi.ac.uk/pub/databases/gwas/releases/latest/

不下载：
  gwas-catalog-associations_ontology-annotated-full.zip — ontology 注释版（与 full 重复）
  gwas-catalog-associations-split.zip                   — 按染色体拆分版（冗余）
  full summary statistics                               — TB 量级，不适合本系统
"""
import logging
import zipfile
from pathlib import Path

from core.base_bronze import BaseBronze

_BASE = "https://ftp.ebi.ac.uk/pub/databases/gwas/releases/latest"

_SOURCES = [
    {
        "filename": "gwas-catalog-associations-full.zip",
        "url": f"{_BASE}/gwas-catalog-associations-full.zip",
        "desc": "GWAS 关联全量（ZIP，解压后约 600 MB）",
    },
    {
        "filename": "gwas-catalog-studies.tsv",
        "url": f"{_BASE}/gwas-catalog-studies.tsv",
        "desc": "研究元数据（PMID / 样本量 / 种族）",
    },
    {
        "filename": "gwas-efo-trait-mappings.tsv",
        "url": f"{_BASE}/gwas-efo-trait-mappings.tsv",
        "desc": "EFO 性状注释（trait → EFO ID）",
    },
    {
        "filename": "gwas-catalog-ancestry.tsv",
        "url": f"{_BASE}/gwas-catalog-ancestry.tsv",
        "desc": "样本种族分布（人群特异性过滤用）",
    },
]


class GWASBronze(BaseBronze):

    def __init__(self, raw_dir: Path, logger: logging.Logger):
        super().__init__(raw_dir, logger)

    def run(self, version_tag: str) -> list[Path]:
        folder = self.raw_dir / "gwas" / version_tag
        folder.mkdir(parents=True, exist_ok=True)
        meta_path = folder / "meta.json"
        meta = self._read_meta(meta_path)

        downloaded: list[Path] = []
        meta_updated = False

        for src in _SOURCES:
            dest = folder / src["filename"]

            if dest.exists() and dest.stat().st_size > 0 and meta.get(src["filename"], {}).get("md5"):
                self.log.info(f"铜层 [GWAS] {src['filename']} 已存在，跳过。")
                downloaded.append(dest)
                continue

            self.log.info(f"铜层 [GWAS] 下载 {src['desc']}...")
            try:
                self._download_stream(src["url"], dest)
            except Exception as e:
                self.log.warning(f"铜层 [GWAS] {src['filename']} 下载失败，尝试 curl: {e}")
                try:
                    self._curl_download(src["url"], dest)
                except Exception as e2:
                    self.log.error(f"铜层 [GWAS] {src['filename']} 失败，跳过: {e2}")
                    continue

            md5 = self._md5(dest)
            meta[src["filename"]] = {
                "url": src["url"],
                "md5": md5,
                "size_bytes": dest.stat().st_size,
            }
            meta_updated = True
            self.log.info(
                f"铜层 [GWAS] {src['filename']} 完成："
                f"{dest.stat().st_size / 1e6:.1f} MB"
            )
            downloaded.append(dest)

        # ZIP 解压：associations-full.zip → 铜层 TSV
        assoc_zip = folder / "gwas-catalog-associations-full.zip"
        if assoc_zip.exists():
            tsv_path = self._extract_associations(assoc_zip, folder)
            if tsv_path and tsv_path not in downloaded:
                downloaded.append(tsv_path)

        if meta_updated:
            meta["version_tag"] = version_tag
            meta["download_date"] = self._now_iso()
            self._write_meta(meta_path, meta)

        return downloaded

    def _extract_associations(self, zip_path: Path, folder: Path) -> Path | None:
        """解压 associations ZIP，返回 TSV 路径（幂等）。"""
        try:
            with zipfile.ZipFile(zip_path, "r") as zf:
                names = zf.namelist()
                tsv_names = [n for n in names if n.endswith(".tsv")]
                if not tsv_names:
                    self.log.warning("  [GWAS] ZIP 内无 TSV 文件")
                    return None

                tsv_name = tsv_names[0]
                # 用稳定文件名保存
                dest = folder / "gwas-catalog-associations.tsv"
                if dest.exists() and dest.stat().st_size > 0:
                    self.log.info(f"  [GWAS] {dest.name} 已解压，跳过。")
                    return dest

                self.log.info(f"  [GWAS] 解压 {tsv_name} → {dest.name}...")
                with zf.open(tsv_name) as src_f, open(dest, "wb") as out_f:
                    while True:
                        chunk = src_f.read(65536)
                        if not chunk:
                            break
                        out_f.write(chunk)

                self.log.info(
                    f"  [GWAS] 解压完成：{dest.stat().st_size / 1e6:.0f} MB"
                )
                return dest
        except zipfile.BadZipFile as e:
            self.log.error(f"  [GWAS] ZIP 损坏：{e}")
            return None
