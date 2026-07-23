"""
STRING 银层 Adapter

输入（来自铜层）：
  9606.protein.info.v12.0.txt.gz         -- 蛋白节点（string_id → gene_name + 描述）
  9606.protein.aliases.v12.0.txt.gz      -- ID 映射（string_id → UniProt/Ensembl/HGNC）
  9606.protein.links.full.v12.0.txt.gz   -- 全量 PPI + 7 类子评分

输出：string.db 中的 3 张表：
  proteins          -- 蛋白节点维度表（~20,000 行）
  protein_aliases   -- ID 映射桥接表（~600,000 行，UniProt 接驳关键）
  interactions      -- 相互作用事实表（~11,000,000 行）

接驳：
  protein_aliases(alias) WHERE source LIKE '%UniProt%Accession%'
      → uniprot.db proteins.accession
      → chembl.db targets.uniprot_accession
      → bindingdb.db targets.uniprot_id
  proteins.preferred_name
      → chembl.db targets.gene_name（fallback）

银层原则：
  - interactions 保留全量（combined_score 0-1000 均入库），金层按 score 过滤
    （≥400 中置信，≥700 高置信，≥900 极高置信）
  - 7 类子评分全部保留，金层可按证据类型组合（如只取 experiments ≥ 200 的物理互作）
  - protein.info 表头以 # 开头（#string_protein_id），aliases 同理
  - links 无 # 表头，空格分隔（非 TSV）
  - protein_aliases 的 source 字段会有数百种，不过滤，全量入库供金层自由查询
"""
import gzip
import logging
from pathlib import Path

from core.base_silver import BaseSilver

_BATCH_SIZE = 50_000   # interactions 量大，用较大批次提升写入效率


class StringSilver(BaseSilver):

    def __init__(self, db_path: Path, logger: logging.Logger):
        super().__init__(db_path, logger)

    # ------------------------------------------------------------------ #
    # 建表                                                                 #
    # ------------------------------------------------------------------ #

    def _init_tables(self):
        with self.conn:
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS proteins (
                    string_id      TEXT PRIMARY KEY,  -- e.g. "9606.ENSP00000000233"
                    preferred_name TEXT,              -- 基因名（接驳 chembl / kegg）
                    protein_size   INTEGER,           -- 氨基酸数
                    annotation     TEXT               -- 功能描述
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_prot_name ON proteins(preferred_name)"
            )

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS protein_aliases (
                    string_id  TEXT NOT NULL,   -- FK → proteins.string_id
                    alias      TEXT NOT NULL,   -- 外部 ID（UniProt、Ensembl、HGNC 等）
                    source     TEXT NOT NULL,   -- 来源类型（UniProt_AC / Ensembl / HGNC_symbol...）
                    PRIMARY KEY (string_id, alias, source)
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_alias_val ON protein_aliases(alias)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_alias_src ON protein_aliases(source)"
            )

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS interactions (
                    protein_a             TEXT NOT NULL,  -- FK → proteins.string_id
                    protein_b             TEXT NOT NULL,  -- FK → proteins.string_id
                    combined_score        INTEGER,        -- 0-1000 综合置信度（金层过滤主字段）
                    score_neighborhood    INTEGER,        -- 基因组共定位
                    score_neighborhood_tr INTEGER,        -- 共定位（跨物种迁移）
                    score_fusion          INTEGER,        -- 基因融合
                    score_cooccurrence    INTEGER,        -- 跨物种共进化
                    score_homology        INTEGER,        -- 序列同源
                    score_coexpression    INTEGER,        -- 共表达
                    score_coexpression_tr INTEGER,        -- 共表达（跨物种迁移）
                    score_experiments     INTEGER,        -- 实验直接证据（最可信）
                    score_experiments_tr  INTEGER,        -- 实验（跨物种迁移）
                    score_database        INTEGER,        -- 数据库收录（KEGG/Reactome 等）
                    score_database_tr     INTEGER,        -- 数据库（跨物种迁移）
                    score_textmining      INTEGER,        -- 文献共现
                    score_textmining_tr   INTEGER,        -- 文献共现（跨物种迁移）
                    PRIMARY KEY (protein_a, protein_b)
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_int_a ON interactions(protein_a)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_int_b ON interactions(protein_b)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_int_score ON interactions(combined_score)"
            )

    # ------------------------------------------------------------------ #
    # 主入口                                                               #
    # ------------------------------------------------------------------ #

    def run(self, file_paths: list[Path], version_tag: str, force: bool = False):
        if not force:
            count = self.conn.execute("SELECT COUNT(*) FROM interactions").fetchone()[0]
            if count > 0:
                self.log.info(
                    f"银层 [STRING] 已有 {count:,} 条互作，跳过重建。"
                    " 使用 --force-silver 强制重建。"
                )
                return

        by_name = {p.name: p for p in file_paths}

        self._load_proteins(by_name.get(
            "9606.protein.info.v12.0.txt.gz"
        ))
        self._load_aliases(by_name.get(
            "9606.protein.aliases.v12.0.txt.gz"
        ))
        self._load_interactions(by_name.get(
            "9606.protein.links.full.v12.0.txt.gz"
        ))

        for tbl in ("proteins", "protein_aliases", "interactions"):
            n = self.conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
            self.log.info(f"  {tbl:<20} {n:>10,} 条")

    # ------------------------------------------------------------------ #
    # 各表加载                                                             #
    # ------------------------------------------------------------------ #

    def _load_proteins(self, path: Path | None):
        """
        protein.info.v12.0.txt.gz → proteins 表
        格式：TSV，表头以 # 开头
          #string_protein_id  preferred_name  protein_size  annotation
        """
        if not path or not path.exists():
            self.log.warning("  [STRING] protein.info 缺失，跳过。")
            return
        self.log.info("  加载 proteins...")

        sql = "INSERT OR IGNORE INTO proteins (string_id,preferred_name,protein_size,annotation) VALUES (?,?,?,?)"
        rows = []
        with gzip.open(path, "rt", encoding="utf-8") as f:
            for line in f:
                if line.startswith("#") or not line.strip():
                    continue
                cols = line.rstrip("\n").split("\t")
                if len(cols) < 4:
                    continue
                try:
                    size = int(cols[2]) if cols[2].isdigit() else None
                except ValueError:
                    size = None
                rows.append((
                    cols[0].strip(),   # string_id
                    cols[1].strip(),   # preferred_name
                    size,
                    cols[3].strip() or None,  # annotation
                ))
        with self.conn:
            self.conn.executemany(sql, rows)
        self.log.info(f"    proteins: {len(rows):,} 条")

    def _load_aliases(self, path: Path | None):
        """
        protein.aliases.v12.0.txt.gz → protein_aliases 表
        格式：TSV，表头以 # 开头
          #string_protein_id  alias  source
        """
        if not path or not path.exists():
            self.log.warning("  [STRING] protein.aliases 缺失，跳过。")
            return
        self.log.info("  加载 protein_aliases...")

        sql = "INSERT OR IGNORE INTO protein_aliases (string_id,alias,source) VALUES (?,?,?)"
        batch = []
        total = 0
        with gzip.open(path, "rt", encoding="utf-8") as f:
            for line in f:
                if line.startswith("#") or not line.strip():
                    continue
                cols = line.rstrip("\n").split("\t")
                if len(cols) < 3:
                    continue
                batch.append((cols[0].strip(), cols[1].strip(), cols[2].strip()))
                if len(batch) >= _BATCH_SIZE:
                    with self.conn:
                        self.conn.executemany(sql, batch)
                    total += len(batch)
                    batch = []
        if batch:
            with self.conn:
                self.conn.executemany(sql, batch)
            total += len(batch)
        self.log.info(f"    protein_aliases: {total:,} 条")

    def _load_interactions(self, path: Path | None):
        """
        protein.links.full.v12.0.txt.gz → interactions 表
        格式：空格分隔，有表头（无 #）
          protein1 protein2 neighborhood neighborhood_transferred fusion
          cooccurence homology coexpression coexpression_transferred
          experiments experiments_transferred database database_transferred
          textmining textmining_transferred combined_score
        """
        if not path or not path.exists():
            self.log.warning("  [STRING] protein.links.full 缺失，跳过。")
            return
        self.log.info("  加载 interactions（全量，约 1100 万行）...")

        sql = """INSERT OR IGNORE INTO interactions
            (protein_a, protein_b,
             score_neighborhood, score_neighborhood_tr, score_fusion,
             score_cooccurrence, score_homology,
             score_coexpression, score_coexpression_tr,
             score_experiments, score_experiments_tr,
             score_database, score_database_tr,
             score_textmining, score_textmining_tr,
             combined_score)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)"""

        batch = []
        total = 0
        with gzip.open(path, "rt", encoding="utf-8") as f:
            header = True
            for line in f:
                # 第一行是列名（无 #）
                if header:
                    header = False
                    continue
                cols = line.rstrip("\n").split(" ")
                if len(cols) < 16:
                    continue
                try:
                    batch.append((
                        cols[0],   # protein_a
                        cols[1],   # protein_b
                        int(cols[2]),   # neighborhood
                        int(cols[3]),   # neighborhood_transferred
                        int(cols[4]),   # fusion
                        int(cols[5]),   # cooccurence
                        int(cols[6]),   # homology
                        int(cols[7]),   # coexpression
                        int(cols[8]),   # coexpression_transferred
                        int(cols[9]),   # experiments
                        int(cols[10]),  # experiments_transferred
                        int(cols[11]),  # database
                        int(cols[12]),  # database_transferred
                        int(cols[13]),  # textmining
                        int(cols[14]),  # textmining_transferred
                        int(cols[15]),  # combined_score
                    ))
                except (ValueError, IndexError):
                    continue

                if len(batch) >= _BATCH_SIZE:
                    with self.conn:
                        self.conn.executemany(sql, batch)
                    total += len(batch)
                    batch = []
                    if total % 1_000_000 == 0:
                        self.log.info(f"    已写入 {total:,} 条互作...")

        if batch:
            with self.conn:
                self.conn.executemany(sql, batch)
            total += len(batch)

        self.log.info(f"    interactions: {total:,} 条")
