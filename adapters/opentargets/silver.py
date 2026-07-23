"""
Open Targets 银层 Adapter

输入（来自铜层，25.12 路径）：
  target/*.parquet                    — 靶点元数据
  disease/*.parquet                   — 疾病本体（EFO/MONDO/HP）
  drug_molecule/*.parquet             — 药物基本信息（id/name/maxPhase）
  known_drug/*.parquet                — 药物↔靶点↔适应症 MoA（drug_mechanism_of_action 在25.12为空）
  association_overall_direct/*.parquet — 靶点↔疾病预计算关联分数
  evidence_chembl/*.parquet           — 临床药物证据
  evidence_gwas_credible_sets/*.parquet — GWAS 遗传关联
  evidence_eva/*.parquet              — EVA/ClinVar 胚系变异证据

输出：opentargets.db 中的 5 张表：
  targets         — 靶点：ensembl_id、symbol、biotype、description
  diseases        — 疾病：disease_id、name、therapeutic_areas(JSON)、parents(JSON)
  drug_mechanisms — 药物作用机制：chembl_id、target_id、action_type
  associations    — 靶点↔疾病关联分数（全量，无过滤）
  evidence        — 证据记录（3 来源：chembl / gwas_credible_sets / eva）

银层原则：
  - 读 Parquet 用 pyarrow，逐批转换为 tuple 写入 SQLite
  - 嵌套字段（list/struct）序列化为 JSON 字符串存储
  - 大表（associations ~1200万）分批写入
"""
import json
import logging
from pathlib import Path
from typing import Iterator

import pyarrow.parquet as pq
import pyarrow as pa

from core.base_silver import BaseSilver

_BATCH_SIZE = 50_000

# evidence 来源目录名 → datasource_id（写入 evidence 表时使用）
_EVIDENCE_DIRS = {
    "evidence_chembl":              "chembl",
    "evidence_gwas_credible_sets":  "gwas_credible_sets",
    "evidence_eva":                 "eva",
}


class OpenTargetsSilver(BaseSilver):

    def __init__(self, db_path: Path, logger: logging.Logger):
        super().__init__(db_path, logger)

    # ------------------------------------------------------------------ #
    # 建表                                                                 #
    # ------------------------------------------------------------------ #

    def _init_tables(self):
        with self.conn:
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS targets (
                    ensembl_id    TEXT PRIMARY KEY,  -- ENSG00000141510
                    symbol        TEXT,              -- TP53
                    biotype       TEXT,              -- protein_coding
                    description   TEXT,
                    approved_name TEXT
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_tgt_symbol ON targets(symbol)"
            )

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS diseases (
                    disease_id         TEXT PRIMARY KEY,  -- EFO_0000616 / MONDO_0004992
                    name               TEXT NOT NULL,
                    description        TEXT,
                    therapeutic_areas  TEXT,  -- JSON: ["EFO_0000616", ...]
                    parents            TEXT   -- JSON: ["EFO_0001379", ...]
                )
            """)

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS drug_mechanisms (
                    chembl_id          TEXT NOT NULL,  -- CHEMBL25（对接 chembl.compounds）
                    drug_name          TEXT,
                    target_id          TEXT NOT NULL,  -- ENSG00000141510
                    action_type        TEXT,           -- INHIBITOR / AGONIST / ...
                    mechanism_of_action TEXT,
                    PRIMARY KEY (chembl_id, target_id, action_type)
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_dm_target ON drug_mechanisms(target_id)"
            )

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS associations (
                    target_id         TEXT NOT NULL,   -- ENSG...
                    disease_id        TEXT NOT NULL,   -- EFO_...
                    overall_score     REAL,
                    genetic_score     REAL,
                    somatic_score     REAL,
                    drug_score        REAL,
                    literature_score  REAL,
                    rna_score         REAL,
                    animal_score      REAL,
                    PRIMARY KEY (target_id, disease_id)
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_assoc_disease ON associations(disease_id)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_assoc_overall ON associations(overall_score)"
            )

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS evidence (
                    target_id      TEXT NOT NULL,
                    disease_id     TEXT NOT NULL,
                    datasource_id  TEXT NOT NULL,  -- chembl / gwas_credible_sets / clinvar_germline
                    score          REAL,
                    pmids          TEXT,           -- JSON: ["12345678", ...]
                    extra          TEXT            -- JSON: 来源特有字段（variant_id、drug_id 等）
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_ev_target ON evidence(target_id)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_ev_disease ON evidence(disease_id)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_ev_source ON evidence(datasource_id)"
            )

    # ------------------------------------------------------------------ #
    # 主入口                                                               #
    # ------------------------------------------------------------------ #

    def run(self, file_paths: list[Path], version_tag: str, force: bool = False):
        if not force:
            count = self.conn.execute("SELECT COUNT(*) FROM targets").fetchone()[0]
            if count > 0:
                self.log.info(
                    f"银层 [OT] 已有 {count} 条靶点，跳过重建。使用 --force-silver 强制重建。"
                )
                return

        # 按父目录名分组
        by_dir: dict[str, list[Path]] = {}
        for p in file_paths:
            key = p.parent.name
            by_dir.setdefault(key, []).append(p)

        self.log.info("银层 [OT] 开始入库...")

        self._load_targets(by_dir.get("target", []))
        self._load_diseases(by_dir.get("disease", []))
        self._load_drug_mechanisms(
            by_dir.get("drug_molecule", []),
            by_dir.get("known_drug", []),
        )
        self._load_associations(by_dir.get("association_overall_direct", []))

        for dir_name, datasource_id in _EVIDENCE_DIRS.items():
            self._load_evidence(by_dir.get(dir_name, []), datasource_id)

        # 汇总
        for tbl in ("targets", "diseases", "drug_mechanisms", "associations", "evidence"):
            n = self.conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
            self.log.info(f"  {tbl:<22} {n:>12,} 条")

    # ------------------------------------------------------------------ #
    # 各表加载                                                              #
    # ------------------------------------------------------------------ #

    def _load_targets(self, files: list[Path]):
        if not files:
            self.log.warning("  [OT] target/ 无文件，跳过。")
            return
        self.log.info(f"  加载 targets（{len(files)} 个文件）...")

        insert_sql = """
            INSERT OR IGNORE INTO targets
            (ensembl_id, symbol, biotype, description, approved_name)
            VALUES (?, ?, ?, ?, ?)
        """
        total = 0
        for batch in self._read_parquet_batches(files):
            rows = []
            for row in batch.to_pylist():
                rows.append((
                    row.get("id"),
                    row.get("approvedSymbol"),
                    row.get("biotype"),
                    row.get("functionDescriptions", [None])[0]
                    if row.get("functionDescriptions") else None,
                    row.get("approvedName"),
                ))
            with self.conn:
                self.conn.executemany(insert_sql, rows)
            total += len(rows)
        self.log.info(f"    targets: {total:,} 行")

    def _load_diseases(self, files: list[Path]):
        if not files:
            self.log.warning("  [OT] disease/ 无文件，跳过。")
            return
        self.log.info(f"  加载 diseases（{len(files)} 个文件）...")

        insert_sql = """
            INSERT OR IGNORE INTO diseases
            (disease_id, name, description, therapeutic_areas, parents)
            VALUES (?, ?, ?, ?, ?)
        """
        total = 0
        for batch in self._read_parquet_batches(files):
            rows = []
            for row in batch.to_pylist():
                rows.append((
                    row.get("id"),
                    row.get("name"),
                    row.get("description"),
                    json.dumps(row.get("therapeuticAreas") or []),
                    json.dumps(row.get("parents") or []),
                ))
            with self.conn:
                self.conn.executemany(insert_sql, rows)
            total += len(rows)
        self.log.info(f"    diseases: {total:,} 行")

    def _load_drug_mechanisms(
        self,
        molecule_files: list[Path],
        moa_files: list[Path],
    ):
        """
        25.12 中药物数据拆为两个目录：
          drug_molecule/ — id（ChEMBL）、name（~16k 条）
          known_drug/    — drugId、targetId、mechanismOfAction、actionType 等（扁平结构）

        drug_mechanism_of_action/ 在 25.12 是空目录，实际数据在 known_drug/。
        先从 drug_molecule 建 chembl_id→name 查找表，再从 known_drug 写入 drug_mechanisms。
        """
        if not moa_files:
            self.log.warning("  [OT] known_drug/ 无文件，跳过。")
            return

        # 第一步：建 chembl_id → drug_name 内存字典
        name_map: dict[str, str] = {}
        if molecule_files:
            self.log.info(f"  构建 drug_name 查找表（{len(molecule_files)} 个文件）...")
            for batch in self._read_parquet_batches(molecule_files):
                for row in batch.to_pylist():
                    cid = row.get("id")
                    if cid:
                        name_map[cid] = row.get("name")

        # 第二步：从 known_drug/ 写入（字段扁平：drugId、targetId、actionType、mechanismOfAction）
        self.log.info(f"  加载 drug_mechanisms（{len(moa_files)} 个文件，来自 known_drug/）...")
        insert_sql = """
            INSERT OR IGNORE INTO drug_mechanisms
            (chembl_id, drug_name, target_id, action_type, mechanism_of_action)
            VALUES (?, ?, ?, ?, ?)
        """
        total = 0
        for batch in self._read_parquet_batches(moa_files):
            rows = []
            for row in batch.to_pylist():
                cid = row.get("drugId")
                tid = row.get("targetId")
                if not cid or not tid:
                    continue
                rows.append((
                    cid,
                    name_map.get(cid),
                    tid,
                    row.get("actionType"),
                    row.get("mechanismOfAction"),
                ))
            with self.conn:
                self.conn.executemany(insert_sql, rows)
            total += len(rows)
        self.log.info(f"    drug_mechanisms: {total:,} 行")

    def _load_associations(self, files: list[Path]):
        if not files:
            self.log.warning("  [OT] associationByOverallDirect/ 无文件，跳过。")
            return
        self.log.info(f"  加载 associations（{len(files)} 个文件，全量无过滤）...")

        insert_sql = """
            INSERT OR IGNORE INTO associations
            (target_id, disease_id, overall_score, genetic_score, somatic_score,
             drug_score, literature_score, rna_score, animal_score)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """

        def _score(row, key):
            v = row.get(key)
            return float(v) if v is not None else None

        total = 0
        for batch in self._read_parquet_batches(files):
            rows = []
            for row in batch.to_pylist():
                # datasource scores 嵌套在 datatypeScores list 里
                dtype_scores: dict[str, float] = {}
                for ds in (row.get("datatypeScores") or []):
                    dtype_scores[ds.get("componentId", "")] = ds.get("score")

                rows.append((
                    row.get("targetId"),
                    row.get("diseaseId"),
                    _score(row, "score"),
                    dtype_scores.get("genetic_association"),
                    dtype_scores.get("somatic_mutation"),
                    dtype_scores.get("known_drug"),
                    dtype_scores.get("literature"),
                    dtype_scores.get("rna_expression"),
                    dtype_scores.get("animal_model"),
                ))
            with self.conn:
                self.conn.executemany(insert_sql, rows)
            total += len(rows)
            if total % 1_000_000 == 0:
                self.log.info(f"    associations 已写入 {total:,} 行...")
        self.log.info(f"    associations: {total:,} 行")

    def _load_evidence(self, files: list[Path], datasource_id: str):
        if not files:
            self.log.warning(f"  [OT] evidence/{datasource_id} 无文件，跳过。")
            return
        self.log.info(f"  加载 evidence/{datasource_id}（{len(files)} 个文件）...")

        insert_sql = """
            INSERT INTO evidence
            (target_id, disease_id, datasource_id, score, pmids, extra)
            VALUES (?, ?, ?, ?, ?, ?)
        """
        total = 0
        for batch in self._read_parquet_batches(files):
            rows = []
            for row in batch.to_pylist():
                target_id = row.get("targetId")
                disease_id = row.get("diseaseId")
                if not target_id or not disease_id:
                    continue

                # 提取 pmids（各来源字段名不同）
                pmids = (
                    row.get("literature")
                    or row.get("publicationIdentifiers")
                    or []
                )
                if isinstance(pmids, str):
                    pmids = [pmids]

                # 来源特有字段打包进 extra
                extra = _extract_extra(row, datasource_id)

                rows.append((
                    target_id,
                    disease_id,
                    datasource_id,
                    row.get("score"),
                    json.dumps(pmids) if pmids else None,
                    json.dumps(extra) if extra else None,
                ))
            with self.conn:
                self.conn.executemany(insert_sql, rows)
            total += len(rows)
        self.log.info(f"    evidence/{datasource_id}: {total:,} 行")

    # ------------------------------------------------------------------ #
    # Parquet 工具                                                          #
    # ------------------------------------------------------------------ #

    def _read_parquet_batches(self, files: list[Path]) -> Iterator[pa.RecordBatch]:
        """逐文件、逐批读取 Parquet，避免一次性载入全部数据到内存。"""
        for path in sorted(files):
            pf = pq.ParquetFile(path)
            for batch in pf.iter_batches(batch_size=_BATCH_SIZE):
                yield batch


# ------------------------------------------------------------------ #
# 模块级工具函数                                                        #
# ------------------------------------------------------------------ #

def _extract_extra(row: dict, datasource_id: str) -> dict:
    """从 evidence 行提取来源特有的重要字段，打包为 dict 供 JSON 存储。"""
    extra = {}
    if datasource_id == "chembl":
        for k in ("drugId", "clinicalPhase", "clinicalStatus", "urls"):
            if row.get(k) is not None:
                extra[k] = row[k]
    elif datasource_id == "gwas_credible_sets":
        for k in ("variantId", "studyId", "beta", "oddsRatio", "pValueMantissa", "pValueExponent"):
            if row.get(k) is not None:
                extra[k] = row[k]
    elif datasource_id == "eva":
        for k in ("variantId", "clinicalSignificances", "confidence", "alleleOrigins"):
            if row.get(k) is not None:
                extra[k] = row[k]
    return extra
