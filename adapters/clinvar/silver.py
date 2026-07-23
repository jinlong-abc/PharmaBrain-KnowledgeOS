"""
ClinVar 银层 Adapter

输入（来自铜层）：
  variant_summary.txt.gz  — 核心，每行=一个变异×一个基因组版本，含致病性+基因+疾病+坐标
  var_citation.txt        — 变异→PubMed 引用（两列：VariationID, PMID）

输出：clinvar.db 中的 3 张表：
  variants           — 变异维度主表（只保留 GRCh38，~150 万行）
  variant_conditions — 变异×疾病事实表（从 PhenotypeList/PhenotypeIDS 展开，~300 万行）
  variant_citations  — 变异→PubMed 引用（轻量，行数待定）

银层原则：
  - 只保留 Assembly == "GRCh38" 的行（variant_summary 每变异有 GRCh37/GRCh38 各一行）
  - review_stars 从 review_status 文本派生（0–4），是金层过滤高置信变异的关键字段
  - clinsig_simple 直接来自 ClinSigSimple 列（ClinVar 官方提供，-1/0/1）
  - 疾病展开：PhenotypeList 和 PhenotypeIDS 均以 "|" 分隔，zip 配对后一病一行
  - condition_source 从 condition_id 前缀派生（MedGen/OMIM/MONDO/Orphanet/HP）
  - variant_summary 有表头（第一行以 #AlleleID 开头），需跳过
"""
import gzip
import logging
from pathlib import Path

from core.base_silver import BaseSilver

_BATCH_SIZE = 10_000
_ASSEMBLY = "GRCh38"

# variant_type → variant_type_std 标准化映射
_TYPE_STD = {
    "single nucleotide variant": "SNV",
    "snv": "SNV",
    "deletion": "Deletion",
    "insertion": "Insertion",
    "duplication": "Duplication",
    "indel": "Indel",
    "inversion": "Inversion",
    "copy number gain": "CNV",
    "copy number loss": "CNV",
    "copy number variation": "CNV",
    "microsatellite": "Microsatellite",
    "short tandem repeat": "Microsatellite",
    "translocation": "Translocation",
    "complex": "Complex",
    "fusion": "Fusion",
    "protein only": "ProteinOnly",
    "no sequence alteration": "NoAlteration",
}


def _std_type(raw: str) -> str:
    return _TYPE_STD.get(raw.strip().lower(), "Other")


# review_status → review_stars 映射
_STARS = {
    "practice guideline": 4,
    "reviewed by expert panel": 3,
    "criteria provided, multiple submitters, no conflicts": 2,
    "criteria provided, single submitter": 1,
    "criteria provided, conflicting classifications": 1,
    "criteria provided, conflicting interpretations": 1,  # 旧版本写法
    "no assertion criteria provided": 0,
    "no assertion provided": 0,
    "no classification provided": 0,
    "no classifications from unflagged records": 0,
}


def _review_stars(review_status: str) -> int:
    return _STARS.get(review_status.strip().lower(), 0)


def _parse_condition_source(condition_id: str) -> str:
    """从 'MedGen:C0023418' 等格式提取来源前缀。"""
    if ":" in condition_id:
        return condition_id.split(":")[0]
    return "Unknown"


class ClinVarSilver(BaseSilver):

    def __init__(self, db_path: Path, logger: logging.Logger):
        super().__init__(db_path, logger)

    # ------------------------------------------------------------------ #
    # 建表                                                                 #
    # ------------------------------------------------------------------ #

    def _init_tables(self):
        with self.conn:
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS variants (
                    variation_id    INTEGER PRIMARY KEY,  -- ClinVar VariationID
                    name            TEXT,                 -- HGVS-like 变异全称
                    variant_type    TEXT,                 -- SNV / Deletion / Insertion / ...
                    gene_symbol     TEXT,                 -- 接驳 uniprot.db proteins.gene_name
                    ncbi_gene_id    INTEGER,              -- 接驳 opentargets.db targets
                    chromosome      TEXT,                 -- 1-22 / X / Y / MT
                    pos_start       INTEGER,              -- GRCh38 坐标
                    pos_stop        INTEGER,
                    ref_allele      TEXT,
                    alt_allele      TEXT,
                    rs_id           INTEGER,              -- dbSNP rsID（NULL 表示无）
                    origin          TEXT,                 -- germline / somatic / both / ...
                    review_status   TEXT,                 -- 原始文本
                    review_stars    INTEGER,              -- 0-4，金层过滤高置信变异的关键字段
                    num_submitters  INTEGER,
                    last_evaluated  TEXT,
                    variant_type_std TEXT  -- SNV/Deletion/Insertion/CNV/… 标准化类别
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_var_gene ON variants(gene_symbol)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_var_rs ON variants(rs_id)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_var_chr ON variants(chromosome, pos_start)"
            )

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS variant_conditions (
                    variation_id          INTEGER NOT NULL,   -- FK → variants
                    condition_name        TEXT,               -- 疾病/表型名称（人类可读）
                    condition_id          TEXT NOT NULL,      -- MedGen:C... / OMIM:... / MONDO:...
                    condition_source      TEXT,               -- MedGen / OMIM / MONDO / Orphanet / HP
                    clinical_significance TEXT,               -- Pathogenic / Likely pathogenic / VUS / ...
                    clinsig_simple        INTEGER,            -- -1=Benign, 0=VUS/Uncertain, 1=Pathogenic
                    PRIMARY KEY (variation_id, condition_id)
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_vc_cond ON variant_conditions(condition_id)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_vc_clinsig ON variant_conditions(clinsig_simple)"
            )

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS variant_citations (
                    variation_id  INTEGER NOT NULL,  -- FK → variants
                    pmid          INTEGER NOT NULL,  -- PubMed ID
                    PRIMARY KEY (variation_id, pmid)
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_vcit_pmid ON variant_citations(pmid)"
            )

    # ------------------------------------------------------------------ #
    # 主入口                                                               #
    # ------------------------------------------------------------------ #

    def run(self, file_paths: list[Path], version_tag: str, force: bool = False):
        if not force:
            count = self.conn.execute("SELECT COUNT(*) FROM variants").fetchone()[0]
            if count > 0:
                self.log.info(
                    f"银层 [ClinVar] 已有 {count} 条变异，跳过重建。使用 --force-silver 强制重建。"
                )
                return

        by_name = {p.name: p for p in file_paths}

        self._load_variants_and_conditions(by_name.get("variant_summary.txt.gz"))
        self._load_citations(by_name.get("var_citation.txt"))

        for tbl in ("variants", "variant_conditions", "variant_citations"):
            n = self.conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
            self.log.info(f"  {tbl:<25} {n:>10,} 条")

    # ------------------------------------------------------------------ #
    # 各表加载                                                             #
    # ------------------------------------------------------------------ #

    def _load_variants_and_conditions(self, path: Path | None):
        """
        variant_summary.txt.gz → variants 表 + variant_conditions 表。
        一次扫描文件，同时填充两张表，避免重复 IO。
        过滤：只保留 Assembly == "GRCh38" 的行。
        """
        if not path or not path.exists():
            self.log.warning("  [ClinVar] variant_summary.txt.gz 缺失，跳过。")
            return
        self.log.info("  加载 variants + variant_conditions（过滤 GRCh38）...")

        var_sql = """
            INSERT OR IGNORE INTO variants
            (variation_id, name, variant_type, gene_symbol, ncbi_gene_id,
             chromosome, pos_start, pos_stop, ref_allele, alt_allele,
             rs_id, origin, review_status, review_stars, num_submitters, last_evaluated,
             variant_type_std)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        cond_sql = """
            INSERT OR IGNORE INTO variant_conditions
            (variation_id, condition_name, condition_id, condition_source,
             clinical_significance, clinsig_simple)
            VALUES (?, ?, ?, ?, ?, ?)
        """

        var_batch, cond_batch = [], []
        var_total = cond_total = 0

        # variant_summary.txt 列索引（表头以 # 开头）：
        # 0:AlleleID  1:Type  2:Name  3:GeneID  4:GeneSymbol  5:HGNC_ID
        # 6:ClinicalSignificance  7:ClinSigSimple  8:LastEvaluated  9:RS#(dbSNP)
        # 10:nsv/esv  11:RCVaccession  12:PhenotypeIDS  13:PhenotypeList
        # 14:Origin  15:OriginSimple  16:Assembly  17:ChromosomeAccession
        # 18:Chromosome  19:Start  20:Stop  21:ReferenceAllele  22:AlternateAllele
        # 23:Cytogenetic  24:ReviewStatus  25:NumberSubmitters  26:Guidelines
        # 27:TestedInGTR  28:OtherIDs  29:SubmitterCategories  30:VariationID
        # 31:PositionVCF  32:ReferenceAlleleVCF  33:AlternateAlleleVCF

        with gzip.open(path, "rt", encoding="utf-8") as f:
            for line in f:
                # 跳过表头（以 # 开头）和空行
                if line.startswith("#") or not line.strip():
                    continue

                cols = line.rstrip("\n").split("\t")
                if len(cols) < 34:
                    continue

                # 只保留 GRCh38
                if cols[16] != _ASSEMBLY:
                    continue

                # --- variants 行 ---
                try:
                    variation_id = int(cols[30])
                except ValueError:
                    continue

                rs_raw = cols[9].strip()
                rs_id = int(rs_raw) if rs_raw and rs_raw != "-1" and rs_raw.lstrip("-").isdigit() else None

                gene_id_raw = cols[3].strip()
                ncbi_gene_id = int(gene_id_raw) if gene_id_raw and gene_id_raw.isdigit() else None

                num_sub_raw = cols[25].strip()
                num_submitters = int(num_sub_raw) if num_sub_raw.isdigit() else None

                try:
                    pos_start = int(cols[19]) if cols[19].strip() else None
                    pos_stop  = int(cols[20]) if cols[20].strip() else None
                except ValueError:
                    pos_start = pos_stop = None

                review_status = cols[24].strip()

                variant_type_raw = cols[1].strip()
                var_batch.append((
                    variation_id,
                    cols[2].strip(),            # name
                    variant_type_raw,           # variant_type
                    cols[4].strip() or None,    # gene_symbol
                    ncbi_gene_id,
                    cols[18].strip() or None,   # chromosome
                    pos_start,
                    pos_stop,
                    cols[32].strip() or None,   # ref_allele (VCF)
                    cols[33].strip() or None,   # alt_allele (VCF)
                    rs_id,
                    cols[15].strip() or None,   # origin (simple)
                    review_status,
                    _review_stars(review_status),
                    num_submitters,
                    cols[8].strip() or None,    # last_evaluated
                    _std_type(variant_type_raw),
                ))

                # --- variant_conditions 展开 ---
                clin_sig = cols[6].strip()
                clinsig_simple_raw = cols[7].strip()
                try:
                    clinsig_simple = int(clinsig_simple_raw)
                except ValueError:
                    clinsig_simple = None

                pheno_ids   = [x.strip() for x in cols[12].split("|") if x.strip()]
                pheno_names = [x.strip() for x in cols[13].split("|") if x.strip()]

                # zip 配对；若长度不一致用空字符串补齐
                max_len = max(len(pheno_ids), len(pheno_names))
                for i in range(max_len):
                    cid  = pheno_ids[i]   if i < len(pheno_ids)   else ""
                    name = pheno_names[i] if i < len(pheno_names) else ""
                    # 跳过无意义的占位值
                    if not cid or cid in ("not provided", "not specified"):
                        continue
                    cond_batch.append((
                        variation_id,
                        name or None,
                        cid,
                        _parse_condition_source(cid),
                        clin_sig or None,
                        clinsig_simple,
                    ))

                # 分批写入
                if len(var_batch) >= _BATCH_SIZE:
                    with self.conn:
                        self.conn.executemany(var_sql, var_batch)
                        self.conn.executemany(cond_sql, cond_batch)
                    var_total  += len(var_batch)
                    cond_total += len(cond_batch)
                    var_batch, cond_batch = [], []
                    if var_total % 200_000 == 0:
                        self.log.info(f"    已处理 {var_total:,} 条变异...")

        # 最后一批
        if var_batch:
            with self.conn:
                self.conn.executemany(var_sql, var_batch)
                self.conn.executemany(cond_sql, cond_batch)
            var_total  += len(var_batch)
            cond_total += len(cond_batch)

        self.log.info(f"    variants: {var_total:,} 条（GRCh38）")
        self.log.info(f"    variant_conditions: {cond_total:,} 条")

    def _load_citations(self, path: Path | None):
        """
        var_citation.txt → variant_citations 表。
        格式：两列 TSV，无表头：VariationID  PMID
        """
        if not path or not path.exists():
            self.log.warning("  [ClinVar] var_citation.txt 缺失，跳过。")
            return
        self.log.info("  加载 variant_citations...")

        rows = []
        with open(path, encoding="utf-8") as f:
            for line in f:
                cols = line.rstrip("\n").split("\t")
                if len(cols) < 2:
                    continue
                try:
                    variation_id = int(cols[0].strip())
                    pmid         = int(cols[1].strip())
                except ValueError:
                    continue
                rows.append((variation_id, pmid))

                if len(rows) >= _BATCH_SIZE:
                    with self.conn:
                        self.conn.executemany(
                            "INSERT OR IGNORE INTO variant_citations (variation_id, pmid) VALUES (?, ?)",
                            rows,
                        )
                    rows = []

        if rows:
            with self.conn:
                self.conn.executemany(
                    "INSERT OR IGNORE INTO variant_citations (variation_id, pmid) VALUES (?, ?)",
                    rows,
                )
        total = self.conn.execute("SELECT COUNT(*) FROM variant_citations").fetchone()[0]
        self.log.info(f"    variant_citations: {total:,} 条")
