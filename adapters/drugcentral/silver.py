"""
DrugCentral 银层 Adapter

输入（来自铜层）：
  drug.target.interaction.tsv.gz — 药物-靶点互作 + MoA（核心）
  structures.smiles.tsv          — 药物结构（SMILES / InChIKey / 分子量等）
  faers_stats.tsv                — FAERS 不良事件统计
  drugcentral.dump.*.sql.gz      — 完整 PostgreSQL dump（可选，提供 indications / pharmacology）

输出：drugcentral.db 中的 6 张表：

  drugs（药物实体，来自 structures.smiles.tsv 或 dump.structures）
    struct_id / name / cas_rn / smiles / inchi / inchikey /
    mw / logp / formula / inn_id

  drug_target_interactions（药物-靶点互作，来自 DTI TSV 或 dump.act_table_full）
    id / struct_id / target_id / gene / uniprot_id /
    act_type / act_value / act_unit / moa / moa_ref /
    action_type / organism

  indications（药物适应症，仅来自 dump.omop_relationship）
    id / struct_id / concept_name / umls_cui /
    snomed_cid / snomed_name / concept_id / relationship

  adverse_events（不良事件，来自 faers_stats.tsv 或 dump.faers）
    id / struct_id / meddra_term / meddra_code / llr /
    llr_threshold / drug_ae / case_count

  pharmacology（PK/PD 属性，仅来自 dump.property）
    id / struct_id / property_type / property_value /
    reference_type / reference_id

  xrefs（跨库 ID 映射，仅来自 dump.identifier）
    id / struct_id / id_type / identifier

解析策略：
  优先从 SQL dump 解析完整数据（indications / pharmacology / xrefs）。
  dump 缺失时，drugs / dti / adverse_events 仍可从 TSV 文件构建。
  dump 解析采用逐行文本扫描：识别 COPY 块 → 流式读取 tab 分隔行 → 批量写入。
  全程流式，不将整个 dump 载入内存。
"""
import gzip
import logging
import re
from pathlib import Path

from core.base_silver import BaseSilver

_BATCH = 10_000

# DTI TSV 列名映射（带表头的文件）
_DTI_COLS = {
    "struct_id":   "STRUCT_ID",
    "target_id":   "TARGET_ID",
    "target_name": "TARGET_NAME",
    "gene":        "GENE",
    "act_value":   "ACT_VALUE",
    "act_unit":    "ACT_UNIT",
    "act_type":    "ACT_TYPE",
    "act_source":  "ACT_SOURCE",
    "relation":    "RELATION",
    "moa":         "MOA",
    "moa_source":  "MOA_SOURCE",
    "action_type": "ACTION_TYPE",
    "organism":    "ORGANISM",
    "uniprot":     "ACCESSION",    # UniProt accession
    "ref_pmid":    "ACT_REF_PMID",
}

# FAERS TSV 列名映射
_FAERS_COLS = {
    "drug_name":  "drug_name",
    "struct_id":  "struct_id",
    "meddra_term":"meddra_pt",
    "meddra_code":"meddra_code",
    "llr":        "llr",
    "llr_threshold": "llr_threshold",
    "drug_ae":    "drug_ae",
    "case_count": "case_count",
}

# dump 里我们关心的表名 → 处理函数名
_DUMP_TABLES = {
    "structures":       "_ingest_dump_structures",
    "act_table_full":   "_ingest_dump_dti",
    "omop_relationship":"_ingest_dump_indications",
    "property":         "_ingest_dump_pharmacology",
    "identifier":       "_ingest_dump_xrefs",
    # FAERS 主表 + 分层子表（female/male/ped/ger）
    "faers":            "_ingest_dump_faers",
    "faers_female":     "_ingest_dump_faers",
    "faers_male":       "_ingest_dump_faers",
    "faers_ped":        "_ingest_dump_faers",
    "faers_ger":        "_ingest_dump_faers",
}


def _safe_float(s: str) -> float | None:
    try:
        return float(s.strip()) if s.strip() else None
    except ValueError:
        return None


def _safe_int(s: str) -> int | None:
    try:
        return int(s.strip()) if s.strip() else None
    except ValueError:
        return None


class DrugCentralSilver(BaseSilver):

    def __init__(self, db_path: Path, logger: logging.Logger):
        super().__init__(db_path, logger)

    # ------------------------------------------------------------------ #
    # 建表                                                                 #
    # ------------------------------------------------------------------ #

    def _init_tables(self):
        with self.conn:
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS drugs (
                    struct_id  INTEGER PRIMARY KEY,
                    name       TEXT,
                    cas_rn     TEXT,
                    smiles     TEXT,
                    inchi      TEXT,
                    inchikey   TEXT,
                    mw         REAL,
                    logp       REAL,
                    formula    TEXT,
                    inn_id     INTEGER
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_drugs_inchikey ON drugs(inchikey)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_drugs_name ON drugs(name)"
            )

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS drug_target_interactions (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    struct_id   INTEGER NOT NULL,   -- → drugs.struct_id
                    target_id   INTEGER,
                    gene        TEXT,
                    uniprot_id  TEXT,               -- → uniprot.db / string.db
                    act_type    TEXT,               -- Ki / IC50 / Kd / EC50 / ...
                    act_value   REAL,
                    act_unit    TEXT,
                    moa         INTEGER,            -- 1=MoA confirmed, 0=not
                    moa_ref     TEXT,
                    action_type TEXT,               -- INHIBITOR / AGONIST / ANTAGONIST / ...
                    organism    TEXT
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_dti_struct ON drug_target_interactions(struct_id)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_dti_uniprot ON drug_target_interactions(uniprot_id)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_dti_gene ON drug_target_interactions(gene)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_dti_moa ON drug_target_interactions(moa)"
            )

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS indications (
                    id           INTEGER PRIMARY KEY AUTOINCREMENT,
                    struct_id    INTEGER NOT NULL,  -- → drugs.struct_id
                    concept_name TEXT,              -- 疾病/症状名称
                    umls_cui     TEXT,              -- UMLS Concept ID
                    snomed_cid   INTEGER,           -- SNOMED CT ID
                    snomed_name  TEXT,
                    concept_id   INTEGER,           -- OMOP Concept ID
                    relationship TEXT               -- indication / contraindication
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_ind_struct ON indications(struct_id)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_ind_name ON indications(concept_name)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_ind_umls ON indications(umls_cui)"
            )

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS adverse_events (
                    id            INTEGER PRIMARY KEY AUTOINCREMENT,
                    struct_id     INTEGER NOT NULL,  -- → drugs.struct_id
                    meddra_term   TEXT,
                    meddra_code   TEXT,
                    llr           REAL,              -- log likelihood ratio（信号强度）
                    llr_threshold REAL,              -- 显著性阈值
                    drug_ae       INTEGER,           -- 1=通过显著性检验（llr > llr_threshold）
                    case_count    INTEGER,           -- 药物+AE 共现报告数
                    subgroup      TEXT               -- NULL=全人群; female/male/ped/ger=分层子集
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_ae_struct ON adverse_events(struct_id)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_ae_meddra ON adverse_events(meddra_code)"
            )
            # 迁移：旧表无 subgroup 列时自动补充
            try:
                self.conn.execute("ALTER TABLE adverse_events ADD COLUMN subgroup TEXT")
            except Exception:
                pass  # 列已存在，忽略

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS pharmacology (
                    id             INTEGER PRIMARY KEY AUTOINCREMENT,
                    struct_id      INTEGER NOT NULL,  -- → drugs.struct_id
                    property_type  TEXT,              -- half-life / protein_binding / ...
                    property_value TEXT,
                    reference_type TEXT,
                    reference_id   TEXT
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_pharm_struct ON pharmacology(struct_id)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_pharm_type ON pharmacology(property_type)"
            )

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS xrefs (
                    id        INTEGER PRIMARY KEY AUTOINCREMENT,
                    struct_id INTEGER NOT NULL,  -- → drugs.struct_id
                    id_type   TEXT,              -- ChEMBL_ID / PubChem_CID / DrugBank_ID / ...
                    identifier TEXT
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_xref_struct ON xrefs(struct_id)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_xref_type_id ON xrefs(id_type, identifier)"
            )

    # ------------------------------------------------------------------ #
    # 主入口                                                               #
    # ------------------------------------------------------------------ #

    def run(self, file_paths: list[Path], version_tag: str, force: bool = False):
        if not force:
            count = self.conn.execute("SELECT COUNT(*) FROM drugs").fetchone()[0]
            if count > 0:
                self.log.info(
                    f"银层 [DrugCentral] 已有 {count:,} 条药物，跳过重建。"
                    " 使用 --force 强制重建。"
                )
                return

        by_name = {p.name: p for p in file_paths}

        # ① 优先尝试从 SQL dump 解析完整数据
        dump_path = self._find_dump(by_name)
        if dump_path:
            self.log.info(f"  [DrugCentral] 使用 SQL dump: {dump_path.name}")
            self._parse_dump(dump_path)
        else:
            self.log.info("  [DrugCentral] 未找到 SQL dump，使用 TSV 模式")

        # ② drugs 表：若 dump 未填充，从 structures.smiles.tsv 补充
        drug_count = self.conn.execute("SELECT COUNT(*) FROM drugs").fetchone()[0]
        if drug_count == 0:
            structures_path = by_name.get("structures.smiles.tsv")
            if structures_path:
                self._load_structures_tsv(structures_path)
            else:
                self.log.warning("  [DrugCentral] structures.smiles.tsv 缺失，drugs 表留空")

        # ③ DTI 表：若 dump 未填充，从 drug.target.interaction.tsv.gz 补充
        dti_count = self.conn.execute(
            "SELECT COUNT(*) FROM drug_target_interactions"
        ).fetchone()[0]
        if dti_count == 0:
            dti_path = by_name.get("drug.target.interaction.tsv.gz")
            if dti_path:
                self._load_dti_tsv(dti_path)
            else:
                self.log.warning(
                    "  [DrugCentral] drug.target.interaction.tsv.gz 缺失，DTI 表留空"
                )

        # ④ 不良事件：若 dump 未填充，从 faers_stats.tsv 补充
        ae_count = self.conn.execute(
            "SELECT COUNT(*) FROM adverse_events WHERE subgroup IS NULL"
        ).fetchone()[0]
        if ae_count == 0:
            faers_path = by_name.get("faers_stats.tsv")
            if faers_path:
                self._load_faers_tsv(faers_path)
            else:
                self.log.info("  [DrugCentral] faers_stats.tsv 缺失，adverse_events 表留空")

        # 统计
        for tbl in ("drugs", "drug_target_interactions", "indications",
                    "adverse_events", "pharmacology", "xrefs"):
            n = self.conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
            self.log.info(f"  {tbl:<30} {n:>10,} 条")

    # ------------------------------------------------------------------ #
    # SQL dump 解析                                                         #
    # ------------------------------------------------------------------ #

    def _find_dump(self, by_name: dict) -> Path | None:
        for name, path in by_name.items():
            if name.startswith("drugcentral.dump.") and name.endswith(".sql.gz"):
                return path
        return None

    def _parse_dump(self, dump_path: Path):
        """
        流式扫描 PostgreSQL dump，逐表提取 COPY 块并写入 SQLite。
        不将整个 dump 载入内存。
        """
        self.log.info(f"  [DrugCentral] 解析 dump（流式）: {dump_path.name}")

        # COPY public.tablename (col1, col2, ...) FROM stdin;
        copy_re = re.compile(
            r"^COPY\s+(?:public\.)?(\w+)\s+\(([^)]+)\)\s+FROM\s+stdin",
            re.IGNORECASE,
        )

        open_fn = gzip.open if dump_path.suffix == ".gz" else open

        with open_fn(dump_path, "rt", encoding="utf-8", errors="replace") as f:
            current_table: str | None = None
            current_cols: list[str] = []
            handler = None
            buffer: list[list[str]] = []

            for line in f:
                line = line.rstrip("\n")

                if current_table is None:
                    m = copy_re.match(line)
                    if m:
                        tbl = m.group(1).lower()
                        cols = [c.strip() for c in m.group(2).split(",")]
                        if tbl in _DUMP_TABLES:
                            current_table = tbl
                            current_cols = cols
                            if tbl.startswith("faers"):
                                # 分层子表：faers→None, faers_female→"female", 等
                                sg = tbl[6:] or None  # 去掉 "faers" 前缀
                                handler = lambda c, r, _sg=sg: self._ingest_dump_faers(c, r, _sg)
                            else:
                                handler = getattr(self, _DUMP_TABLES[tbl])
                            buffer = []
                            self.log.info(f"    → 解析表 {tbl} (列: {cols[:5]}...)")
                else:
                    if line == "\\.":
                        # 块结束，冲刷剩余缓冲
                        if buffer and handler:
                            handler(current_cols, buffer)
                        current_table = None
                        current_cols = []
                        handler = None
                        buffer = []
                    else:
                        # PostgreSQL dump 使用 \N 表示 NULL
                        row = [
                            None if v == "\\N" else v
                            for v in line.split("\t")
                        ]
                        buffer.append(row)
                        if len(buffer) >= _BATCH:
                            if handler:
                                handler(current_cols, buffer)
                            buffer = []

    def _col_idx(self, cols: list[str], name: str) -> int | None:
        """返回列名在 cols 中的索引，大小写不敏感，找不到返回 None。"""
        lower = [c.lower() for c in cols]
        try:
            return lower.index(name.lower())
        except ValueError:
            return None

    def _get(self, row: list, idx: int | None):
        if idx is None or idx >= len(row):
            return None
        return row[idx]

    def _ingest_dump_structures(self, cols: list[str], rows: list[list]):
        ci = {k: self._col_idx(cols, k)
              for k in ("struct_id", "name", "cas_reg_no", "smiles",
                        "inchi", "inchikey", "cd_mw", "logp", "cd_formula", "inn_id")}
        data = []
        for row in rows:
            data.append((
                _safe_int(self._get(row, ci["struct_id"]) or ""),
                self._get(row, ci["name"]),
                self._get(row, ci["cas_reg_no"]),
                self._get(row, ci["smiles"]),
                self._get(row, ci["inchi"]),
                self._get(row, ci["inchikey"]),
                _safe_float(self._get(row, ci["cd_mw"]) or ""),
                _safe_float(self._get(row, ci["logp"]) or ""),
                self._get(row, ci["cd_formula"]),
                _safe_int(self._get(row, ci["inn_id"]) or ""),
            ))
        with self.conn:
            self.conn.executemany(
                "INSERT OR IGNORE INTO drugs "
                "(struct_id,name,cas_rn,smiles,inchi,inchikey,mw,logp,formula,inn_id) "
                "VALUES (?,?,?,?,?,?,?,?,?,?)",
                data,
            )

    def _ingest_dump_dti(self, cols: list[str], rows: list[list]):
        ci = {k: self._col_idx(cols, k)
              for k in ("struct_id", "target_id", "gene", "accession",
                        "act_type", "act_value", "act_unit", "moa",
                        "moa_source", "action_type", "organism")}
        data = []
        for row in rows:
            data.append((
                _safe_int(self._get(row, ci["struct_id"]) or ""),
                _safe_int(self._get(row, ci["target_id"]) or ""),
                self._get(row, ci["gene"]),
                self._get(row, ci["accession"]),
                self._get(row, ci["act_type"]),
                _safe_float(self._get(row, ci["act_value"]) or ""),
                self._get(row, ci["act_unit"]),
                _safe_int(self._get(row, ci["moa"]) or ""),
                self._get(row, ci["moa_source"]),
                self._get(row, ci["action_type"]),
                self._get(row, ci["organism"]),
            ))
        with self.conn:
            self.conn.executemany(
                "INSERT INTO drug_target_interactions "
                "(struct_id,target_id,gene,uniprot_id,act_type,act_value,act_unit,"
                "moa,moa_ref,action_type,organism) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                data,
            )

    def _ingest_dump_indications(self, cols: list[str], rows: list[list]):
        ci = {k: self._col_idx(cols, k)
              for k in ("struct_id", "concept_name", "umls_cui",
                        "snomed_cid", "snomed_name", "concept_id", "relationship")}
        data = []
        for row in rows:
            data.append((
                _safe_int(self._get(row, ci["struct_id"]) or ""),
                self._get(row, ci["concept_name"]),
                self._get(row, ci["umls_cui"]),
                _safe_int(self._get(row, ci["snomed_cid"]) or ""),
                self._get(row, ci["snomed_name"]),
                _safe_int(self._get(row, ci["concept_id"]) or ""),
                self._get(row, ci["relationship"]),
            ))
        with self.conn:
            self.conn.executemany(
                "INSERT INTO indications "
                "(struct_id,concept_name,umls_cui,snomed_cid,snomed_name,concept_id,relationship) "
                "VALUES (?,?,?,?,?,?,?)",
                data,
            )

    def _ingest_dump_pharmacology(self, cols: list[str], rows: list[list]):
        ci = {k: self._col_idx(cols, k)
              for k in ("struct_id", "property_name", "property_value",
                        "reference_type", "reference_id")}
        data = []
        for row in rows:
            data.append((
                _safe_int(self._get(row, ci["struct_id"]) or ""),
                self._get(row, ci["property_name"]),
                self._get(row, ci["property_value"]),
                self._get(row, ci["reference_type"]),
                self._get(row, ci["reference_id"]),
            ))
        with self.conn:
            self.conn.executemany(
                "INSERT INTO pharmacology "
                "(struct_id,property_type,property_value,reference_type,reference_id) "
                "VALUES (?,?,?,?,?)",
                data,
            )

    def _ingest_dump_xrefs(self, cols: list[str], rows: list[list]):
        ci = {k: self._col_idx(cols, k)
              for k in ("struct_id", "id_type", "identifier")}
        data = []
        for row in rows:
            data.append((
                _safe_int(self._get(row, ci["struct_id"]) or ""),
                self._get(row, ci["id_type"]),
                self._get(row, ci["identifier"]),
            ))
        with self.conn:
            self.conn.executemany(
                "INSERT INTO xrefs (struct_id,id_type,identifier) VALUES (?,?,?)",
                data,
            )

    def _ingest_dump_faers(self, cols: list[str], rows: list[list],
                           subgroup: str | None = None):
        """
        解析 dump 中的 faers / faers_female / faers_male / faers_ped / faers_ger 表。
        dump 列：id, struct_id, meddra_name, meddra_code, level,
                 llr, llr_threshold, drug_ae, drug_no_ae, no_drug_ae, no_drug_no_ae
        注意：dump 里的 drug_ae 列是"共现报告数"（case_count），不是布尔值。
              布尔 drug_ae 由 llr > llr_threshold 推断。
        """
        ci = {k: self._col_idx(cols, k)
              for k in ("struct_id", "meddra_name", "meddra_code",
                        "llr", "llr_threshold", "drug_ae")}
        data = []
        for row in rows:
            llr = _safe_float(self._get(row, ci["llr"]) or "")
            llr_thresh = _safe_float(self._get(row, ci["llr_threshold"]) or "")
            is_sig = 1 if (llr is not None and llr_thresh is not None
                           and llr > llr_thresh) else 0
            case_count = _safe_int(self._get(row, ci["drug_ae"]) or "")
            data.append((
                _safe_int(self._get(row, ci["struct_id"]) or ""),
                self._get(row, ci["meddra_name"]),
                self._get(row, ci["meddra_code"]),
                llr,
                llr_thresh,
                is_sig,
                case_count,
                subgroup,
            ))
        with self.conn:
            self.conn.executemany(
                "INSERT INTO adverse_events "
                "(struct_id,meddra_term,meddra_code,llr,llr_threshold,"
                "drug_ae,case_count,subgroup) VALUES (?,?,?,?,?,?,?,?)",
                data,
            )

    # ------------------------------------------------------------------ #
    # TSV 回退解析（dump 不可用时）                                         #
    # ------------------------------------------------------------------ #

    def _load_structures_tsv(self, path: Path):
        """解析 structures.smiles.tsv（无压缩）。"""
        self.log.info("  [DrugCentral] 加载 structures.smiles.tsv...")
        # 列：struct_id, inchi, inchikey, smiles, cd_formula, cd_mw, logp,
        #      cas_reg_no, name, inn_id, ...
        rows: list[tuple] = []
        total = 0

        with open(path, "r", encoding="utf-8", errors="replace") as f:
            header_line = f.readline().rstrip("\n")
            headers = [h.strip().lower() for h in header_line.split("\t")]
            ci = {k: headers.index(k) if k in headers else None
                  for k in ("struct_id", "name", "cas_reg_no", "smiles",
                             "inchi", "inchikey", "cd_mw", "logp", "cd_formula", "inn_id")}

            for line in f:
                cols = line.rstrip("\n").split("\t")
                rows.append((
                    _safe_int(cols[ci["struct_id"]] if ci["struct_id"] is not None else ""),
                    cols[ci["name"]] if ci["name"] is not None else None,
                    cols[ci["cas_reg_no"]] if ci["cas_reg_no"] is not None else None,
                    cols[ci["smiles"]] if ci["smiles"] is not None else None,
                    cols[ci["inchi"]] if ci["inchi"] is not None else None,
                    cols[ci["inchikey"]] if ci["inchikey"] is not None else None,
                    _safe_float(cols[ci["cd_mw"]] if ci["cd_mw"] is not None else ""),
                    _safe_float(cols[ci["logp"]] if ci["logp"] is not None else ""),
                    cols[ci["cd_formula"]] if ci["cd_formula"] is not None else None,
                    _safe_int(cols[ci["inn_id"]] if ci["inn_id"] is not None else ""),
                ))
                total += 1

                if len(rows) >= _BATCH:
                    with self.conn:
                        self.conn.executemany(
                            "INSERT OR IGNORE INTO drugs "
                            "(struct_id,name,cas_rn,smiles,inchi,inchikey,"
                            "mw,logp,formula,inn_id) VALUES (?,?,?,?,?,?,?,?,?,?)",
                            rows,
                        )
                    rows = []

        if rows:
            with self.conn:
                self.conn.executemany(
                    "INSERT OR IGNORE INTO drugs "
                    "(struct_id,name,cas_rn,smiles,inchi,inchikey,"
                    "mw,logp,formula,inn_id) VALUES (?,?,?,?,?,?,?,?,?,?)",
                    rows,
                )
        self.log.info(f"    drugs: {total:,} 条")

    def _load_dti_tsv(self, path: Path):
        """解析 drug.target.interaction.tsv.gz。"""
        self.log.info("  [DrugCentral] 加载 drug.target.interaction.tsv.gz...")
        rows: list[tuple] = []
        total = 0

        open_fn = gzip.open if path.suffix == ".gz" else open
        with open_fn(path, "rt", encoding="utf-8", errors="replace") as f:
            header_line = f.readline().rstrip("\n")
            headers = [h.strip() for h in header_line.split("\t")]
            # 列名大小写不敏感映射
            hl = [h.upper() for h in headers]

            def idx(name: str) -> int | None:
                try:
                    return hl.index(name.upper())
                except ValueError:
                    return None

            ci = {k: idx(v) for k, v in _DTI_COLS.items()}

            def gcol(row_cols, key):
                i = ci.get(key)
                if i is None or i >= len(row_cols):
                    return None
                v = row_cols[i].strip()
                return v if v else None

            for line in f:
                cols = line.rstrip("\n").split("\t")
                rows.append((
                    _safe_int(gcol(cols, "struct_id") or ""),
                    _safe_int(gcol(cols, "target_id") or ""),
                    gcol(cols, "gene"),
                    gcol(cols, "uniprot"),
                    gcol(cols, "act_type"),
                    _safe_float(gcol(cols, "act_value") or ""),
                    gcol(cols, "act_unit"),
                    _safe_int(gcol(cols, "moa") or ""),
                    gcol(cols, "moa_source"),
                    gcol(cols, "action_type"),
                    gcol(cols, "organism"),
                ))
                total += 1

                if len(rows) >= _BATCH:
                    with self.conn:
                        self.conn.executemany(
                            "INSERT INTO drug_target_interactions "
                            "(struct_id,target_id,gene,uniprot_id,act_type,act_value,act_unit,"
                            "moa,moa_ref,action_type,organism) "
                            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                            rows,
                        )
                    rows = []
                    if total % 50_000 == 0:
                        self.log.info(f"    已处理 {total:,} 行...")

        if rows:
            with self.conn:
                self.conn.executemany(
                    "INSERT INTO drug_target_interactions "
                    "(struct_id,target_id,gene,uniprot_id,act_type,act_value,act_unit,"
                    "moa,moa_ref,action_type,organism) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    rows,
                )
        self.log.info(f"    drug_target_interactions: {total:,} 条")

    def _load_faers_tsv(self, path: Path):
        """解析 faers_stats.tsv（无压缩）。"""
        self.log.info("  [DrugCentral] 加载 faers_stats.tsv...")
        rows: list[tuple] = []
        total = 0

        with open(path, "r", encoding="utf-8", errors="replace") as f:
            header_line = f.readline().rstrip("\n")
            headers = [h.strip().lower() for h in header_line.split("\t")]

            def idx(name: str) -> int | None:
                return headers.index(name) if name in headers else None

            ci = {k: idx(v) for k, v in _FAERS_COLS.items()}

            def gcol(row_cols, key):
                i = ci.get(key)
                if i is None or i >= len(row_cols):
                    return None
                v = row_cols[i].strip()
                return v if v else None

            for line in f:
                cols = line.rstrip("\n").split("\t")
                llr = _safe_float(gcol(cols, "llr") or "")
                llr_thresh = _safe_float(gcol(cols, "llr_threshold") or "")
                # drug_ae：显式字段 or 推断（llr > llr_threshold）
                drug_ae_raw = gcol(cols, "drug_ae")
                if drug_ae_raw is not None:
                    drug_ae = 1 if drug_ae_raw.strip() in ("1", "t", "true", "yes") else 0
                elif llr is not None and llr_thresh is not None:
                    drug_ae = 1 if llr > llr_thresh else 0
                else:
                    drug_ae = None

                rows.append((
                    _safe_int(gcol(cols, "struct_id") or ""),
                    gcol(cols, "meddra_term"),
                    gcol(cols, "meddra_code"),
                    llr,
                    llr_thresh,
                    drug_ae,
                    _safe_int(gcol(cols, "case_count") or ""),
                ))
                total += 1

                if len(rows) >= _BATCH:
                    with self.conn:
                        self.conn.executemany(
                            "INSERT INTO adverse_events "
                            "(struct_id,meddra_term,meddra_code,llr,llr_threshold,"
                            "drug_ae,case_count) VALUES (?,?,?,?,?,?,?)",
                            rows,
                        )
                    rows = []

        if rows:
            with self.conn:
                self.conn.executemany(
                    "INSERT INTO adverse_events "
                    "(struct_id,meddra_term,meddra_code,llr,llr_threshold,"
                    "drug_ae,case_count) VALUES (?,?,?,?,?,?,?)",
                    rows,
                )
        self.log.info(f"    adverse_events: {total:,} 条")
