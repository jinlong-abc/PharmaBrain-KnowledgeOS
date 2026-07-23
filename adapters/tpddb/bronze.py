"""
TPDdb 铜层 Adapter

TPDdb（idrblab 课题组，NAR 2026）：覆盖 6 种靶向蛋白降解模态的综合数据库。
PROTAC-DB 是 PROTAC 专深库；TPDdb 是降解剂宽度库，核心增量是：
    分子胶（Molecular Glue，~6,000 条）— CRBN/RBX1 等 E3，无 Linker 三元结构
    LYTAC（~325 条）— 靶向溶酶体降解，靶向胞外蛋白
    ATTEC（~171 条）— 自噬靶向嵌合体，靶向蛋白聚集体
    AUTAC（~24 条）/ AUTOTAC（~30 条）— 自噬降解剂
    PROTAC（重叠已在 PROTAC-DB）— 保留以维持数据完整性

数据来源：https://tpddb.idrblab.net/download
直接 download：tab 分隔 .txt 文件，无需协议点击（与 ADCdb/PROTAC-DB 不同）

===========================================================================
下载内容
===========================================================================

主表（化合物信息）：
    MG_main_table.txt       (~1.7MB, 6005 行)  分子胶
    AUTAC_main_table.txt    (~6KB,   23 行)    AUTAC
    ATTEC_main_table.txt    (~48KB,  170 行)   ATTEC
    AUTOTAC_main_table.txt  (~8KB,   29 行)    AUTOTAC
    LYTAC_main_table.txt    (~74KB,  324 行)   LYTAC
    PROTAC_main_table.txt   (~6.9MB, ~22K 行)  PROTAC（与 PROTAC-DB 部分重叠）

    字段：TPD ID / TPD NAME / PubChem synonyms / SMILES / [Subtype（仅MG）] /
          Formula / Target Symbol / Target ID / Ligase / Source

活性数据：
    MG_activity.txt                   (~120KB)  分子胶活性
    Lysosome-based_TPD_activity.txt   (~26KB)   AUTAC/ATTEC/AUTOTAC/LYTAC 活性
    PROTAC_activity.txt               (~1MB)    PROTAC 活性

    字段：TPD ID / Activity Type / Target Symbols / Target IDs / Cell Line / Activity

关联信息：
    TPD_Related_Diseases.txt  (~6.9MB) 疾病关联（ICD-11 / Orphanet）
    TPD_PDB.txt               (~3KB)   PDB 共晶结构

字段说明（Activity）：
    Activity Type: DC50 / Dmax / Cell viability_1/2/3 / IC50 / Kd / ...
    Activity: 可能是数值（"4nM"）或半定量（"+" / "++" / "+++" / "++++"）
"""
from pathlib import Path
import logging

from core.base_bronze import BaseBronze

_BASE_URL = "https://tpddb.idrblab.net/sites/files/tpd_download"

# (filename, description)
_FILES = [
    # 主表
    ("MG_main_table.txt",              "分子胶主表"),
    ("AUTAC_main_table.txt",           "AUTAC 主表"),
    ("ATTEC_main_table.txt",           "ATTEC 主表"),
    ("AUTOTAC_main_table.txt",         "AUTOTAC 主表"),
    ("LYTAC_main_table.txt",           "LYTAC 主表"),
    ("PROTAC_main_table.txt",          "PROTAC 主表（与 PROTAC-DB 部分重叠）"),
    # 活性
    ("MG_activity.txt",                "分子胶活性数据"),
    ("Lysosome-based_TPD_activity.txt","溶酶体途径活性数据（AUTAC/ATTEC/AUTOTAC/LYTAC）"),
    ("PROTAC_activity.txt",            "PROTAC 活性数据"),
    # 关联
    ("TPD_Related_Diseases.txt",       "疾病关联（ICD-11 / Orphanet）"),
    ("TPD_PDB.txt",                    "PDB 共晶结构索引"),
]

# 文件名 → 降解剂类型
_FILE_TO_TYPE = {
    "MG_main_table.txt":     "MolecularGlue",
    "AUTAC_main_table.txt":  "AUTAC",
    "ATTEC_main_table.txt":  "ATTEC",
    "AUTOTAC_main_table.txt":"AUTOTAC",
    "LYTAC_main_table.txt":  "LYTAC",
    "PROTAC_main_table.txt": "PROTAC",
}


class TPDdbBronze(BaseBronze):
    """
    TPDdb 铜层：下载 11 个 TXT 文件。

    目录结构：
        raw/tpddb/{version}/
            MG_main_table.txt
            AUTAC_main_table.txt
            ATTEC_main_table.txt
            AUTOTAC_main_table.txt
            LYTAC_main_table.txt
            PROTAC_main_table.txt
            MG_activity.txt
            Lysosome-based_TPD_activity.txt
            PROTAC_activity.txt
            TPD_Related_Diseases.txt
            TPD_PDB.txt
            meta.json
    """

    def run(self, version_tag: str, force: bool = False) -> list[Path]:
        folder = self.raw_dir / "tpddb" / version_tag
        folder.mkdir(parents=True, exist_ok=True)

        meta_path = folder / "meta.json"
        meta = self._read_meta(meta_path)
        saved: list[Path] = []

        for filename, desc in _FILES:
            dest = folder / filename
            if dest.exists() and not force:
                self.log.info(f"  [跳过] {filename}（已存在）")
                saved.append(dest)
                continue

            url = f"{_BASE_URL}/{filename}"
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
            f"铜层 [TPDdb] 完成：{len(saved)}/{len(_FILES)} 个文件，路径 {folder}"
        )
        return saved
