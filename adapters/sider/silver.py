"""
SIDER 银层 Adapter

输入（来自铜层）：
  meddra_all_se.tsv.gz        — 副作用映射（CID × MedDRA，含PT+LLT）
  meddra_freq.tsv.gz          — 副作用发生频率
  meddra_all_indications.tsv.gz — 适应症
  drug_names.tsv              — CID → 药物名
  drug_atc_codes.tsv          — CID → ATC（可选）

输出：sider.db 中的 4 张表：

  drugs（药物实体）
    cid / name / atc_codes（JSON，因一药可对应多ATC）

  side_effects（副作用事实，仅保留 PT 行）
    id / cid / umls_cui_drug / meddra_cui / meddra_name
    只保留PT：LLT是PT的同义词/下位词，不代表独立临床概念，且DrugCentral FAERS
    也用PT级别，保持一致才能直接JOIN对比。

  side_effect_freq（副作用频率，仅保留 PT 行）
    id / cid / meddra_cui / meddra_name / freq_lower / freq_upper /
    placebo_freq / freq_description
    单独建表：只有~30%的药物×副作用对有频率数据，合并进side_effects会产生大量NULL。
    分开后查询意图更清晰：side_effects=有哪些，freq=多常见。

  indications（适应症，仅保留 PT 行）
    id / cid / umls_cui_drug / concept_name / meddra_cui / detection_method
    单独建表：下游JOIN目标（疾病库）和副作用完全不同，合并反而增加查询复杂度。

列格式说明（meddra_all_se.tsv 无表头，按位置解析）：
  col0: CID_flat（PubChem CID，去立体异构，银层主键）
  col1: CID_stereo（含立体化学的CID，铜层备用）
  col2: UMLS_CUI_drug（药物的UMLS概念ID）
  col3: MedDRA_concept_type（PT 或 LLT）
  col4: UMLS_CUI_MedDRA（副作用的MedDRA UMLS CUI，桥接DrugCentral用）
  col5: side_effect_name

列格式说明（meddra_freq.tsv 无表头，按位置解析）：
  col0: CID_flat
  col1: CID_stereo
  col2: UMLS_CUI_drug
  col3: placebo（y/n）
  col4: freq_lower（0.0-1.0，NULL=只有文字描述）
  col5: freq_upper
  col6: freq_description（原始文字，如"1-10%" / "common" / ""）
  col7: add_info（额外说明，通常为空）
  col8: meddra_type（PT 或 LLT）
  col9: UMLS_CUI_MedDRA
  col10: side_effect_name

列格式说明（meddra_all_indications.tsv 无表头，按位置解析）：
  col0: CID_flat
  col1: UMLS_CUI_drug
  col2: detection_method（NLP / label annotated）
  col3: concept_name（疾病名称）
  col4: meddra_type（PT 或 LLT）
  col5: UMLS_CUI_MedDRA

接驳：
  drugs.cid → unichem.db xrefs(src_id=22)（PubChem CID桥接入口）
  side_effects.meddra_cui → drugcentral.db adverse_events.meddra_code
      （说明书视角 vs FAERS真实世界信号，安全性双视角核心）
  indications.umls_cui_drug → drugcentral.db indications.umls_cui
  indications.concept_name → ontology.db synonyms（疾病名对齐EFO/MONDO）
"""
import gzip
import json
import logging
from collections import defaultdict
from pathlib import Path

from core.base_silver import BaseSilver

_BATCH = 10_000


def _safe_float(s: str | None) -> float | None:
    if not s or not s.strip():
        return None
    try:
        return float(s.strip())
    except ValueError:
        return None


def _safe_int(s: str | None) -> int | None:
    if not s or not s.strip():
        return None
    try:
        return int(s.strip())
    except ValueError:
        return None


def _parse_cid(s: str | None) -> int | None:
    """
    解析 SIDER 的 CID 字段，支持两种格式：
      STITCH 格式：CID1XXXXXXXX（如 CID100000085 → 85）
      普通格式：纯数字字符串（如 "85"）
    STITCH ID 规则：CID1 后跟零填充到 8 位的 PubChem CID。
    """
    if not s:
        return None
    s = s.strip()
    if s.startswith("CID1"):
        return _safe_int(s[4:])   # 去掉 "CID1" 前缀，剩余部分即 PubChem CID（含前导零，int 自动处理）
    return _safe_int(s)


class SIDERSilver(BaseSilver):

    def __init__(self, db_path: Path, logger: logging.Logger):
        super().__init__(db_path, logger)

    # ------------------------------------------------------------------ #
    # 建表                                                                 #
    # ------------------------------------------------------------------ #

    def _init_tables(self):
        with self.conn:
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS drugs (
                    cid        INTEGER PRIMARY KEY,  -- PubChem CID (flat)
                    name       TEXT,
                    atc_codes  TEXT                  -- JSON array，如 ["C07AB03","C07AB04"]
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_drugs_name ON drugs(name)"
            )

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS side_effects (
                    id           INTEGER PRIMARY KEY AUTOINCREMENT,
                    cid          INTEGER NOT NULL,   -- → drugs.cid
                    umls_cui_drug TEXT,              -- 药物的UMLS CUI
                    meddra_cui   TEXT,               -- MedDRA UMLS CUI，桥接DrugCentral
                    meddra_name  TEXT
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_se_cid ON side_effects(cid)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_se_meddra ON side_effects(meddra_cui)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_se_name ON side_effects(meddra_name)"
            )

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS side_effect_freq (
                    id               INTEGER PRIMARY KEY AUTOINCREMENT,
                    cid              INTEGER NOT NULL,   -- → drugs.cid
                    meddra_cui       TEXT,
                    meddra_name      TEXT,
                    freq_lower       REAL,   -- 0.0-1.0，NULL=只有文字描述
                    freq_upper       REAL,
                    placebo_freq     INTEGER, -- 1=该条目来自安慰剂对照组
                    freq_description TEXT    -- 原始文字描述，如"1-10%"/"common"
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_freq_cid ON side_effect_freq(cid)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_freq_meddra ON side_effect_freq(meddra_cui)"
            )

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS indications (
                    id               INTEGER PRIMARY KEY AUTOINCREMENT,
                    cid              INTEGER NOT NULL,   -- → drugs.cid
                    umls_cui_drug    TEXT,
                    concept_name     TEXT,               -- 疾病/症状名称
                    meddra_cui       TEXT,
                    detection_method TEXT                -- NLP / label annotated
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_ind_cid ON indications(cid)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_ind_concept ON indications(concept_name)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_ind_umls ON indications(umls_cui_drug)"
            )

    # ------------------------------------------------------------------ #
    # 主入口                                                               #
    # ------------------------------------------------------------------ #

    def run(self, file_paths: list[Path], version_tag: str, force: bool = False):
        if not force:
            count = self.conn.execute("SELECT COUNT(*) FROM drugs").fetchone()[0]
            if count > 0:
                self.log.info(
                    f"银层 [SIDER] 已有 {count:,} 条药物，跳过重建。"
                    " 使用 --force 强制重建。"
                )
                return

        by_name = {p.name: p for p in file_paths}

        # ① drugs 表
        # 名称来源：indications_processed.tsv（含 pubchem_id + drugbank_name）
        # ATC 来源：原服务器已下线，暂留 NULL
        ind_proc_path = by_name.get("indications_processed.tsv")
        se_path_for_cid = by_name.get("meddra_all_se.tsv.gz")
        self._load_drugs(ind_proc_path, se_path_for_cid)

        # ② side_effects 表（来自 meddra_all_se.tsv.gz，仅PT）
        se_path = by_name.get("meddra_all_se.tsv.gz")
        if se_path:
            self._load_side_effects(se_path)
        else:
            self.log.error("  [SIDER] meddra_all_se.tsv.gz 缺失，side_effects 表留空")

        # ③ side_effect_freq 表（来自 meddra_freq.tsv.gz，仅PT）
        freq_path = by_name.get("meddra_freq.tsv.gz")
        if freq_path:
            self._load_side_effect_freq(freq_path)
        else:
            self.log.warning("  [SIDER] meddra_freq.tsv.gz 缺失，side_effect_freq 表留空")

        # ④ indications 表（来自 meddra_all_indications.tsv.gz，仅PT）
        ind_path = by_name.get("meddra_all_indications.tsv.gz")
        if ind_path:
            self._load_indications(ind_path)
        else:
            self.log.warning("  [SIDER] meddra_all_indications.tsv.gz 缺失，indications 表留空")

        # 统计
        for tbl in ("drugs", "side_effects", "side_effect_freq", "indications"):
            n = self.conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
            self.log.info(f"  {tbl:<25} {n:>10,} 条")

    # ------------------------------------------------------------------ #
    # ① drugs                                                              #
    # ------------------------------------------------------------------ #

    def _load_drugs(self, ind_proc_path: Path | None, se_path: Path | None):
        """
        构建 drugs 表。

        名称来源（优先）：indications_processed.tsv（dhimmel整理版，含pubchem_id + drugbank_name）
          格式：drugbank_id / drugbank_name / pubchem_id / stitch_id_flat / ...（有表头）

        CID 补全：meddra_all_se.tsv.gz 扫一遍收集全量 CID（有些药只有副作用没有适应症）

        ATC 编码：原服务器已下线，atc_codes 字段暂留 NULL。
        """
        self.log.info("  [SIDER] 构建 drugs 表...")

        # ① 从 indications_processed.tsv 提取 CID → 名称
        cid_name: dict[int, str] = {}
        if ind_proc_path and ind_proc_path.exists():
            import csv
            with open(ind_proc_path, "r", encoding="utf-8", errors="replace") as f:
                reader = csv.DictReader(f, delimiter="\t")
                for row in reader:
                    cid = _safe_int(row.get("pubchem_id", ""))
                    name = (row.get("drugbank_name") or "").strip()
                    if cid and name and cid not in cid_name:
                        cid_name[cid] = name
            self.log.info(f"    从 indications_processed.tsv 获取 {len(cid_name):,} 个药物名称")
        else:
            self.log.warning("  [SIDER] indications_processed.tsv 缺失，药物名称将留空")

        # ② 从 meddra_all_se.tsv.gz 补全剩余 CID（有副作用但无适应症的药物）
        all_cids: set[int] = set(cid_name.keys())
        if se_path and se_path.exists():
            with gzip.open(se_path, "rt", encoding="utf-8", errors="replace") as f:
                for line in f:
                    parts = line.rstrip("\n").split("\t")
                    if len(parts) < 1:
                        continue
                    cid = _parse_cid(parts[0])
                    if cid:
                        all_cids.add(cid)
            self.log.info(f"    meddra_all_se 补全后共 {len(all_cids):,} 个唯一 CID")

        # ③ 写入 drugs 表
        rows = [(cid, cid_name.get(cid), None) for cid in sorted(all_cids)]
        total = 0
        for i in range(0, len(rows), _BATCH):
            with self.conn:
                self.conn.executemany(
                    "INSERT OR IGNORE INTO drugs (cid, name, atc_codes) VALUES (?,?,?)",
                    rows[i:i + _BATCH],
                )
            total += len(rows[i:i + _BATCH])

        named = sum(1 for _, n, _ in rows if n)
        self.log.info(f"    drugs: {total:,} 条（其中 {named:,} 条有药物名称）")

    # ------------------------------------------------------------------ #
    # ② side_effects                                                       #
    # ------------------------------------------------------------------ #

    def _load_side_effects(self, path: Path):
        """
        解析 meddra_all_se.tsv.gz，只保留 MedDRA_concept_type == 'PT' 的行。

        列（无表头，按位置）：
          0: CID_flat  1: CID_stereo  2: UMLS_CUI_drug
          3: meddra_type(PT/LLT)  4: meddra_cui  5: side_effect_name
        """
        self.log.info("  [SIDER] 加载 meddra_all_se.tsv.gz（只保留PT）...")
        rows: list[tuple] = []
        total = llt_skipped = 0

        with gzip.open(path, "rt", encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.rstrip("\n")
                if not line:
                    continue
                parts = line.split("\t")
                if len(parts) < 6:
                    continue

                meddra_type = parts[3].strip()
                if meddra_type != "PT":
                    llt_skipped += 1
                    continue

                cid = _parse_cid(parts[0])
                if not cid:
                    continue

                rows.append((
                    cid,
                    parts[2].strip() or None,   # umls_cui_drug
                    parts[4].strip() or None,   # meddra_cui
                    parts[5].strip() or None,   # meddra_name
                ))
                total += 1

                if len(rows) >= _BATCH:
                    with self.conn:
                        self.conn.executemany(
                            "INSERT INTO side_effects "
                            "(cid, umls_cui_drug, meddra_cui, meddra_name) "
                            "VALUES (?,?,?,?)",
                            rows,
                        )
                    rows = []
                    if total % 100_000 == 0:
                        self.log.info(f"    已处理 {total:,} 行...")

        if rows:
            with self.conn:
                self.conn.executemany(
                    "INSERT INTO side_effects "
                    "(cid, umls_cui_drug, meddra_cui, meddra_name) "
                    "VALUES (?,?,?,?)",
                    rows,
                )
        self.log.info(
            f"    side_effects: {total:,} 条（PT），跳过 LLT {llt_skipped:,} 行"
        )

    # ------------------------------------------------------------------ #
    # ③ side_effect_freq                                                   #
    # ------------------------------------------------------------------ #

    def _load_side_effect_freq(self, path: Path):
        """
        解析 meddra_freq.tsv.gz，只保留 meddra_type == 'PT' 的行。

        列（无表头，按位置，实测格式）：
          0: CID_flat(STITCH)  1: CID_stereo  2: UMLS_CUI_drug
          3: placebo(y/n/空)  4: freq_description("21%"/"common"/空)
          5: freq_lower(0.21)  6: freq_upper(0.21)
          7: meddra_type(PT/LLT)  8: meddra_cui  9: side_effect_name
        """
        self.log.info("  [SIDER] 加载 meddra_freq.tsv.gz（只保留PT）...")
        rows: list[tuple] = []
        total = llt_skipped = 0

        with gzip.open(path, "rt", encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.rstrip("\n")
                if not line:
                    continue
                parts = line.split("\t")
                if len(parts) < 10:
                    continue

                meddra_type = parts[7].strip()
                if meddra_type != "PT":
                    llt_skipped += 1
                    continue

                cid = _parse_cid(parts[0])
                if not cid:
                    continue

                placebo_raw = parts[3].strip().lower()
                placebo = 1 if placebo_raw == "y" else 0

                rows.append((
                    cid,
                    parts[8].strip() or None,    # meddra_cui
                    parts[9].strip() or None,    # meddra_name
                    _safe_float(parts[5]),        # freq_lower
                    _safe_float(parts[6]),        # freq_upper
                    placebo,
                    parts[4].strip() or None,    # freq_description
                ))
                total += 1

                if len(rows) >= _BATCH:
                    with self.conn:
                        self.conn.executemany(
                            "INSERT INTO side_effect_freq "
                            "(cid, meddra_cui, meddra_name, freq_lower, freq_upper, "
                            "placebo_freq, freq_description) "
                            "VALUES (?,?,?,?,?,?,?)",
                            rows,
                        )
                    rows = []

        if rows:
            with self.conn:
                self.conn.executemany(
                    "INSERT INTO side_effect_freq "
                    "(cid, meddra_cui, meddra_name, freq_lower, freq_upper, "
                    "placebo_freq, freq_description) "
                    "VALUES (?,?,?,?,?,?,?)",
                    rows,
                )
        self.log.info(
            f"    side_effect_freq: {total:,} 条（PT），跳过 LLT {llt_skipped:,} 行"
        )

    # ------------------------------------------------------------------ #
    # ④ indications                                                        #
    # ------------------------------------------------------------------ #

    def _load_indications(self, path: Path):
        """
        解析 meddra_all_indications.tsv.gz，只保留 meddra_type == 'PT' 的行。

        列（无表头，按位置）：
          0: CID_flat  1: UMLS_CUI_drug  2: detection_method
          3: concept_name  4: meddra_type  5: meddra_cui
        """
        self.log.info("  [SIDER] 加载 meddra_all_indications.tsv.gz（只保留PT）...")
        rows: list[tuple] = []
        total = llt_skipped = 0

        with gzip.open(path, "rt", encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.rstrip("\n")
                if not line:
                    continue
                parts = line.split("\t")
                if len(parts) < 6:
                    continue

                meddra_type = parts[4].strip()
                if meddra_type != "PT":
                    llt_skipped += 1
                    continue

                cid = _parse_cid(parts[0])
                if not cid:
                    continue

                rows.append((
                    cid,
                    parts[1].strip() or None,   # umls_cui_drug
                    parts[3].strip() or None,   # concept_name
                    parts[5].strip() or None,   # meddra_cui
                    parts[2].strip() or None,   # detection_method
                ))
                total += 1

                if len(rows) >= _BATCH:
                    with self.conn:
                        self.conn.executemany(
                            "INSERT INTO indications "
                            "(cid, umls_cui_drug, concept_name, meddra_cui, detection_method) "
                            "VALUES (?,?,?,?,?)",
                            rows,
                        )
                    rows = []

        if rows:
            with self.conn:
                self.conn.executemany(
                    "INSERT INTO indications "
                    "(cid, umls_cui_drug, concept_name, meddra_cui, detection_method) "
                    "VALUES (?,?,?,?,?)",
                    rows,
                )
        self.log.info(
            f"    indications: {total:,} 条（PT），跳过 LLT {llt_skipped:,} 行"
        )
