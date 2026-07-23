"""
CovBinderInPDB 银层 Adapter

从铜层 CSV 解析 3 张表：
    cov_structures   — PDB 共价结合结构索引
    cov_modifications — 共价修饰事件（残基 + 弹头类型）
    cov_binders      — 共价小分子化学实体

数据来自论文：
    Zhang X. et al., J. Chem. Inf. Model. 2022
    7,375 条记录，2,189 个独特小分子，3,555 个 PDB 结构
    9 类靶点残基：Cys > Lys > Ser > Tyr > Asp/Glu/His/Met/Thr
"""
from __future__ import annotations

import csv
import logging
from pathlib import Path
from typing import Generator

from core.base_silver import BaseSilver


class CovBinderInPDBSilver(BaseSilver):
    # ------------------------------------------------------------------ #
    # 建表                                                                 #
    # ------------------------------------------------------------------ #

    def _init_tables(self):
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS cov_structures (
                pdb_id          TEXT PRIMARY KEY,
                resolution_a    REAL,
                method          TEXT,
                version_tag     TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_covstr_pdb
                ON cov_structures(pdb_id);

            CREATE TABLE IF NOT EXISTS cov_modifications (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                pdb_id          TEXT NOT NULL,
                chain_id        TEXT,
                target_uniprot  TEXT,
                target_gene     TEXT,
                residue_type    TEXT,
                residue_number  TEXT,
                ccd_code        TEXT,
                warhead_class   TEXT,
                modification_type TEXT,
                version_tag     TEXT,
                FOREIGN KEY (pdb_id) REFERENCES cov_structures(pdb_id)
            );
            CREATE INDEX IF NOT EXISTS idx_covmod_pdb
                ON cov_modifications(pdb_id);
            CREATE INDEX IF NOT EXISTS idx_covmod_uniprot
                ON cov_modifications(target_uniprot);
            CREATE INDEX IF NOT EXISTS idx_covmod_residue
                ON cov_modifications(residue_type);
            CREATE INDEX IF NOT EXISTS idx_covmod_ccd
                ON cov_modifications(ccd_code);

            CREATE TABLE IF NOT EXISTS cov_binders (
                ccd_code        TEXT PRIMARY KEY,
                name            TEXT,
                smiles          TEXT,
                inchikey        TEXT,
                reactive_group  TEXT,
                mechanism       TEXT,
                version_tag     TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_covbind_inchikey
                ON cov_binders(inchikey);
            CREATE INDEX IF NOT EXISTS idx_covbind_reactive
                ON cov_binders(reactive_group);
        """)
        self.conn.commit()

    # ------------------------------------------------------------------ #
    # 入口                                                                 #
    # ------------------------------------------------------------------ #

    def run(self, folder: Path, version_tag: str, force: bool = False) -> dict:
        if force:
            self.conn.executescript("""
                DELETE FROM cov_modifications;
                DELETE FROM cov_structures;
                DELETE FROM cov_binders;
            """)
            self.conn.commit()

        # 找主数据 CSV（文件名可能不同）
        csv_path = self._find_main_csv(folder)
        if csv_path is None:
            self.log.error(f"  ✗ 在 {folder} 找不到主数据 CSV 文件")
            return {"structures": 0, "modifications": 0, "binders": 0}

        self.log.info(f"  使用数据文件：{csv_path.name}")

        # 先打印列名供调试
        with csv_path.open(encoding="utf-8", errors="replace") as f:
            header = f.readline().strip()
        self.log.info(f"  列名（前200字符）：{header[:200]}")

        n_mods, n_str, n_bind = self._process_main_csv(csv_path, version_tag)

        stats = {
            "structures":   n_str,
            "modifications": n_mods,
            "binders":      n_bind,
        }
        self.log.info(f"银层 [CovBinderInPDB] 完成：{stats}")
        return stats

    # ------------------------------------------------------------------ #
    # 主 CSV 解析                                                          #
    # ------------------------------------------------------------------ #

    def _find_main_csv(self, folder: Path) -> Path | None:
        """在铜层目录里找主数据 CSV。优先级：包含 'all' 的 > 最大文件。"""
        csvs = list(folder.glob("*.csv"))
        if not csvs:
            return None
        for c in csvs:
            if "all" in c.name.lower() or "data" in c.name.lower():
                return c
        return max(csvs, key=lambda p: p.stat().st_size)

    def _process_main_csv(
        self, path: Path, version_tag: str
    ) -> tuple[int, int, int]:
        """
        解析主 CSV，填充三张表。

        实际列名（CovBinderInPDB_2022Q4_AllRecords.csv）：
            record_id, full_residue_name, pdb_id, chain_id, res_num,
            binder_type, warhead_name, binder_id, binder_chain_id,
            binder_num, binder_id_in_adduct, binder_smiles, adduct_smiles,
            unp_accessionid, unp_resnum, drugbank_id, BindingDB_react_id,
            doi, note
        """
        structs: dict[str, dict] = {}    # pdb_id → row
        binders: dict[str, dict] = {}    # binder_id → row
        mod_rows: list[tuple] = []

        for row in self._iter_csv(path):
            pdb_id = self._clean(row.get("pdb_id"))
            if not pdb_id:
                continue
            pdb_id = pdb_id.upper()

            chain_id        = self._clean(row.get("chain_id"))
            target_uniprot  = self._clean(row.get("unp_accessionid"))
            target_gene     = None   # 文件中无 gene symbol 字段
            residue_type    = self._clean(row.get("full_residue_name"))
            residue_number  = self._clean(row.get("res_num") or row.get("unp_resnum"))
            ccd_code        = self._clean(row.get("binder_id_in_adduct"))   # 3-letter CCD
            smiles          = self._clean(row.get("binder_smiles"))
            inchikey        = None   # 文件中无 InChIKey 字段
            warhead_class   = self._clean(row.get("warhead_name"))
            modification_type = self._clean(row.get("binder_type"))        # "inhibitor" 等
            binder_id       = self._clean(row.get("binder_id"))            # CB0000001 等
            reactive_group  = self._clean(row.get("warhead_name"))
            mechanism       = self._clean(row.get("binder_type"))

            # 结构表（去重，文件中无 resolution 字段，留 NULL）
            if pdb_id not in structs:
                structs[pdb_id] = {
                    "pdb_id": pdb_id,
                    "resolution_a": None,
                    "method": None,
                    "version_tag": version_tag,
                }

            # 配体表（以 binder_id 去重，如 CB0000001）
            binder_key = binder_id or ccd_code or smiles
            if binder_key and binder_key not in binders:
                binders[binder_key] = {
                    "ccd_code": ccd_code or binder_key,
                    "name": binder_id,   # binder_id 形如 CB0000001，无人类可读名
                    "smiles": smiles,
                    "inchikey": inchikey,
                    "reactive_group": reactive_group,
                    "mechanism": mechanism,
                    "version_tag": version_tag,
                }

            # 修饰事件表（全量）
            mod_rows.append((
                pdb_id, chain_id, target_uniprot, target_gene,
                residue_type, residue_number,
                ccd_code, warhead_class, modification_type,
                version_tag,
            ))

        # 写入
        self.conn.executemany("""
            INSERT OR REPLACE INTO cov_structures
            (pdb_id, resolution_a, method, version_tag)
            VALUES (:pdb_id, :resolution_a, :method, :version_tag)
        """, structs.values())

        self.conn.executemany("""
            INSERT OR REPLACE INTO cov_binders
            (ccd_code, name, smiles, inchikey, reactive_group, mechanism, version_tag)
            VALUES (:ccd_code, :name, :smiles, :inchikey, :reactive_group, :mechanism, :version_tag)
        """, binders.values())

        self.conn.executemany("""
            INSERT INTO cov_modifications
            (pdb_id, chain_id, target_uniprot, target_gene,
             residue_type, residue_number, ccd_code,
             warhead_class, modification_type, version_tag)
            VALUES (?,?,?,?,?,?,?,?,?,?)
        """, mod_rows)

        self.conn.commit()

        self.log.info(
            f"  {path.name}: {len(mod_rows)} 修饰事件 / "
            f"{len(structs)} 结构 / {len(binders)} 配体"
        )
        return len(mod_rows), len(structs), len(binders)

    # ------------------------------------------------------------------ #
    # 辅助方法                                                             #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _iter_csv(path: Path) -> Generator[dict, None, None]:
        with path.open(encoding="utf-8", errors="replace") as f:
            reader = csv.DictReader(f)
            for row in reader:
                if any(v and v.strip() for v in row.values()):
                    yield row

    @staticmethod
    def _clean(val) -> str | None:
        if val is None:
            return None
        v = str(val).strip()
        return None if v in ("", ".", "N/A", "NA", "n/a", "None", "NULL", "-") else v

    @staticmethod
    def _to_float(val) -> float | None:
        if val is None:
            return None
        try:
            return float(str(val).strip())
        except (ValueError, AttributeError):
            return None
