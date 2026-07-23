"""
DRAMP 3.0 银层 Adapter

从铜层 TXT 文件解析 3 张表：
    dramp_sequences  — 通用 AMP 主表（序列 + 活性 + 结构注释）
    dramp_patents    — 专利 AMP（专利号 + 序列）
    dramp_stability  — 稳定性数据（半衰期）

数据来源：DRAMP 3.0，CPU Bio-informatics Group，南京药科大学
"""
from __future__ import annotations

import csv
from pathlib import Path

from core.base_silver import BaseSilver


class DRAMPSilver(BaseSilver):

    def _init_tables(self):
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS dramp_sequences (
                dramp_id            TEXT PRIMARY KEY,
                sequence            TEXT,
                length              INTEGER,
                name                TEXT,
                uniprot             TEXT,
                family              TEXT,
                gene                TEXT,
                source              TEXT,
                activity            TEXT,
                pdb_id              TEXT,
                hemolytic_activity  TEXT,
                linear_cyclic       TEXT,
                cytotoxicity        TEXT,
                pubmed_id           TEXT,
                version_tag         TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_dramp_seq_len
                ON dramp_sequences(length);
            CREATE INDEX IF NOT EXISTS idx_dramp_seq_activity
                ON dramp_sequences(activity);

            CREATE TABLE IF NOT EXISTS dramp_patents (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                dramp_id        TEXT NOT NULL,
                sequence        TEXT,
                length          INTEGER,
                name            TEXT,
                source          TEXT,
                activity        TEXT,
                patent_no       TEXT,
                patent_type     TEXT,
                pub_date        TEXT,
                title           TEXT,
                version_tag     TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_dramp_pat_id
                ON dramp_patents(dramp_id);
            CREATE INDEX IF NOT EXISTS idx_dramp_pat_no
                ON dramp_patents(patent_no);

            CREATE TABLE IF NOT EXISTS dramp_stability (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                dramp_id        TEXT NOT NULL,
                sequence        TEXT,
                name            TEXT,
                half_life       TEXT,
                stab_type       TEXT,
                assay           TEXT,
                activity        TEXT,
                version_tag     TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_dramp_stab_id
                ON dramp_stability(dramp_id);
        """)
        self.conn.commit()

    # ------------------------------------------------------------------ #
    # 入口                                                                 #
    # ------------------------------------------------------------------ #

    def run(self, folder: Path, version_tag: str, force: bool = False) -> dict:
        if force:
            self.conn.executescript("""
                DELETE FROM dramp_stability;
                DELETE FROM dramp_patents;
                DELETE FROM dramp_sequences;
            """)
            self.conn.commit()

        n_seq   = self._process_general(folder / "general_amps.txt", version_tag)
        n_pat   = self._process_patents(folder / "patent_amps.txt", version_tag)
        n_stab  = self._process_stability(folder / "stability_amps.txt", version_tag)

        stats = {"sequences": n_seq, "patents": n_pat, "stability": n_stab}
        self.log.info(f"银层 [DRAMP] 完成：{stats}")
        return stats

    # ------------------------------------------------------------------ #
    # general_amps.txt                                                     #
    # ------------------------------------------------------------------ #

    def _process_general(self, path: Path, version_tag: str) -> int:
        if not path.exists():
            self.log.warning(f"  ✗ 文件不存在：{path}")
            return 0

        rows: list[tuple] = []
        for row in self._iter_tsv(path):
            dramp_id = self._clean(row.get("DRAMP_ID"))
            if not dramp_id:
                continue
            length_raw = self._clean(row.get("Sequence_Length"))
            rows.append((
                dramp_id,
                self._clean(row.get("Sequence")),
                int(length_raw) if length_raw and length_raw.isdigit() else None,
                self._clean(row.get("Name")),
                self._clean(row.get("Swiss_Prot_Entry")),
                self._clean(row.get("Family")),
                self._clean(row.get("Gene")),
                self._clean(row.get("Source")),
                self._clean(row.get("Activity")),
                self._clean(row.get("PDB_ID")),
                self._clean(row.get("Hemolytic_activity")),
                self._clean(row.get("Linear/Cyclic/Branched")),
                self._clean(row.get("Cytotoxicity")),
                self._clean(row.get("Pubmed_ID")),
                version_tag,
            ))

        self.conn.executemany("""
            INSERT OR REPLACE INTO dramp_sequences
            (dramp_id, sequence, length, name, uniprot, family, gene, source,
             activity, pdb_id, hemolytic_activity, linear_cyclic, cytotoxicity,
             pubmed_id, version_tag)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, rows)
        self.conn.commit()
        self.log.info(f"  general_amps.txt：{len(rows)} 条序列")
        return len(rows)

    # ------------------------------------------------------------------ #
    # patent_amps.txt                                                      #
    # ------------------------------------------------------------------ #

    def _process_patents(self, path: Path, version_tag: str) -> int:
        if not path.exists():
            self.log.warning(f"  ✗ 文件不存在：{path}")
            return 0

        rows: list[tuple] = []
        for row in self._iter_tsv(path):
            dramp_id = self._clean(row.get("DRAMP_ID"))
            if not dramp_id:
                continue
            length_raw = self._clean(row.get("Sequence_Length"))
            rows.append((
                dramp_id,
                self._clean(row.get("Sequence")),
                int(length_raw) if length_raw and length_raw.isdigit() else None,
                self._clean(row.get("Name")),
                self._clean(row.get("Source")),
                self._clean(row.get("Activity")),
                self._clean(row.get("Patent_No")),
                self._clean(row.get("Patent_Type")),
                self._clean(row.get("Publication_Date")),
                self._clean(row.get("Patent_Title")),
                version_tag,
            ))

        self.conn.executemany("""
            INSERT INTO dramp_patents
            (dramp_id, sequence, length, name, source, activity,
             patent_no, patent_type, pub_date, title, version_tag)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)
        """, rows)
        self.conn.commit()
        self.log.info(f"  patent_amps.txt：{len(rows)} 条专利记录")
        return len(rows)

    # ------------------------------------------------------------------ #
    # stability_amps.txt                                                   #
    # ------------------------------------------------------------------ #

    def _process_stability(self, path: Path, version_tag: str) -> int:
        if not path.exists():
            self.log.warning(f"  ✗ 文件不存在：{path}")
            return 0

        rows: list[tuple] = []
        for row in self._iter_tsv(path):
            dramp_id = self._clean(row.get("DRAMP_ID"))
            if not dramp_id:
                continue
            rows.append((
                dramp_id,
                self._clean(row.get("Sequence")),
                self._clean(row.get("Name")),
                self._clean(row.get("half_life")),
                self._clean(row.get("Type")),
                self._clean(row.get("Assay")),
                self._clean(row.get("Activity")),
                version_tag,
            ))

        self.conn.executemany("""
            INSERT INTO dramp_stability
            (dramp_id, sequence, name, half_life, stab_type, assay, activity, version_tag)
            VALUES (?,?,?,?,?,?,?,?)
        """, rows)
        self.conn.commit()
        self.log.info(f"  stability_amps.txt：{len(rows)} 条稳定性记录")
        return len(rows)

    # ------------------------------------------------------------------ #
    # 辅助方法                                                             #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _iter_tsv(path: Path):
        with path.open(encoding="utf-8", errors="replace") as f:
            reader = csv.DictReader(f, delimiter="\t")
            for row in reader:
                # strip quotes from keys (stability file wraps headers in quotes)
                yield {k.strip('"').strip(): v for k, v in row.items()}

    @staticmethod
    def _clean(val) -> str | None:
        if val is None:
            return None
        v = str(val).strip().strip('"')
        return None if v in ("", ".", "N/A", "NA", "n/a", "None", "NULL", "-",
                              "Not found", "No entry found", "Not metioned clearly",
                              "Not mentioned clearly") else v
