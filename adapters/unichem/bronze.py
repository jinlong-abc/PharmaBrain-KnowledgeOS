"""
UniChem 铜层 Adapter

下载策略：
  UniChem 提供两种格式：
    table_dumps/  -- 全量三张表（source / reference / structure）
    wholeSourceMapping/ -- 预计算的两两库对照文件（小，快）

  我们下载：
    1. source.tsv.gz     -- 来源注册表（<1MB，必下）
    2. reference.tsv.gz  -- 全量跨库映射（1.4GB，银层主来源）
    3. 关键两两对照文件   -- 铜层备用，直接解决已知断层（均为小文件）

  不下载：
    structure.tsv.gz（13GB）-- InChI 字符串全量，我们不需要重建结构

铜层已知来源 ID（来自 source.tsv）：
  1=ChEMBL  2=DrugBank  3=RCSB_PDB  7=ChEBI  14=FDA_SRS
  22=PubChem  31=BindingDB  34=DrugCentral  37=BRENDA  4=GtoPdb
"""
import logging
from pathlib import Path

from core.base_bronze import BaseBronze

_BASE     = "https://ftp.ebi.ac.uk/pub/databases/chembl/UniChem/data"
_DUMPS    = f"{_BASE}/table_dumps"
_PAIRWISE = f"{_BASE}/wholeSourceMapping"

# 主表文件
_MAIN_SOURCES = [
    {
        "url": f"{_DUMPS}/source.tsv.gz",
        "filename": "source.tsv.gz",
        "desc": "来源注册表（src_id → 数据库名称）",
    },
    {
        "url": f"{_DUMPS}/reference.tsv.gz",
        "filename": "reference.tsv.gz",
        "desc": "全量跨库映射（UCI ↔ SRC_ID ↔ COMPOUND_ID，核心，银层主来源）",
    },
]

# 两两库对照文件（铜层备用，直接解决关键断层）
# 格式：src_idX/src{X}src{Y}.txt.gz，X < Y
_PAIRWISE_SOURCES = [
    {
        "url": f"{_PAIRWISE}/src_id1/src1src7.txt.gz",
        "filename": "pair_chembl_chebi.txt.gz",
        "desc": "ChEMBL↔ChEBI 直接对照（解决 Reactome↔ChEMBL 断层）",
    },
    {
        "url": f"{_PAIRWISE}/src_id1/src1src22.txt.gz",
        "filename": "pair_chembl_pubchem.txt.gz",
        "desc": "ChEMBL↔PubChem 直接对照",
    },
    {
        "url": f"{_PAIRWISE}/src_id1/src1src2.txt.gz",
        "filename": "pair_chembl_drugbank.txt.gz",
        "desc": "ChEMBL↔DrugBank 直接对照",
    },
    {
        "url": f"{_PAIRWISE}/src_id7/src7src22.txt.gz",
        "filename": "pair_chebi_pubchem.txt.gz",
        "desc": "ChEBI↔PubChem 直接对照",
    },
    {
        "url": f"{_PAIRWISE}/src_id1/src1src3.txt.gz",
        "filename": "pair_chembl_pdb.txt.gz",
        "desc": "ChEMBL↔PDB 配体对照（配合 ligand_expo 使用）",
    },
    {
        "url": f"{_PAIRWISE}/src_id1/src1src34.txt.gz",
        "filename": "pair_chembl_drugcentral.txt.gz",
        "desc": "ChEMBL↔DrugCentral 直接对照（铜层备用）",
    },
]


class UniChemBronze(BaseBronze):

    def __init__(self, raw_dir: Path, logger: logging.Logger):
        super().__init__(raw_dir, logger)

    def run(self, version_tag: str) -> list[Path]:
        folder = self.raw_dir / "unichem" / version_tag
        folder.mkdir(parents=True, exist_ok=True)
        meta_path = folder / "meta.json"
        meta = self._read_meta(meta_path)

        downloaded: list[Path] = []
        meta_updated = False

        for src in _MAIN_SOURCES + _PAIRWISE_SOURCES:
            fname = src["filename"]
            dest = folder / fname

            if dest.exists() and dest.stat().st_size > 0 and meta.get(fname, {}).get("md5"):
                self.log.info(f"铜层 [UniChem] {fname} 已存在，跳过。")
                downloaded.append(dest)
                continue

            self.log.info(f"铜层 [UniChem] 下载 {src['desc']} ({fname})...")
            try:
                self._download_stream(src["url"], dest)
            except Exception as e:
                self.log.warning(f"  [UniChem] {fname} 下载失败，跳过：{e}")
                if dest.exists():
                    dest.unlink()
                continue

            md5 = self._md5(dest)
            size_mb = dest.stat().st_size / 1e6
            meta[fname] = {"url": src["url"], "md5": md5, "size_bytes": dest.stat().st_size}
            meta_updated = True
            self.log.info(f"  完成：{size_mb:.1f} MB")
            downloaded.append(dest)

        if meta_updated:
            meta["version_tag"] = version_tag
            meta["download_date"] = self._now_iso()
            self._write_meta(meta_path, meta)

        self.log.info(f"铜层 [UniChem] 完成：{len(downloaded)} 个文件")
        return downloaded
