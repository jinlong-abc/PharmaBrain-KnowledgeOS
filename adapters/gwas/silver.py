"""
GWAS Catalog 银层 Adapter

输入（来自铜层）：
  gwas-catalog-associations.tsv  — 核心关联（~106 万行）
  gwas-catalog-studies.tsv       — 研究元数据（按 PUBMEDID 去重）
  gwas-efo-trait-mappings.tsv    — EFO 性状注释（trait 名 → EFO/MONDO ID）

输出：gwas.db 中的 3 张表：

  associations（~106 万行）
    核心：rsID × 性状 × 研究，p-value / OR-β / 风险等位基因
    已预计算 pvalue_mlog，金层直接按阈值过滤（≥7.3 ≈ 5×10⁻⁸）

  studies（~6 万行，按 PUBMEDID 去重）
    研究元数据：作者、期刊、样本量

  traits（~3 万行，按 EFO ID 去重）
    EFO/MONDO 性状注册表；term_id 格式与 ontology.db 一致

PVALUE_MLOG：文件中已有 -log10(p) 列，直接读取，无需重算。
rsID：取 SNPS 列（多 SNP 情况取第一个），与 clinvar.db 通过 rs_id 桥接。
EFO 规范化：URI http://purl.obolibrary.org/obo/MONDO_0002974 → MONDO:0002974
             URI http://www.ebi.ac.uk/efo/EFO_0000616       → EFO:0000616
"""
import logging
from pathlib import Path

from core.base_silver import BaseSilver

_BATCH_SIZE = 10_000

# 关联文件列索引（0-based）
_A = {
    "pubmed_id":      1,
    "trait_name":     7,
    "chr_id":        11,
    "chr_pos":       12,
    "mapped_gene":   14,
    "snp_risk":      20,   # "rs123-A"
    "snps":          21,   # "rs123"
    "context":       24,
    "risk_af":       26,
    "p_value":       27,
    "pvalue_mlog":   28,
    "or_beta":       30,
    "ci_95":         31,
}

# 研究文件列索引（0-based）
_S = {
    "pubmed_id":   1,
    "first_author":2,
    "date":        3,
    "journal":     4,
    "title":       6,
    "trait_name":  7,
    "sample_size": 8,
    "platform":   10,
}


def _uri_to_efo_id(uri: str) -> str | None:
    """
    将 EFO/MONDO/HP OBO URI 转换为 CURIE 格式。
    http://purl.obolibrary.org/obo/MONDO_0002974 → MONDO:0002974
    http://www.ebi.ac.uk/efo/EFO_0000616         → EFO:0000616
    """
    if not uri:
        return None
    # 取最后一段路径
    last = uri.rstrip("/").split("/")[-1]
    # OBO 格式：MONDO_0002974 → MONDO:0002974
    if "_" in last:
        parts = last.split("_", 1)
        return f"{parts[0]}:{parts[1]}"
    return None


def _safe_float(s: str) -> float | None:
    try:
        return float(s.strip())
    except (ValueError, AttributeError):
        return None


def _safe_int(s: str) -> int | None:
    try:
        return int(s.strip().split(".")[0])
    except (ValueError, AttributeError):
        return None


def _first_rsid(snps_field: str) -> str | None:
    """SNPS 列可能有多个逗号/空格分隔的 rsID，取第一个有效 rs... ID。"""
    if not snps_field:
        return None
    for tok in snps_field.replace(",", " ").split():
        tok = tok.strip()
        if tok.startswith("rs") or tok.startswith("RS"):
            return tok
    return snps_field.strip() or None


class GWASSilver(BaseSilver):

    def __init__(self, db_path: Path, logger: logging.Logger):
        super().__init__(db_path, logger)

    # ------------------------------------------------------------------ #
    # 建表                                                                 #
    # ------------------------------------------------------------------ #

    def _init_tables(self):
        with self.conn:
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS traits (
                    efo_id       TEXT PRIMARY KEY,   -- "EFO:0001360" / "MONDO:0005148"
                    trait_name   TEXT NOT NULL,       -- 原始性状名（GWAS Catalog 使用）
                    uri          TEXT                 -- 原始 OBO URI
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_traits_name ON traits(trait_name)"
            )

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS studies (
                    pubmed_id    TEXT PRIMARY KEY,
                    first_author TEXT,
                    pub_date     TEXT,
                    journal      TEXT,
                    title        TEXT,
                    sample_size  TEXT,
                    platform     TEXT
                )
            """)

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS associations (
                    assoc_id     INTEGER PRIMARY KEY AUTOINCREMENT,
                    pubmed_id    TEXT NOT NULL,    -- FK → studies.pubmed_id
                    trait_name   TEXT NOT NULL,    -- DISEASE/TRAIT (原始)
                    efo_id       TEXT,             -- FK → traits.efo_id（ontology.db 桥接键）
                    rsid         TEXT,             -- rs... ID（clinvar.db 桥接键）
                    risk_allele  TEXT,             -- 风险等位基因
                    chr_id       TEXT,
                    chr_pos      INTEGER,
                    mapped_gene  TEXT,
                    context      TEXT,             -- intron_variant / missense_variant...
                    risk_af      REAL,             -- 风险等位基因频率
                    p_value      REAL,
                    pvalue_mlog  REAL,             -- -log10(p)，已预计算
                    or_beta      REAL,             -- OR（>1）或 β 系数（<0 或 float）
                    ci_95        TEXT              -- "95% CI [1.04-1.09]"
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_assoc_rsid    ON associations(rsid)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_assoc_efo     ON associations(efo_id)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_assoc_pmlog   ON associations(pvalue_mlog)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_assoc_pubmed  ON associations(pubmed_id)"
            )

    # ------------------------------------------------------------------ #
    # 主入口                                                               #
    # ------------------------------------------------------------------ #

    def run(self, file_paths: list[Path], version_tag: str, force: bool = False):
        if not force:
            count = self.conn.execute("SELECT COUNT(*) FROM associations").fetchone()[0]
            if count > 0:
                self.log.info(
                    f"银层 [GWAS] 已有 {count:,} 条关联，跳过重建。"
                    " 使用 --force-silver 强制重建。"
                )
                return

        by_name = {p.name: p for p in file_paths}

        # 1. traits（EFO 映射，构建 dict 供 associations 用）
        trait_efo: dict[str, tuple[str, str]] = {}  # trait_name → (efo_id, uri)
        traits_path = by_name.get("gwas-efo-trait-mappings.tsv")
        if traits_path:
            trait_efo = self._load_traits(traits_path)
        else:
            self.log.warning("  [GWAS] gwas-efo-trait-mappings.tsv 缺失，EFO 桥接将为空。")

        # 2. studies
        studies_path = by_name.get("gwas-catalog-studies.tsv")
        if studies_path:
            self._load_studies(studies_path)
        else:
            self.log.warning("  [GWAS] gwas-catalog-studies.tsv 缺失，跳过。")

        # 3. associations
        assoc_path = by_name.get("gwas-catalog-associations.tsv")
        if assoc_path:
            self._load_associations(assoc_path, trait_efo)
        else:
            self.log.warning("  [GWAS] gwas-catalog-associations.tsv 缺失，跳过。")

        # 统计
        for tbl in ("traits", "studies", "associations"):
            n = self.conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
            self.log.info(f"  {tbl:<14} {n:>10,} 条")

    # ------------------------------------------------------------------ #
    # traits                                                               #
    # ------------------------------------------------------------------ #

    def _load_traits(self, path: Path) -> dict[str, tuple[str, str]]:
        """
        解析 gwas-efo-trait-mappings.tsv → traits 表 + 返回 dict。
        列：Disease trait | EFO term | EFO URI | Parent term | Parent URI
        """
        self.log.info("  [GWAS] 加载 EFO 性状映射...")
        trait_efo: dict[str, tuple[str, str]] = {}
        rows: list[tuple] = []
        seen_efo: set[str] = set()

        with open(path, "r", encoding="utf-8", errors="replace") as f:
            header = True
            for line in f:
                if header:
                    header = False
                    continue
                cols = line.rstrip("\n").split("\t")
                if len(cols) < 3:
                    continue
                trait_name = cols[0].strip()
                uri = cols[2].strip()
                efo_id = _uri_to_efo_id(uri)
                if not trait_name or not efo_id:
                    continue

                trait_efo[trait_name] = (efo_id, uri)

                if efo_id not in seen_efo:
                    rows.append((efo_id, cols[1].strip(), uri))
                    seen_efo.add(efo_id)

        with self.conn:
            self.conn.executemany(
                "INSERT OR IGNORE INTO traits (efo_id,trait_name,uri) VALUES (?,?,?)",
                rows,
            )
        self.log.info(f"    traits: {len(rows):,} 条（按 EFO ID 去重）")
        return trait_efo

    # ------------------------------------------------------------------ #
    # studies                                                              #
    # ------------------------------------------------------------------ #

    def _load_studies(self, path: Path):
        """
        解析 gwas-catalog-studies.tsv → studies 表（按 PUBMEDID 去重）。
        文件每个 PUBMEDID 可能有多行（不同 trait），只取首行。
        """
        self.log.info("  [GWAS] 加载研究元数据...")
        seen: set[str] = set()
        rows: list[tuple] = []

        with open(path, "r", encoding="utf-8", errors="replace") as f:
            header = True
            for line in f:
                if header:
                    header = False
                    continue
                cols = line.rstrip("\n").split("\t")
                if len(cols) <= max(_S.values()):
                    continue
                pmid = cols[_S["pubmed_id"]].strip()
                if not pmid or pmid in seen:
                    continue
                seen.add(pmid)
                rows.append((
                    pmid,
                    cols[_S["first_author"]].strip(),
                    cols[_S["date"]].strip(),
                    cols[_S["journal"]].strip(),
                    cols[_S["title"]].strip(),
                    cols[_S["sample_size"]].strip(),
                    cols[_S["platform"]].strip(),
                ))

        with self.conn:
            self.conn.executemany(
                "INSERT OR IGNORE INTO studies "
                "(pubmed_id,first_author,pub_date,journal,title,sample_size,platform) "
                "VALUES (?,?,?,?,?,?,?)",
                rows,
            )
        self.log.info(f"    studies: {len(rows):,} 条（去重后）")

    # ------------------------------------------------------------------ #
    # associations                                                         #
    # ------------------------------------------------------------------ #

    def _load_associations(self, path: Path, trait_efo: dict):
        """
        流式解析 gwas-catalog-associations.tsv → associations 表。
        """
        self.log.info(
            "  [GWAS] 加载关联（流式，~106 万行）..."
        )
        sql = """
            INSERT INTO associations
              (pubmed_id, trait_name, efo_id, rsid, risk_allele,
               chr_id, chr_pos, mapped_gene, context,
               risk_af, p_value, pvalue_mlog, or_beta, ci_95)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """
        batch: list[tuple] = []
        total = 0

        with open(path, "r", encoding="utf-8", errors="replace") as f:
            header = True
            for line in f:
                if header:
                    header = False
                    continue
                cols = line.rstrip("\n").split("\t")
                if len(cols) <= max(_A.values()):
                    continue

                def col(key):
                    return cols[_A[key]].strip()

                trait_name = col("trait_name")
                efo_id = trait_efo.get(trait_name, (None, None))[0]

                # rsID：SNPS 列，多值取第一个
                rsid = _first_rsid(col("snps"))

                # 风险等位基因：从 "rs123-A" 中提取 "A"
                snp_risk_raw = col("snp_risk")
                risk_allele = None
                if "-" in snp_risk_raw:
                    risk_allele = snp_risk_raw.rsplit("-", 1)[-1] or None

                batch.append((
                    col("pubmed_id"),
                    trait_name,
                    efo_id,
                    rsid,
                    risk_allele,
                    col("chr_id") or None,
                    _safe_int(col("chr_pos")),
                    col("mapped_gene") or None,
                    col("context") or None,
                    _safe_float(col("risk_af")),
                    _safe_float(col("p_value")),
                    _safe_float(col("pvalue_mlog")),
                    _safe_float(col("or_beta")),
                    col("ci_95") or None,
                ))
                total += 1

                if len(batch) >= _BATCH_SIZE:
                    with self.conn:
                        self.conn.executemany(sql, batch)
                    batch = []
                    if total % 100_000 == 0:
                        self.log.info(f"    已处理 {total:,} 行...")

        if batch:
            with self.conn:
                self.conn.executemany(sql, batch)

        self.log.info(f"    associations: {total:,} 条")
