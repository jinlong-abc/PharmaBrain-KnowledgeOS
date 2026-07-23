"""
ClinicalTrials 银层 Adapter

输入（来自铜层，AACT pipe-delimited .txt，| 分隔，UTF-8，第一行为表头）：
  studies.txt             — 核心元数据
  interventions.txt       — 药物干预措施
  conditions.txt          — 适应症（自由文本）
  browse_conditions.txt   — NLM MeSH 疾病标注
  browse_interventions.txt — NLM MeSH 药物分类标注

输出：clinicaltrials.db 中的 4 张表：

  studies（约 20 万行，过滤 INTERVENTIONAL）
    nct_id / brief_title / overall_status / phase / study_type /
    enrollment / start_date / completion_date / last_updated
    只保留 study_type=INTERVENTIONAL（有干预组），排除观察性研究。
    OBSERVATIONAL 无"测试药物"概念，无法与药化数据库桥接。

  interventions（药物干预）
    id / nct_id / intervention_type / name / description
    只保留 intervention_type IN ('DRUG','BIOLOGICAL')。
    name 字段是与 ChEMBL/DrugCentral/UniChem 桥接的入口（名称匹配，模糊操作）。

  conditions（适应症自由文本）
    id / nct_id / name / downcase_name
    保留全量，标准化由 mesh_terms 和金层处理。

  mesh_terms（MeSH 标注，browse_conditions + browse_interventions 合并）
    id / nct_id / mesh_category（condition/intervention）/ mesh_term / downcase_mesh_term
    合并两个文件，用 mesh_category 区分，直接桥接 ontology.db terms(source=MESH)。

AACT pipe-delimited 格式说明：
  分隔符：| （竖线，非逗号）
  第一行：列名（含 id / nct_id 等）
  空值：空字符串，无特殊 NULL 标记
  编码：UTF-8

接驳：
  interventions.name → drugcentral.db drugs.name（已上市药）
  interventions.name → chembl.db compound_synonyms（候选化合物）
  mesh_terms(condition) → ontology.db terms.term_name WHERE source='MESH'
  studies.phase + interventions.name → chembl.db drug_indications.max_phase（交叉验证）
"""
import logging
from pathlib import Path

from core.base_silver import BaseSilver

_BATCH = 10_000

# interventions 只保留这两种类型
_DRUG_TYPES = {"DRUG", "BIOLOGICAL"}

# studies 只保留这种类型
_INTERVENTIONAL = "INTERVENTIONAL"


def _g(cols: dict[str, int], parts: list[str], name: str) -> str | None:
    """安全取列值，空字符串返回 None。"""
    i = cols.get(name)
    if i is None or i >= len(parts):
        return None
    v = parts[i].strip()
    return v if v else None


class ClinicalTrialsSilver(BaseSilver):

    def __init__(self, db_path: Path, logger: logging.Logger):
        super().__init__(db_path, logger)

    # ------------------------------------------------------------------ #
    # 建表                                                                 #
    # ------------------------------------------------------------------ #

    def _init_tables(self):
        with self.conn:
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS studies (
                    nct_id             TEXT PRIMARY KEY,
                    brief_title        TEXT,
                    overall_status     TEXT,  -- RECRUITING/COMPLETED/TERMINATED/...
                    phase              TEXT,  -- PHASE1/PHASE2/PHASE3/PHASE4/NA
                    study_type         TEXT,  -- INTERVENTIONAL（已过滤）
                    enrollment         INTEGER,
                    start_date         TEXT,
                    completion_date    TEXT,
                    last_updated       TEXT
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_studies_status "
                "ON studies(overall_status)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_studies_phase "
                "ON studies(phase)"
            )

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS interventions (
                    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
                    nct_id             TEXT NOT NULL,    -- → studies.nct_id
                    intervention_type  TEXT,             -- DRUG / BIOLOGICAL
                    name               TEXT,             -- 药物名（桥接入口）
                    name_lower         TEXT,             -- 小写标准化，查询用
                    description        TEXT
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_intv_nct "
                "ON interventions(nct_id)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_intv_name "
                "ON interventions(name_lower)"
            )

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS conditions (
                    id           INTEGER PRIMARY KEY AUTOINCREMENT,
                    nct_id       TEXT NOT NULL,    -- → studies.nct_id
                    name         TEXT,
                    downcase_name TEXT
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_cond_nct "
                "ON conditions(nct_id)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_cond_name "
                "ON conditions(downcase_name)"
            )

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS mesh_terms (
                    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
                    nct_id              TEXT NOT NULL,  -- → studies.nct_id
                    mesh_category       TEXT,           -- 'condition' / 'intervention'
                    mesh_term           TEXT,
                    downcase_mesh_term  TEXT
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_mesh_nct "
                "ON mesh_terms(nct_id)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_mesh_term "
                "ON mesh_terms(downcase_mesh_term)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_mesh_cat "
                "ON mesh_terms(mesh_category)"
            )

    # ------------------------------------------------------------------ #
    # 主入口                                                               #
    # ------------------------------------------------------------------ #

    def run(self, file_paths: list[Path], version_tag: str, force: bool = False):
        if not force:
            count = self.conn.execute(
                "SELECT COUNT(*) FROM studies"
            ).fetchone()[0]
            if count > 0:
                self.log.info(
                    f"银层 [ClinicalTrials] 已有 {count:,} 条，跳过重建。"
                    " 使用 --force 强制重建。"
                )
                return

        by_name = {p.name: p for p in file_paths}

        # ① studies（主键表，先建，后续表需要 NCT_ID 存在）
        studies_path = by_name.get("studies.txt")
        if studies_path:
            nct_ids = self._load_studies(studies_path)
        else:
            self.log.error("  [ClinicalTrials] studies.txt 缺失，终止。")
            return

        # ② interventions
        intv_path = by_name.get("interventions.txt")
        if intv_path:
            self._load_interventions(intv_path, nct_ids)
        else:
            self.log.warning("  [ClinicalTrials] interventions.txt 缺失，跳过。")

        # ③ conditions
        cond_path = by_name.get("conditions.txt")
        if cond_path:
            self._load_conditions(cond_path, nct_ids)
        else:
            self.log.warning("  [ClinicalTrials] conditions.txt 缺失，跳过。")

        # ④ mesh_terms（合并 browse_conditions + browse_interventions）
        bc_path = by_name.get("browse_conditions.txt")
        bi_path = by_name.get("browse_interventions.txt")
        if bc_path or bi_path:
            self._load_mesh_terms(bc_path, bi_path, nct_ids)
        else:
            self.log.warning("  [ClinicalTrials] browse_*.txt 均缺失，mesh_terms 留空。")

        # 统计
        for tbl in ("studies", "interventions", "conditions", "mesh_terms"):
            n = self.conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
            self.log.info(f"  {tbl:<16} {n:>10,} 条")

    # ------------------------------------------------------------------ #
    # ① studies                                                            #
    # ------------------------------------------------------------------ #

    def _load_studies(self, path: Path) -> set[str]:
        """
        解析 studies.txt → studies 表。
        只保留 study_type = INTERVENTIONAL。
        返回已写入的 nct_id 集合（供后续表过滤用）。
        """
        self.log.info("  [ClinicalTrials] 加载 studies.txt（过滤 INTERVENTIONAL）...")
        rows: list[tuple] = []
        nct_ids: set[str] = set()
        total = skipped = 0

        with open(path, "r", encoding="utf-8", errors="replace") as f:
            header_line = f.readline().rstrip("\n")
            cols = {h.strip().lower(): i
                    for i, h in enumerate(header_line.split("|"))}

            for line in f:
                parts = line.rstrip("\n").split("|")

                def g(name): return _g(cols, parts, name)

                nct_id    = g("nct_id")
                study_type = (g("study_type") or "").upper()

                if not nct_id:
                    skipped += 1
                    continue
                # 只保留 INTERVENTIONAL
                if study_type != _INTERVENTIONAL:
                    skipped += 1
                    continue

                enrollment_raw = g("enrollment")
                try:
                    enrollment = int(enrollment_raw) if enrollment_raw else None
                except ValueError:
                    enrollment = None

                rows.append((
                    nct_id,
                    g("brief_title"),
                    (g("overall_status") or "").upper() or None,
                    self._norm_phase(g("phase")),
                    study_type,
                    enrollment,
                    g("start_date"),
                    g("completion_date"),
                    g("last_update_posted_date") or g("last_update_submitted_date"),
                ))
                nct_ids.add(nct_id)
                total += 1

                if len(rows) >= _BATCH:
                    with self.conn:
                        self.conn.executemany(
                            "INSERT OR IGNORE INTO studies "
                            "(nct_id,brief_title,overall_status,phase,study_type,"
                            "enrollment,start_date,completion_date,last_updated) "
                            "VALUES (?,?,?,?,?,?,?,?,?)",
                            rows,
                        )
                    rows = []
                    if total % 50_000 == 0:
                        self.log.info(f"    已处理 {total:,} 行...")

        if rows:
            with self.conn:
                self.conn.executemany(
                    "INSERT OR IGNORE INTO studies "
                    "(nct_id,brief_title,overall_status,phase,study_type,"
                    "enrollment,start_date,completion_date,last_updated) "
                    "VALUES (?,?,?,?,?,?,?,?,?)",
                    rows,
                )
        self.log.info(
            f"    studies: {total:,} 条 INTERVENTIONAL"
            f"（跳过 {skipped:,} 条 OBSERVATIONAL/其他）"
        )
        return nct_ids

    @staticmethod
    def _norm_phase(raw: str | None) -> str | None:
        """
        标准化 phase 字段。
        AACT 中 phase 值如：'Phase 1' / 'Phase 2' / 'Phase 1/Phase 2' / 'N/A' 等。
        统一转为：PHASE1 / PHASE2 / PHASE3 / PHASE4 / PHASE1_PHASE2 / PHASE2_PHASE3 / NA
        """
        if not raw:
            return None
        v = raw.strip().upper()
        mapping = {
            "PHASE 1":          "PHASE1",
            "PHASE 2":          "PHASE2",
            "PHASE 3":          "PHASE3",
            "PHASE 4":          "PHASE4",
            "PHASE 1/PHASE 2":  "PHASE1_PHASE2",
            "PHASE 2/PHASE 3":  "PHASE2_PHASE3",
            "EARLY PHASE 1":    "EARLY_PHASE1",
            "N/A":              "NA",
            "NOT APPLICABLE":   "NA",
        }
        return mapping.get(v, v) or None

    # ------------------------------------------------------------------ #
    # ② interventions                                                      #
    # ------------------------------------------------------------------ #

    def _load_interventions(self, path: Path, nct_ids: set[str]):
        """
        解析 interventions.txt → interventions 表。
        只保留 intervention_type IN (DRUG, BIOLOGICAL) 且 nct_id 在 studies 中。
        """
        self.log.info(
            "  [ClinicalTrials] 加载 interventions.txt（过滤 DRUG/BIOLOGICAL）..."
        )
        rows: list[tuple] = []
        total = skipped = 0

        with open(path, "r", encoding="utf-8", errors="replace") as f:
            cols = {h.strip().lower(): i
                    for i, h in enumerate(f.readline().rstrip("\n").split("|"))}

            for line in f:
                parts = line.rstrip("\n").split("|")

                def g(name): return _g(cols, parts, name)

                nct_id = g("nct_id")
                itype  = (g("intervention_type") or "").upper()

                if not nct_id or nct_id not in nct_ids:
                    skipped += 1
                    continue
                if itype not in _DRUG_TYPES:
                    skipped += 1
                    continue

                name = g("name")
                rows.append((
                    nct_id,
                    itype,
                    name,
                    name.lower().strip() if name else None,
                    g("description"),
                ))
                total += 1

                if len(rows) >= _BATCH:
                    with self.conn:
                        self.conn.executemany(
                            "INSERT INTO interventions "
                            "(nct_id,intervention_type,name,name_lower,description) "
                            "VALUES (?,?,?,?,?)",
                            rows,
                        )
                    rows = []

        if rows:
            with self.conn:
                self.conn.executemany(
                    "INSERT INTO interventions "
                    "(nct_id,intervention_type,name,name_lower,description) "
                    "VALUES (?,?,?,?,?)",
                    rows,
                )
        self.log.info(
            f"    interventions: {total:,} 条（跳过 {skipped:,} 非药物/不在库中）"
        )

    # ------------------------------------------------------------------ #
    # ③ conditions                                                         #
    # ------------------------------------------------------------------ #

    def _load_conditions(self, path: Path, nct_ids: set[str]):
        """解析 conditions.txt → conditions 表（全量，不过滤内容）。"""
        self.log.info("  [ClinicalTrials] 加载 conditions.txt...")
        rows: list[tuple] = []
        total = 0

        with open(path, "r", encoding="utf-8", errors="replace") as f:
            cols = {h.strip().lower(): i
                    for i, h in enumerate(f.readline().rstrip("\n").split("|"))}

            for line in f:
                parts = line.rstrip("\n").split("|")

                def g(name): return _g(cols, parts, name)

                nct_id = g("nct_id")
                if not nct_id or nct_id not in nct_ids:
                    continue

                name = g("name")
                rows.append((
                    nct_id,
                    name,
                    g("downcase_name") or (name.lower() if name else None),
                ))
                total += 1

                if len(rows) >= _BATCH:
                    with self.conn:
                        self.conn.executemany(
                            "INSERT INTO conditions (nct_id,name,downcase_name) "
                            "VALUES (?,?,?)",
                            rows,
                        )
                    rows = []

        if rows:
            with self.conn:
                self.conn.executemany(
                    "INSERT INTO conditions (nct_id,name,downcase_name) "
                    "VALUES (?,?,?)",
                    rows,
                )
        self.log.info(f"    conditions: {total:,} 条")

    # ------------------------------------------------------------------ #
    # ④ mesh_terms                                                         #
    # ------------------------------------------------------------------ #

    def _load_mesh_terms(
        self,
        bc_path: Path | None,
        bi_path: Path | None,
        nct_ids: set[str],
    ):
        """
        合并 browse_conditions.txt（category=condition）
            + browse_interventions.txt（category=intervention）
        → mesh_terms 表。
        """
        self.log.info(
            "  [ClinicalTrials] 加载 browse_conditions + browse_interventions → mesh_terms..."
        )
        total = 0

        for path, category in [
            (bc_path, "condition"),
            (bi_path, "intervention"),
        ]:
            if not path:
                continue

            rows: list[tuple] = []

            with open(path, "r", encoding="utf-8", errors="replace") as f:
                cols = {h.strip().lower(): i
                        for i, h in enumerate(f.readline().rstrip("\n").split("|"))}

                for line in f:
                    parts = line.rstrip("\n").split("|")

                    def g(name): return _g(cols, parts, name)

                    nct_id = g("nct_id")
                    if not nct_id or nct_id not in nct_ids:
                        continue

                    term = g("mesh_term")
                    rows.append((
                        nct_id,
                        category,
                        term,
                        g("downcase_mesh_term") or (term.lower() if term else None),
                    ))
                    total += 1

                    if len(rows) >= _BATCH:
                        with self.conn:
                            self.conn.executemany(
                                "INSERT INTO mesh_terms "
                                "(nct_id,mesh_category,mesh_term,downcase_mesh_term) "
                                "VALUES (?,?,?,?)",
                                rows,
                            )
                        rows = []

            if rows:
                with self.conn:
                    self.conn.executemany(
                        "INSERT INTO mesh_terms "
                        "(nct_id,mesh_category,mesh_term,downcase_mesh_term) "
                        "VALUES (?,?,?,?)",
                        rows,
                    )
            self.log.info(f"    {category}: 累计 {total:,} 条")

        self.log.info(f"    mesh_terms 合计: {total:,} 条")
