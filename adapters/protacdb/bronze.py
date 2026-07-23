"""
PROTAC-DB 3.0 铜层 Adapter

PROTAC-DB（浙江大学侯廷军团队）：全球最大 PROTAC 数据库，收录 6,111 条 PROTAC 及
其弹头（Warhead）、接头（Linker）、E3 配体、生物活性、三元复合物结构数据。

数据来源：https://cadd.zju.edu.cn/protacdb/downloads
数据许可：非商业学术研究免费使用，不得向第三方传播原始数据。

===========================================================================
下载内容
===========================================================================

protac.csv      (~8.5MB, 9,381 行)
    格式：每行 = PROTAC compound × 靶蛋白（UniProt）× 活性测量值
    字段：Compound ID / Uniprot / Target / E3 ligase / PDB / Name / Smiles /
          DC50 (nM) / Dmax (%) / IC50/EC50/Kd/Ki to Target / to E3 / Ternary /
          Cellular IC50/GI50/EC50 / PAMPA / Caco-2 透膜性 / 物化性质 / InChIKey
    说明：同一 Compound ID 可有多行（靶向多个蛋白的 PROTAC），去重后约 6,111 个
          唯一化合物。

warhead.csv     (~706KB, 1,462 行)
    格式：每行 = Warhead × 靶蛋白 × 活性测量值
    字段：Compound ID / Uniprot / Target / Name / Smiles / IC50/EC50/Kd/Ki /
          物化性质 / InChIKey / BindingDB / PubChem / ChEMBL
    说明：569 个唯一 Warhead（弹头，不含 Linker/E3 配体部分）。

e3_ligand.csv   (~59KB, 118 行)
    格式：每行 = E3 配体 × E3 连接酶（Uniprot）× 活性测量值
    字段：与 warhead.csv 相同结构
    说明：107 个唯一 E3 配体（pomalidomide/VHL-1/CRBN 配体等）。

linker.csv      (~682KB, 2,750 行)
    格式：每行 = 一个 Linker 结构（无靶点/活性信息）
    字段：Compound ID / Smiles / Smiles_R（含 R 基团标记）/ 物化性质 / InChIKey

不下载：
    SDF 结构文件（与 CSV 重复，结构通过 SMILES / InChIKey 传递）
    三元复合物 CSV（可选铜层备用，待后续添加）
"""
from pathlib import Path
import logging

from core.base_bronze import BaseBronze

_BASE_URL = "https://cadd.zju.edu.cn/protacdb/statics/binaryDownload"

# (dataset_key, filename, description)
_FILES = [
    ("protac",    "protac.csv",    "PROTAC 主表（化合物 × 靶蛋白 × 活性）"),
    ("warhead",   "warhead.csv",   "Warhead 弹头（化合物 × 靶蛋白 × 活性）"),
    ("e3_ligand", "e3_ligand.csv", "E3 配体（化合物 × E3 连接酶 × 活性）"),
    ("linker",    "linker.csv",    "Linker 接头（化合物 × 物化性质）"),
]


class PRORACDBBronze(BaseBronze):
    """
    PROTAC-DB 铜层：下载 4 个 CSV 文件。

    目录结构：
        raw/protacdb/{version}/
            protac.csv
            warhead.csv
            e3_ligand.csv
            linker.csv
            meta.json
    """

    def run(self, version_tag: str, force: bool = False) -> list[Path]:
        folder = self.raw_dir / "protacdb" / version_tag
        folder.mkdir(parents=True, exist_ok=True)

        meta_path = folder / "meta.json"
        meta = self._read_meta(meta_path)

        saved: list[Path] = []

        for dataset, filename, desc in _FILES:
            dest = folder / filename

            # 幂等：文件已存在且非强制模式则跳过
            if dest.exists() and not force:
                self.log.info(f"  [跳过] {filename}（已存在）")
                saved.append(dest)
                continue

            url = f"{_BASE_URL}/csv/{dataset}/{dataset}.csv"
            self.log.info(f"  下载 {filename}：{desc}")
            try:
                etag = self._download_stream(url, dest)
                meta[filename] = {
                    "url": url,
                    "etag": etag,
                    "size": dest.stat().st_size,
                    "downloaded_at": self._now_iso(),
                }
                saved.append(dest)
                self.log.info(f"  ✓ {filename}（{dest.stat().st_size:,} bytes）")
            except Exception as e:
                self.log.error(f"  ✗ {filename} 下载失败：{e}")

        self._write_meta(meta_path, meta)
        self.log.info(
            f"铜层 [PROTAC-DB] 完成：{len(saved)}/{len(_FILES)} 个文件，"
            f"路径 {folder}"
        )
        return saved
