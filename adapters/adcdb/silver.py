"""
ADCdb 银层 Adapter

七张表：adcs / antibodies / payloads / linkers / antigens /
        payload_targets / adc_indications / adc_bioactivities

===========================================================================
表设计原则
===========================================================================

adcs（核心表，每行一个 ADC）：
    - adc_id         : ADCdb 内部 ID（DRG0XXXXX）
    - adc_name       : INN/通用名（如 Trastuzumab deruxtecan）
    - brand_name     : 商品名（如 Enhertu）
    - drug_status    : 开发阶段（Approved/Phase 3/Phase 2/Phase 1/Investigative）
    - approval_info  : 批准细节（"Approved (FDA): Dec 05, 2019"）
    - dar            : Drug-to-Antibody Ratio（平均每个抗体连接的载药分子数）
    - antibody_id    : FK → antibodies.antibody_id
    - antigen_id     : FK → antigens.antigen_id
    - payload_id     : FK → payloads.payload_id
    - linker_id      : FK → linkers.linker_id
    - payload_target_id : FK → payload_targets.target_id
    - organizations  : 研发/上市公司（分号分隔多个）
    - synonyms       : 别名（分号分隔）
    - drugbank_id    : DrugBank 交叉索引
    - pubchem_sid    : PubChem Substance ID

antibodies（抗体组件）：
    - antibody_id    : ANI0XXXXX
    - name           : 抗体 INN 名（如 Trastuzumab）
    - subtype        : 亚型（Humanized IgG1-kappa 等）
    - heavy_chain_seq : 重链可变区序列（用于 ANARCI V 基因注释）
    - light_chain_seq : 轻链可变区序列
    - chembl_id      : ChEMBL 交叉索引

payloads（载药/弹头）：
    - payload_id     : PAY0XXXXX
    - name           : 载药名（如 DX-8951 derivative / DXd）
    - mechanism      : 作用机制（如 Topoisomerase I inhibitor）
    - mol_formula    : 分子式
    - mol_weight     : 分子量（Da）
    - pubchem_cid    : PubChem CID（连接 pubchem.db 化学属性）
    - inchikey       : InChIKey（连接 pubchem.db / chembl.db）
    - logp           : 亲脂性

linkers（连接子）：
    - linker_id      : LIN0XXXXX
    - name           : 连接子名（如 Mc-Val-Cit-PABC）
    - linker_type    : 类型（Cathepsin-cleavable / Non-cleavable 等）
    - cleavable      : 可裂解性（1=cleavable, 0=non-cleavable）
    - inchikey       : InChIKey
    - pubchem_cid    : PubChem CID

antigens（抗体靶点，即肿瘤抗原）：
    - antigen_id     : TAR0XXXXX
    - name           : 靶点名（如 HER2/ErbB2）
    - gene_name      : HGNC 基因名（如 ERBB2）
    - ncbi_gene_id   : NCBI Gene ID
    - uniprot_id     : UniProt 登录号（连接 uniprot.db）
    - protein_family : 蛋白家族
    - aa_sequence    : 氨基酸序列

payload_targets（载药作用靶点）：
    - target_id      : PATR0XXXXX
    - name           : 靶点名（如 DNA Topoisomerase I）
    - gene_name      : 基因名（如 TOP1）
    - ncbi_gene_id   : NCBI Gene ID
    - uniprot_id     : UniProt ID（连接 uniprot.db）

adc_indications（ADC 适应症，每个 ADC 有多个）：
    - adc_id         : FK → adcs.adc_id
    - indication     : 癌症/疾病类型（如 Breast cancer）
    - clinical_status: 该适应症的研究状态（Approved/Phase 3 等）

adc_bioactivities（体外/体内/临床活性数据）：
    - adc_id         : FK → adcs.adc_id
    - assay_type     : in_vitro_ic50 / pdx_tgi / cdx_tgi / clinical_trial
    - cell_line      : 细胞系（体外/CDX/PDX 时有值）
    - value_text     : 原始数值字符串（含单位，如 "2.3 ng/mL"）
    - value_num      : 数值部分（用于排序）
    - unit           : 单位（ng/mL 等）
    - nct_number     : ClinicalTrials.gov NCT 编号（临床试验时有值）
    - source_page    : 来源 HTML 文件名（调试用）

===========================================================================
跨库索引映射
===========================================================================

    payloads.pubchem_cid → pubchem.db compounds.cid
        通过 PubChem CID 查询分子精确结构、ATC 编码、化合物描述

    payloads.inchikey → pubchem.db / chembl.db
        InChIKey 是化学结构的通用哈希，可跨库匹配同一化合物的不同记录

    antigens.uniprot_id → uniprot.db proteins.uniprot_ac
        ADC 靶点蛋白的结构域、功能注释、疾病关联

    antigens.gene_name → kegg.db pathways / string.db interactions
        ADC 靶点参与的信号通路和 PPI 网络

    antibodies.heavy_chain_seq → gold 层 ANARCI → imgt.db germline_genes
        运行 ANARCI(sequence, scheme='imgt') → 分配 VH/VL 胚系基因
        评估抗体人源化程度 → 预测免疫原性

    adc_bioactivities.nct_number → clinicaltrials.db studies.nct_id
        临床试验结果（ORR/PFS/OS 等 efficacy 数据）与注册信息关联

    adc_indications.indication → ontology.db terms（DOID/MeSH）
        规范化癌症术语，支持跨库疾病查询
"""
import json
import logging
import re
from html.parser import HTMLParser
from pathlib import Path
from typing import Optional

from core.base_silver import BaseSilver


class ADCdbSilver(BaseSilver):

    def _init_tables(self):
        c = self.conn

        c.execute("""
            CREATE TABLE IF NOT EXISTS adcs (
                adc_id              TEXT PRIMARY KEY,
                adc_name            TEXT,
                brand_name          TEXT,
                drug_status         TEXT,
                approval_info       TEXT,
                dar                 REAL,
                antibody_id         TEXT,
                antigen_id          TEXT,
                payload_id          TEXT,
                linker_id           TEXT,
                payload_target_id   TEXT,
                organizations       TEXT,
                synonyms            TEXT,
                drugbank_id         TEXT,
                pubchem_sid         TEXT,
                source_file         TEXT
            )
        """)

        c.execute("""
            CREATE TABLE IF NOT EXISTS antibodies (
                antibody_id         TEXT PRIMARY KEY,
                name                TEXT,
                subtype             TEXT,
                heavy_chain_seq     TEXT,
                light_chain_seq     TEXT,
                chembl_id           TEXT,
                source_file         TEXT
            )
        """)

        c.execute("""
            CREATE TABLE IF NOT EXISTS payloads (
                payload_id          TEXT PRIMARY KEY,
                name                TEXT,
                mechanism           TEXT,
                mol_formula         TEXT,
                mol_weight          REAL,
                pubchem_cid         TEXT,
                inchikey            TEXT,
                logp                REAL,
                source_file         TEXT
            )
        """)

        c.execute("""
            CREATE TABLE IF NOT EXISTS linkers (
                linker_id           TEXT PRIMARY KEY,
                name                TEXT,
                linker_type         TEXT,
                cleavable           INTEGER,
                inchikey            TEXT,
                pubchem_cid         TEXT,
                source_file         TEXT
            )
        """)

        c.execute("""
            CREATE TABLE IF NOT EXISTS antigens (
                antigen_id          TEXT PRIMARY KEY,
                name                TEXT,
                gene_name           TEXT,
                ncbi_gene_id        TEXT,
                uniprot_id          TEXT,
                protein_family      TEXT,
                aa_sequence         TEXT,
                source_file         TEXT
            )
        """)

        c.execute("""
            CREATE TABLE IF NOT EXISTS payload_targets (
                target_id           TEXT PRIMARY KEY,
                name                TEXT,
                gene_name           TEXT,
                ncbi_gene_id        TEXT,
                uniprot_id          TEXT,
                source_file         TEXT
            )
        """)

        c.execute("""
            CREATE TABLE IF NOT EXISTS adc_indications (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                adc_id          TEXT    NOT NULL,
                indication      TEXT,
                indication_lower TEXT,
                clinical_status TEXT,
                UNIQUE (adc_id, indication_lower, clinical_status)
            )
        """)

        c.execute("""
            CREATE TABLE IF NOT EXISTS adc_bioactivities (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                adc_id          TEXT    NOT NULL,
                assay_type      TEXT,
                cell_line       TEXT,
                value_text      TEXT,
                value_num       REAL,
                unit            TEXT,
                nct_number      TEXT,
                source_file     TEXT
            )
        """)

        # ── 索引 ────────────────────────────────────────────────────────
        for idx_sql in [
            "CREATE INDEX IF NOT EXISTS idx_adc_status   ON adcs (drug_status)",
            "CREATE INDEX IF NOT EXISTS idx_adc_antibody ON adcs (antibody_id)",
            "CREATE INDEX IF NOT EXISTS idx_adc_antigen  ON adcs (antigen_id)",
            "CREATE INDEX IF NOT EXISTS idx_adc_payload  ON adcs (payload_id)",
            "CREATE INDEX IF NOT EXISTS idx_adc_linker   ON adcs (linker_id)",
            "CREATE INDEX IF NOT EXISTS idx_adc_drugbank ON adcs (drugbank_id)",
            "CREATE INDEX IF NOT EXISTS idx_adc_pubchemsid ON adcs (pubchem_sid)",
            "CREATE INDEX IF NOT EXISTS idx_payload_cid  ON payloads (pubchem_cid)",
            "CREATE INDEX IF NOT EXISTS idx_payload_ik   ON payloads (inchikey)",
            "CREATE INDEX IF NOT EXISTS idx_antigen_uni  ON antigens (uniprot_id)",
            "CREATE INDEX IF NOT EXISTS idx_antigen_gene ON antigens (gene_name)",
            "CREATE INDEX IF NOT EXISTS idx_ind_adc      ON adc_indications (adc_id)",
            "CREATE INDEX IF NOT EXISTS idx_ind_lower    ON adc_indications (indication_lower)",
            "CREATE INDEX IF NOT EXISTS idx_bio_adc      ON adc_bioactivities (adc_id)",
            "CREATE INDEX IF NOT EXISTS idx_bio_nct      ON adc_bioactivities (nct_number)",
        ]:
            c.execute(idx_sql)

        c.commit()

    # ------------------------------------------------------------------ #

    def run(self, file_paths: list[Path], version_tag: str, force: bool = False):
        """
        file_paths：铜层目录下所有 HTML 文件（或铜层根目录的列表）。
        银层按实体类型处理：先 adcs，再 antibodies/payloads/linkers/antigens/targets。
        """
        # 支持传入铜层根目录（单个 Path），或 HTML 文件列表
        if len(file_paths) == 1 and file_paths[0].is_dir():
            bronze_dir = file_paths[0]
        elif file_paths and file_paths[0].suffix != ".html":
            bronze_dir = file_paths[0]
        else:
            bronze_dir = None

        if bronze_dir and bronze_dir.is_dir():
            html_files = {
                etype: list((bronze_dir / etype).glob("*.html"))
                for etype in _ENTITY_META_SILVER
            }
        else:
            # 按文件名中的 ID 前缀分类
            html_files = {etype: [] for etype in _ENTITY_META_SILVER}
            for p in file_paths:
                for etype, prefix in _ENTITY_META_SILVER.items():
                    if p.stem.startswith(prefix):
                        html_files[etype].append(p)
                        break

        if force:
            self.log.info("银层 [ADCdb] force=True，清空已有数据...")
            for tbl in ["adcs", "antibodies", "payloads", "linkers",
                        "antigens", "payload_targets",
                        "adc_indications", "adc_bioactivities"]:
                self.conn.execute(f"DELETE FROM {tbl}")
            self.conn.commit()

        # 按顺序处理各实体类型
        self._process_adcs(html_files.get("adc", []))
        self._process_antibodies(html_files.get("antibody", []))
        self._process_payloads(html_files.get("payload", []))
        self._process_linkers(html_files.get("linker", []))
        self._process_antigens(html_files.get("antigen", []))
        self._process_payload_targets(html_files.get("payload_target", []))

        # 汇总
        for tbl in ["adcs", "antibodies", "payloads", "linkers",
                    "antigens", "payload_targets", "adc_indications", "adc_bioactivities"]:
            n = self.conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
            self.log.info(f"  {tbl}: {n:,} 行")

    # ================================================================== #
    #  ADC 详情页解析                                                      #
    # ================================================================== #

    def _process_adcs(self, files: list[Path]):
        self.log.info(f"银层 [ADCdb] 解析 ADC 详情页：{len(files)} 个文件")
        n_ok = n_fail = 0
        ind_rows: list[tuple] = []
        bio_rows: list[tuple] = []

        for path in files:
            adc_id = path.stem
            text = _html_to_text(path.read_text(encoding="utf-8", errors="replace"))
            kv   = _extract_kv(text)

            row = (
                adc_id,
                kv.get("ADC Name") or kv.get("adc name"),
                kv.get("Brand Name") or kv.get("brand name"),
                kv.get("Drug Status") or kv.get("drug status"),
                _extract_approval_info(text),
                _parse_float(kv.get("Drug-to-Antibody Ratio") or kv.get("DAR")),
                _first_id(text, r'\bANI0[A-Z0-9]{5}\b'),
                _first_id(text, r'\bTAR0[A-Z0-9]{5}\b'),
                _first_id(text, r'\bPAY0[A-Z0-9]{5}\b'),
                _first_id(text, r'\bLIN0[A-Z0-9]{5}\b'),
                _first_id(text, r'\bPATR0[A-Z0-9]{5}\b'),
                kv.get("Organization") or kv.get("Organizations"),
                kv.get("Synonyms") or kv.get("Synonym"),
                kv.get("DrugBank ID") or kv.get("DrugBank"),
                _extract_pubchem_sid(text),
                path.name,
            )
            try:
                self.conn.execute(
                    """INSERT OR REPLACE INTO adcs
                       (adc_id, adc_name, brand_name, drug_status, approval_info,
                        dar, antibody_id, antigen_id, payload_id, linker_id,
                        payload_target_id, organizations, synonyms,
                        drugbank_id, pubchem_sid, source_file)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    row,
                )
                n_ok += 1

                # ── 适应症 ──────────────────────────────────────────────
                for ind, status in _extract_indications(text):
                    ind_rows.append((adc_id, ind, ind.lower(), status))

                # ── 活性数据 ────────────────────────────────────────────
                for bio_row in _extract_bioactivities(text, adc_id, path.name):
                    bio_rows.append(bio_row)

            except Exception as e:
                n_fail += 1
                self.log.debug(f"  ADC {adc_id} 插入失败：{e}")

        # 批量插入适应症和活性数据
        if ind_rows:
            self.conn.executemany(
                "INSERT OR IGNORE INTO adc_indications "
                "(adc_id, indication, indication_lower, clinical_status) "
                "VALUES (?,?,?,?)",
                ind_rows,
            )
        if bio_rows:
            self.conn.executemany(
                "INSERT OR IGNORE INTO adc_bioactivities "
                "(adc_id, assay_type, cell_line, value_text, value_num, unit, "
                "nct_number, source_file) VALUES (?,?,?,?,?,?,?,?)",
                bio_rows,
            )
        self.conn.commit()
        self.log.info(f"  ADC：成功 {n_ok}，失败 {n_fail}")

    # ================================================================== #
    #  抗体详情页解析                                                       #
    # ================================================================== #

    def _process_antibodies(self, files: list[Path]):
        self.log.info(f"银层 [ADCdb] 解析抗体：{len(files)} 个文件")
        rows = []
        for path in files:
            ab_id = path.stem
            text = _html_to_text(path.read_text(encoding="utf-8", errors="replace"))
            kv   = _extract_kv(text)
            rows.append((
                ab_id,
                kv.get("Antibody Name") or kv.get("Name"),
                kv.get("Subtype") or kv.get("Type"),
                _extract_sequence(text, "heavy"),
                _extract_sequence(text, "light"),
                kv.get("ChEMBL ID") or kv.get("ChEMBL"),
                path.name,
            ))
        if rows:
            self.conn.executemany(
                "INSERT OR REPLACE INTO antibodies "
                "(antibody_id, name, subtype, heavy_chain_seq, light_chain_seq, "
                "chembl_id, source_file) VALUES (?,?,?,?,?,?,?)",
                rows,
            )
            self.conn.commit()
        self.log.info(f"  抗体：{len(rows)} 条")

    # ================================================================== #
    #  载药详情页解析                                                       #
    # ================================================================== #

    def _process_payloads(self, files: list[Path]):
        self.log.info(f"银层 [ADCdb] 解析载药：{len(files)} 个文件")
        rows = []
        for path in files:
            pay_id = path.stem
            text   = _html_to_text(path.read_text(encoding="utf-8", errors="replace"))
            kv     = _extract_kv(text)
            rows.append((
                pay_id,
                kv.get("Payload Name") or kv.get("Name"),
                kv.get("Mechanism of Action") or kv.get("MOA") or kv.get("Mechanism"),
                kv.get("Molecular Formula") or kv.get("Formula"),
                _parse_float(kv.get("Molecular Weight") or kv.get("MW")),
                kv.get("PubChem CID") or kv.get("PubChem"),
                kv.get("InChIKey"),
                _parse_float(kv.get("LogP") or kv.get("XLogP")),
                path.name,
            ))
        if rows:
            self.conn.executemany(
                "INSERT OR REPLACE INTO payloads "
                "(payload_id, name, mechanism, mol_formula, mol_weight, "
                "pubchem_cid, inchikey, logp, source_file) VALUES (?,?,?,?,?,?,?,?,?)",
                rows,
            )
            self.conn.commit()
        self.log.info(f"  载药：{len(rows)} 条")

    # ================================================================== #
    #  连接子详情页解析                                                     #
    # ================================================================== #

    def _process_linkers(self, files: list[Path]):
        self.log.info(f"银层 [ADCdb] 解析连接子：{len(files)} 个文件")
        rows = []
        for path in files:
            lin_id = path.stem
            text   = _html_to_text(path.read_text(encoding="utf-8", errors="replace"))
            kv     = _extract_kv(text)
            rows.append((
                lin_id,
                kv.get("Linker Name") or kv.get("Name"),
                kv.get("Linker Type") or kv.get("Type"),
                _parse_cleavable(kv.get("Cleavability") or kv.get("Cleavable")),
                kv.get("InChIKey"),
                kv.get("PubChem CID") or kv.get("PubChem"),
                path.name,
            ))
        if rows:
            self.conn.executemany(
                "INSERT OR REPLACE INTO linkers "
                "(linker_id, name, linker_type, cleavable, inchikey, pubchem_cid, "
                "source_file) VALUES (?,?,?,?,?,?,?)",
                rows,
            )
            self.conn.commit()
        self.log.info(f"  连接子：{len(rows)} 条")

    # ================================================================== #
    #  抗原详情页解析                                                       #
    # ================================================================== #

    def _process_antigens(self, files: list[Path]):
        self.log.info(f"银层 [ADCdb] 解析抗原靶点：{len(files)} 个文件")
        rows = []
        for path in files:
            ag_id = path.stem
            text  = _html_to_text(path.read_text(encoding="utf-8", errors="replace"))
            kv    = _extract_kv(text)
            rows.append((
                ag_id,
                kv.get("Antigen Name") or kv.get("Name") or kv.get("Target Name"),
                kv.get("Gene Name") or kv.get("Gene"),
                kv.get("Gene ID") or kv.get("NCBI Gene ID"),
                kv.get("UniProt") or kv.get("UniProt Entry") or kv.get("UniProt ID"),
                kv.get("Protein Family") or kv.get("Family"),
                _extract_aa_sequence(text),
                path.name,
            ))
        if rows:
            self.conn.executemany(
                "INSERT OR REPLACE INTO antigens "
                "(antigen_id, name, gene_name, ncbi_gene_id, uniprot_id, "
                "protein_family, aa_sequence, source_file) VALUES (?,?,?,?,?,?,?,?)",
                rows,
            )
            self.conn.commit()
        self.log.info(f"  抗原靶点：{len(rows)} 条")

    # ================================================================== #
    #  载药靶点详情页解析                                                   #
    # ================================================================== #

    def _process_payload_targets(self, files: list[Path]):
        self.log.info(f"银层 [ADCdb] 解析载药靶点：{len(files)} 个文件")
        rows = []
        for path in files:
            tgt_id = path.stem
            text   = _html_to_text(path.read_text(encoding="utf-8", errors="replace"))
            kv     = _extract_kv(text)
            rows.append((
                tgt_id,
                kv.get("Target Name") or kv.get("Name"),
                kv.get("Gene Name") or kv.get("Gene"),
                kv.get("Gene ID") or kv.get("NCBI Gene ID"),
                kv.get("UniProt") or kv.get("UniProt Entry"),
                path.name,
            ))
        if rows:
            self.conn.executemany(
                "INSERT OR REPLACE INTO payload_targets "
                "(target_id, name, gene_name, ncbi_gene_id, uniprot_id, "
                "source_file) VALUES (?,?,?,?,?,?)",
                rows,
            )
            self.conn.commit()
        self.log.info(f"  载药靶点：{len(rows)} 条")


# ══════════════════════════════════════════════════════════════════════════════
#  HTML 解析工具函数（无第三方依赖）
# ══════════════════════════════════════════════════════════════════════════════

# 实体类型 → ID 前缀（用于按文件名分类时）
_ENTITY_META_SILVER = {
    "adc":            "DRG0",
    "antibody":       "ANI0",
    "antigen":        "TAR0",
    "payload":        "PAY0",
    "linker":         "LIN0",
    "payload_target": "PATR0",
}


class _TextExtractor(HTMLParser):
    """将 HTML 转为纯文本，保留行结构。"""

    def __init__(self):
        super().__init__()
        self._parts: list[str] = []
        self._skip = False

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "noscript"):
            self._skip = True
        elif tag in ("br", "p", "div", "tr", "li", "h1", "h2", "h3", "h4"):
            self._parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript"):
            self._skip = False

    def handle_data(self, data):
        if not self._skip:
            self._parts.append(data)

    def get_text(self) -> str:
        return "".join(self._parts)


def _html_to_text(html: str) -> str:
    """将 HTML 转为多行纯文本（不依赖 BeautifulSoup）。"""
    parser = _TextExtractor()
    try:
        parser.feed(html)
    except Exception:
        pass
    text = parser.get_text()
    # 合并空白行，但保留结构
    lines = [ln.strip() for ln in text.splitlines()]
    lines = [ln for ln in lines if ln]
    return "\n".join(lines)


# ── 字段提取 ──────────────────────────────────────────────────────────────────

# 常见 ADCdb 字段名（用于键值提取）
_KNOWN_KEYS = [
    "ADC ID", "ADC Name", "Brand Name", "Drug Status", "Organization", "Organizations",
    "Synonyms", "Synonym", "Drug-to-Antibody Ratio", "DAR",
    "DrugBank ID", "DrugBank", "TTD ID", "ChEBI", "ChEMBL ID", "ChEMBL",
    "Antibody Name", "Antibody ID",
    "Payload Name", "Payload ID",
    "Linker Name", "Linker ID",
    "Antigen Name", "Target Name", "Antigen ID",
    "Gene Name", "Gene", "Gene ID", "NCBI Gene ID",
    "UniProt", "UniProt Entry", "UniProt ID", "HGNC ID", "KEGG ID",
    "Protein Family", "Family",
    "Subtype", "Type",
    "Molecular Formula", "Formula",
    "Molecular Weight", "MW",
    "PubChem CID", "PubChem", "PubChem SID",
    "InChIKey",
    "LogP", "XLogP",
    "Linker Type", "Cleavability", "Cleavable",
    "Mechanism of Action", "MOA", "Mechanism",
]

# 按长度降序排列，避免短名称错误匹配长名称
_KNOWN_KEYS_SORTED = sorted(_KNOWN_KEYS, key=len, reverse=True)


def _extract_kv(text: str) -> dict:
    """
    从纯文本中提取键值对。
    策略：遍历已知键名，寻找"键名：值"或"键名\\n值"模式。
    Drupal 字段通常渲染为相邻行：标签行 + 值行。
    """
    kv: dict = {}
    lines = text.splitlines()

    for i, line in enumerate(lines):
        line_stripped = line.strip().rstrip(":")
        # 完全匹配键名（大小写不敏感）
        for key in _KNOWN_KEYS_SORTED:
            if line_stripped.lower() == key.lower():
                # 值在同行冒号后或下一非空行
                rest = line.split(":", 1)
                if len(rest) > 1 and rest[1].strip():
                    kv[key] = rest[1].strip()
                elif i + 1 < len(lines) and lines[i + 1].strip():
                    kv[key] = lines[i + 1].strip()
                break
        # 同行 "Key: Value" 模式
        m = re.match(r'^([A-Za-z][A-Za-z\s\-/]{2,40}):\s+(.+)$', line)
        if m:
            k, v = m.group(1).strip(), m.group(2).strip()
            # 只收录已知键
            for known in _KNOWN_KEYS_SORTED:
                if k.lower() == known.lower():
                    kv.setdefault(known, v)
                    break

    return kv


def _extract_approval_info(text: str) -> Optional[str]:
    """提取批准信息，如 'Approved (FDA): Dec 05, 2019'。"""
    m = re.search(
        r'Approved\s*\([^)]+\)\s*:?\s*\w+\s+\d+,\s*\d{4}',
        text, re.IGNORECASE
    )
    return m.group(0).strip() if m else None


def _extract_pubchem_sid(text: str) -> Optional[str]:
    """提取 PubChem SID，如 SID: 12345678 或 PubChem SID: ...。"""
    m = re.search(r'(?:PubChem\s+)?SID[:\s]+(\d{6,})', text, re.IGNORECASE)
    return m.group(1) if m else None


def _extract_indications(text: str) -> list[tuple[str, str]]:
    """
    提取适应症列表，返回 (indication_text, clinical_status) 对。
    ADCdb 通常渲染为：cancer_type(状态) 或 按状态分组的列表。
    """
    results = []
    # 模式 1："Breast cancer (Approved)" / "DLBCL (Phase 3)"
    for m in re.finditer(
        r'([A-Z][a-zA-Z\s\-/]+(?:cancer|leukemia|lymphoma|myeloma|carcinoma'
        r'|sarcoma|tumor|tumour|disease|syndrome|adenocarcinoma)[a-zA-Z\s\-/]*)'
        r'\s*\(([^\)]+)\)',
        text, re.IGNORECASE
    ):
        ind    = m.group(1).strip()
        status = m.group(2).strip()
        if len(ind) > 5 and len(ind) < 100:
            results.append((ind, status))

    return results[:50]  # 限制上限，防止噪声


def _extract_bioactivities(
    text: str, adc_id: str, source_file: str
) -> list[tuple]:
    """
    提取活性数据行（IC50、TGI、临床试验 NCT 编号）。
    返回 (adc_id, assay_type, cell_line, value_text, value_num, unit, nct_number, source_file) 列表。
    """
    rows = []

    # IC50 值：如 "2.3 ng/mL" / "0.15 µg/mL" / "45 nM"
    for m in re.finditer(
        r'IC50[:\s]+([0-9.]+)\s*(ng/mL|µg/mL|ug/mL|nM|pM|μM|µM)',
        text, re.IGNORECASE
    ):
        val_str = f"{m.group(1)} {m.group(2)}"
        rows.append((
            adc_id, "in_vitro_ic50", None,
            val_str, _parse_float(m.group(1)), m.group(2).strip(),
            None, source_file,
        ))

    # TGI 值：如 "TGI: 85%" 或 "Tumor Growth Inhibition: 90.2%"
    for m in re.finditer(
        r'(?:TGI|Tumor\s+Growth\s+Inhibition)[:\s]+([0-9.]+)\s*%',
        text, re.IGNORECASE
    ):
        rows.append((
            adc_id, "pdx_tgi", None,
            f"{m.group(1)}%", _parse_float(m.group(1)), "%",
            None, source_file,
        ))

    # NCT 编号（临床试验）
    for m in re.finditer(r'\b(NCT\d{8})\b', text):
        rows.append((
            adc_id, "clinical_trial", None,
            None, None, None,
            m.group(1), source_file,
        ))

    return rows


def _extract_sequence(text: str, chain: str) -> Optional[str]:
    """
    提取抗体链序列。
    ADCdb 通常在标签"Heavy Chain Variable Region"等附近显示序列。
    """
    # 寻找氨基酸序列段（纯大写字母，长度 > 50）
    label_map = {
        "heavy": ["Heavy Chain Variable", "Heavy Variable", "VH"],
        "light": ["Light Chain Variable", "Light Variable", "VL", "Kappa", "Lambda"],
    }
    labels = label_map.get(chain, [])

    lines = text.splitlines()
    for i, line in enumerate(lines):
        if any(lbl.lower() in line.lower() for lbl in labels):
            # 向后查找序列行（仅含大写字母，长度 > 50）
            for j in range(i + 1, min(i + 10, len(lines))):
                candidate = re.sub(r'\s+', '', lines[j])
                if re.match(r'^[ACDEFGHIKLMNPQRSTVWY]{50,}$', candidate):
                    return candidate
    return None


def _extract_aa_sequence(text: str) -> Optional[str]:
    """提取抗原/靶点蛋白的氨基酸序列（通常较长，300-1500 aa）。"""
    # 找最长的纯氨基酸序列段
    candidates = re.findall(r'[ACDEFGHIKLMNPQRSTVWY]{100,}', text)
    if candidates:
        return max(candidates, key=len)
    return None


def _first_id(text: str, pattern: str) -> Optional[str]:
    """从文本中提取第一个匹配指定模式的 ID。"""
    m = re.search(pattern, text)
    return m.group(0) if m else None


def _parse_float(val: Optional[str]) -> Optional[float]:
    """从字符串提取数值。"""
    if not val:
        return None
    m = re.search(r'[\d.]+', str(val))
    try:
        return float(m.group(0)) if m else None
    except ValueError:
        return None


def _parse_cleavable(val: Optional[str]) -> Optional[int]:
    """将可裂解性字段转为 0/1。"""
    if not val:
        return None
    lower = val.lower()
    if "non" in lower or "not" in lower or "no" in lower:
        return 0
    if "cleav" in lower or "yes" in lower:
        return 1
    return None
