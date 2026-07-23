"""
KEGG 银层 Adapter

输入（来自铜层）：
  pathway_list.tsv   — 通路 ID + 名称
  pathway_links.tsv  — 基因→通路关联（hsa:gene_id  path:pathway_id）
  gene_list.tsv      — 基因 ID + 符号 + 描述
  uniprot_conv.tsv   — KEGG基因 → UniProt accession
  ncbi_conv.tsv      — KEGG基因 → NCBI Gene ID
  compound_list.tsv  — 化合物 ID + 名称
  drug_list.tsv      — 药物 ID + 名称
  pathways/*.txt     — 每条通路的详情（DESCRIPTION, CLASS, DRUG 等字段）

输出：kegg.db 中的 6 张表：
  pathways      — 通路主表（kegg_id, name, description, class, subclass）
  pathway_genes — 通路-基因关联（多对多）
  genes         — 人类基因（kegg_gene_id, gene_symbol, definition）
  gene_xrefs    — 基因跨库映射（→ UniProt / NCBI Gene）
  compounds     — 化合物（kegg_id, name）
  drugs         — 药物（kegg_id, name）
"""
import logging
import re
from pathlib import Path

from core.base_silver import BaseSilver


class KEGGSilver(BaseSilver):

    def __init__(self, db_path: Path, logger: logging.Logger):
        super().__init__(db_path, logger)

    # ------------------------------------------------------------------ #
    # 建表                                                                 #
    # ------------------------------------------------------------------ #

    def _init_tables(self):
        with self.conn:
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS pathways (
                    kegg_id     TEXT PRIMARY KEY,  -- hsa00010
                    name        TEXT NOT NULL,
                    description TEXT,
                    class       TEXT,              -- Metabolism
                    subclass    TEXT               -- Carbohydrate metabolism
                )
            """)

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS pathway_genes (
                    pathway_id  TEXT NOT NULL,
                    gene_id     TEXT NOT NULL,     -- hsa:10327
                    PRIMARY KEY (pathway_id, gene_id)
                )
            """)
            self.conn.execute("CREATE INDEX IF NOT EXISTS idx_pg_gene ON pathway_genes(gene_id)")

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS genes (
                    kegg_gene_id TEXT PRIMARY KEY, -- hsa:10327
                    gene_symbol  TEXT NOT NULL,
                    definition   TEXT
                )
            """)
            self.conn.execute("CREATE INDEX IF NOT EXISTS idx_gene_sym ON genes(gene_symbol)")

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS gene_xrefs (
                    kegg_gene_id TEXT NOT NULL,
                    db_name      TEXT NOT NULL,    -- uniprot / ncbi-geneid
                    external_id  TEXT NOT NULL,
                    PRIMARY KEY (kegg_gene_id, db_name, external_id)
                )
            """)
            self.conn.execute("CREATE INDEX IF NOT EXISTS idx_gx_ext ON gene_xrefs(db_name, external_id)")

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS compounds (
                    kegg_id TEXT PRIMARY KEY,      -- C00001
                    name    TEXT NOT NULL
                )
            """)

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS drugs (
                    kegg_id TEXT PRIMARY KEY,      -- D00001
                    name    TEXT NOT NULL
                )
            """)

    # ------------------------------------------------------------------ #
    # 主入口                                                               #
    # ------------------------------------------------------------------ #

    def run(self, file_paths: list[Path], version_tag: str, force: bool = False):
        if not force:
            count = self.conn.execute("SELECT COUNT(*) FROM pathways").fetchone()[0]
            if count > 0:
                self.log.info(
                    f"银层 [KEGG] 已有 {count} 条通路，跳过重建。使用 --force-silver 强制重建。"
                )
                return

        # 按文件名分组
        by_name = {f.name: f for f in file_paths}
        pathway_details = [f for f in file_paths if f.parent.name == "pathways"]

        self.log.info("银层 [KEGG] 开始入库...")

        # 顺序：先主表，再子表（保证 FK 一致性）
        self._process_pathways(by_name.get("pathway_list.tsv"), pathway_details)
        self._process_pathway_genes(by_name.get("pathway_links.tsv"))
        self._process_genes(by_name.get("gene_list.tsv"))
        self._process_gene_xrefs(by_name.get("uniprot_conv.tsv"), "uniprot")
        self._process_gene_xrefs(by_name.get("ncbi_conv.tsv"), "ncbi-geneid")
        self._process_simple_list(by_name.get("compound_list.tsv"), "compounds")
        self._process_simple_list(by_name.get("drug_list.tsv"), "drugs")

        # 汇总
        for tbl in ("pathways", "pathway_genes", "genes", "gene_xrefs", "compounds", "drugs"):
            n = self.conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
            self.log.info(f"  {tbl:<18} {n:>8} 条")

    # ------------------------------------------------------------------ #
    # 各文件处理方法                                                        #
    # ------------------------------------------------------------------ #

    def _process_pathways(self, list_file: Path | None, detail_files: list[Path]):
        """
        合并 pathway_list.tsv（名称）和 pathways/*.txt（description/class）。
        先从 list 文件建立所有 pathway 记录，再用 detail 文件补充 description/class。
        """
        if not list_file:
            return

        self.log.info(f"  解析 {list_file.name}...")
        rows = {}  # kegg_id → (name, description, class, subclass)

        for line in list_file.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            parts = line.split("\t", 1)
            kegg_id = parts[0].strip()           # hsa01100
            name_raw = parts[1].strip() if len(parts) > 1 else ""
            # 名称末尾带 "- Homo sapiens (human)"，去掉让其简洁
            name = re.sub(r"\s*-\s*Homo sapiens.*$", "", name_raw).strip()
            rows[kegg_id] = (kegg_id, name, None, None, None)

        # 用 detail 文件补充 description / class
        self.log.info(f"  解析 {len(detail_files)} 条通路详情...")
        for detail_file in detail_files:
            pid, desc, cls, subcls = self._parse_pathway_detail(detail_file)
            if pid and pid in rows:
                _, name, _, _, _ = rows[pid]
                rows[pid] = (pid, name, desc, cls, subcls)

        with self.conn:
            self.conn.executemany("""
                INSERT INTO pathways (kegg_id, name, description, class, subclass)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(kegg_id) DO UPDATE SET
                    name=excluded.name, description=excluded.description,
                    class=excluded.class, subclass=excluded.subclass
            """, rows.values())

        self.log.info(f"  通路入库：{len(rows)} 条")

    @staticmethod
    def _parse_pathway_detail(path: Path) -> tuple[str | None, str | None, str | None, str | None]:
        """
        从 KEGG flat-file 格式解析：ENTRY, DESCRIPTION, CLASS。
        DESCRIPTION 可能跨多行（续行以空格开头）。
        返回 (pathway_id, description, class, subclass)
        """
        pathway_id = None
        description_lines: list[str] = []
        class_line: str | None = None
        current_section: str | None = None

        for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if not raw.strip() or raw.strip() == "///":
                current_section = None
                continue

            if raw[0] != " ":  # 新字段（不是续行）
                key = raw.split()[0]
                value = raw[len(key):].strip()
                current_section = key

                if key == "ENTRY":
                    pathway_id = value.split()[0]  # hsa00010
                elif key == "DESCRIPTION":
                    description_lines = [value]
                elif key == "CLASS":
                    class_line = value
                    current_section = None  # CLASS 不需要处理续行
            else:
                # 续行：追加到当前字段
                if current_section == "DESCRIPTION":
                    description_lines.append(raw.strip())

        description = " ".join(description_lines).strip() or None
        cls = subclass = None
        if class_line:
            parts = class_line.split(";", 1)
            cls = parts[0].strip()
            subclass = parts[1].strip() if len(parts) > 1 else None

        return pathway_id, description, cls, subclass

    def _process_pathway_genes(self, link_file: Path | None):
        """
        pathway_links.tsv 格式：hsa:10327\tpath:hsa00010
        存储为 (pathway_id=hsa00010, gene_id=hsa:10327)
        """
        if not link_file:
            return
        self.log.info(f"  解析 {link_file.name}...")

        rows = []
        for line in link_file.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            parts = line.split("\t")
            if len(parts) < 2:
                continue
            gene_id = parts[0].strip()                         # hsa:10327
            pathway_id = parts[1].strip().replace("path:", "")  # hsa00010
            rows.append((pathway_id, gene_id))

        with self.conn:
            self.conn.executemany(
                "INSERT OR IGNORE INTO pathway_genes (pathway_id, gene_id) VALUES (?, ?)",
                rows,
            )
        self.log.info(f"  通路-基因关联：{len(rows)} 条")

    def _process_genes(self, gene_file: Path | None):
        """
        gene_list.tsv 格式（4列）：
          hsa:10327\tCDS\t1\tAKR1A1, ALIAS; aldo-keto reductase...
        """
        if not gene_file:
            return
        self.log.info(f"  解析 {gene_file.name}...")

        rows = []
        for line in gene_file.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            cols = line.split("\t")
            if len(cols) < 4:
                continue
            kegg_gene_id = cols[0].strip()   # hsa:10327
            symbols_and_def = cols[3].strip()

            # "AKR1A1, ALIAS1; aldo-keto reductase..." → symbol, definition
            if ";" in symbols_and_def:
                symbols_part, definition = symbols_and_def.split(";", 1)
                gene_symbol = symbols_part.split(",")[0].strip()
                definition = definition.strip()
            else:
                gene_symbol = symbols_and_def.split(",")[0].strip()
                definition = ""

            rows.append((kegg_gene_id, gene_symbol, definition or None))

        with self.conn:
            self.conn.executemany("""
                INSERT INTO genes (kegg_gene_id, gene_symbol, definition)
                VALUES (?, ?, ?)
                ON CONFLICT(kegg_gene_id) DO UPDATE SET
                    gene_symbol=excluded.gene_symbol, definition=excluded.definition
            """, rows)
        self.log.info(f"  基因入库：{len(rows)} 条")

    def _process_gene_xrefs(self, conv_file: Path | None, db_name: str):
        """
        conv 文件格式：hsa:1\tup:P04217  或  hsa:1\tncbi-geneid:1
        strip 掉外部 ID 的前缀（up: / ncbi-geneid:）
        """
        if not conv_file:
            return
        self.log.info(f"  解析 {conv_file.name} ({db_name})...")

        # 根据 db_name 确定要 strip 的前缀
        prefix_map = {"uniprot": "up:", "ncbi-geneid": "ncbi-geneid:"}
        prefix = prefix_map.get(db_name, "")

        rows = []
        for line in conv_file.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            parts = line.split("\t")
            if len(parts) < 2:
                continue
            kegg_gene_id = parts[0].strip()
            external_id = parts[1].strip().removeprefix(prefix)
            rows.append((kegg_gene_id, db_name, external_id))

        with self.conn:
            self.conn.executemany(
                "INSERT OR IGNORE INTO gene_xrefs (kegg_gene_id, db_name, external_id) VALUES (?, ?, ?)",
                rows,
            )
        self.log.info(f"  基因 xrefs ({db_name})：{len(rows)} 条")

    def _process_simple_list(self, list_file: Path | None, table: str):
        """
        化合物/药物列表格式：C00001\tH2O; Water
        取第一个名称（分号前）作为 name，完整字符串保留在 name 字段。
        """
        if not list_file:
            return
        self.log.info(f"  解析 {list_file.name} → {table}...")

        rows = []
        for line in list_file.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            parts = line.split("\t", 1)
            if len(parts) < 2:
                continue
            kegg_id = parts[0].strip()    # C00001 或 D00001（无前缀）
            name = parts[1].split(";")[0].strip()  # 取第一个名称
            rows.append((kegg_id, name))

        with self.conn:
            self.conn.executemany(
                f"INSERT OR IGNORE INTO {table} (kegg_id, name) VALUES (?, ?)",
                rows,
            )
        self.log.info(f"  {table}：{len(rows)} 条")
