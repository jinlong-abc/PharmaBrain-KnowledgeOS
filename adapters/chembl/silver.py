"""
ChEMBL 银层 Adapter

输入（来自铜层）：
  chembl_<N>.db  — ChEMBL 原始 SQLite 数据库（只读）

输出：chembl.db 中的 6 张表：
  compounds        — 化合物主表（含 canonical_smiles + standard_inchi_key）
  targets          — 靶点主表（蛋白、细胞、组织等）
  target_uniprot   — 靶点 → UniProt accession 映射（独立一张表）
  activities       — 活性数据（只存原始 standard_value/units，不做数学变换）
  drug_indications — 药物适应症（含 efo_id，直接来自 ChEMBL 原始映射表）
  nct_to_chembl    — NCT_ID → ChEMBL 化合物精确映射（来自 indication_refs）
                     这是 ClinicalTrials ↔ 药化数据库桥接的 Tier-1 路径，
                     比名称匹配可靠，覆盖约 48,820 条 NCT → 7,609 个化合物。

银层原则：
  - 只做"提取+重塑"，不做任何数学加工（pChEMBL = -log10(value) 是金层的事）
  - activities 表只保留有 standard_value 且 standard_type 不为空的记录
  - 大表（activities ~2000 万行）使用游标分批写入，避免内存溢出
"""
import sqlite3
import logging
from pathlib import Path

from core.base_silver import BaseSilver

_BATCH_SIZE = 50_000  # 每批写入行数


class ChEMBLSilver(BaseSilver):

    def __init__(self, db_path: Path, logger: logging.Logger):
        super().__init__(db_path, logger)

    # ------------------------------------------------------------------ #
    # 建表                                                                 #
    # ------------------------------------------------------------------ #

    def _init_tables(self):
        with self.conn:
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS compounds (
                    chembl_id          TEXT PRIMARY KEY,  -- CHEMBL25
                    pref_name          TEXT,              -- Aspirin
                    max_phase          INTEGER,           -- 4 = 上市
                    molecule_type      TEXT,              -- Small molecule / Protein / ...
                    canonical_smiles   TEXT,
                    standard_inchi_key TEXT               -- 27 位 InChIKey
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_cmp_inchikey ON compounds(standard_inchi_key)"
            )

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS targets (
                    chembl_id   TEXT PRIMARY KEY,  -- CHEMBL203
                    pref_name   TEXT NOT NULL,
                    target_type TEXT,              -- SINGLE PROTEIN / PROTEIN COMPLEX / ...
                    organism    TEXT,              -- Homo sapiens
                    tax_id      INTEGER            -- 9606
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_tgt_type ON targets(target_type)"
            )

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS target_uniprot (
                    target_chembl_id   TEXT NOT NULL,  -- CHEMBL203
                    uniprot_accession  TEXT NOT NULL,  -- P00533
                    component_type     TEXT,           -- PROTEIN
                    PRIMARY KEY (target_chembl_id, uniprot_accession)
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_tu_uniprot ON target_uniprot(uniprot_accession)"
            )

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS activities (
                    activity_id            INTEGER PRIMARY KEY,  -- ChEMBL 内部 ID
                    molecule_chembl_id     TEXT NOT NULL,        -- CHEMBL25
                    target_chembl_id       TEXT,                 -- CHEMBL203（部分活性无明确靶点）
                    assay_chembl_id        TEXT,
                    doc_chembl_id          TEXT,
                    standard_type          TEXT,                 -- IC50 / Ki / Kd / EC50 / ...
                    standard_relation      TEXT,                 -- = / > / < / ...
                    standard_value         REAL NOT NULL,
                    standard_units         TEXT,                 -- nM / uM / %  / ...
                    confidence_score       INTEGER,              -- 0-9，靶点置信度（9=直接单蛋白）
                    data_validity_comment  TEXT                  -- NULL=正常，否则含异常描述
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_act_mol ON activities(molecule_chembl_id)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_act_tgt ON activities(target_chembl_id)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_act_type ON activities(standard_type)"
            )

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS drug_indications (
                    drugind_id         INTEGER PRIMARY KEY,
                    molecule_chembl_id TEXT NOT NULL,
                    max_phase_for_ind  REAL,    -- 该适应症的最高临床期（0.5/1/2/3/4）
                    mesh_id            TEXT,    -- D000000
                    mesh_heading       TEXT,    -- MeSH 疾病名称
                    efo_id             TEXT,    -- EFO_0000249（来自 ChEMBL 原始映射，非计算）
                    efo_term           TEXT     -- Alzheimer's disease
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_di_mol ON drug_indications(molecule_chembl_id)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_di_efo ON drug_indications(efo_id)"
            )

            # NCT_ID → ChEMBL 精确映射（Tier-1 ClinicalTrials 桥接）
            # 来源：indication_refs WHERE ref_type='ClinicalTrials'
            # ref_id 字段是逗号分隔的 NCT_ID 列表，已在加载时展开为一行一个
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS nct_to_chembl (
                    nct_id             TEXT NOT NULL,   -- NCT00048568
                    molecule_chembl_id TEXT NOT NULL,   -- CHEMBL1201823
                    drugind_id         INTEGER,         -- → drug_indications.drugind_id
                    mesh_heading       TEXT,            -- 适应症名称（来自 drug_indication）
                    efo_term           TEXT,
                    PRIMARY KEY (nct_id, molecule_chembl_id)
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_nct_nct ON nct_to_chembl(nct_id)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_nct_mol ON nct_to_chembl(molecule_chembl_id)"
            )

    # ------------------------------------------------------------------ #
    # 主入口                                                               #
    # ------------------------------------------------------------------ #

    def run(self, file_paths: list[Path], version_tag: str, force: bool = False):
        # file_paths 只有一个元素：chembl_<N>.db
        db_files = [p for p in file_paths if p.suffix == ".db"]
        if not db_files:
            self.log.error("银层 [ChEMBL] 未找到 .db 文件，跳过。")
            return
        src_db = db_files[0]

        if not force:
            count = self.conn.execute("SELECT COUNT(*) FROM compounds").fetchone()[0]
            if count > 0:
                self.log.info(
                    f"银层 [ChEMBL] 已有 {count} 条化合物，跳过重建。使用 --force-silver 强制重建。"
                )
                return

        self.log.info(f"银层 [ChEMBL] 连接原始库：{src_db.name}")
        src_conn = sqlite3.connect(src_db)
        src_conn.execute("PRAGMA query_only=ON")  # 只读，防误操作

        try:
            self._load_compounds(src_conn)
            self._load_targets(src_conn)
            self._load_target_uniprot(src_conn)
            self._load_activities(src_conn)
            self._load_drug_indications(src_conn)
            self._load_nct_to_chembl(src_conn)
        finally:
            src_conn.close()

        # 汇总
        for tbl in ("compounds", "targets", "target_uniprot", "activities",
                    "drug_indications", "nct_to_chembl"):
            n = self.conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
            self.log.info(f"  {tbl:<20} {n:>10,} 条")

    # ------------------------------------------------------------------ #
    # 各表加载方法                                                          #
    # ------------------------------------------------------------------ #

    def _load_compounds(self, src: sqlite3.Connection):
        self.log.info("  加载 compounds...")
        sql = """
            SELECT
                md.chembl_id,
                md.pref_name,
                md.max_phase,
                md.molecule_type,
                cs.canonical_smiles,
                cs.standard_inchi_key
            FROM molecule_dictionary md
            LEFT JOIN compound_structures cs ON md.molregno = cs.molregno
        """
        self._batch_insert(
            src, sql, "compounds",
            "(chembl_id, pref_name, max_phase, molecule_type, canonical_smiles, standard_inchi_key)"
        )

    def _load_targets(self, src: sqlite3.Connection):
        self.log.info("  加载 targets...")
        sql = """
            SELECT
                chembl_id,
                pref_name,
                target_type,
                organism,
                tax_id
            FROM target_dictionary
        """
        self._batch_insert(
            src, sql, "targets",
            "(chembl_id, pref_name, target_type, organism, tax_id)"
        )

    def _load_target_uniprot(self, src: sqlite3.Connection):
        self.log.info("  加载 target_uniprot...")
        sql = """
            SELECT
                td.chembl_id          AS target_chembl_id,
                cs.accession          AS uniprot_accession,
                cs.component_type
            FROM target_dictionary td
            JOIN target_components tc  ON td.tid          = tc.tid
            JOIN component_sequences cs ON tc.component_id = cs.component_id
            WHERE cs.accession IS NOT NULL
        """
        self._batch_insert(
            src, sql, "target_uniprot",
            "(target_chembl_id, uniprot_accession, component_type)"
        )

    def _load_activities(self, src: sqlite3.Connection):
        """
        活性表约 2000 万行，使用游标分批写入，避免内存爆掉。
        只保留 standard_value 非空、standard_type 非空的记录。
        不加 pchembl_value（-log10 变换属于金层）。
        """
        self.log.info("  加载 activities（大表，分批写入）...")
        sql = """
            SELECT
                a.activity_id,
                md.chembl_id           AS molecule_chembl_id,
                td.chembl_id           AS target_chembl_id,
                ass.chembl_id          AS assay_chembl_id,
                docs.chembl_id         AS doc_chembl_id,
                a.standard_type,
                a.standard_relation,
                a.standard_value,
                a.standard_units,
                ass.confidence_score,
                a.data_validity_comment
            FROM activities a
            JOIN molecule_dictionary md  ON a.molregno  = md.molregno
            JOIN assays ass              ON a.assay_id  = ass.assay_id
            JOIN target_dictionary td    ON ass.tid     = td.tid
            LEFT JOIN docs              ON a.doc_id    = docs.doc_id
            WHERE a.standard_value IS NOT NULL
              AND a.standard_type  IS NOT NULL
        """
        insert_sql = """
            INSERT OR IGNORE INTO activities
            (activity_id, molecule_chembl_id, target_chembl_id, assay_chembl_id,
             doc_chembl_id, standard_type, standard_relation, standard_value, standard_units,
             confidence_score, data_validity_comment)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        cursor = src.execute(sql)
        total = 0
        while True:
            rows = cursor.fetchmany(_BATCH_SIZE)
            if not rows:
                break
            with self.conn:
                self.conn.executemany(insert_sql, rows)
            total += len(rows)
            if total % 500_000 == 0:
                self.log.info(f"    activities 已写入 {total:,} 行...")
        self.log.info(f"    activities 完成：{total:,} 行")

    def _load_drug_indications(self, src: sqlite3.Connection):
        """
        efo_id 直接来自 ChEMBL drug_indication 表（ChEMBL 23+ 内置 EFO 映射）。
        这是银层的正当提取，不是计算。
        """
        self.log.info("  加载 drug_indications...")

        # 先探测 drug_indication 表是否有 efo_id 列（ChEMBL 版本兼容）
        cols = {
            row[1]
            for row in src.execute("PRAGMA table_info(drug_indication)").fetchall()
        }
        has_efo = "efo_id" in cols
        has_efo_term = "efo_term" in cols

        efo_sel = "di.efo_id" if has_efo else "NULL"
        efo_term_sel = "di.efo_term" if has_efo_term else "NULL"

        if not has_efo:
            self.log.warning(
                "  [ChEMBL] drug_indication 表无 efo_id 列，该版本可能较旧，efo_id 留 NULL。"
            )

        sql = f"""
            SELECT
                di.drugind_id,
                md.chembl_id    AS molecule_chembl_id,
                di.max_phase_for_ind,
                di.mesh_id,
                di.mesh_heading,
                {efo_sel}       AS efo_id,
                {efo_term_sel}  AS efo_term
            FROM drug_indication di
            JOIN molecule_dictionary md ON di.molregno = md.molregno
        """
        self._batch_insert(
            src, sql, "drug_indications",
            "(drugind_id, molecule_chembl_id, max_phase_for_ind, mesh_id, mesh_heading, efo_id, efo_term)"
        )

    def _load_nct_to_chembl(self, src: sqlite3.Connection):
        """
        从 indication_refs(ref_type='ClinicalTrials') 提取 NCT_ID → ChEMBL 精确映射。

        indication_refs.ref_id 字段是逗号分隔的多个 NCT_ID（如 "NCT001,NCT002,NCT003"），
        这里展开为每行一个 NCT_ID。

        这是 ClinicalTrials ↔ 药化数据库桥接的 Tier-1 路径，100% 精确，无需名称匹配。
        覆盖 ~48,820 条记录 → ~7,609 个 ChEMBL 化合物。
        """
        self.log.info("  加载 nct_to_chembl（indication_refs ClinicalTrials 映射）...")

        sql = """
            SELECT
                ir.ref_id,
                md.chembl_id    AS molecule_chembl_id,
                di.drugind_id,
                di.mesh_heading,
                di.efo_term
            FROM indication_refs ir
            JOIN drug_indication di ON di.drugind_id = ir.drugind_id
            JOIN molecule_dictionary md ON md.molregno = di.molregno
            WHERE ir.ref_type = 'ClinicalTrials'
        """
        insert_sql = """
            INSERT OR IGNORE INTO nct_to_chembl
            (nct_id, molecule_chembl_id, drugind_id, mesh_heading, efo_term)
            VALUES (?, ?, ?, ?, ?)
        """
        rows: list[tuple] = []
        total = 0

        try:
            for ref_id, chembl_id, drugind_id, mesh_heading, efo_term in src.execute(sql):
                # ref_id 可能是 "NCT001,NCT002,NCT003" 逗号分隔，展开
                for nct_id in str(ref_id).split(","):
                    nct_id = nct_id.strip()
                    if not nct_id.startswith("NCT"):
                        continue
                    rows.append((nct_id, chembl_id, drugind_id, mesh_heading, efo_term))
                    total += 1

                    if len(rows) >= _BATCH_SIZE:
                        with self.conn:
                            self.conn.executemany(insert_sql, rows)
                        rows = []

            if rows:
                with self.conn:
                    self.conn.executemany(insert_sql, rows)

        except Exception as e:
            self.log.warning(f"  [ChEMBL] nct_to_chembl 加载失败（indication_refs 可能不存在）: {e}")
            return

        self.log.info(f"    nct_to_chembl: {total:,} 条（展开后）")

    # ------------------------------------------------------------------ #
    # 工具方法                                                              #
    # ------------------------------------------------------------------ #

    def _batch_insert(
        self,
        src: sqlite3.Connection,
        select_sql: str,
        table: str,
        columns: str,
    ):
        """
        通用分批写入：从 src 查询，INSERT OR IGNORE 到 self.conn 的 table。
        """
        placeholders = ", ".join(["?"] * columns.count(",") + ["?"])
        insert_sql = f"INSERT OR IGNORE INTO {table} {columns} VALUES ({placeholders})"

        cursor = src.execute(select_sql)
        total = 0
        while True:
            rows = cursor.fetchmany(_BATCH_SIZE)
            if not rows:
                break
            with self.conn:
                self.conn.executemany(insert_sql, rows)
            total += len(rows)
        self.log.info(f"    {table}: {total:,} 行")
