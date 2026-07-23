"""
UniChem 银层 Adapter

输入（来自铜层）：
  source.tsv.gz    -- 来源注册表（src_id → name/description）
  reference.tsv.gz -- 全量跨库映射（UCI, SRC_ID, SRC_COMPOUND_ID, ASSIGNMENT）

输出：unichem.db 中的 2 张表：
  sources  -- 来源注册表（~50 行）
  xrefs    -- 跨库 ID 映射（过滤后约 2000-5000 万行）

过滤策略：
  reference.tsv.gz 包含所有 ~70+ 个数据库的映射（约 2 亿行）。
  只保留我们关心的 10 个 src_id，其余丢弃，大幅压缩银层体积。

  保留的 src_id（来自 source.tsv 实测）：
    1  = ChEMBL       → chembl.db compounds.chembl_id
    2  = DrugBank      → 待建 DrugBank 库
    3  = RCSB PDB      → pdb.db 配体索引
    4  = GtoPdb        → Guide to Pharmacology
    7  = ChEBI         → reactome.db 小分子（解决 Reactome↔ChEMBL 断层）
    14 = FDA SRS       → UNII 监管唯一标识符
    22 = PubChem       → bindingdb.db ligands.pubchem_cid
    31 = BindingDB     → bindingdb.db 直接验证
    34 = DrugCentral   → 待建 DrugCentral 库
    37 = BRENDA        → 酶底物映射

金层查询模式（JOIN on uci）：
  给定 ChEBI ID → 找 ChEMBL ID：
    SELECT x2.external_id FROM xrefs x1 JOIN xrefs x2 ON x1.uci=x2.uci
    WHERE x1.src_id=7 AND x1.external_id='15422' AND x2.src_id=1

银层原则：
  - reference.tsv.gz 文件头：UCI  SRC_ID  SRC_COMPOUND_ID  ASSIGNMENT
  - ASSIGNMENT 列标注是否为主要映射（1=primary），银层全量保留，金层可按需过滤
  - 流式解析，按行过滤 src_id，不先全量载入内存
"""
import gzip
import io
import logging
import subprocess
from pathlib import Path

from core.base_silver import BaseSilver

_BATCH_SIZE = 200_000

# 只保留这些 src_id 的映射（其余丢弃）
_KEEP_SRC_IDS = {1, 2, 3, 4, 7, 14, 22, 31, 34, 37}


class UniChemSilver(BaseSilver):

    def __init__(self, db_path: Path, logger: logging.Logger):
        super().__init__(db_path, logger)

    # ------------------------------------------------------------------ #
    # 建表                                                                 #
    # ------------------------------------------------------------------ #

    def _init_tables(self):
        with self.conn:
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS sources (
                    src_id      INTEGER PRIMARY KEY,
                    name        TEXT NOT NULL,   -- 短名（chembl / chebi / pubchem...）
                    name_long   TEXT,            -- 完整名称
                    description TEXT             -- 来源说明
                )
            """)

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS xrefs (
                    uci         INTEGER NOT NULL,  -- UniChem 内部化合物 ID（桥接键）
                    src_id      INTEGER NOT NULL,  -- FK → sources.src_id
                    external_id TEXT NOT NULL,     -- 在该数据库中的 ID
                    assignment  INTEGER,           -- 1=主要映射，0=次要
                    PRIMARY KEY (src_id, external_id)
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_xref_uci ON xrefs(uci)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_xref_src ON xrefs(src_id)"
            )

    # ------------------------------------------------------------------ #
    # 主入口                                                               #
    # ------------------------------------------------------------------ #

    def run(self, file_paths: list[Path], version_tag: str, force: bool = False):
        if not force:
            count = self.conn.execute("SELECT COUNT(*) FROM xrefs").fetchone()[0]
            if count > 0:
                self.log.info(
                    f"银层 [UniChem] 已有 {count:,} 条映射，跳过重建。"
                    " 使用 --force-silver 强制重建。"
                )
                return

        by_name = {p.name: p for p in file_paths}

        self._load_sources(by_name.get("source.tsv.gz"))
        self._load_xrefs(by_name.get("reference.tsv.gz"))

        for tbl in ("sources", "xrefs"):
            n = self.conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
            self.log.info(f"  {tbl:<10} {n:>12,} 条")

    # ------------------------------------------------------------------ #
    # 各表加载                                                             #
    # ------------------------------------------------------------------ #

    def _load_sources(self, path: Path | None):
        """
        source.tsv.gz → sources 表
        格式：TSV，有表头（SRC_ID  NAME  NAME_LONG  DESCRIPTION）
        """
        if not path or not path.exists():
            self.log.warning("  [UniChem] source.tsv.gz 缺失，跳过。")
            return
        self.log.info("  加载 sources...")

        sql = "INSERT OR IGNORE INTO sources (src_id,name,name_long,description) VALUES (?,?,?,?)"
        rows = []
        with gzip.open(path, "rt", encoding="utf-8") as f:
            header = True
            for line in f:
                if header:
                    header = False
                    continue
                cols = line.rstrip("\n").split("\t")
                if len(cols) < 2:
                    continue
                try:
                    src_id = int(cols[0].strip())
                except ValueError:
                    continue
                rows.append((
                    src_id,
                    cols[1].strip() if len(cols) > 1 else None,
                    cols[2].strip() if len(cols) > 2 else None,
                    cols[3].strip() if len(cols) > 3 else None,
                ))
        with self.conn:
            self.conn.executemany(sql, rows)
        self.log.info(f"    sources: {len(rows)} 条")

    def _load_xrefs(self, path: Path | None):
        """
        reference.tsv.gz → xrefs 表（流式解析，按 src_id 过滤）
        格式：TSV，有表头（UCI  SRC_ID  SRC_COMPOUND_ID  ASSIGNMENT）
        约 2 亿行全量，过滤后保留 ~20-50% 的行
        """
        if not path or not path.exists():
            self.log.warning("  [UniChem] reference.tsv.gz 缺失，跳过。")
            return
        self.log.info(
            f"  加载 xrefs（流式过滤 src_id ∈ {sorted(_KEEP_SRC_IDS)}）..."
            " 文件约 1.4GB，需要几分钟..."
        )

        sql = "INSERT OR IGNORE INTO xrefs (uci,src_id,external_id,assignment) VALUES (?,?,?,?)"
        batch = []
        total_read = total_kept = 0

        # zcat 解压（C 实现，比 gzip.open 快 5-10x）
        proc = subprocess.Popen(
            ["zcat", str(path)],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
        with io.TextIOWrapper(proc.stdout, encoding="utf-8", errors="replace") as f:
            header = True
            for line in f:
                if header:
                    header = False
                    continue
                cols = line.rstrip("\n").split("\t")
                if len(cols) < 3:
                    continue
                total_read += 1

                try:
                    src_id = int(cols[1].strip())
                except ValueError:
                    continue

                if src_id not in _KEEP_SRC_IDS:
                    continue

                try:
                    uci = int(cols[0].strip())
                except ValueError:
                    continue

                assignment = None
                if len(cols) >= 4:
                    try:
                        assignment = int(cols[3].strip())
                    except ValueError:
                        pass

                batch.append((uci, src_id, cols[2].strip(), assignment))
                total_kept += 1

                if len(batch) >= _BATCH_SIZE:
                    with self.conn:
                        self.conn.executemany(sql, batch)
                    batch = []
                    if total_read % 10_000_000 == 0:
                        self.log.info(
                            f"    已扫描 {total_read/1e6:.0f}M 行，"
                            f"保留 {total_kept/1e6:.1f}M 条..."
                        )

        if batch:
            with self.conn:
                self.conn.executemany(sql, batch)

        self.log.info(
            f"    扫描完成：{total_read/1e6:.0f}M 行 → 保留 {total_kept:,} 条"
        )
