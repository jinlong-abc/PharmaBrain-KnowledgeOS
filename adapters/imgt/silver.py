"""
IMGT 银层 Adapter

一张表：germline_genes

设计原则：
    IMGT 银层的职责很单纯——解析胚系基因 FASTA，建立规范化的参考序列表。
    这张表本身不做分析；它是 gold 层 ANARCI 注释流程的后台参考，
    以及 SAbDab/Thera-SAbDab chain_pairs.heavy_subclass 字段的胚系家族来源。

FASTA 头行解析（IMGT V-QUEST 格式）：

    >M99641|IGHV1-2*01|Homo sapiens|F|V-REGION|1..296|296 nt|rev-compl| | | | |
     ^       ^           ^           ^ ^
     |       |           |           | region_type
     |       |           |           functional
     |       |           species
     |       allele_name
     imgt_accession (GenBank)

    字段用 | 分隔，空字段保留（| |）

allele_name 解析（示例：IGHV1-2*01）：
    chain_type   = IGH   (前3字符)
    region       = V     (第4字符)
    gene         = IGHV1-2  (allele 中 * 之前的部分)
    gene_family  = IGHV1    (gene 中连字符之前的部分，D/J 基因无连字符则等于 gene)
    allele_num   = 01    (* 之后的部分)

功能性说明（functional 字段）：
    F   = Functional — 完整 V(D)J 重排，能产生正常免疫球蛋白
    P   = Pseudogene — 有致死性突变（提前终止/移码），不产生功能蛋白
    ORF = Open Reading Frame — 有完整编码序列但不常见（等位基因频率极低）

为什么保留 P 和 ORF：
    ① 抗体测序时偶尔会注释到 P/ORF 等位基因（突变频率高的个体）
    ② 研究抗体多样性时需要完整的等位基因参考集
    ③ 铜层原则：宁冗余勿遗漏，gold 层按需过滤

序列说明：
    nt_sequence：去除 IMGT 空位（...）后的纯核苷酸序列（用于 BLAST/ANARCI）
    nt_gapped：含 IMGT 间隙字符（...）的原始序列（用于 IMGT 编号位置对应）
    不存储氨基酸序列：
        V 基因翻译需要知道读码框，D 基因很短（~23nt），J 基因是部分序列
        ANARCI 在运行时直接翻译，不需要预存 AA

跨库索引映射：

    germline_genes.allele → therasabdab.db sequences.germline_v
        ANARCI 对 Thera-SAbDab 序列注释后，将 V 基因分配写回此字段
        （当前为 NULL，gold 层完成 ANARCI 注释后填充）

    germline_genes.allele → sabdab.db chain_pairs.heavy_subclass / light_subclass
        注意：SAbDab 的 heavy_subclass 是家族级别（IGHV3），不是完整等位基因名
        精确匹配：allele LIKE heavy_subclass || '%'
        示例：chain_pairs.heavy_subclass='IGHV3' → germline_genes.allele LIKE 'IGHV3%'

    germline_genes（V 基因）→ gold 层 ANARCI 注释 → therasabdab.db sequences
        核心 gold 层工作流：
          1. 读取 therasabdab sequences 表的 vh_sequence/vl_sequence
          2. ANARCI(sequence, scheme='imgt') → V 基因名 + CDR 位置
          3. 用 IMGT V-QUEST 胚系序列计算相似度（V 基因人源化评分）
          4. 回写 sequences.germline_v / cdr1 / cdr2 / cdr3
"""
import logging
import re
from pathlib import Path
from typing import Optional

from core.base_silver import BaseSilver

# IMGT FASTA 头中的功能性代码
_VALID_FUNCTIONAL = {"F", "P", "ORF", "[F]", "[P]", "(F)", "(ORF)"}

# 从文件名推断 region 类型（备用，当头信息解析失败时使用）
_FILENAME_TO_REGION = {
    "IGHV": "V", "IGKV": "V", "IGLV": "V",
    "IGHD": "D",
    "IGHJ": "J", "IGKJ": "J", "IGLJ": "J",
}


class IMGTSilver(BaseSilver):

    def _init_tables(self):
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS germline_genes (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                allele          TEXT    NOT NULL UNIQUE,
                gene            TEXT    NOT NULL,
                gene_family     TEXT    NOT NULL,
                chain_type      TEXT    NOT NULL,
                region          TEXT    NOT NULL,
                functional      TEXT,
                nt_sequence     TEXT,
                nt_gapped       TEXT,
                nt_length       INTEGER,
                imgt_accession  TEXT,
                source_file     TEXT
            )
        """)
        # 核心查询索引
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_imgt_allele "
            "ON germline_genes (allele)"
        )
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_imgt_gene "
            "ON germline_genes (gene)"
        )
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_imgt_family "
            "ON germline_genes (gene_family)"
        )
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_imgt_region "
            "ON germline_genes (chain_type, region)"
        )
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_imgt_functional "
            "ON germline_genes (functional)"
        )
        self.conn.commit()

    # ------------------------------------------------------------------ #

    def run(self, file_paths: list[Path], version_tag: str, force: bool = False):
        if force:
            self.log.info("银层 [IMGT] force=True，清空已有数据...")
            self.conn.execute("DELETE FROM germline_genes")
            self.conn.commit()

        n_existing = self.conn.execute(
            "SELECT COUNT(*) FROM germline_genes"
        ).fetchone()[0]
        if n_existing > 0 and not force:
            self.log.info(
                f"银层 [IMGT] 已有 {n_existing:,} 条 germline_genes，"
                "跳过（--force 重建）"
            )
            return

        total_inserted = 0
        for fasta_path in sorted(file_paths):
            n = self._load_fasta(fasta_path)
            total_inserted += n

        n_final = self.conn.execute(
            "SELECT COUNT(*) FROM germline_genes"
        ).fetchone()[0]
        self.log.info(
            f"银层 [IMGT] 完成：germline_genes={n_final:,} 条等位基因"
        )

    # ------------------------------------------------------------------ #

    def _load_fasta(self, path: Path) -> int:
        """解析一个 FASTA 文件，插入 germline_genes 表。返回插入行数。"""
        # 从文件名推断 region 类型（备用）
        stem = path.stem.upper()   # e.g. "IGHV"
        fallback_region = _FILENAME_TO_REGION.get(stem, "V")

        self.log.info(f"银层 [IMGT] 解析 {path.name}...")

        records = list(_parse_fasta(path))
        self.log.info(f"  {path.name}：读取 {len(records)} 条序列")

        rows: list[tuple] = []
        for header, nt_gapped in records:
            parsed = _parse_header(header)
            if parsed is None:
                self.log.debug(f"  无法解析头行，跳过：{header[:80]}")
                continue

            allele, accession, functional = parsed
            gene, gene_family, chain_type, region = _parse_allele_name(
                allele, fallback_region
            )
            if gene is None:
                self.log.debug(f"  无法解析等位基因名，跳过：{allele}")
                continue

            # 去除 IMGT 间隙字符（点）得到纯核苷酸序列
            nt_seq = re.sub(r"[.\s]", "", nt_gapped).upper()
            nt_len = len(nt_seq) if nt_seq else None

            rows.append((
                allele,
                gene,
                gene_family,
                chain_type,
                region,
                functional or None,
                nt_seq or None,
                nt_gapped.strip() or None,
                nt_len,
                accession or None,
                path.name,
            ))

        if rows:
            self.conn.executemany(
                """INSERT OR IGNORE INTO germline_genes
                   (allele, gene, gene_family, chain_type, region,
                    functional, nt_sequence, nt_gapped, nt_length,
                    imgt_accession, source_file)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                rows,
            )
            self.conn.commit()

        n_inserted = self.conn.execute(
            f"SELECT COUNT(*) FROM germline_genes WHERE source_file=?",
            (path.name,),
        ).fetchone()[0]
        self.log.info(f"  {path.name}：插入 {n_inserted:,} 条（总解析 {len(rows):,} 条）")
        return n_inserted


# ── FASTA 解析工具函数 ──────────────────────────────────────────────────────

def _parse_fasta(path: Path):
    """
    生成器：依次 yield (header, sequence) 对。
    header 是 > 之后的完整行（不含 >）。
    sequence 是所有序列行拼接后的字符串（含 IMGT 间隙字符）。
    """
    header = None
    seq_lines: list[str] = []

    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.rstrip("\n")
            if line.startswith(">"):
                if header is not None:
                    yield header, "".join(seq_lines)
                header = line[1:]   # 去掉 >
                seq_lines = []
            else:
                seq_lines.append(line.strip())

    if header is not None:
        yield header, "".join(seq_lines)


def _parse_header(header: str) -> Optional[tuple[str, str, str]]:
    """
    解析 IMGT FASTA 头行，返回 (allele_name, imgt_accession, functional)。

    两种常见格式：
      格式 A（标准 V-QUEST）：
        M99641|IGHV1-2*01|Homo sapiens|F|V-REGION|1..296|296 nt|...
      格式 B（简化）：
        IGHV1-2*01|F|V-REGION|...
    """
    header = header.strip()
    if not header:
        return None

    parts = [p.strip() for p in header.split("|")]

    if len(parts) >= 4:
        # 判断第一个字段是 accession 还是 allele 名
        first = parts[0]
        if re.match(r'^IG[HKL][VDJ]', first):
            # 格式 B：allele 在第 1 字段
            allele      = first
            accession   = None
            functional  = parts[1] if len(parts) > 1 else None
        else:
            # 格式 A：accession 在第 1 字段，allele 在第 2 字段
            accession  = first if first else None
            allele     = parts[1] if len(parts) > 1 else None
            functional = parts[3] if len(parts) > 3 else None
    elif len(parts) == 1:
        # 极简格式：只有等位基因名
        allele     = parts[0]
        accession  = None
        functional = None
    else:
        return None

    if not allele or not re.match(r'^IG[HKL][VDJ]', allele):
        return None

    # 标准化功能性代码（去除括号）
    if functional:
        functional = functional.strip().upper().strip("[]()").strip()
        if functional not in ("F", "P", "ORF"):
            functional = None

    return allele, accession or "", functional or ""


def _parse_allele_name(
    allele: str, fallback_region: str = "V"
) -> tuple[Optional[str], Optional[str], Optional[str], Optional[str]]:
    """
    从等位基因名解析组件。支持 IMGT 全部命名变体。

    标准命名：
        IGHV1-2*01  → gene=IGHV1-2,      family=IGHV1,    chain=IGH, region=V
        IGHD3-10*01 → gene=IGHD3-10,     family=IGHD3,    chain=IGH, region=D
        IGHJ4*02    → gene=IGHJ4,         family=IGHJ4,    chain=IGH, region=J
        IGKV1-5*01  → gene=IGKV1-5,      family=IGKV1,    chain=IGK, region=V
        IGLV1-44*01 → gene=IGLV1-44,     family=IGLV1,    chain=IGL, region=V

    复杂命名（IMGT 特殊基因）：
        IGHV1-38-4*01  → gene=IGHV1-38-4,  family=IGHV1  （三段连字符）
        IGHV1-NL1*01   → gene=IGHV1-NL1,   family=IGHV1  （NL=新位点）
        IGHV1/OR15-1*01→ gene=IGHV1/OR15-1,family=IGHV1  （/OR=孤儿基因）
        IGKV1/OR-2*01  → gene=IGKV1/OR-2,  family=IGKV1  （κ 孤儿）

    gene_family 规则：
        取 gene_suffix 中第一个连字符或斜杠之前的数字部分，
        OR 孤儿基因也归入对应家族编号（IGHV1/OR15 → IGHV1）。

    返回 (gene, gene_family, chain_type, region)，无法解析时返回 (None,None,None,None)。
    """
    # 去掉可能的空格和括号（如 "(IGHV1-2*01)"）
    allele = allele.strip().strip("()")

    # 更宽松的正则：gene_suffix 可含连字符、数字、字母、斜杠
    m = re.match(
        r'^(IG([HKL])([VDJ]))([\w/][\w/\-]*)\*(\w+)$',
        allele,
        re.IGNORECASE,
    )
    if not m:
        return None, None, None, None

    full_prefix  = m.group(1).upper()   # IGHV / IGKV / IGLV / IGHD / IGHJ 等
    chain_letter = m.group(2).upper()   # H / K / L
    region       = m.group(3).upper()   # V / D / J
    gene_suffix  = m.group(4)           # "1-2" / "1-38-4" / "1/OR15-1" / "1-NL1"

    chain_type = "IG" + chain_letter           # IGH / IGK / IGL
    gene       = full_prefix + gene_suffix     # IGHV1-2 / IGHV1/OR15-1

    # gene_family：取 gene_suffix 中首个数字块（连字符/斜杠之前）
    # "1-2"      → "1"
    # "1-38-4"   → "1"
    # "1/OR15-1" → "1"
    # "1-NL1"    → "1"
    # "3-10"     → "3"
    fm = re.match(r'^(\d+)', gene_suffix)
    family_num  = fm.group(1) if fm else gene_suffix.split("-")[0].split("/")[0]
    gene_family = full_prefix + family_num     # IGHV1 / IGHD3 / IGHJ4

    return gene, gene_family, chain_type, region
