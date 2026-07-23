"""
TPDdb 银层 Adapter

从铜层 11 个 TXT 文件中解析数据，写入 SQLite 银层数据库。

表结构：
    tpd_compounds       — 化合物基本信息（来自 *_main_table.txt）
    tpd_bioactivities   — 活性数据（来自 *_activity.txt）
    tpd_diseases        — 疾病关联（来自 TPD_Related_Diseases.txt）
    tpd_pdb_structures  — PDB 共晶结构（来自 TPD_PDB.txt）
"""
from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Generator

from core.base_silver import BaseSilver

# 主表文件 → degrader_type
_MAIN_TABLE_TYPE = {
    "MG_main_table.txt":      "MolecularGlue",
    "AUTAC_main_table.txt":   "AUTAC",
    "ATTEC_main_table.txt":   "ATTEC",
    "AUTOTAC_main_table.txt": "AUTOTAC",
    "LYTAC_main_table.txt":   "LYTAC",
    "PROTAC_main_table.txt":  "PROTAC",
}

# 活性文件 → degrader_type
_ACTIVITY_TYPE = {
    "MG_activity.txt":                 "MolecularGlue",
    "Lysosome-based_TPD_activity.txt": "Lysosome",   # 涵盖 AUTAC/ATTEC/AUTOTAC/LYTAC
    "PROTAC_activity.txt":             "PROTAC",
}

_SEMI_QUANT = {"+", "++", "+++", "++++", "-"}
_VALUE_RE = re.compile(r"^([0-9]*\.?[0-9]+(?:[eE][+-]?\d+)?)\s*([a-zA-Z%/]*)")


class TPDdbSilver(BaseSilver):
    # ------------------------------------------------------------------ #
    # 建表                                                                 #
    # ------------------------------------------------------------------ #

    def _init_tables(self):
        c = self.conn
        c.executescript("""
            CREATE TABLE IF NOT EXISTS tpd_compounds (
                tpd_id          TEXT PRIMARY KEY,
                tpd_name        TEXT,
                synonyms        TEXT,
                smiles          TEXT,
                formula         TEXT,
                degrader_type   TEXT NOT NULL,
                subtype         TEXT,
                target_symbol   TEXT,
                target_id       TEXT,
                ligase          TEXT,
                source          TEXT,
                version_tag     TEXT
            );

            CREATE INDEX IF NOT EXISTS idx_tpd_compounds_type
                ON tpd_compounds(degrader_type);
            CREATE INDEX IF NOT EXISTS idx_tpd_compounds_target
                ON tpd_compounds(target_symbol);
            CREATE INDEX IF NOT EXISTS idx_tpd_compounds_ligase
                ON tpd_compounds(ligase);

            CREATE TABLE IF NOT EXISTS tpd_bioactivities (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                tpd_id          TEXT NOT NULL,
                degrader_type   TEXT,
                activity_type   TEXT,
                target_symbols  TEXT,
                target_ids      TEXT,
                cell_line       TEXT,
                activity_raw    TEXT,
                activity_value  REAL,
                activity_unit   TEXT,
                semi_quant      TEXT,
                version_tag     TEXT,
                FOREIGN KEY (tpd_id) REFERENCES tpd_compounds(tpd_id)
            );

            CREATE INDEX IF NOT EXISTS idx_tpd_bio_tpd_id
                ON tpd_bioactivities(tpd_id);
            CREATE INDEX IF NOT EXISTS idx_tpd_bio_type
                ON tpd_bioactivities(activity_type);

            CREATE TABLE IF NOT EXISTS tpd_diseases (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                tpd_id          TEXT NOT NULL,
                disease_name    TEXT,
                icd11_code      TEXT,
                orphanet_id     TEXT,
                version_tag     TEXT,
                FOREIGN KEY (tpd_id) REFERENCES tpd_compounds(tpd_id)
            );

            CREATE INDEX IF NOT EXISTS idx_tpd_diseases_tpd_id
                ON tpd_diseases(tpd_id);
            CREATE INDEX IF NOT EXISTS idx_tpd_diseases_icd11
                ON tpd_diseases(icd11_code);

            CREATE TABLE IF NOT EXISTS tpd_pdb_structures (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                tpd_id          TEXT NOT NULL,
                pdb_id          TEXT,
                description     TEXT,
                version_tag     TEXT,
                FOREIGN KEY (tpd_id) REFERENCES tpd_compounds(tpd_id)
            );

            CREATE INDEX IF NOT EXISTS idx_tpd_pdb_tpd_id
                ON tpd_pdb_structures(tpd_id);
            CREATE INDEX IF NOT EXISTS idx_tpd_pdb_pdb_id
                ON tpd_pdb_structures(pdb_id);
        """)
        self.conn.commit()

    # ------------------------------------------------------------------ #
    # 入口                                                                 #
    # ------------------------------------------------------------------ #

    def run(self, folder: Path, version_tag: str, force: bool = False) -> dict:
        """
        folder: 铜层目录（raw/tpddb/{version_tag}/）
        返回各表插入行数统计。
        """
        if force:
            self.log.info("force=True，清空已有数据…")
            self.conn.executescript("""
                DELETE FROM tpd_pdb_structures;
                DELETE FROM tpd_diseases;
                DELETE FROM tpd_bioactivities;
                DELETE FROM tpd_compounds;
            """)
            self.conn.commit()

        stats = {
            "compounds":    self._process_main_tables(folder, version_tag),
            "bioactivities": self._process_activities(folder, version_tag),
            "diseases":     self._process_diseases(folder, version_tag),
            "pdb":          self._process_pdb(folder, version_tag),
        }
        self.log.info(
            f"银层 [TPDdb] 完成：{stats}"
        )
        return stats

    # ------------------------------------------------------------------ #
    # 主表                                                                 #
    # ------------------------------------------------------------------ #

    def _process_main_tables(self, folder: Path, version_tag: str) -> int:
        total = 0
        for filename, dtype in _MAIN_TABLE_TYPE.items():
            path = folder / filename
            if not path.exists():
                self.log.warning(f"  [跳过] {filename}（文件不存在）")
                continue

            rows = []
            for row in self._iter_tsv(path):
                tpd_id = self._clean(row.get("TPD ID") or row.get("TPDID"))
                if not tpd_id:
                    continue
                rows.append((
                    tpd_id,
                    self._clean(row.get("TPD NAME") or row.get("TPDNAME")),
                    self._clean(row.get("PubChem synonyms") or row.get("SYNONYMS")),
                    self._clean(row.get("SMILES")),
                    self._clean(row.get("Formula") or row.get("FORMULA")),
                    dtype,
                    self._clean(row.get("Subtype") or row.get("SUBTYPE")),
                    self._clean(row.get("Target Symbol") or row.get("TARGET SYMBOL")),
                    self._clean(row.get("Target ID") or row.get("TARGET ID")),
                    self._clean(row.get("Ligase") or row.get("LIGASE")),
                    self._clean(row.get("Source") or row.get("SOURCE")),
                    version_tag,
                ))

            self.conn.executemany("""
                INSERT OR REPLACE INTO tpd_compounds
                (tpd_id, tpd_name, synonyms, smiles, formula,
                 degrader_type, subtype, target_symbol, target_id,
                 ligase, source, version_tag)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
            """, rows)
            self.conn.commit()
            self.log.info(f"  {filename}: {len(rows)} 行 [{dtype}]")
            total += len(rows)
        return total

    # ------------------------------------------------------------------ #
    # 活性数据                                                             #
    # ------------------------------------------------------------------ #

    def _process_activities(self, folder: Path, version_tag: str) -> int:
        total = 0
        for filename, dtype in _ACTIVITY_TYPE.items():
            path = folder / filename
            if not path.exists():
                self.log.warning(f"  [跳过] {filename}（文件不存在）")
                continue

            rows = []
            for row in self._iter_tsv(path):
                tpd_id = self._clean(row.get("TPD ID") or row.get("TPDID"))
                if not tpd_id:
                    continue
                raw_act = self._clean(row.get("Activity") or row.get("ACTIVITY"))
                val, unit, semi = self._parse_activity(raw_act)
                rows.append((
                    tpd_id,
                    dtype,
                    self._clean(row.get("Activity Type") or row.get("ACTIVITY TYPE")),
                    self._clean(row.get("Target Symbols") or row.get("TARGET SYMBOLS")),
                    self._clean(row.get("Target IDs") or row.get("TARGET IDS")),
                    self._clean(row.get("Cell Line") or row.get("CELL LINE")),
                    raw_act,
                    val,
                    unit,
                    semi,
                    version_tag,
                ))

            self.conn.executemany("""
                INSERT INTO tpd_bioactivities
                (tpd_id, degrader_type, activity_type, target_symbols, target_ids,
                 cell_line, activity_raw, activity_value, activity_unit,
                 semi_quant, version_tag)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)
            """, rows)
            self.conn.commit()
            self.log.info(f"  {filename}: {len(rows)} 行 [{dtype}]")
            total += len(rows)
        return total

    # ------------------------------------------------------------------ #
    # 疾病关联                                                             #
    # ------------------------------------------------------------------ #

    def _process_diseases(self, folder: Path, version_tag: str) -> int:
        path = folder / "TPD_Related_Diseases.txt"
        if not path.exists():
            self.log.warning("  [跳过] TPD_Related_Diseases.txt（文件不存在）")
            return 0

        rows = []
        for row in self._iter_tsv(path):
            tpd_id = self._clean(row.get("TPD_ID") or row.get("TPD ID") or row.get("TPDID"))
            if not tpd_id:
                continue
            rows.append((
                tpd_id,
                self._clean(row.get("Disease_Names") or row.get("Disease") or row.get("DISEASE")),
                self._clean(row.get("ICD-11") or row.get("ICD11")),
                self._clean(row.get("OrphaID/Cellosaurus verified NCIt code") or row.get("Orphanet") or row.get("OrphaID")),
                version_tag,
            ))

        self.conn.executemany("""
            INSERT INTO tpd_diseases
            (tpd_id, disease_name, icd11_code, orphanet_id, version_tag)
            VALUES (?,?,?,?,?)
        """, rows)
        self.conn.commit()
        self.log.info(f"  TPD_Related_Diseases.txt: {len(rows)} 行")
        return len(rows)

    # ------------------------------------------------------------------ #
    # PDB 结构                                                             #
    # ------------------------------------------------------------------ #

    def _process_pdb(self, folder: Path, version_tag: str) -> int:
        path = folder / "TPD_PDB.txt"
        if not path.exists():
            self.log.warning("  [跳过] TPD_PDB.txt（文件不存在）")
            return 0

        rows = []
        for row in self._iter_tsv(path):
            tpd_id = self._clean(row.get("TPD_ID") or row.get("TPD ID") or row.get("TPDID"))
            if not tpd_id:
                continue
            rows.append((
                tpd_id,
                self._clean(row.get("Complex_PDB_ID") or row.get("PDB ID") or row.get("PDB")),
                self._clean(row.get("Description") or row.get("DESCRIPTION")),
                version_tag,
            ))

        self.conn.executemany("""
            INSERT INTO tpd_pdb_structures
            (tpd_id, pdb_id, description, version_tag)
            VALUES (?,?,?,?)
        """, rows)
        self.conn.commit()
        self.log.info(f"  TPD_PDB.txt: {len(rows)} 行")
        return len(rows)

    # ------------------------------------------------------------------ #
    # 辅助方法                                                             #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _iter_tsv(path: Path) -> Generator[dict, None, None]:
        """逐行读取 tab 分隔文件，忽略空行，yield dict。"""
        with path.open(encoding="utf-8", errors="replace") as f:
            reader = csv.DictReader(f, delimiter="\t")
            for row in reader:
                if any(v.strip() for v in row.values() if v):
                    yield row

    @staticmethod
    def _clean(val: str | None) -> str | None:
        """去首尾空白；'.' / '' / 'N/A' → None。"""
        if val is None:
            return None
        v = str(val).strip()
        if v in ("", ".", "N/A", "NA", "n/a", "None", "NULL"):
            return None
        return v

    @staticmethod
    def _parse_activity(raw: str | None) -> tuple[float | None, str | None, str | None]:
        """
        解析活性字段。
        返回 (numeric_value, unit, semi_quant_symbol)
        例：
            "4nM"   → (4.0, "nM", None)
            "0.3µM" → (0.3, "µM", None)
            "++"    → (None, None, "++")
            "+"     → (None, None, "+")
            None    → (None, None, None)
        """
        if raw is None:
            return None, None, None
        s = raw.strip()
        if s in _SEMI_QUANT:
            return None, None, s
        m = _VALUE_RE.match(s)
        if m:
            try:
                val = float(m.group(1))
                unit = m.group(2) or None
                return val, unit, None
            except ValueError:
                pass
        return None, None, None
