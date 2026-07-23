"""
Reactome 银层 Adapter

输入（来自铜层）：
  ReactomePathways.txt          — 3列 TSV：pathway_id, name, species
  ReactomePathwaysRelation.txt  — 2列 TSV：parent_id, child_id
  UniProt2Reactome.txt          — 6列 TSV：uniprot_acc, pathway_id, url, name, evidence_code, species
  Ensembl2Reactome.txt          — 6列 TSV：ensembl_id, pathway_id, url, name, evidence_code, species
  Pathways2GoTerms_human.txt    — 3列 TSV（含表头）：pathway_id, name, go_id
  HumanDiseasePathways.txt      — 2列 TSV：pathway_id, name（无表头）

输出：reactome.db 中的 5 张表：
  pathways          — 人类通路主表（附疾病标记）
  pathway_relations — 通路层级父子关系（只保留 R-HSA- 人类条目）
  protein_pathways  — UniProt蛋白 → 通路（Homo sapiens，直接注释）
  gene_pathways     — Ensembl基因 → 通路（Homo sapiens，直接注释）
  pathway_go_terms  — 通路 → GO Term 交叉引用

银层原则：
  - 铜层全物种文件在此过滤，只保留 Homo sapiens（species 列 == "Homo sapiens"）
  - pathway_relations 通过 pathway_id 前缀 R-HSA- 过滤人类条目
  - 不做祖先传播（All_Levels 展开留给金层）
  - evidence_code 原值保留（IEA / TAS / IC 等），不在银层解读
"""
import logging
from pathlib import Path

from core.base_silver import BaseSilver

_BATCH_SIZE = 10_000
_HUMAN_SPECIES = "Homo sapiens"
_HUMAN_PREFIX = "R-HSA-"


class ReactomeSilver(BaseSilver):

    def __init__(self, db_path: Path, logger: logging.Logger):
        super().__init__(db_path, logger)

    # ------------------------------------------------------------------ #
    # 建表                                                                 #
    # ------------------------------------------------------------------ #

    def _init_tables(self):
        with self.conn:
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS pathways (
                    pathway_id  TEXT PRIMARY KEY,   -- R-HSA-109581
                    name        TEXT NOT NULL,
                    is_disease  INTEGER DEFAULT 0,  -- 1 = 来自 HumanDiseasePathways.txt
                    summation   TEXT                -- 来自 pathway2summation.txt
                )
            """)

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS pathway_relations (
                    parent_id  TEXT NOT NULL,   -- R-HSA-xxxxxx
                    child_id   TEXT NOT NULL,   -- R-HSA-xxxxxx
                    PRIMARY KEY (parent_id, child_id)
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_pr_child ON pathway_relations(child_id)"
            )

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS protein_pathways (
                    uniprot_acc   TEXT NOT NULL,   -- P04637
                    pathway_id    TEXT NOT NULL,   -- R-HSA-5633007
                    evidence_code TEXT,            -- IEA / TAS / IC
                    PRIMARY KEY (uniprot_acc, pathway_id)
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_pp_pathway ON protein_pathways(pathway_id)"
            )

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS gene_pathways (
                    ensembl_id    TEXT NOT NULL,   -- ENSG00000141510
                    pathway_id    TEXT NOT NULL,   -- R-HSA-5633007
                    evidence_code TEXT,
                    PRIMARY KEY (ensembl_id, pathway_id)
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_gp_pathway ON gene_pathways(pathway_id)"
            )

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS pathway_go_terms (
                    pathway_id  TEXT NOT NULL,   -- R-HSA-73843
                    go_id       TEXT NOT NULL,   -- GO:0006015
                    PRIMARY KEY (pathway_id, go_id)
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_pgt_go ON pathway_go_terms(go_id)"
            )

    # ------------------------------------------------------------------ #
    # 主入口                                                               #
    # ------------------------------------------------------------------ #

    def run(self, file_paths: list[Path], version_tag: str, force: bool = False):
        if not force:
            count = self.conn.execute("SELECT COUNT(*) FROM pathways").fetchone()[0]
            if count > 0:
                self.log.info(
                    f"银层 [Reactome] 已有 {count} 条通路，跳过重建。使用 --force-silver 强制重建。"
                )
                return

        by_name = {p.name: p for p in file_paths}

        # 加载疾病通路集合（供 pathways 表打标记）
        disease_ids = self._load_disease_ids(by_name.get("HumanDiseasePathways.txt"))

        self._load_pathways(by_name.get("ReactomePathways.txt"), disease_ids)
        self._load_summations(by_name.get("pathway2summation.txt"))
        self._load_pathway_relations(by_name.get("ReactomePathwaysRelation.txt"))
        self._load_protein_pathways(by_name.get("UniProt2Reactome.txt"))
        self._load_gene_pathways(by_name.get("Ensembl2Reactome.txt"))
        self._load_pathway_go_terms(by_name.get("Pathways2GoTerms_human.txt"))

        # 汇总
        for tbl in ("pathways", "pathway_relations", "protein_pathways",
                    "gene_pathways", "pathway_go_terms"):
            n = self.conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
            self.log.info(f"  {tbl:<20} {n:>10,} 条")

    # ------------------------------------------------------------------ #
    # 各表加载                                                             #
    # ------------------------------------------------------------------ #

    def _load_disease_ids(self, path: Path | None) -> set[str]:
        """解析 HumanDiseasePathways.txt，返回疾病通路 ID 集合。"""
        if not path or not path.exists():
            self.log.warning("  [Reactome] HumanDiseasePathways.txt 缺失，is_disease 标记将全为 0。")
            return set()
        ids: set[str] = set()
        with open(path, encoding="utf-8") as f:
            for line in f:
                cols = line.rstrip("\n").split("\t")
                if cols and cols[0].startswith(_HUMAN_PREFIX):
                    ids.add(cols[0])
        self.log.info(f"  疾病通路标记：{len(ids)} 条")
        return ids

    def _load_pathways(self, path: Path | None, disease_ids: set[str]):
        """ReactomePathways.txt → pathways 表（只保留 Homo sapiens）。"""
        if not path or not path.exists():
            self.log.warning("  [Reactome] ReactomePathways.txt 缺失，跳过。")
            return
        self.log.info("  加载 pathways...")
        rows = []
        with open(path, encoding="utf-8") as f:
            for line in f:
                cols = line.rstrip("\n").split("\t")
                if len(cols) < 3:
                    continue
                pid, name, species = cols[0], cols[1], cols[2]
                if species != _HUMAN_SPECIES:
                    continue
                rows.append((pid, name, 1 if pid in disease_ids else 0))
        with self.conn:
            self.conn.executemany(
                "INSERT OR IGNORE INTO pathways (pathway_id, name, is_disease) VALUES (?, ?, ?)",
                rows,
            )
        self.log.info(f"    pathways: {len(rows):,} 条（人类）")

    def _load_summations(self, path: Path | None):
        """pathway2summation.txt → 更新 pathways.summation（只更新已有人类通路）。"""
        if not path or not path.exists():
            self.log.warning("  [Reactome] pathway2summation.txt 缺失，summation 将为空。")
            return
        self.log.info("  加载 pathway summations...")
        rows = []
        with open(path, encoding="utf-8") as f:
            for line in f:
                cols = line.rstrip("\n").split("\t")
                # 表头：Identifier, Name, Summation
                if len(cols) < 3 or cols[0] == "Identifier":
                    continue
                pid = cols[0]
                # 只更新人类通路（R-HSA-），其他物种通路不在 pathways 表里
                if not pid.startswith(_HUMAN_PREFIX):
                    continue
                rows.append((cols[2], pid))
        with self.conn:
            self.conn.executemany(
                "UPDATE pathways SET summation = ? WHERE pathway_id = ?",
                rows,
            )
        updated = self.conn.execute(
            "SELECT COUNT(*) FROM pathways WHERE summation IS NOT NULL"
        ).fetchone()[0]
        self.log.info(f"    summation 填充：{updated:,} 条通路")

    def _load_pathway_relations(self, path: Path | None):
        """ReactomePathwaysRelation.txt → pathway_relations 表（只保留 R-HSA- 条目）。"""
        if not path or not path.exists():
            self.log.warning("  [Reactome] ReactomePathwaysRelation.txt 缺失，跳过。")
            return
        self.log.info("  加载 pathway_relations...")
        rows = []
        with open(path, encoding="utf-8") as f:
            for line in f:
                cols = line.rstrip("\n").split("\t")
                if len(cols) < 2:
                    continue
                parent, child = cols[0], cols[1]
                # 两端都必须是人类通路
                if parent.startswith(_HUMAN_PREFIX) and child.startswith(_HUMAN_PREFIX):
                    rows.append((parent, child))
        with self.conn:
            self.conn.executemany(
                "INSERT OR IGNORE INTO pathway_relations (parent_id, child_id) VALUES (?, ?)",
                rows,
            )
        self.log.info(f"    pathway_relations: {len(rows):,} 条（人类）")

    def _load_protein_pathways(self, path: Path | None):
        """UniProt2Reactome.txt → protein_pathways 表（Homo sapiens）。"""
        if not path or not path.exists():
            self.log.warning("  [Reactome] UniProt2Reactome.txt 缺失，跳过。")
            return
        self.log.info("  加载 protein_pathways（过滤 Homo sapiens）...")

        insert_sql = "INSERT OR IGNORE INTO protein_pathways (uniprot_acc, pathway_id, evidence_code) VALUES (?, ?, ?)"
        total = 0
        batch = []

        with open(path, encoding="utf-8") as f:
            for line in f:
                cols = line.rstrip("\n").split("\t")
                # 格式：uniprot_acc, pathway_id, url, name, evidence_code, species
                if len(cols) < 6:
                    continue
                if cols[5] != _HUMAN_SPECIES:
                    continue
                batch.append((cols[0], cols[1], cols[4]))
                if len(batch) >= _BATCH_SIZE:
                    with self.conn:
                        self.conn.executemany(insert_sql, batch)
                    total += len(batch)
                    batch = []

        if batch:
            with self.conn:
                self.conn.executemany(insert_sql, batch)
            total += len(batch)

        self.log.info(f"    protein_pathways: {total:,} 条（人类）")

    def _load_gene_pathways(self, path: Path | None):
        """Ensembl2Reactome.txt → gene_pathways 表（Homo sapiens）。"""
        if not path or not path.exists():
            self.log.warning("  [Reactome] Ensembl2Reactome.txt 缺失，跳过。")
            return
        self.log.info("  加载 gene_pathways（过滤 Homo sapiens）...")

        insert_sql = "INSERT OR IGNORE INTO gene_pathways (ensembl_id, pathway_id, evidence_code) VALUES (?, ?, ?)"
        total = 0
        batch = []

        with open(path, encoding="utf-8") as f:
            for line in f:
                cols = line.rstrip("\n").split("\t")
                # 格式：ensembl_id, pathway_id, url, name, evidence_code, species
                if len(cols) < 6:
                    continue
                if cols[5] != _HUMAN_SPECIES:
                    continue
                batch.append((cols[0], cols[1], cols[4]))
                if len(batch) >= _BATCH_SIZE:
                    with self.conn:
                        self.conn.executemany(insert_sql, batch)
                    total += len(batch)
                    batch = []

        if batch:
            with self.conn:
                self.conn.executemany(insert_sql, batch)
            total += len(batch)

        self.log.info(f"    gene_pathways: {total:,} 条（人类）")

    def _load_pathway_go_terms(self, path: Path | None):
        """Pathways2GoTerms_human.txt → pathway_go_terms 表。"""
        if not path or not path.exists():
            self.log.warning("  [Reactome] Pathways2GoTerms_human.txt 缺失，跳过。")
            return
        self.log.info("  加载 pathway_go_terms...")
        rows = []
        with open(path, encoding="utf-8") as f:
            for line in f:
                cols = line.rstrip("\n").split("\t")
                # 第一行是表头：Identifier, Name, GO_Term
                if len(cols) < 3 or cols[0] == "Identifier":
                    continue
                rows.append((cols[0], cols[2]))
        with self.conn:
            self.conn.executemany(
                "INSERT OR IGNORE INTO pathway_go_terms (pathway_id, go_id) VALUES (?, ?)",
                rows,
            )
        self.log.info(f"    pathway_go_terms: {len(rows):,} 条")
