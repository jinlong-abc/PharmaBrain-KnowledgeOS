"""
GO 银层 Adapter

输入：
  go-basic.obo     — OBO 格式纯文本（术语 + 层级关系）
  goa_human.gaf.gz — GAF 格式（17列 TSV，人类蛋白注释）

输出：go.db 中的 3 张表：
  terms              — GO 术语主表（~50k 条）
  term_relations     — 父子关系（is_a / part_of / regulates 等）
  protein_annotations — 蛋白-GO 关联（~600k 条）
"""
import gzip
import logging
import re
from pathlib import Path

from core.base_silver import BaseSilver

_BATCH_SIZE = 2000


class GOSilver(BaseSilver):

    def __init__(self, db_path: Path, logger: logging.Logger):
        super().__init__(db_path, logger)

    # ------------------------------------------------------------------ #
    # 建表                                                                 #
    # ------------------------------------------------------------------ #

    def _init_tables(self):
        with self.conn:
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS terms (
                    go_id       TEXT PRIMARY KEY,
                    name        TEXT NOT NULL,
                    namespace   TEXT NOT NULL,
                    definition  TEXT,
                    is_obsolete INTEGER DEFAULT 0,
                    version_tag TEXT
                )
            """)
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS term_relations (
                    child_id      TEXT NOT NULL,
                    parent_id     TEXT NOT NULL,
                    relation_type TEXT NOT NULL,
                    PRIMARY KEY (child_id, parent_id, relation_type)
                )
            """)
            self.conn.execute("CREATE INDEX IF NOT EXISTS idx_rel_child  ON term_relations(child_id)")
            self.conn.execute("CREATE INDEX IF NOT EXISTS idx_rel_parent ON term_relations(parent_id)")

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS protein_annotations (
                    id            INTEGER PRIMARY KEY AUTOINCREMENT,
                    uniprot_acc   TEXT NOT NULL,
                    go_id         TEXT NOT NULL,
                    evidence_code TEXT NOT NULL,
                    aspect        TEXT NOT NULL,
                    is_not        INTEGER DEFAULT 0,
                    qualifier     TEXT,
                    assigned_by   TEXT,
                    version_tag   TEXT
                )
            """)
            self.conn.execute("CREATE INDEX IF NOT EXISTS idx_pa_acc ON protein_annotations(uniprot_acc)")
            self.conn.execute("CREATE INDEX IF NOT EXISTS idx_pa_go  ON protein_annotations(go_id)")
            self.conn.execute("CREATE INDEX IF NOT EXISTS idx_pa_ev  ON protein_annotations(evidence_code)")

    # ------------------------------------------------------------------ #
    # 主入口                                                               #
    # ------------------------------------------------------------------ #

    def run(self, file_paths: list[Path], version_tag: str, force: bool = False):
        if not force:
            count = self.conn.execute("SELECT COUNT(*) FROM terms").fetchone()[0]
            if count > 0:
                self.log.info(
                    f"银层 [GO] 已有 {count} 条术语，跳过重建。使用 --force-silver 强制重建。"
                )
                return

        obo = next((p for p in file_paths if p.suffix == ".obo"), None)
        gaf = next((p for p in file_paths if p.name.endswith(".gaf.gz")), None)

        if obo:
            self._process_obo(obo, version_tag)
        if gaf:
            self._process_gaf(gaf, version_tag)

    # ------------------------------------------------------------------ #
    # OBO 解析                                                             #
    # ------------------------------------------------------------------ #

    def _process_obo(self, path: Path, version_tag: str):
        self.log.info(f"银层 [GO] 解析 {path.name}...")
        terms, relations = [], []

        for term, rels in self._parse_obo(path):
            terms.append((
                term["id"],
                term.get("name", ""),
                term.get("namespace", ""),
                term.get("definition", ""),
                term.get("is_obsolete", 0),
                version_tag,
            ))
            for rel_type, parent_id in rels:
                relations.append((term["id"], parent_id, rel_type))

        with self.conn:
            self.conn.executemany("""
                INSERT INTO terms (go_id, name, namespace, definition, is_obsolete, version_tag)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(go_id) DO UPDATE SET
                    name=excluded.name, namespace=excluded.namespace,
                    definition=excluded.definition, is_obsolete=excluded.is_obsolete,
                    version_tag=excluded.version_tag
            """, terms)

            self.conn.executemany("""
                INSERT OR IGNORE INTO term_relations (child_id, parent_id, relation_type)
                VALUES (?, ?, ?)
            """, relations)

        self.log.info(f"  术语：{len(terms)} 条，父子关系：{len(relations)} 条")

    @staticmethod
    def _parse_obo(path: Path):
        """
        生成器：逐个 [Term] 块解析，yield (term_dict, [(rel_type, parent_id), ...])。
        跳过 [Typedef] 等非 Term 块。
        """
        current: dict | None = None
        current_rels: list = []

        with open(path, "r", encoding="utf-8") as f:
            for raw_line in f:
                line = raw_line.strip()
                if not line or line.startswith("!"):
                    continue

                if line == "[Term]":
                    if current and "id" in current:
                        yield current, current_rels
                    current = {}
                    current_rels = []

                elif line.startswith("["):
                    # [Typedef] 或其他块，结束当前 Term
                    if current and "id" in current:
                        yield current, current_rels
                    current = None
                    current_rels = []

                elif current is not None:
                    key, _, value = line.partition(":")
                    key = key.strip()
                    value = value.strip()

                    if key == "id":
                        current["id"] = value
                    elif key == "name":
                        current["name"] = value
                    elif key == "namespace":
                        current["namespace"] = value
                    elif key == "def":
                        m = re.search(r'"([^"]*)"', value)
                        current["definition"] = m.group(1) if m else value
                    elif key == "is_obsolete":
                        current["is_obsolete"] = 1 if value == "true" else 0
                    elif key == "is_a":
                        parent_id = value.split("!")[0].strip()
                        current_rels.append(("is_a", parent_id))
                    elif key == "relationship":
                        parts = value.split(None, 2)
                        if len(parts) >= 2:
                            rel_type = parts[0]
                            parent_id = parts[1].split("!")[0].strip()
                            current_rels.append((rel_type, parent_id))

        if current and "id" in current:
            yield current, current_rels

    # ------------------------------------------------------------------ #
    # GAF 解析                                                             #
    # ------------------------------------------------------------------ #

    def _process_gaf(self, path: Path, version_tag: str):
        self.log.info(f"银层 [GO] 解析 {path.name}...")
        total = 0
        batch = []

        with gzip.open(path, "rt", encoding="utf-8") as f:
            for line in f:
                if line.startswith("!"):
                    continue
                cols = line.rstrip("\n").split("\t")
                if len(cols) < 15 or cols[0] != "UniProtKB":
                    continue

                acc = cols[1]
                qualifier_raw = cols[3]   # e.g. "enables" or "NOT|enables"
                go_id = cols[4]
                evidence_code = cols[6]
                aspect = cols[8]          # P / F / C
                assigned_by = cols[14]

                # NOT 标注：负向注释（该蛋白不具备此 GO 功能）
                is_not = 1 if "NOT" in qualifier_raw.upper() else 0
                qualifier = qualifier_raw.replace("NOT|", "").replace("|NOT", "").strip()

                batch.append((acc, go_id, evidence_code, aspect, is_not, qualifier, assigned_by, version_tag))

                if len(batch) >= _BATCH_SIZE:
                    self._insert_annotations(batch)
                    total += len(batch)
                    batch = []

        if batch:
            self._insert_annotations(batch)
            total += len(batch)

        self.log.info(f"  蛋白-GO 注释：{total} 条")

    def _insert_annotations(self, batch: list):
        with self.conn:
            self.conn.executemany("""
                INSERT INTO protein_annotations
                    (uniprot_acc, go_id, evidence_code, aspect, is_not, qualifier, assigned_by, version_tag)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, batch)
