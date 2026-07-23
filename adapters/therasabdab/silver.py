"""
Thera-SAbDab 银层 Adapter

四张表：

  antibodies (id, inn_name, inn_name_lower, format, heavy_chain_isotype,
              light_chain_isotype, source_species, highest_phase, est_status,
              conditions_approved, conditions_active, target_raw, year_recommended)
      来源：TheraSAbDab_SeqStruc_OnlineDownload.csv
      意义：抗体主实体表。其他三张表通过 antibody_id 外键关联。
            inn_name_lower 支持与 ClinicalTrials interventions.name_lower 精确匹配；
            抗体 INN 名规范化程度远高于小分子，名称桥接基本不需要 PubChem 中转。

  sequences (id, antibody_id, chain_type, sequence, cdr1, cdr2, cdr3, germline_v)
      来源：HeavySequence / LightSequence 列（双特异性另有 ifbispec 列）
      意义：单抗 2 行（VH/VL），双特异性 4 行（VH/VL/VH2/VL2），纳米抗体 1 行。
            CDR 字段保留 schema 但暂为 NULL（Thera-SAbDab CSV 不含 CDR 标注）。

  targets (id, antibody_id, target_name, target_lower, uniprot_id, gene_symbol)
      来源：Target 列（双特异性用分号分隔，如 "FOLH1/GCPII/PSMA;CD3E"）
      意义：独立建表支持双特异性 1:N 靶点。target_lower 索引，uniprot_id 桥接 uniprot.db。

  structures (id, antibody_id, pdb_id, chain_codes, si_pct, has_antigen, resolution_a)
      来源：100%/99%/95-98% SI Structure 三列（格式 "7vux:HL"）
            + sabdab_summary_all.tsv 补充分辨率/抗原信息
      意义：pdb_id 桥接 pdb.db；si_pct 记录序列相似度；chain_codes 记录链标识符。
"""
import csv
import io
import logging
import re
from pathlib import Path
from typing import Optional

from core.base_silver import BaseSilver

# 靶点 → (uniprot_id, gene_symbol) 预设映射
_TARGET_UNIPROT: dict[str, tuple[Optional[str], Optional[str]]] = {
    "pd-1":         ("Q15116", "PDCD1"),
    "pdcd1":        ("Q15116", "PDCD1"),
    "pd-l1":        ("Q9NZQ7", "CD274"),
    "cd274":        ("Q9NZQ7", "CD274"),
    "ctla-4":       ("P16410", "CTLA4"),
    "ctla4":        ("P16410", "CTLA4"),
    "her2":         ("P04626", "ERBB2"),
    "erbb2":        ("P04626", "ERBB2"),
    "vegf":         ("P15692", "VEGFA"),
    "vegfa":        ("P15692", "VEGFA"),
    "vegfr2":       ("P35968", "KDR"),
    "kdr":          ("P35968", "KDR"),
    "egfr":         ("P00533", "EGFR"),
    "cd20":         ("P11836", "MS4A1"),
    "ms4a1":        ("P11836", "MS4A1"),
    "cd19":         ("P15391", "CD19"),
    "cd3":          ("P09693", "CD247"),
    "cd3e":         ("P07766", "CD3E"),
    "tnf":          ("P01375", "TNF"),
    "tnf-alpha":    ("P01375", "TNF"),
    "il-6":         ("P05231", "IL6"),
    "il6":          ("P05231", "IL6"),
    "il-6r":        ("P08887", "IL6R"),
    "il6r":         ("P08887", "IL6R"),
    "il-17a":       ("Q16552", "IL17A"),
    "il-23":        ("Q9NPF7", "IL23A"),
    "il-4r":        ("P24394", "IL4R"),
    "rankl":        ("O14788", "TNFSF11"),
    "rank-l":       ("O14788", "TNFSF11"),
    "igf-1r":       ("P08069", "IGF1R"),
    "pcsk9":        ("Q8NBP7", "PCSK9"),
    "cd38":         ("P28907", "CD38"),
    "slamf7":       ("Q9NQ25", "SLAMF7"),
    "bcma":         ("Q02223", "TNFRSF17"),
    "tnfrsf17":     ("Q02223", "TNFRSF17"),
    "cd52":         ("P31358", "CD52"),
    "il-5":         ("P05113", "IL5"),
    "tslp":         ("Q969D9", "TSLP"),
    "cgrp":         ("P06881", "CALCA"),
    "ngf":          ("P01138", "NGF"),
    "c5":           ("P01031", "C5"),
    "factor d":     ("P00746", "CFD"),
    "cfd":          ("P00746", "CFD"),
    "cd47":         ("Q08722", "CD47"),
    "tigit":        ("Q495A1", "TIGIT"),
    "lag-3":        ("P18627", "LAG3"),
    "lag3":         ("P18627", "LAG3"),
    "tim-3":        ("Q8TDQ0", "HAVCR2"),
    "folh1":        ("Q04609", "FOLH1"),
    "psma":         ("Q04609", "FOLH1"),
    "epcam":        ("P16422", "EPCAM"),
    "ccr4":         ("P51679", "CCR4"),
    "il-13":        ("P35225", "IL13"),
    "muc16":        (None, "MUC16"),
    "ca125":        (None, "MUC16"),
    "muc16/ca125":  (None, "MUC16"),
    "gd2":          (None, None),
    "rsv":          (None, None),
    "il-2":         ("P60568", "IL2"),
}


class TheraSAbDabSilver(BaseSilver):

    def _init_tables(self):
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS antibodies (
                id                   INTEGER PRIMARY KEY AUTOINCREMENT,
                inn_name             TEXT NOT NULL,
                inn_name_lower       TEXT NOT NULL,
                format               TEXT,
                heavy_chain_isotype  TEXT,
                light_chain_isotype  TEXT,
                source_species       TEXT,
                highest_phase        TEXT,
                est_status           TEXT,
                conditions_approved  TEXT,
                conditions_active    TEXT,
                target_raw           TEXT,
                year_recommended     TEXT,
                UNIQUE (inn_name_lower)
            )
        """)
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_ab_inn_lower ON antibodies (inn_name_lower)"
        )
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_ab_status ON antibodies (est_status)"
        )

        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS sequences (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                antibody_id INTEGER NOT NULL REFERENCES antibodies(id),
                chain_type  TEXT NOT NULL,
                sequence    TEXT,
                cdr1        TEXT,
                cdr2        TEXT,
                cdr3        TEXT,
                germline_v  TEXT
            )
        """)
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_seq_ab ON sequences (antibody_id)"
        )

        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS targets (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                antibody_id  INTEGER NOT NULL REFERENCES antibodies(id),
                target_name  TEXT NOT NULL,
                target_lower TEXT NOT NULL,
                uniprot_id   TEXT,
                gene_symbol  TEXT,
                UNIQUE (antibody_id, target_lower)
            )
        """)
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_tgt_lower ON targets (target_lower)"
        )
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_tgt_uniprot ON targets (uniprot_id)"
        )

        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS structures (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                antibody_id  INTEGER NOT NULL REFERENCES antibodies(id),
                pdb_id       TEXT NOT NULL,
                chain_codes  TEXT,
                si_pct       INTEGER,
                has_antigen  INTEGER,
                resolution_a REAL,
                UNIQUE (antibody_id, pdb_id)
            )
        """)
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_str_pdb ON structures (pdb_id)"
        )
        self.conn.commit()

    def run(self, file_paths: list[Path], version_tag: str, force: bool = False):
        if force:
            self.log.info("银层 [TheraSAbDab] force=True，清空已有数据...")
            for tbl in ("structures", "targets", "sequences", "antibodies"):
                self.conn.execute(f"DELETE FROM {tbl}")
            self.conn.commit()

        cnt = self.conn.execute("SELECT COUNT(*) FROM antibodies").fetchone()[0]
        if cnt > 0 and not force:
            self.log.info(
                f"银层 [TheraSAbDab] 已有 {cnt:,} 条 antibodies，跳过（--force 重建）"
            )
            return

        file_map = {p.name: p for p in file_paths}

        main_path = file_map.get("TheraSAbDab_SeqStruc_OnlineDownload.csv")
        if not main_path:
            self.log.error("银层 [TheraSAbDab] 未找到主 CSV，终止。")
            return
        self._load_main(main_path)

        sabdab_path = file_map.get("sabdab_summary_all.tsv")
        if sabdab_path:
            self._enrich_structures(sabdab_path)
        else:
            self.log.warning("银层 [TheraSAbDab] 未找到 sabdab_summary_all.tsv")

        n_ab  = self.conn.execute("SELECT COUNT(*) FROM antibodies").fetchone()[0]
        n_seq = self.conn.execute("SELECT COUNT(*) FROM sequences").fetchone()[0]
        n_tgt = self.conn.execute("SELECT COUNT(*) FROM targets").fetchone()[0]
        n_str = self.conn.execute("SELECT COUNT(*) FROM structures").fetchone()[0]
        self.log.info(
            f"银层 [TheraSAbDab] 完成："
            f"antibodies={n_ab:,}, sequences={n_seq:,}, "
            f"targets={n_tgt:,}, structures={n_str:,}"
        )

    # ------------------------------------------------------------------ #

    def _load_main(self, path: Path):
        self.log.info(f"银层 [TheraSAbDab] 解析 {path.name}...")
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        reader = csv.DictReader(io.StringIO(text))
        self.log.info(f"  列：{reader.fieldnames}")

        ab_rows:   list[tuple] = []
        seq_cache: list[dict]  = []
        tgt_cache: list[dict]  = []
        str_cache: list[dict]  = []

        for row in reader:
            inn = (row.get("Therapeutic") or "").strip()
            if not inn or inn.lower() in ("nan", "n/a", ""):
                continue
            inn_lower = inn.lower()

            fmt      = (row.get("Format") or "").strip()
            hiso     = (row.get("CH1 Isotype") or "").strip()
            liso     = (row.get("VD LC") or "").strip()
            genetics = (row.get("Genetics (Bispecifics delimited with semicolon)") or "").strip()
            source   = self._parse_source(genetics)
            phase    = (row.get("Highest_Clin_Trial (Feb '25)") or "").strip()
            status   = (row.get("Est. Status") or "").strip()
            cond_a   = (row.get("Conditions Approved") or "").strip()
            cond_c   = (row.get("Conditions Active") or "").strip()
            target   = (row.get("Target") or "").strip()
            year_r   = (row.get("Year Recommended") or "").strip()

            ab_rows.append((
                inn, inn_lower,
                fmt or None, hiso or None, liso or None, source,
                phase or None, status or None,
                cond_a or None, cond_c or None,
                target or None, year_r or None,
            ))
            seq_cache.append({
                "inn": inn_lower,
                "vh":  (row.get("HeavySequence") or "").strip(),
                "vl":  (row.get("LightSequence") or "").strip(),
                "vh2": (row.get("HeavySequence(ifbispec)") or "").strip(),
                "vl2": (row.get("LightSequence(ifbispec)") or "").strip(),
            })
            tgt_cache.append({"inn": inn_lower, "target_raw": target})
            str_cache.append({
                "inn": inn_lower,
                "p100": row.get("100% SI Structure") or "",
                "p99":  row.get("99% SI Structure") or "",
                "p95":  row.get("95-98% SI Structure") or "",
            })

        self.conn.executemany(
            """INSERT OR IGNORE INTO antibodies
               (inn_name, inn_name_lower, format, heavy_chain_isotype,
                light_chain_isotype, source_species, highest_phase, est_status,
                conditions_approved, conditions_active, target_raw, year_recommended)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            ab_rows,
        )
        self.conn.commit()
        self.log.info(f"  antibodies 插入 {len(ab_rows)} 行")

        id_map: dict[str, int] = dict(
            self.conn.execute("SELECT inn_name_lower, id FROM antibodies")
        )

        # sequences
        seq_batch: list[tuple] = []
        for r in seq_cache:
            ab_id = id_map.get(r["inn"])
            if ab_id is None:
                continue
            for chain, seq in [("VH", r["vh"]), ("VL", r["vl"]),
                                ("VH2", r["vh2"]), ("VL2", r["vl2"])]:
                if seq and seq.lower() not in ("na", "nan", "none", ""):
                    seq_batch.append((ab_id, chain, seq, None, None, None, None))
        self.conn.executemany(
            "INSERT INTO sequences (antibody_id, chain_type, sequence, cdr1, cdr2, cdr3, germline_v) VALUES (?,?,?,?,?,?,?)",
            seq_batch,
        )
        self.conn.commit()
        self.log.info(f"  sequences 插入 {len(seq_batch)} 行")

        # targets
        tgt_batch: list[tuple] = []
        for r in tgt_cache:
            ab_id = id_map.get(r["inn"])
            if ab_id is None:
                continue
            for tname in self._split_targets(r["target_raw"]):
                tl = tname.lower().strip()
                uniprot, gene = _TARGET_UNIPROT.get(tl, (None, None))
                tgt_batch.append((ab_id, tname.strip(), tl, uniprot, gene))
        self.conn.executemany(
            "INSERT OR IGNORE INTO targets (antibody_id, target_name, target_lower, uniprot_id, gene_symbol) VALUES (?,?,?,?,?)",
            tgt_batch,
        )
        self.conn.commit()
        self.log.info(f"  targets 插入 {len(tgt_batch)} 行")

        # structures
        str_batch: list[tuple] = []
        for r in str_cache:
            ab_id = id_map.get(r["inn"])
            if ab_id is None:
                continue
            for si_pct, raw in [(100, r["p100"]), (99, r["p99"]), (95, r["p95"])]:
                for pdb_id, chains in self._parse_pdb_field(raw):
                    str_batch.append((ab_id, pdb_id, chains, si_pct, None, None))
        self.conn.executemany(
            "INSERT OR IGNORE INTO structures (antibody_id, pdb_id, chain_codes, si_pct, has_antigen, resolution_a) VALUES (?,?,?,?,?,?)",
            str_batch,
        )
        self.conn.commit()
        self.log.info(f"  structures（初始）插入 {len(str_batch)} 行")

    def _enrich_structures(self, path: Path):
        self.log.info(f"银层 [TheraSAbDab] 补全结构元数据（{path.name}）...")
        known: set[str] = set(
            r[0] for r in self.conn.execute("SELECT DISTINCT pdb_id FROM structures")
        )
        updated = 0
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            reader = csv.DictReader(f, delimiter="\t")
            for row in reader:
                pdb = (row.get("pdb") or row.get("PDB") or "").strip().upper()
                if not pdb or pdb not in known:
                    continue
                try:
                    res = float(row.get("resolution") or "")
                except (ValueError, TypeError):
                    res = None
                ag = (row.get("antigen_chain") or "").strip()
                has_ag = 1 if ag and ag.upper() != "NA" else 0
                self.conn.execute(
                    "UPDATE structures SET resolution_a=?, has_antigen=? WHERE pdb_id=? AND resolution_a IS NULL",
                    (res, has_ag, pdb),
                )
                updated += 1
        self.conn.commit()
        self.log.info(f"  structures 元数据更新：{updated:,} 行")

    @staticmethod
    def _parse_source(genetics: str) -> Optional[str]:
        if not genetics:
            return None
        first = genetics.split(";")[0].strip().lower()
        mapping = {
            "human": "Human", "humanised": "Humanised", "humanized": "Humanised",
            "chimeric": "Chimeric", "murine": "Murine", "mouse": "Murine",
        }
        return mapping.get(first)

    @staticmethod
    def _split_targets(raw: str) -> list[str]:
        if not raw or raw.strip().lower() in ("nan", "n/a", "na", ""):
            return []
        return [p.strip() for p in raw.split(";") if p.strip()]

    @staticmethod
    def _parse_pdb_field(raw: str) -> list[tuple[str, str]]:
        """解析 PDB 字段，格式：'7vux:HL' 或多条空格/逗号/分号分隔。"""
        if not raw or raw.strip().lower() in ("none", "nan", "na", ""):
            return []
        results = []
        for entry in re.split(r"[\s,;|]+", raw.strip()):
            entry = entry.strip()
            if not entry or entry.lower() in ("none", "nan", "na"):
                continue
            if ":" in entry:
                pdb_part, chains = entry.split(":", 1)
            else:
                pdb_part, chains = entry, ""
            pdb_id = pdb_part.strip().upper()
            if len(pdb_id) == 4 and re.match(r"^[A-Z0-9]{4}$", pdb_id):
                results.append((pdb_id, chains.strip()))
        return results
