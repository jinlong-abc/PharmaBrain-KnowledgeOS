"""
PROTAC-DB 3.0 银层 Adapter

六张表：protacs / protac_bioactivities /
        warheads / warhead_bioactivities /
        e3_ligands / linkers

===========================================================================
数据结构说明
===========================================================================

protac.csv 是"宽格式"（wide format）：
    每行 = 一个 PROTAC compound × 一个靶蛋白 × 一批活性值
    同一 Compound ID + InChIKey 可有多行（targeting 不同蛋白）
    → 解析策略：
        ① 按 InChIKey 去重 → protacs 表（唯一化合物）
        ② 保留每行 → protac_bioactivities 表（化合物-靶点-活性三元组）

warhead.csv / e3_ligand.csv 结构相同：
    每行 = 化合物 × 靶蛋白 × 活性值
    → 同样拆分为：warheads/e3_ligands（唯一化合物）+ *_bioactivities（活性）

linker.csv 没有靶点/活性数据，直接 1:1 建表。

===========================================================================
表设计
===========================================================================

protacs（PROTAC 唯一化合物表）：
    protac_id       : PROTAC-DB 内部 ID
    name            : 化合物名称
    smiles          : 规范 SMILES
    inchikey        : InChIKey（跨库结构桥接键）
    inchi           : InChI
    mw              : 分子量（Da）
    xlogp3          : 亲脂性
    tpsa            : 拓扑极性表面积（Ų）
    hba             : 氢键受体数
    hbd             : 氢键供体数
    rotatable_bonds : 可旋转键数
    heavy_atoms     : 重原子数
    ring_count      : 环数
    formula         : 分子式

protac_bioactivities（PROTAC 活性表）：
    protac_id       : FK → protacs.protac_id
    uniprot_id      : 靶蛋白 UniProt ID
    target_name     : 靶蛋白名称
    e3_ligase       : E3 连接酶名称
    pdb_id          : 三元复合物 PDB（若有）
    dc50_nm         : DC50（半数降解浓度，nM）— PROTAC 特有
    dmax_pct        : Dmax（最大降解率，%）— PROTAC 特有
    ic50_target_nm  : PROTAC 对靶蛋白的 IC50
    ec50_target_nm  : PROTAC 对靶蛋白的 EC50
    kd_target_nm    : PROTAC 对靶蛋白的 Kd
    ic50_e3_nm      : PROTAC 对 E3 的 IC50
    kd_e3_nm        : PROTAC 对 E3 的 Kd
    ic50_cellular_nm: 细胞水平 IC50
    ec50_cellular_nm: 细胞水平 EC50
    pampa_papp      : PAMPA 透膜性（nm/s）
    caco2_a2b_papp  : Caco-2 A→B 透膜性（nm/s）
    article_doi     : 文献 DOI

warheads（Warhead 弹头唯一化合物表）：
    warhead_id, name, smiles, inchikey, inchi, mw, formula,
    pubchem_cid, chembl_id, bindingdb_id

warhead_bioactivities（Warhead 活性）：
    warhead_id, uniprot_id, target_name,
    ic50_nm, ec50_nm, kd_nm, ki_nm, article_doi

e3_ligands（E3 配体唯一化合物表）：
    e3_id, name, smiles, inchikey, inchi, mw, formula,
    pubchem_cid, chembl_id, bindingdb_id

e3_ligand_bioactivities（E3 配体活性）：
    e3_id, uniprot_id, target_name,
    ic50_nm, ec50_nm, kd_nm, ki_nm, article_doi

linkers（Linker 接头）：
    linker_id, smiles, smiles_r, inchikey, inchi, mw, xlogp3, tpsa, formula

===========================================================================
跨库索引映射
===========================================================================

    protacs.inchikey → chembl.db compounds.standard_inchi_key
    protacs.inchikey → pubchem.db compounds.inchikey
    protacs.inchikey → unichem.db xrefs（→ 全库 ID 桥接）
    protac_bioactivities.uniprot_id → uniprot.db proteins.accession
    warheads.chembl_id → chembl.db compounds.chembl_id
    warheads.pubchem_cid → pubchem.db compounds.cid
    e3_ligands.uniprot_id（via bioactivities）→ uniprot.db proteins
    e3_bioactivities target → CRBN(Q96SW2) / VHL(P40337) / MDM2(Q00987) 等
"""
import csv
import io
import logging
from pathlib import Path
from typing import Optional

from core.base_silver import BaseSilver


class PRORACDBSilver(BaseSilver):

    def _init_tables(self):
        c = self.conn

        c.execute("""
            CREATE TABLE IF NOT EXISTS protacs (
                protac_id       INTEGER PRIMARY KEY,
                name            TEXT,
                smiles          TEXT,
                inchikey        TEXT,
                inchi           TEXT,
                mw              REAL,
                xlogp3          REAL,
                tpsa            REAL,
                hba             INTEGER,
                hbd             INTEGER,
                rotatable_bonds INTEGER,
                heavy_atoms     INTEGER,
                ring_count      INTEGER,
                formula         TEXT,
                source_file     TEXT
            )
        """)

        c.execute("""
            CREATE TABLE IF NOT EXISTS protac_bioactivities (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                protac_id       INTEGER NOT NULL,
                uniprot_id      TEXT,
                target_name     TEXT,
                e3_ligase       TEXT,
                pdb_id          TEXT,
                dc50_nm         REAL,
                dmax_pct        REAL,
                ic50_target_nm  REAL,
                ec50_target_nm  REAL,
                kd_target_nm    REAL,
                ic50_e3_nm      REAL,
                kd_e3_nm        REAL,
                ic50_cellular_nm REAL,
                ec50_cellular_nm REAL,
                pampa_papp      REAL,
                caco2_a2b_papp  REAL,
                article_doi     TEXT,
                source_file     TEXT
            )
        """)

        c.execute("""
            CREATE TABLE IF NOT EXISTS warheads (
                warhead_id      INTEGER PRIMARY KEY,
                name            TEXT,
                smiles          TEXT,
                inchikey        TEXT,
                inchi           TEXT,
                mw              REAL,
                formula         TEXT,
                pubchem_cid     TEXT,
                chembl_id       TEXT,
                bindingdb_id    TEXT,
                source_file     TEXT
            )
        """)

        c.execute("""
            CREATE TABLE IF NOT EXISTS warhead_bioactivities (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                warhead_id      INTEGER NOT NULL,
                uniprot_id      TEXT,
                target_name     TEXT,
                ic50_nm         REAL,
                ec50_nm         REAL,
                kd_nm           REAL,
                ki_nm           REAL,
                article_doi     TEXT,
                source_file     TEXT
            )
        """)

        c.execute("""
            CREATE TABLE IF NOT EXISTS e3_ligands (
                e3_id           INTEGER PRIMARY KEY,
                name            TEXT,
                smiles          TEXT,
                inchikey        TEXT,
                inchi           TEXT,
                mw              REAL,
                formula         TEXT,
                pubchem_cid     TEXT,
                chembl_id       TEXT,
                bindingdb_id    TEXT,
                source_file     TEXT
            )
        """)

        c.execute("""
            CREATE TABLE IF NOT EXISTS e3_ligand_bioactivities (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                e3_id           INTEGER NOT NULL,
                uniprot_id      TEXT,
                target_name     TEXT,
                ic50_nm         REAL,
                ec50_nm         REAL,
                kd_nm           REAL,
                ki_nm           REAL,
                article_doi     TEXT,
                source_file     TEXT
            )
        """)

        c.execute("""
            CREATE TABLE IF NOT EXISTS linkers (
                linker_id       INTEGER PRIMARY KEY,
                smiles          TEXT,
                smiles_r        TEXT,
                inchikey        TEXT,
                inchi           TEXT,
                mw              REAL,
                xlogp3          REAL,
                tpsa            REAL,
                hba             INTEGER,
                hbd             INTEGER,
                rotatable_bonds INTEGER,
                heavy_atoms     INTEGER,
                ring_count      INTEGER,
                formula         TEXT,
                source_file     TEXT
            )
        """)

        # 索引
        for sql in [
            "CREATE INDEX IF NOT EXISTS idx_protac_ik   ON protacs (inchikey)",
            "CREATE INDEX IF NOT EXISTS idx_pbio_pid    ON protac_bioactivities (protac_id)",
            "CREATE INDEX IF NOT EXISTS idx_pbio_uni    ON protac_bioactivities (uniprot_id)",
            "CREATE INDEX IF NOT EXISTS idx_pbio_e3     ON protac_bioactivities (e3_ligase)",
            "CREATE INDEX IF NOT EXISTS idx_wh_ik       ON warheads (inchikey)",
            "CREATE INDEX IF NOT EXISTS idx_wh_chembl   ON warheads (chembl_id)",
            "CREATE INDEX IF NOT EXISTS idx_wbio_wid    ON warhead_bioactivities (warhead_id)",
            "CREATE INDEX IF NOT EXISTS idx_wbio_uni    ON warhead_bioactivities (uniprot_id)",
            "CREATE INDEX IF NOT EXISTS idx_e3_ik       ON e3_ligands (inchikey)",
            "CREATE INDEX IF NOT EXISTS idx_e3bio_eid   ON e3_ligand_bioactivities (e3_id)",
            "CREATE INDEX IF NOT EXISTS idx_e3bio_uni   ON e3_ligand_bioactivities (uniprot_id)",
            "CREATE INDEX IF NOT EXISTS idx_linker_ik   ON linkers (inchikey)",
        ]:
            c.execute(sql)

        c.commit()

    # ------------------------------------------------------------------ #

    def run(self, file_paths: list[Path], version_tag: str, force: bool = False):
        folder = file_paths[0] if (file_paths and file_paths[0].is_dir()) else None
        if folder is None:
            folder = file_paths[0].parent

        if force:
            self.log.info("银层 [PROTAC-DB] force=True，清空已有数据...")
            for tbl in ["protacs", "protac_bioactivities",
                        "warheads", "warhead_bioactivities",
                        "e3_ligands", "e3_ligand_bioactivities", "linkers"]:
                self.conn.execute(f"DELETE FROM {tbl}")
            self.conn.commit()

        def find(name: str) -> Optional[Path]:
            p = folder / name
            return p if p.exists() else None

        self._process_protacs(find("protac.csv"))
        self._process_warheads(find("warhead.csv"))
        self._process_e3_ligands(find("e3_ligand.csv"))
        self._process_linkers(find("linker.csv"))

        for tbl in ["protacs", "protac_bioactivities",
                    "warheads", "warhead_bioactivities",
                    "e3_ligands", "e3_ligand_bioactivities", "linkers"]:
            n = self.conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
            self.log.info(f"  {tbl}: {n:,} 行")

    # ================================================================== #
    #  PROTAC 解析
    # ================================================================== #

    def _process_protacs(self, path: Optional[Path]):
        if not path:
            self.log.warning("protac.csv 不存在，跳过")
            return

        self.log.info(f"银层 [PROTAC-DB] 解析 PROTAC：{path.name}")
        seen_ids: set[int] = set()
        compound_rows: list[tuple] = []
        activity_rows: list[tuple] = []

        for row in _iter_csv(path):
            cid = _int(row.get("Compound ID"))
            if cid is None:
                continue

            # 唯一化合物（按 Compound ID 去重，取第一次出现的化学属性）
            if cid not in seen_ids:
                seen_ids.add(cid)
                compound_rows.append((
                    cid,
                    row.get("Name") or None,
                    row.get("Smiles") or None,
                    row.get("InChI Key") or None,
                    row.get("InChI") or None,
                    _float(row.get("Molecular Weight")),
                    _float(row.get("XLogP3")),
                    _float(row.get("Topological Polar Surface Area")),
                    _int(row.get("Hydrogen Bond Acceptor Count")),
                    _int(row.get("Hydrogen Bond Donor Count")),
                    _int(row.get("Rotatable Bond Count")),
                    _int(row.get("Heavy Atom Count")),
                    _int(row.get("Ring Count")),
                    row.get("Molecular Formula") or None,
                    path.name,
                ))

            # 活性数据（每行保留）
            activity_rows.append((
                cid,
                row.get("Uniprot") or None,
                row.get("Target") or None,
                row.get("E3 ligase") or None,
                row.get("PDB") or None,
                _float(row.get("DC50 (nM)")),
                _float(row.get("Dmax (%)")),
                _float(row.get("IC50 (nM, Protac to Target)")),
                _float(row.get("EC50 (nM, Protac to Target)")),
                _float(row.get("Kd (nM, Protac to Target)")),
                _float(row.get("IC50 (nM, Protac to E3)")),
                _float(row.get("Kd (nM, Protac to E3)")),
                _float(row.get("IC50 (nM, Cellular activities)")),
                _float(row.get("EC50 (nM, Cellular activities)")),
                _float(row.get("PAMPA Papp (nm/s, Permeability)")),
                _float(row.get("Caco-2 A2B Papp (nm/s, Permeability)")),
                row.get("Article DOI") or None,
                path.name,
            ))

        if compound_rows:
            self.conn.executemany(
                "INSERT OR IGNORE INTO protacs "
                "(protac_id, name, smiles, inchikey, inchi, mw, xlogp3, tpsa, "
                "hba, hbd, rotatable_bonds, heavy_atoms, ring_count, formula, source_file) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                compound_rows,
            )
        if activity_rows:
            self.conn.executemany(
                "INSERT INTO protac_bioactivities "
                "(protac_id, uniprot_id, target_name, e3_ligase, pdb_id, "
                "dc50_nm, dmax_pct, ic50_target_nm, ec50_target_nm, kd_target_nm, "
                "ic50_e3_nm, kd_e3_nm, ic50_cellular_nm, ec50_cellular_nm, "
                "pampa_papp, caco2_a2b_papp, article_doi, source_file) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                activity_rows,
            )
        self.conn.commit()
        self.log.info(f"  PROTAC：{len(compound_rows)} 个化合物，{len(activity_rows)} 条活性记录")

    # ================================================================== #
    #  Warhead 解析
    # ================================================================== #

    def _process_warheads(self, path: Optional[Path]):
        if not path:
            self.log.warning("warhead.csv 不存在，跳过")
            return

        self.log.info(f"银层 [PROTAC-DB] 解析 Warhead：{path.name}")
        seen_ids: set[int] = set()
        compound_rows: list[tuple] = []
        activity_rows: list[tuple] = []

        for row in _iter_csv(path):
            cid = _int(row.get("Compound ID"))
            if cid is None:
                continue

            if cid not in seen_ids:
                seen_ids.add(cid)
                compound_rows.append((
                    cid,
                    row.get("Name") or None,
                    row.get("Smiles") or None,
                    row.get("InChI Key") or None,
                    row.get("InChI") or None,
                    _float(row.get("Molecular Weight")),
                    row.get("Molecular Formula") or None,
                    row.get("PubChem") or None,
                    row.get("ChEMBL") or None,
                    row.get("BindingDB") or None,
                    path.name,
                ))

            activity_rows.append((
                cid,
                row.get("Uniprot") or None,
                row.get("Target") or None,
                _float(row.get("IC50 (nM)")),
                _float(row.get("EC50 (nM)")),
                _float(row.get("Kd (nM)")),
                _float(row.get("Ki (nM)")),
                row.get("Article DOI") or None,
                path.name,
            ))

        if compound_rows:
            self.conn.executemany(
                "INSERT OR IGNORE INTO warheads "
                "(warhead_id, name, smiles, inchikey, inchi, mw, formula, "
                "pubchem_cid, chembl_id, bindingdb_id, source_file) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                compound_rows,
            )
        if activity_rows:
            self.conn.executemany(
                "INSERT INTO warhead_bioactivities "
                "(warhead_id, uniprot_id, target_name, ic50_nm, ec50_nm, "
                "kd_nm, ki_nm, article_doi, source_file) "
                "VALUES (?,?,?,?,?,?,?,?,?)",
                activity_rows,
            )
        self.conn.commit()
        self.log.info(f"  Warhead：{len(compound_rows)} 个化合物，{len(activity_rows)} 条活性记录")

    # ================================================================== #
    #  E3 配体解析
    # ================================================================== #

    def _process_e3_ligands(self, path: Optional[Path]):
        if not path:
            self.log.warning("e3_ligand.csv 不存在，跳过")
            return

        self.log.info(f"银层 [PROTAC-DB] 解析 E3 配体：{path.name}")
        seen_ids: set[int] = set()
        compound_rows: list[tuple] = []
        activity_rows: list[tuple] = []

        for row in _iter_csv(path):
            cid = _int(row.get("Compound ID"))
            if cid is None:
                continue

            if cid not in seen_ids:
                seen_ids.add(cid)
                compound_rows.append((
                    cid,
                    row.get("Name") or None,
                    row.get("Smiles") or None,
                    row.get("InChI Key") or None,
                    row.get("InChI") or None,
                    _float(row.get("Molecular Weight")),
                    row.get("Molecular Formula") or None,
                    row.get("PubChem") or None,
                    row.get("ChEMBL") or None,
                    row.get("BindingDB") or None,
                    path.name,
                ))

            activity_rows.append((
                cid,
                row.get("Uniprot") or None,
                row.get("Target") or None,
                _float(row.get("IC50 (nM)")),
                _float(row.get("EC50 (nM)")),
                _float(row.get("Kd (nM)")),
                _float(row.get("Ki (nM)")),
                row.get("Article DOI") or None,
                path.name,
            ))

        if compound_rows:
            self.conn.executemany(
                "INSERT OR IGNORE INTO e3_ligands "
                "(e3_id, name, smiles, inchikey, inchi, mw, formula, "
                "pubchem_cid, chembl_id, bindingdb_id, source_file) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                compound_rows,
            )
        if activity_rows:
            self.conn.executemany(
                "INSERT INTO e3_ligand_bioactivities "
                "(e3_id, uniprot_id, target_name, ic50_nm, ec50_nm, "
                "kd_nm, ki_nm, article_doi, source_file) "
                "VALUES (?,?,?,?,?,?,?,?,?)",
                activity_rows,
            )
        self.conn.commit()
        self.log.info(f"  E3 配体：{len(compound_rows)} 个化合物，{len(activity_rows)} 条活性记录")

    # ================================================================== #
    #  Linker 解析
    # ================================================================== #

    def _process_linkers(self, path: Optional[Path]):
        if not path:
            self.log.warning("linker.csv 不存在，跳过")
            return

        self.log.info(f"银层 [PROTAC-DB] 解析 Linker：{path.name}")
        rows: list[tuple] = []

        for row in _iter_csv(path):
            cid = _int(row.get("Compound ID"))
            if cid is None:
                continue
            rows.append((
                cid,
                row.get("Smiles") or None,
                row.get("Smiles_R") or None,
                row.get("InChI Key") or None,
                row.get("InChI") or None,
                _float(row.get("Molecular Weight")),
                _float(row.get("XLogP3")),
                _float(row.get("Topological Polar Surface Area")),
                _int(row.get("Hydrogen Bond Acceptor Count")),
                _int(row.get("Hydrogen Bond Donor Count")),
                _int(row.get("Rotatable Bond Count")),
                _int(row.get("Heavy Atom Count")),
                _int(row.get("Ring Count")),
                row.get("Molecular Formula") or None,
                path.name,
            ))

        if rows:
            self.conn.executemany(
                "INSERT OR IGNORE INTO linkers "
                "(linker_id, smiles, smiles_r, inchikey, inchi, mw, xlogp3, tpsa, "
                "hba, hbd, rotatable_bonds, heavy_atoms, ring_count, formula, source_file) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                rows,
            )
            self.conn.commit()
        self.log.info(f"  Linker：{len(rows)} 条")


# ══════════════════════════════════════════════════════════════════════════════
#  工具函数
# ══════════════════════════════════════════════════════════════════════════════

def _iter_csv(path: Path):
    """逐行读取 CSV，返回列名 → 值的字典。"""
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            yield row


def _float(val: Optional[str]) -> Optional[float]:
    if not val or str(val).strip() in ("", "-", "N/A", "NA"):
        return None
    try:
        return float(str(val).strip())
    except ValueError:
        return None


def _int(val: Optional[str]) -> Optional[int]:
    if not val or str(val).strip() in ("", "-", "N/A", "NA"):
        return None
    try:
        return int(str(val).strip())
    except ValueError:
        return None
