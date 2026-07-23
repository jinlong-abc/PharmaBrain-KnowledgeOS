"""
DepMap 银层 Adapter

输入（来自铜层，DepMap Public 24Q2）：
  Model.csv                                    — 细胞系元数据
  CRISPRGeneEffect.csv                         — 依赖性分值宽表（行=细胞系，列=基因）
  CRISPRGeneDependency.csv                     — 依赖概率宽表（可选）
  OmicsExpressionProteinCodingGenesTPMLogp1.csv — 基因表达宽表（可选）
  AchillesCommonEssentialControls.csv          — 必需基因对照（可选，质控用）

输出：depmap.db 中的 4 张表：

  cell_lines（细胞系实体，来自 Model.csv）
    model_id / ccle_name / cell_line_name / primary_disease / lineage /
    lineage_subtype / msi_status / growth_pattern
    约 1800 行，model_id（ACH-xxxxxx）是全局主键。
    primary_disease 是金层最常用的过滤字段。

  gene_effect（CRISPR 依赖性分值，宽表→长表，只保留 effect_score < -0.5）
    id / model_id / gene_symbol / entrez_id / effect_score
    原始矩阵约 1000 × 18000 = 1800 万，过滤后约 150-300 万行。
    -0.5 是 DepMap 官方建议的"选择性必需基因"阈值，接近 0 的行无查询价值。

  gene_dependency（CRISPR 依赖概率，宽表→长表，只保留 probability > 0.5）
    id / model_id / gene_symbol / entrez_id / probability
    与 gene_effect 分表：两者统计含义不同，effect 是连续分值，
    dependency 是经贝叶斯校正的概率，合并会混淆查询语义。

  gene_expression（基因表达，宽表→长表，只保留 tpm_log1p > 1）
    id / model_id / gene_symbol / entrez_id / tpm_log1p
    过滤掉几乎不表达（TPM < e^1-1 ≈ 1.7）的行，保留约 30-40%。

宽表格式说明：
  - 第一列（无表头或 "Unnamed: 0"）= model_id（ACH-xxxxxx）
  - 其余列头格式：
      gene_effect / gene_dependency：  "GENE_SYMBOL (ENTREZ_ID)"  如 "EGFR (1956)"
      gene_expression：                 "GENE_SYMBOL (ENTREZ_ID)"  同上
  - 用 pandas 读取 + stack() 转长表，再按阈值过滤

接驳：
  gene_effect.gene_symbol → uniprot.db proteins（gene_name 字段）
  gene_effect.gene_symbol → drugcentral.db drug_target_interactions.gene
      （靶点验证：DTI 里有药 + DepMap 里有依赖性 = 双重验证高置信度靶点）
  gene_effect.gene_symbol → string.db nodes（蛋白互作网络）
  gene_effect.gene_symbol → opentargets.db associations（靶点-疾病双向验证）
  cell_lines.primary_disease — 癌种关键词 → 无直接 ID 桥接，金层语义匹配
"""
import logging
import re
from pathlib import Path

import pandas as pd

from core.base_silver import BaseSilver

_BATCH        = 50_000
_EFFECT_THRESH  = -0.5    # Chronos 分值阈值：低于此值视为显著依赖
_DEP_THRESH     = 0.5     # 依赖概率阈值
_EXPR_THRESH    = 1.0     # tpm_log1p 阈值（≈TPM > 1.7）


def _parse_gene_col(col: str) -> tuple[str, int | None]:
    """
    解析列名 "EGFR (1956)" → ("EGFR", 1956)
    列名无括号时 → (col.strip(), None)
    """
    m = re.match(r"^(.+?)\s+\((\d+)\)$", col.strip())
    if m:
        return m.group(1), int(m.group(2))
    return col.strip(), None


class DepMapSilver(BaseSilver):

    def __init__(self, db_path: Path, logger: logging.Logger):
        super().__init__(db_path, logger)

    # ------------------------------------------------------------------ #
    # 建表                                                                 #
    # ------------------------------------------------------------------ #

    def _init_tables(self):
        with self.conn:
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS cell_lines (
                    model_id         TEXT PRIMARY KEY,   -- ACH-xxxxxx
                    ccle_name        TEXT,               -- CELLLINENAME_TISSUE
                    cell_line_name   TEXT,
                    primary_disease  TEXT,               -- 金层最常用过滤字段
                    lineage          TEXT,
                    lineage_subtype  TEXT,
                    msi_status       TEXT,               -- MSS / MSI-H / MSI-L
                    growth_pattern   TEXT                -- Adherent / Suspension
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_cl_disease "
                "ON cell_lines(primary_disease)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_cl_lineage "
                "ON cell_lines(lineage)"
            )

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS gene_effect (
                    id            INTEGER PRIMARY KEY AUTOINCREMENT,
                    model_id      TEXT    NOT NULL,   -- → cell_lines.model_id
                    gene_symbol   TEXT    NOT NULL,   -- → uniprot / string / drugcentral
                    entrez_id     INTEGER,
                    effect_score  REAL    NOT NULL    -- Chronos 分值，< -0.5 视为显著依赖
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_ge_gene "
                "ON gene_effect(gene_symbol)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_ge_model "
                "ON gene_effect(model_id)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_ge_score "
                "ON gene_effect(effect_score)"
            )

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS gene_dependency (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    model_id    TEXT    NOT NULL,
                    gene_symbol TEXT    NOT NULL,
                    entrez_id   INTEGER,
                    probability REAL    NOT NULL    -- 贝叶斯校正后的依赖概率，> 0.5 视为依赖
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_gd_gene  ON gene_dependency(gene_symbol)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_gd_model ON gene_dependency(model_id)"
            )

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS gene_expression (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    model_id    TEXT    NOT NULL,
                    gene_symbol TEXT    NOT NULL,
                    entrez_id   INTEGER,
                    tpm_log1p   REAL    NOT NULL    -- log1p(TPM)，> 1 ≈ TPM > 1.7
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_gexpr_gene  ON gene_expression(gene_symbol)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_gexpr_model ON gene_expression(model_id)"
            )

    # ------------------------------------------------------------------ #
    # 主入口                                                               #
    # ------------------------------------------------------------------ #

    def run(self, file_paths: list[Path], version_tag: str, force: bool = False):
        if not force:
            n = self.conn.execute("SELECT COUNT(*) FROM cell_lines").fetchone()[0]
            if n > 0:
                self.log.info(
                    f"银层 [DepMap] 已有 {n:,} 个细胞系，跳过重建。"
                    " 使用 --force 强制重建。"
                )
                return

        by_name = {p.name: p for p in file_paths}

        # ① cell_lines
        model_path = by_name.get("Model.csv")
        if model_path:
            self._load_cell_lines(model_path)
        else:
            self.log.error("  [DepMap] Model.csv 缺失，无法构建 cell_lines 表")
            return

        # ② gene_effect（核心，必须）
        ge_path = by_name.get("CRISPRGeneEffect.csv")
        if ge_path:
            self._load_matrix(
                path       = ge_path,
                table      = "gene_effect",
                value_col  = "effect_score",
                threshold  = _EFFECT_THRESH,
                keep_below = True,    # 保留 < 阈值
                sql        = (
                    "INSERT INTO gene_effect "
                    "(model_id, gene_symbol, entrez_id, effect_score) "
                    "VALUES (?, ?, ?, ?)"
                ),
            )
        else:
            self.log.error("  [DepMap] CRISPRGeneEffect.csv 缺失")

        # ③ gene_dependency（可选）
        gd_path = by_name.get("CRISPRGeneDependency.csv")
        if gd_path:
            self._load_matrix(
                path       = gd_path,
                table      = "gene_dependency",
                value_col  = "probability",
                threshold  = _DEP_THRESH,
                keep_below = False,   # 保留 > 阈值
                sql        = (
                    "INSERT INTO gene_dependency "
                    "(model_id, gene_symbol, entrez_id, probability) "
                    "VALUES (?, ?, ?, ?)"
                ),
            )
        else:
            self.log.info("  [DepMap] CRISPRGeneDependency.csv 缺失，跳过。")

        # ④ gene_expression（可选）
        expr_path = by_name.get("OmicsExpressionProteinCodingGenesTPMLogp1.csv")
        if expr_path:
            self._load_matrix(
                path       = expr_path,
                table      = "gene_expression",
                value_col  = "tpm_log1p",
                threshold  = _EXPR_THRESH,
                keep_below = False,   # 保留 > 阈值
                sql        = (
                    "INSERT INTO gene_expression "
                    "(model_id, gene_symbol, entrez_id, tpm_log1p) "
                    "VALUES (?, ?, ?, ?)"
                ),
            )
        else:
            self.log.info("  [DepMap] OmicsExpression CSV 缺失，跳过。")

        for tbl in ("cell_lines", "gene_effect", "gene_dependency", "gene_expression"):
            n = self.conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
            self.log.info(f"  {tbl:<35} {n:>10,} 条")

    # ------------------------------------------------------------------ #
    # cell_lines                                                           #
    # ------------------------------------------------------------------ #

    def _load_cell_lines(self, path: Path):
        """
        解析 Model.csv → cell_lines 表。

        Model.csv 列（24Q2）：
          ModelID / CellLineName / StrippedCellLineName / CCLEName /
          RRID / COSMICID / ... / OncotreeLineage / OncotreePrimaryDisease /
          OncotreeSubtype / GrowthPattern / ... / MSIStatus / ...
        列名可能随版本变化，用 header 动态定位。
        """
        self.log.info("  [DepMap] 加载 Model.csv...")
        df = pd.read_csv(path, dtype=str, low_memory=False)
        df.columns = df.columns.str.strip()

        def col(candidates: list[str]) -> str | None:
            """从候选列名中找第一个存在的列，不区分大小写。"""
            lower = {c.lower(): c for c in df.columns}
            for c in candidates:
                if c.lower() in lower:
                    return lower[c.lower()]
            return None

        mid_col    = col(["ModelID", "StrippedCellLineName", "model_id"])
        ccle_col   = col(["CCLEName", "CCLE_Name", "ccle_name"])
        name_col   = col(["CellLineName", "cell_line_name"])
        dis_col    = col(["OncotreePrimaryDisease", "primary_disease", "Disease"])
        lin_col    = col(["OncotreeLineage", "lineage"])
        sub_col    = col(["OncotreeSubtype", "lineage_subtype"])
        msi_col    = col(["MSIStatus", "msi_status"])
        grow_col   = col(["GrowthPattern", "growth_pattern"])

        if not mid_col:
            self.log.error("  [DepMap] Model.csv 找不到 ModelID 列")
            return

        rows = []
        for _, row in df.iterrows():
            def g(c):
                if c and pd.notna(row.get(c, "")):
                    v = str(row[c]).strip()
                    return v if v and v.lower() != "nan" else None
                return None

            rows.append((
                g(mid_col),
                g(ccle_col),
                g(name_col),
                g(dis_col),
                g(lin_col),
                g(sub_col),
                g(msi_col),
                g(grow_col),
            ))

        with self.conn:
            self.conn.executemany(
                "INSERT OR IGNORE INTO cell_lines "
                "(model_id, ccle_name, cell_line_name, primary_disease, "
                "lineage, lineage_subtype, msi_status, growth_pattern) "
                "VALUES (?,?,?,?,?,?,?,?)",
                rows,
            )
        self.log.info(f"    cell_lines: {len(rows):,} 条")

    # ------------------------------------------------------------------ #
    # 宽表 → 长表（gene_effect / gene_dependency / gene_expression）       #
    # ------------------------------------------------------------------ #

    def _load_matrix(
        self,
        path: Path,
        table: str,
        value_col: str,
        threshold: float,
        keep_below: bool,
        sql: str,
    ):
        """
        通用宽表→长表转换 + 阈值过滤 + 批量写入。

        宽表格式：
          行：细胞系（model_id，如 ACH-001234）
          列：基因（如 "EGFR (1956)"）
          值：连续数值（effect_score / probability / tpm_log1p）

        keep_below=True  → 保留 value < threshold（gene_effect）
        keep_below=False → 保留 value > threshold（gene_dependency / expression）

        内存策略：
          整张矩阵约 200MB CSV，pandas read_csv 后约 800MB 内存（float64）。
          stack() 后立即过滤，不在内存中保留完整长表，按批写入 SQLite。
        """
        self.log.info(
            f"  [DepMap] 加载 {path.name} → {table} "
            f"（{'<' if keep_below else '>'} {threshold}）..."
        )
        try:
            # 先读取，再对数据列单独转 float32
            # pandas 2.x 中 dtype="float32" 会尝试转换 index 列导致报错
            df = pd.read_csv(path, index_col=0)
            df = df.astype("float32")
        except Exception as e:
            self.log.error(f"  [DepMap] 读取 {path.name} 失败: {e}")
            return

        # index 是 model_id（如 ACH-001234）
        df.index.name = "model_id"

        # 过滤列：转 long 之前，先去掉全为 NaN 的行/列节省内存
        df.dropna(axis=0, how="all", inplace=True)
        df.dropna(axis=1, how="all", inplace=True)

        self.log.info(
            f"    矩阵大小：{df.shape[0]} 细胞系 × {df.shape[1]} 基因"
        )

        # 宽→长
        series = df.stack(dropna=True)   # MultiIndex: (model_id, gene_col)
        del df   # 释放内存

        # 阈值过滤
        if keep_below:
            series = series[series < threshold]
        else:
            series = series[series > threshold]

        self.log.info(f"    过滤后：{len(series):,} 行")

        # 批量写入
        batch: list[tuple] = []
        total = 0

        for (model_id, gene_col), value in series.items():
            gene_symbol, entrez_id = _parse_gene_col(str(gene_col))
            batch.append((model_id, gene_symbol, entrez_id, float(value)))
            total += 1

            if len(batch) >= _BATCH:
                with self.conn:
                    self.conn.executemany(sql, batch)
                batch = []
                if total % 500_000 == 0:
                    self.log.info(f"    已写入 {total:,} 行...")

        if batch:
            with self.conn:
                self.conn.executemany(sql, batch)

        self.log.info(f"    {table}: {total:,} 条写入完成")
