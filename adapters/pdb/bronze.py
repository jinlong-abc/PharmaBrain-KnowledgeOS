"""
PDB 铜层 Adapter

策略：只下载索引和配体字典，不下载结构文件（.cif/.pdb）。
      结构文件 Agent 按需动态获取，不预先缓存。

来源：
  RCSB FTP：https://files.rcsb.org/pub/pdb/
  SIFTS    ：https://ftp.ebi.ac.uk/pub/databases/msd/sifts/
  Ligand Expo：http://ligand-expo.rcsb.org/dictionaries/

下载文件：
  entries.idx               — 所有 PDB 条目元数据索引（~21万行，~20MB）
  pdb_entry_type.txt        — 条目类型（prot/nuc/prot-nuc，用于过滤）
  pdb_chain_uniprot.tsv.gz  — SIFTS：PDB chain → UniProt 权威映射（~70万行，15MB）
  components.cif.gz         — PDB 化学成分字典（~4万配体，SMILES/InChIKey，180MB压缩）
  cc-to-pdb.tss             — 配体三字母码 → 含该配体的PDB条目列表（铜层备用，~30MB）
"""
import logging
import subprocess
from pathlib import Path

from core.base_bronze import BaseBronze

_RCSB    = "https://files.rcsb.org/pub/pdb"
_SIFTS   = "https://ftp.ebi.ac.uk/pub/databases/msd/sifts/flatfiles/tsv"
_LIGEXPO = "http://ligand-expo.rcsb.org/dictionaries"

_SOURCES = [
    {
        "filename": "entries.idx",
        "url": f"{_RCSB}/derived_data/index/entries.idx",
        "desc": "所有PDB条目元数据索引（~21万行，~20MB）",
        "required": True,
        "min_size": 5_000_000,
        "use_wget": False,
    },
    {
        "filename": "pdb_entry_type.txt",
        "url": f"{_RCSB}/derived_data/pdb_entry_type.txt",
        "desc": "条目类型（prot/nuc/prot-nuc，过滤非蛋白条目用）",
        "required": True,
        "min_size": 500_000,
        "use_wget": False,
    },
    {
        "filename": "pdb_chain_uniprot.tsv.gz",
        "url": f"{_SIFTS}/pdb_chain_uniprot.tsv.gz",
        "desc": "SIFTS：PDB chain → UniProt 权威映射（核心桥接表，~70万行）",
        "required": True,
        "min_size": 2_000_000,
        "use_wget": True,
    },
    {
        "filename": "components.cif.gz",
        "url": f"{_RCSB}/data/monomers/components.cif.gz",
        "desc": "PDB化学成分字典（~4万配体，SMILES/InChI/InChIKey，180MB压缩）",
        "required": True,
        "min_size": 50_000_000,
        "use_wget": True,
    },
    {
        "filename": "cc-to-pdb.tss",
        "url": f"{_LIGEXPO}/cc-to-pdb.tss",
        "desc": "配体三字母码 → 含该配体的PDB条目列表（铜层备用，entry_ligands表来源）",
        "required": False,
        "min_size": 5_000_000,
        "use_wget": False,
    },
]


class PDBBronze(BaseBronze):

    def __init__(self, raw_dir: Path, logger: logging.Logger):
        super().__init__(raw_dir, logger)

    def run(self, version_tag: str) -> list[Path]:
        folder = self.raw_dir / "pdb" / version_tag
        folder.mkdir(parents=True, exist_ok=True)
        meta_path = folder / "meta.json"
        meta = self._read_meta(meta_path)

        downloaded: list[Path] = []
        meta_updated = False

        for src in _SOURCES:
            fname = src["filename"]
            dest = folder / fname

            if dest.exists() and dest.stat().st_size > 0 and meta.get(fname, {}).get("md5"):
                self.log.info(f"铜层 [PDB] {fname} 已存在，跳过。")
                downloaded.append(dest)
                continue

            self.log.info(f"铜层 [PDB] 下载 {src['desc']}...")
            ok = False

            if src.get("use_wget"):
                ok = self._wget_download(src["url"], dest)
            if not ok:
                try:
                    self._download_stream(src["url"], dest)
                    ok = True
                except Exception as e:
                    self.log.warning(f"  [PDB] requests 失败，尝试 curl: {e}")
                    try:
                        self._curl_download(src["url"], dest)
                        ok = True
                    except Exception as e2:
                        ok = False

            if not ok:
                msg = f"  [PDB] {fname} 下载失败"
                if src["required"]:
                    self.log.error(msg + "（必要文件，银层将无法构建）")
                else:
                    self.log.warning(msg + "（可选，跳过）")
                if dest.exists():
                    dest.unlink()
                continue

            size = dest.stat().st_size
            if size < src["min_size"]:
                self.log.error(
                    f"  [PDB] {fname} 文件过小（{size/1e6:.1f}MB < "
                    f"{src['min_size']/1e6:.0f}MB），疑似下载失败，删除。"
                )
                dest.unlink()
                continue

            md5 = self._md5(dest)
            meta[fname] = {"url": src["url"], "md5": md5, "size_bytes": size}
            meta_updated = True
            self.log.info(f"  完成：{size / 1e6:.1f} MB")
            downloaded.append(dest)

        if meta_updated:
            meta["version_tag"] = version_tag
            meta["download_date"] = self._now_iso()
            self._write_meta(meta_path, meta)

        self.log.info(f"铜层 [PDB] 完成：{len(downloaded)} 个文件")
        return downloaded

    def _wget_download(self, url: str, dest: Path) -> bool:
        try:
            result = subprocess.run(
                ["wget", "-q", "--timeout=120", "-O", str(dest), url],
                capture_output=True,
                timeout=600,
            )
            if result.returncode == 0 and dest.exists() and dest.stat().st_size > 0:
                return True
            self.log.warning(
                f"  wget 返回码 {result.returncode}: {result.stderr.decode()[:200]}"
            )
            return False
        except Exception as e:
            self.log.warning(f"  wget 异常: {e}")
            return False
