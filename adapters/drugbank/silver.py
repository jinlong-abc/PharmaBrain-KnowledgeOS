"""
DrugBank 银层 Adapter

输入（来自铜层）：
    drugbank_all_full_database.xml  — DrugBank 全量 XML（约 4 GB）

输出：drugbank.db 中的 10 张表：

    drugs                 — 药物主表（每行一个 DrugBank 条目）
    drug_groups           — 药物状态标签（approved/experimental/withdrawn/...）
    drug_synonyms         — 所有别名（INN/商品名/研究代码）
    drug_categories       — 治疗类别（含 MeSH ID）
    external_identifiers  — 跨库 ID（ChEMBL/PubChem/UniProt/CAS 等）
    calculated_properties — 计算理化性质（logP/MW/pKa/HBD/HBA 等）
    drug_targets          — 药物靶点（蛋白，含 UniProt accession）
    drug_enzymes          — 代谢酶（CYP450 等）
    drug_transporters     — 转运体
    drug_interactions     — 药物-药物相互作用

===========================================================================
表设计原则
===========================================================================

drugs（主表）：
    drugbank_id      : 主键（DB00001 等，7位）
    name             : 通用名
    description      : 详细描述（来自 <description>，可能很长）
    cas_number       : CAS 号（跨库连接键）
    unii             : FDA UNII（美国统一成分标识符）
    state            : solid / liquid / gas / solution
    drug_type        : small molecule / biotech（XML 根节点 type 属性）
    indication       : 适应症文本（非结构化，保留原文用于 NLP）
    mechanism        : 作用机制文本
    pharmacodynamics : 药效学文本
    metabolism       : 代谢文本
    half_life        : 半衰期文本（原始字符串）
    protein_binding  : 蛋白结合率文本
    version_tag      : 数据版本

drug_groups（多对多，一个药物可有多个 group）：
    drugbank_id      : FK → drugs
    group_name       : approved / experimental / withdrawn / nutraceutical / ...

drug_synonyms：
    drugbank_id, synonym, language, coder

drug_categories：
    drugbank_id, category, mesh_id

external_identifiers（核心跨库映射）：
    drugbank_id, resource, identifier
    resource 常见值：ChEMBL, PubChem Compound, PubChem Substance,
                     UniProtKB, KEGG Drug, KEGG Compound,
                     FDA NDC, RxCUI, Wikipedia, TTD Drug

calculated_properties：
    drugbank_id, kind, value, source
    kind 常见值：logP, logS, Water Solubility, Molecular Weight,
                 Molecular Formula, Hydrogen Bond Donor Count,
                 Hydrogen Bond Acceptor Count, Polar Surface Area, pKa

drug_targets / drug_enzymes / drug_transporters（结构相同）：
    drugbank_id      : FK → drugs
    polypeptide_id   : DrugBank 内部蛋白 ID
    uniprot_id       : UniProt accession（连接 uniprot.db，核心跨库键）
    gene_name        : HGNC 基因名
    name             : 蛋白全名
    organism         : 物种
    known_action     : yes / no / unknown（是否已知是直接靶点）
    actions          : 药理动作（inhibitor/agonist/... 分号分隔多个）

drug_interactions：
    drugbank_id      : 源药物
    target_drugbank_id : 目标药物
    description      : 相互作用描述文本

===========================================================================
实现说明
===========================================================================

DrugBank XML 未压缩约 4 GB，不能 ElementTree.parse() 整个文件。
使用 xml.etree.ElementTree.iterparse() 流式处理：
    - 每解析完一个 <drug> 元素立即提取数据、写入缓冲区、释放内存
    - 批量写入（BATCH_SIZE=500 条）避免频繁 commit
    - 全量约 14,000 条药物 + biotech，处理时间约 2-5 分钟

DrugBank XML 命名空间：
    xmlns="http://www.drugbank.ca"
所有标签需加前缀 {http://www.drugbank.ca}
"""
import logging
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Optional

from core.base_silver import BaseSilver

_NS = "http://www.drugbank.ca"
_T = f"{{{_NS}}}"  # 命名空间前缀简写，用于 f"{_T}drug"

_BATCH_SIZE = 500


def _tag(name: str) -> str:
    """生成带命名空间的完整标签名。"""
    return f"{_T}{name}"


def _text(elem: ET.Element, path: str) -> Optional[str]:
    """从子元素提取文本，路径用 / 分隔（带命名空间）。"""
    parts = path.split("/")
    cur = elem
    for part in parts:
        if cur is None:
            return None
        cur = cur.find(_tag(part))
    if cur is None or cur.text is None:
        return None
    return cur.text.strip() or None


class DrugBankSilver(BaseSilver):

    def __init__(self, db_path: Path, logger: logging.Logger):
        super().__init__(db_path, logger)

    # ------------------------------------------------------------------ #
    #  建表                                                                #
    # ------------------------------------------------------------------ #

    def _init_tables(self):
        with self.conn:
            self.conn.executescript("""
                CREATE TABLE IF NOT EXISTS drugs (
                    drugbank_id       TEXT PRIMARY KEY,
                    name              TEXT NOT NULL,
                    description       TEXT,
                    cas_number        TEXT,
                    unii              TEXT,
                    state             TEXT,
                    drug_type         TEXT,
                    indication        TEXT,
                    mechanism         TEXT,
                    pharmacodynamics  TEXT,
                    metabolism        TEXT,
                    half_life         TEXT,
                    protein_binding   TEXT,
                    version_tag       TEXT
                );

                CREATE TABLE IF NOT EXISTS drug_groups (
                    drugbank_id  TEXT NOT NULL,
                    group_name   TEXT NOT NULL,
                    PRIMARY KEY (drugbank_id, group_name)
                );
                CREATE INDEX IF NOT EXISTS idx_dg_group
                    ON drug_groups(group_name);

                CREATE TABLE IF NOT EXISTS drug_synonyms (
                    id           INTEGER PRIMARY KEY AUTOINCREMENT,
                    drugbank_id  TEXT NOT NULL,
                    synonym      TEXT NOT NULL,
                    language     TEXT,
                    coder        TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_syn_dbid
                    ON drug_synonyms(drugbank_id);
                CREATE INDEX IF NOT EXISTS idx_syn_lower
                    ON drug_synonyms(synonym COLLATE NOCASE);

                CREATE TABLE IF NOT EXISTS drug_categories (
                    id           INTEGER PRIMARY KEY AUTOINCREMENT,
                    drugbank_id  TEXT NOT NULL,
                    category     TEXT NOT NULL,
                    mesh_id      TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_cat_dbid
                    ON drug_categories(drugbank_id);

                CREATE TABLE IF NOT EXISTS external_identifiers (
                    id           INTEGER PRIMARY KEY AUTOINCREMENT,
                    drugbank_id  TEXT NOT NULL,
                    resource     TEXT NOT NULL,
                    identifier   TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_ext_dbid
                    ON external_identifiers(drugbank_id);
                CREATE INDEX IF NOT EXISTS idx_ext_res_id
                    ON external_identifiers(resource, identifier);

                CREATE TABLE IF NOT EXISTS calculated_properties (
                    id           INTEGER PRIMARY KEY AUTOINCREMENT,
                    drugbank_id  TEXT NOT NULL,
                    kind         TEXT NOT NULL,
                    value        TEXT,
                    source       TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_prop_dbid
                    ON calculated_properties(drugbank_id);
                CREATE INDEX IF NOT EXISTS idx_prop_kind
                    ON calculated_properties(kind);

                CREATE TABLE IF NOT EXISTS drug_targets (
                    id               INTEGER PRIMARY KEY AUTOINCREMENT,
                    drugbank_id      TEXT NOT NULL,
                    polypeptide_id   TEXT,
                    uniprot_id       TEXT,
                    gene_name        TEXT,
                    name             TEXT,
                    organism         TEXT,
                    known_action     TEXT,
                    actions          TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_tgt_dbid
                    ON drug_targets(drugbank_id);
                CREATE INDEX IF NOT EXISTS idx_tgt_uniprot
                    ON drug_targets(uniprot_id);

                CREATE TABLE IF NOT EXISTS drug_enzymes (
                    id               INTEGER PRIMARY KEY AUTOINCREMENT,
                    drugbank_id      TEXT NOT NULL,
                    polypeptide_id   TEXT,
                    uniprot_id       TEXT,
                    gene_name        TEXT,
                    name             TEXT,
                    organism         TEXT,
                    known_action     TEXT,
                    actions          TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_enz_dbid
                    ON drug_enzymes(drugbank_id);
                CREATE INDEX IF NOT EXISTS idx_enz_uniprot
                    ON drug_enzymes(uniprot_id);

                CREATE TABLE IF NOT EXISTS drug_transporters (
                    id               INTEGER PRIMARY KEY AUTOINCREMENT,
                    drugbank_id      TEXT NOT NULL,
                    polypeptide_id   TEXT,
                    uniprot_id       TEXT,
                    gene_name        TEXT,
                    name             TEXT,
                    organism         TEXT,
                    known_action     TEXT,
                    actions          TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_trans_dbid
                    ON drug_transporters(drugbank_id);
                CREATE INDEX IF NOT EXISTS idx_trans_uniprot
                    ON drug_transporters(uniprot_id);

                CREATE TABLE IF NOT EXISTS drug_interactions (
                    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
                    drugbank_id         TEXT NOT NULL,
                    target_drugbank_id  TEXT NOT NULL,
                    description         TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_ddi_src
                    ON drug_interactions(drugbank_id);
                CREATE INDEX IF NOT EXISTS idx_ddi_tgt
                    ON drug_interactions(target_drugbank_id);
            """)

    # ------------------------------------------------------------------ #
    #  主入口                                                              #
    # ------------------------------------------------------------------ #

    def run(self, file_paths: list[Path], version_tag: str, force: bool = False):
        xml_path = self._find_xml(file_paths)
        if xml_path is None:
            raise ValueError(f"未在 file_paths 中找到 .xml 文件：{file_paths}")

        if force:
            self.log.info("银层 [DrugBank] force=True，清空已有数据...")
            self._truncate_all()

        self.log.info(f"银层 [DrugBank] 开始解析 {xml_path.name}（约 4 GB，请耐心等待）...")
        counts = self._parse_and_insert(xml_path, version_tag)

        self.log.info(
            "银层 [DrugBank] 完成：" +
            ", ".join(f"{k}={v:,}" for k, v in counts.items())
        )

    # ------------------------------------------------------------------ #
    #  流式解析                                                            #
    # ------------------------------------------------------------------ #

    def _parse_and_insert(self, xml_path: Path, version_tag: str) -> dict:
        """
        使用 iterparse 流式解析 DrugBank XML。
        每处理完一个 <drug> 元素后立即清空，避免内存堆积。
        """
        counts = {
            "drugs": 0, "groups": 0, "synonyms": 0, "categories": 0,
            "ext_ids": 0, "properties": 0,
            "targets": 0, "enzymes": 0, "transporters": 0, "interactions": 0,
        }

        # 缓冲区
        buf_drugs, buf_groups, buf_synonyms, buf_categories = [], [], [], []
        buf_ext, buf_props = [], []
        buf_targets, buf_enzymes, buf_transporters, buf_interactions = [], [], [], []

        def flush():
            self._bulk_insert(buf_drugs, buf_groups, buf_synonyms, buf_categories,
                              buf_ext, buf_props,
                              buf_targets, buf_enzymes, buf_transporters, buf_interactions)
            for b in [buf_drugs, buf_groups, buf_synonyms, buf_categories,
                      buf_ext, buf_props,
                      buf_targets, buf_enzymes, buf_transporters, buf_interactions]:
                b.clear()

        drug_tag = _tag("drug")

        for event, elem in ET.iterparse(str(xml_path), events=("end",)):
            if elem.tag != drug_tag:
                continue

            # 跳过嵌套在 drug-interactions 内的 <drug> 引用元素（只有 drugbank-id 子节点）
            primary_id = self._extract_primary_id(elem)
            if not primary_id:
                elem.clear()
                continue

            drug_type = elem.get("type", "")  # small molecule / biotech

            row = (
                primary_id,
                _text(elem, "name"),
                _text(elem, "description"),
                _text(elem, "cas-number"),
                _text(elem, "unii"),
                _text(elem, "state"),
                drug_type,
                _text(elem, "indication"),
                _text(elem, "mechanism-of-action"),
                _text(elem, "pharmacodynamics"),
                _text(elem, "metabolism"),
                _text(elem, "half-life"),
                _text(elem, "protein-binding"),
                version_tag,
            )
            buf_drugs.append(row)
            counts["drugs"] += 1

            # groups
            for g in elem.findall(f".//{_tag('group')}"):
                if g.text:
                    buf_groups.append((primary_id, g.text.strip()))
                    counts["groups"] += 1

            # synonyms
            for s in elem.findall(f".//{_tag('synonym')}"):
                if s.text:
                    buf_synonyms.append((
                        primary_id,
                        s.text.strip(),
                        s.get("language"),
                        s.get("coder"),
                    ))
                    counts["synonyms"] += 1

            # categories
            for cat in elem.findall(f".//{_tag('category')}"):
                name = _text(cat, "category")
                mesh = _text(cat, "mesh-id")
                if name:
                    buf_categories.append((primary_id, name, mesh))
                    counts["categories"] += 1

            # external identifiers
            for ext in elem.findall(f".//{_tag('external-identifier')}"):
                resource = _text(ext, "resource")
                identifier = _text(ext, "identifier")
                if resource and identifier:
                    buf_ext.append((primary_id, resource, identifier))
                    counts["ext_ids"] += 1

            # calculated properties
            for prop in elem.findall(
                f".//{_tag('calculated-properties')}/{_tag('property')}"
            ):
                kind = _text(prop, "kind")
                value = _text(prop, "value")
                source = _text(prop, "source")
                if kind:
                    buf_props.append((primary_id, kind, value, source))
                    counts["properties"] += 1

            # targets / enzymes / transporters
            for section, buf, key in [
                ("targets", buf_targets, "targets"),
                ("enzymes", buf_enzymes, "enzymes"),
                ("transporters", buf_transporters, "transporters"),
            ]:
                for protein_elem in elem.findall(
                    f".//{_tag(section)}/{_tag(section[:-1])}"
                ):
                    rows, n = self._extract_protein_rows(primary_id, protein_elem)
                    buf.extend(rows)
                    counts[key] += n

            # drug interactions
            for di in elem.findall(
                f".//{_tag('drug-interactions')}/{_tag('drug-interaction')}"
            ):
                target_id_elem = di.find(_tag("drugbank-id"))
                desc = _text(di, "description")
                if target_id_elem is not None and target_id_elem.text:
                    buf_interactions.append((
                        primary_id,
                        target_id_elem.text.strip(),
                        desc,
                    ))
                    counts["interactions"] += 1

            # 批量写入
            if len(buf_drugs) >= _BATCH_SIZE:
                flush()
                self.log.info(f"  已处理 {counts['drugs']:,} 条药物...")

            elem.clear()  # ← 关键：释放已处理元素的内存

        # 写入剩余
        flush()
        return counts

    # ------------------------------------------------------------------ #
    #  蛋白行提取（targets/enzymes/transporters 共用）                      #
    # ------------------------------------------------------------------ #

    def _extract_protein_rows(
        self, drugbank_id: str, protein_elem: ET.Element
    ) -> tuple[list, int]:
        """从 <target>/<enzyme>/<transporter> 元素提取蛋白信息。"""
        rows = []
        polypeptide = protein_elem.find(_tag("polypeptide"))

        # known-action
        known_action = _text(protein_elem, "known-action")

        # actions（可能有多个）
        actions = ";".join(
            a.text.strip()
            for a in protein_elem.findall(f".//{_tag('action')}")
            if a.text
        ) or None

        if polypeptide is not None:
            poly_id = polypeptide.get("id")  # DrugBank 蛋白 ID
            # UniProt ID 在 external-identifiers 里
            uniprot_id = None
            for ext in polypeptide.findall(
                f".//{_tag('external-identifier')}"
            ):
                resource = _text(ext, "resource")
                identifier = _text(ext, "identifier")
                if resource == "UniProtKB" and identifier:
                    uniprot_id = identifier
                    break

            rows.append((
                drugbank_id,
                poly_id,
                uniprot_id,
                _text(polypeptide, "gene-name"),
                _text(polypeptide, "name"),
                _text(polypeptide, "organism"),
                known_action,
                actions,
            ))
        else:
            # 无 polypeptide（某些老条目只有名称）
            rows.append((
                drugbank_id, None, None,
                None,
                _text(protein_elem, "name"),
                None,
                known_action, actions,
            ))

        return rows, len(rows)

    # ------------------------------------------------------------------ #
    #  批量写入                                                            #
    # ------------------------------------------------------------------ #

    def _bulk_insert(
        self,
        drugs, groups, synonyms, categories,
        ext_ids, props,
        targets, enzymes, transporters, interactions,
    ):
        with self.conn:
            if drugs:
                self.conn.executemany(
                    """INSERT OR IGNORE INTO drugs
                       (drugbank_id, name, description, cas_number, unii,
                        state, drug_type, indication, mechanism,
                        pharmacodynamics, metabolism, half_life,
                        protein_binding, version_tag)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    drugs,
                )
            if groups:
                self.conn.executemany(
                    "INSERT OR IGNORE INTO drug_groups (drugbank_id, group_name) VALUES (?,?)",
                    groups,
                )
            if synonyms:
                self.conn.executemany(
                    "INSERT INTO drug_synonyms (drugbank_id, synonym, language, coder) "
                    "VALUES (?,?,?,?)",
                    synonyms,
                )
            if categories:
                self.conn.executemany(
                    "INSERT INTO drug_categories (drugbank_id, category, mesh_id) "
                    "VALUES (?,?,?)",
                    categories,
                )
            if ext_ids:
                self.conn.executemany(
                    "INSERT INTO external_identifiers (drugbank_id, resource, identifier) "
                    "VALUES (?,?,?)",
                    ext_ids,
                )
            if props:
                self.conn.executemany(
                    "INSERT INTO calculated_properties (drugbank_id, kind, value, source) "
                    "VALUES (?,?,?,?)",
                    props,
                )
            if targets:
                self.conn.executemany(
                    "INSERT INTO drug_targets "
                    "(drugbank_id, polypeptide_id, uniprot_id, gene_name, name, "
                    " organism, known_action, actions) VALUES (?,?,?,?,?,?,?,?)",
                    targets,
                )
            if enzymes:
                self.conn.executemany(
                    "INSERT INTO drug_enzymes "
                    "(drugbank_id, polypeptide_id, uniprot_id, gene_name, name, "
                    " organism, known_action, actions) VALUES (?,?,?,?,?,?,?,?)",
                    enzymes,
                )
            if transporters:
                self.conn.executemany(
                    "INSERT INTO drug_transporters "
                    "(drugbank_id, polypeptide_id, uniprot_id, gene_name, name, "
                    " organism, known_action, actions) VALUES (?,?,?,?,?,?,?,?)",
                    transporters,
                )
            if interactions:
                self.conn.executemany(
                    "INSERT INTO drug_interactions "
                    "(drugbank_id, target_drugbank_id, description) VALUES (?,?,?)",
                    interactions,
                )

    # ------------------------------------------------------------------ #
    #  工具                                                                #
    # ------------------------------------------------------------------ #

    def _extract_primary_id(self, drug_elem: ET.Element) -> Optional[str]:
        """提取主 DrugBank ID（primary="true" 的那个）。"""
        for id_elem in drug_elem.findall(_tag("drugbank-id")):
            if id_elem.get("primary") == "true" and id_elem.text:
                return id_elem.text.strip()
        return None

    def _find_xml(self, file_paths: list[Path]) -> Optional[Path]:
        for p in file_paths:
            if p.suffix == ".xml" and p.exists():
                return p
        return None

    def _truncate_all(self):
        tables = [
            "drugs", "drug_groups", "drug_synonyms", "drug_categories",
            "external_identifiers", "calculated_properties",
            "drug_targets", "drug_enzymes", "drug_transporters", "drug_interactions",
        ]
        with self.conn:
            for t in tables:
                self.conn.execute(f"DELETE FROM {t}")
