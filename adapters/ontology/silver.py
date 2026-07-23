"""
Disease Ontology 银层 Adapter

输入（来自铜层）：
  efo.obo           — EFO 本体（OBO 格式）
  mondo.obo         — MONDO 本体（OBO 格式）
  desc{year}.xml    — MeSH 主题词描述符（XML）
  qual{year}.xml    — MeSH 副主题词（XML，铜层备用，银层暂不入库）
  supp{year}.xml    — MeSH 补充概念（XML，铜层备用，银层暂不入库）

输出：ontology.db 中的 4 张表：

  terms       — 所有术语主表（EFO + MONDO + MeSH 统一 namespace）
  hierarchy   — 父子关系（is_a / part_of / tree_number_derived）
  synonyms    — 术语同义词（EXACT / BROAD / RELATED / NARROW）
  xrefs       — 跨库 ID 映射（EFO→MeSH, EFO→MONDO, MONDO→OMIM 等）

term_id 格式规范：
  EFO  : "EFO:0000400"    （OBO 原生格式）
  MONDO: "MONDO:0005148"  （OBO 原生格式）
  MeSH : "MeSH:D003920"   （加 MeSH: 前缀）

金层接驳：
  - Open Targets 疾病 → terms WHERE source='EFO'
  - ClinVar 疾病概念 → xrefs WHERE xref_id LIKE 'MeSH:%'
  - OMIM 遗传病 → xrefs WHERE xref_id LIKE 'OMIM:%' (via MONDO)
  - EFO ↔ MeSH 跨库桥接：xrefs 表中同时存两个方向
"""
import logging
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from core.base_silver import BaseSilver

_BATCH_SIZE = 5_000


class OntologySilver(BaseSilver):

    def __init__(self, db_path: Path, logger: logging.Logger):
        super().__init__(db_path, logger)

    # ------------------------------------------------------------------ #
    # 建表                                                                 #
    # ------------------------------------------------------------------ #

    def _init_tables(self):
        with self.conn:
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS terms (
                    term_id     TEXT PRIMARY KEY,   -- "EFO:0000400" / "MeSH:D003920"
                    source      TEXT NOT NULL,       -- "EFO" | "MONDO" | "MeSH"
                    name        TEXT NOT NULL,
                    definition  TEXT,
                    is_obsolete INTEGER DEFAULT 0,
                    version_tag TEXT
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_terms_source ON terms(source)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_terms_name ON terms(name)"
            )

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS hierarchy (
                    child_id      TEXT NOT NULL,
                    parent_id     TEXT NOT NULL,
                    relation_type TEXT NOT NULL,   -- "is_a" | "part_of" | "tree_derived"
                    PRIMARY KEY (child_id, parent_id, relation_type)
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_hier_child  ON hierarchy(child_id)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_hier_parent ON hierarchy(parent_id)"
            )

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS synonyms (
                    term_id TEXT NOT NULL,
                    synonym TEXT NOT NULL,
                    scope   TEXT,    -- "EXACT" | "BROAD" | "NARROW" | "RELATED"
                    PRIMARY KEY (term_id, synonym)
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_syn_term ON synonyms(term_id)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_syn_text ON synonyms(synonym)"
            )

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS xrefs (
                    term_id TEXT NOT NULL,
                    xref_id TEXT NOT NULL,   -- "MeSH:D003920" / "OMIM:125853"
                    PRIMARY KEY (term_id, xref_id)
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_xref_term ON xrefs(term_id)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_xref_id   ON xrefs(xref_id)"
            )

    # ------------------------------------------------------------------ #
    # 主入口                                                               #
    # ------------------------------------------------------------------ #

    def run(self, file_paths: list[Path], version_tag: str, force: bool = False):
        if not force:
            count = self.conn.execute("SELECT COUNT(*) FROM terms").fetchone()[0]
            if count > 0:
                self.log.info(
                    f"银层 [Ontology] 已有 {count:,} 条术语，跳过重建。"
                    " 使用 --force-silver 强制重建。"
                )
                return

        by_name = {p.name: p for p in file_paths}

        # EFO
        efo_path = by_name.get("efo.obo")
        if efo_path:
            self._load_obo(efo_path, source="EFO", version_tag=version_tag)
        else:
            self.log.warning("  [Ontology] efo.obo 缺失，跳过。")

        # MONDO
        mondo_path = by_name.get("mondo.obo")
        if mondo_path:
            self._load_obo(mondo_path, source="MONDO", version_tag=version_tag)
        else:
            self.log.warning("  [Ontology] mondo.obo 缺失，跳过。")

        # MeSH（描述符 XML，文件名含年份）
        mesh_desc = next((p for p in file_paths if p.name.startswith("desc") and p.name.endswith(".xml")), None)
        if mesh_desc:
            self._load_mesh_desc(mesh_desc, version_tag=version_tag)
        else:
            self.log.warning("  [Ontology] desc{year}.xml 缺失，跳过。")

        # 统计
        for tbl in ("terms", "hierarchy", "synonyms", "xrefs"):
            n = self.conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
            self.log.info(f"  {tbl:<10} {n:>10,} 条")

    # ------------------------------------------------------------------ #
    # OBO 解析（EFO + MONDO 共用）                                         #
    # ------------------------------------------------------------------ #

    def _load_obo(self, path: Path, source: str, version_tag: str):
        self.log.info(f"  [Ontology] 解析 {path.name} → source={source}...")
        terms, hier, syns, xrefs = [], [], [], []
        n_terms = 0

        for term_dict, rels, syn_list, xref_list in self._parse_obo(path):
            term_id = term_dict["id"]
            terms.append((
                term_id,
                source,
                term_dict.get("name", ""),
                term_dict.get("definition", ""),
                term_dict.get("is_obsolete", 0),
                version_tag,
            ))
            for rel_type, parent_id in rels:
                hier.append((term_id, parent_id, rel_type))
            for syn_text, scope in syn_list:
                syns.append((term_id, syn_text, scope))
            for xref_id in xref_list:
                xrefs.append((term_id, xref_id))
            n_terms += 1

        self._bulk_insert_terms(terms)
        self._bulk_insert(
            "INSERT OR IGNORE INTO hierarchy (child_id,parent_id,relation_type) VALUES (?,?,?)",
            hier,
        )
        self._bulk_insert(
            "INSERT OR IGNORE INTO synonyms (term_id,synonym,scope) VALUES (?,?,?)",
            syns,
        )
        self._bulk_insert(
            "INSERT OR IGNORE INTO xrefs (term_id,xref_id) VALUES (?,?)",
            xrefs,
        )
        self.log.info(
            f"    术语 {n_terms:,}，层级 {len(hier):,}，"
            f"同义词 {len(syns):,}，xrefs {len(xrefs):,}"
        )

    @staticmethod
    def _parse_obo(path: Path):
        """
        生成器：解析 OBO 文件，逐 [Term] 块 yield：
          (term_dict, rels, synonyms, xrefs)
          rels      : [(rel_type, parent_id), ...]
          synonyms  : [(text, scope), ...]
          xrefs     : [xref_id_str, ...]
        """
        # OBO xref 行过滤：只保留有意义的跨库引用前缀
        _KEEP_XREF_PREFIXES = {
            "MeSH", "MESH", "OMIM", "DOID", "HP", "Orphanet",
            "ICD9", "ICD10", "ICD11", "NCIT", "SNOMEDCT",
            "UMLS", "EFO", "MONDO",
        }

        current: dict | None = None
        current_rels: list = []
        current_syns: list = []
        current_xrefs: list = []

        def _extract_scope(raw: str) -> tuple[str, str]:
            """从 OBO synonym 行提取文本和 scope。"""
            m = re.match(r'"((?:[^"\\]|\\.)*)"\s+(\w+)', raw)
            if m:
                return m.group(1), m.group(2).upper()
            return raw.strip(), "RELATED"

        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for raw_line in f:
                line = raw_line.strip()
                if not line or line.startswith("!"):
                    continue

                if line == "[Term]":
                    if current and "id" in current:
                        yield current, current_rels, current_syns, current_xrefs
                    current = {}
                    current_rels = []
                    current_syns = []
                    current_xrefs = []

                elif line.startswith("["):
                    if current and "id" in current:
                        yield current, current_rels, current_syns, current_xrefs
                    current = None

                elif current is not None:
                    key, _, value = line.partition(":")
                    key = key.strip()
                    value = value.strip()

                    if key == "id":
                        current["id"] = value
                    elif key == "name":
                        current["name"] = value
                    elif key == "def":
                        m = re.search(r'"((?:[^"\\]|\\.)*)"', value)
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
                    elif key == "synonym":
                        text, scope = _extract_scope(value)
                        if text:
                            current_syns.append((text, scope))
                    elif key == "xref":
                        # value 可能是 "MeSH:D003920" 或 "MeSH:D003920 {说明}"
                        xref_raw = value.split("{")[0].strip()
                        prefix = xref_raw.split(":")[0]
                        if prefix in _KEEP_XREF_PREFIXES:
                            # 统一 MESH → MeSH
                            xref_normalized = xref_raw.replace("MESH:", "MeSH:", 1)
                            current_xrefs.append(xref_normalized)

        if current and "id" in current:
            yield current, current_rels, current_syns, current_xrefs

    # ------------------------------------------------------------------ #
    # MeSH XML 解析                                                        #
    # ------------------------------------------------------------------ #

    def _load_mesh_desc(self, path: Path, version_tag: str):
        """
        解析 MeSH desc{year}.xml：
          - 每个 DescriptorRecord → terms
          - TreeNumber → 层级关系（父节点 = 去掉最后段的树号）
          - ConceptList > TermList → 同义词
        """
        self.log.info(f"  [Ontology] 解析 {path.name}（iterparse）...")

        terms: list = []
        hier: list = []
        syns: list = []

        # 第一遍：建立树号 → descriptor_ui 的映射（用于生成 hierarchy）
        self.log.info("    第一遍：建立 TreeNumber → UI 映射...")
        tree2ui: dict[str, str] = {}

        for event, elem in ET.iterparse(str(path), events=("end",)):
            if elem.tag == "DescriptorRecord":
                ui = self._xml_text(elem, "DescriptorUI") or ""
                if not ui:
                    elem.clear()
                    continue
                for tn_elem in elem.findall(".//TreeNumber"):
                    if tn_elem.text:
                        tree2ui[tn_elem.text.strip()] = ui
                elem.clear()

        self.log.info(f"    TreeNumber 总数：{len(tree2ui):,}")

        # 第二遍：提取 terms + hierarchy + synonyms
        self.log.info("    第二遍：提取 terms / hierarchy / synonyms...")

        for event, elem in ET.iterparse(str(path), events=("end",)):
            if elem.tag != "DescriptorRecord":
                continue

            ui = self._xml_text(elem, "DescriptorUI") or ""
            name_el = elem.find(".//DescriptorName/String")
            name = name_el.text.strip() if name_el is not None and name_el.text else ""
            if not ui or not name:
                elem.clear()
                continue

            term_id = f"MeSH:{ui}"

            # ScopeNote → definition
            scope_note_el = elem.find(".//ScopeNote")
            definition = scope_note_el.text.strip() if scope_note_el is not None and scope_note_el.text else None

            terms.append((term_id, "MeSH", name, definition, 0, version_tag))

            # 树号 → 层级关系
            for tn_elem in elem.findall(".//TreeNumber"):
                if not tn_elem.text:
                    continue
                tn = tn_elem.text.strip()
                parts = tn.rsplit(".", 1)
                if len(parts) == 2:
                    parent_tn = parts[0]
                    parent_ui = tree2ui.get(parent_tn)
                    if parent_ui:
                        hier.append((term_id, f"MeSH:{parent_ui}", "tree_derived"))

            # 同义词：ConceptList 里所有非首选 Term
            pref_term = name  # 首选名排除
            for term_el in elem.findall(".//TermList/Term"):
                t_str_el = term_el.find("String")
                if t_str_el is None or not t_str_el.text:
                    continue
                t_text = t_str_el.text.strip()
                if t_text and t_text != pref_term:
                    syns.append((term_id, t_text, "EXACT"))

            elem.clear()

            if len(terms) % 10_000 == 0:
                self.log.info(f"    已处理 {len(terms):,} 条 Descriptor...")

        # 批量写入
        self._bulk_insert_terms(terms)
        self._bulk_insert(
            "INSERT OR IGNORE INTO hierarchy (child_id,parent_id,relation_type) VALUES (?,?,?)",
            hier,
        )
        self._bulk_insert(
            "INSERT OR IGNORE INTO synonyms (term_id,synonym,scope) VALUES (?,?,?)",
            syns,
        )
        self.log.info(
            f"    MeSH: 术语 {len(terms):,}，层级 {len(hier):,}，同义词 {len(syns):,}"
        )

    # ------------------------------------------------------------------ #
    # 工具                                                                 #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _xml_text(elem: ET.Element, tag: str) -> str | None:
        child = elem.find(tag)
        if child is not None and child.text:
            return child.text.strip()
        return None

    def _bulk_insert_terms(self, rows: list):
        sql = """
            INSERT INTO terms (term_id,source,name,definition,is_obsolete,version_tag)
            VALUES (?,?,?,?,?,?)
            ON CONFLICT(term_id) DO UPDATE SET
                name=excluded.name, definition=excluded.definition,
                is_obsolete=excluded.is_obsolete, version_tag=excluded.version_tag
        """
        for i in range(0, len(rows), _BATCH_SIZE):
            with self.conn:
                self.conn.executemany(sql, rows[i:i + _BATCH_SIZE])

    def _bulk_insert(self, sql: str, rows: list):
        for i in range(0, len(rows), _BATCH_SIZE):
            with self.conn:
                self.conn.executemany(sql, rows[i:i + _BATCH_SIZE])
