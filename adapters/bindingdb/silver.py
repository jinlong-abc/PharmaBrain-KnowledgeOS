"""
BindingDB 银层 Adapter

输入（来自铜层）：
  BindingDB_All.tsv.zip -- 核心，全量测量值 TSV（zip 内含同名 .tsv 文件）

输出：bindingdb.db 中的 3 张表：
  ligands      -- 化合物维度表（~90万 个化合物，以 InChIKey 为主键）
  targets      -- 靶点维度表（~9千 个蛋白靶点，以 UniProt accession 为主键）
  measurements -- 测量事实表（~800万 行，每行一个 Ki/IC50/Kd/EC50/kon/koff 值）

接驳：
  ligands.chembl_id   → chembl.db compounds.chembl_id
  targets.uniprot_id  → uniprot.db proteins.accession
  measurements.pmid   → clinvar.db variant_citations.pmid（共用 PMID 空间）

银层原则：
  - 每行 TSV 最多含 Ki/IC50/Kd/EC50/kon/koff 共 6 个数值，非空的各自写一行到 measurements
  - TSV 实际结构：每个蛋白链各有一组列（Chain 1 到 Chain 50+），取 Chain 1 的 UniProt。
    若 Chain 1 SwissProt 为空，尝试 Chain 1 TrEMBL；再空则跳过（无法关联靶点）。
  - InChIKey 为空的行同样跳过（无法关联化合物）
  - 数值前缀 ">" "<" "~" 保存到 value_qualifier，数值本身存 value_nm（nM 为单位）
  - kon/koff 单位不同（M-1-s-1 / s-1），value_nm 列存原始数值，value_unit 标注单位
  - 按列名动态定位（不硬编码列号），兼容 BindingDB 小版本列顺序变动

TSV 实际列名（202603 版本确认）：
  Col  3: Ligand InChI Key
  Col  5: BindingDB Ligand Name
  Col  6: Target Name
  Col  7: Target Source Organism According to Curator or DataSource
  Col  8-13: Ki/IC50/Kd/EC50/kon/koff (nM / M-1-s-1 / s-1)
  Col 14: pH
  Col 15: Temp (C)
  Col 16: Curation/DataSource
  Col 17: Article DOI
  Col 19: PMID
  Col 31: PubChem CID
  Col 34: ChEMBL ID of Ligand
  Col 44: UniProt (SwissProt) Primary ID of Target Chain 1
  Col 49: UniProt (TrEMBL) Primary ID of Target Chain 1
"""
import csv
import io
import logging
import zipfile
from pathlib import Path

from core.base_silver import BaseSilver

_BATCH_SIZE = 10_000

# ---- TSV 列名常量（202603 版本实测） -------------------------------------------
_C_INCHI_KEY     = "Ligand InChI Key"
_C_SMILES        = "Ligand SMILES"
_C_NAME          = "BindingDB Ligand Name"
_C_TARGET_NAME   = "Target Name"
_C_ORGANISM      = "Target Source Organism According to Curator or DataSource"
_C_KI            = "Ki (nM)"
_C_IC50          = "IC50 (nM)"
_C_KD            = "Kd (nM)"
_C_EC50          = "EC50 (nM)"
_C_KON           = "kon (M-1-s-1)"
_C_KOFF          = "koff (s-1)"
_C_PH            = "pH"
_C_TEMP          = "Temp (C)"
_C_SOURCE        = "Curation/DataSource"
_C_DOI           = "Article DOI"
_C_PMID          = "PMID"
_C_UNIPROT_SW    = "UniProt (SwissProt) Primary ID of Target Chain 1"
_C_UNIPROT_TR    = "UniProt (TrEMBL) Primary ID of Target Chain 1"
_C_PUBCHEM_CID   = "PubChem CID"
_C_CHEMBL_LIGAND = "ChEMBL ID of Ligand"

# assay_type → (列名, 单位)
_ASSAY_COLS = [
    ("Ki",   _C_KI,   "nM"),
    ("IC50", _C_IC50, "nM"),
    ("Kd",   _C_KD,   "nM"),
    ("EC50", _C_EC50, "nM"),
    ("kon",  _C_KON,  "M-1-s-1"),
    ("koff", _C_KOFF, "s-1"),
]


def _parse_value(raw: str):
    """
    解析可能含 ">", "<", "~" 前缀的数值字符串。
    返回 (qualifier: str|None, value: float|None)。
    """
    s = raw.strip()
    if not s:
        return None, None
    qualifier = None
    if s[0] in (">", "<", "~"):
        qualifier = s[0]
        s = s[1:].strip()
    try:
        return qualifier, float(s.replace(",", ""))
    except ValueError:
        return None, None


def _str_or_none(s: str) -> str | None:
    v = s.strip()
    return v if v else None


def _int_or_none(s: str) -> int | None:
    v = s.strip()
    if not v:
        return None
    try:
        return int(float(v))  # PubChem CID 有时带小数点
    except ValueError:
        return None


class BindingDBSilver(BaseSilver):

    def __init__(self, db_path: Path, logger: logging.Logger):
        super().__init__(db_path, logger)

    # ------------------------------------------------------------------ #
    # 建表                                                                 #
    # ------------------------------------------------------------------ #

    def _init_tables(self):
        with self.conn:
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS ligands (
                    inchi_key   TEXT PRIMARY KEY,         -- 标准化结构指纹，全局唯一
                    smiles      TEXT,                     -- SMILES 字符串
                    name        TEXT,                     -- 化合物名称
                    pubchem_cid INTEGER,                  -- PubChem CID（接驳 PubChem）
                    chembl_id   TEXT                      -- 接驳 chembl.db compounds.chembl_id
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_lig_chembl ON ligands(chembl_id)"
            )

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS targets (
                    uniprot_id   TEXT PRIMARY KEY,        -- UniProt accession（接驳 uniprot.db）
                    target_name  TEXT,                    -- 靶点名称
                    organism     TEXT                     -- 物种来源
                )
            """)

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS measurements (
                    measurement_id   INTEGER PRIMARY KEY AUTOINCREMENT,
                    ligand_inchi_key TEXT NOT NULL,       -- FK → ligands.inchi_key
                    target_uniprot   TEXT NOT NULL,       -- FK → targets.uniprot_id
                    assay_type       TEXT NOT NULL,       -- Ki / IC50 / Kd / EC50 / kon / koff
                    value_nm         REAL,                -- 数值（nM；kon/koff 用原始单位）
                    value_unit       TEXT,                -- nM / M-1-s-1 / s-1
                    value_qualifier  TEXT,                -- NULL / ">" / "<" / "~"
                    ph               REAL,
                    temp_c           REAL,
                    pmid             INTEGER,             -- PubMed ID（接驳文献库）
                    doi              TEXT,
                    data_source      TEXT
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_meas_lig ON measurements(ligand_inchi_key)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_meas_tgt ON measurements(target_uniprot)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_meas_type ON measurements(assay_type)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_meas_pmid ON measurements(pmid)"
            )

    # ------------------------------------------------------------------ #
    # 主入口                                                               #
    # ------------------------------------------------------------------ #

    def run(self, file_paths: list[Path], version_tag: str, force: bool = False):
        if not force:
            count = self.conn.execute("SELECT COUNT(*) FROM measurements").fetchone()[0]
            if count > 0:
                self.log.info(
                    f"银层 [BindingDB] 已有 {count:,} 条测量值，跳过重建。"
                    " 使用 --force-silver 强制重建。"
                )
                return

        by_name = {p.name: p for p in file_paths}
        tsv_zip = by_name.get("BindingDB_All.tsv.zip")

        if not tsv_zip or not tsv_zip.exists():
            self.log.error("  [BindingDB] BindingDB_All.tsv.zip 缺失，跳过银层构建。")
            return

        self._load_all(tsv_zip)

        for tbl in ("ligands", "targets", "measurements"):
            n = self.conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
            self.log.info(f"  {tbl:<15} {n:>10,} 条")

    # ------------------------------------------------------------------ #
    # 数据加载                                                             #
    # ------------------------------------------------------------------ #

    def _load_all(self, zip_path: Path):
        """
        一次扫描 TSV，同时写入 ligands / targets / measurements 三张表。
        ligands / targets 用内存 seen 集合去重。
        """
        self.log.info(f"  解压并扫描 {zip_path.name}...")

        lig_sql = "INSERT OR IGNORE INTO ligands (inchi_key,smiles,name,pubchem_cid,chembl_id) VALUES (?,?,?,?,?)"
        tgt_sql = "INSERT OR IGNORE INTO targets (uniprot_id,target_name,organism) VALUES (?,?,?)"
        mea_sql = """INSERT INTO measurements
            (ligand_inchi_key,target_uniprot,assay_type,value_nm,value_unit,
             value_qualifier,ph,temp_c,pmid,doi,data_source)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)"""

        seen_ligs: set[str] = set()
        seen_tgts: set[str] = set()
        lig_batch, tgt_batch, mea_batch = [], [], []
        total_rows = total_meas = 0

        with zipfile.ZipFile(zip_path) as zf:
            tsv_name = next(
                (n for n in zf.namelist() if n.endswith(".tsv")),
                None,
            )
            if not tsv_name:
                self.log.error("  [BindingDB] zip 内未找到 .tsv 文件！")
                return
            self.log.info(f"  读取 zip 内文件：{tsv_name}")

            with zf.open(tsv_name) as raw_f:
                f = io.TextIOWrapper(raw_f, encoding="utf-8", errors="replace")
                reader = csv.reader(f, delimiter="\t")

                headers = next(reader)
                idx = {h.strip(): i for i, h in enumerate(headers)}

                # 验证关键列存在
                required = [_C_INCHI_KEY, _C_KI, _C_UNIPROT_SW]
                missing = [c for c in required if c not in idx]
                if missing:
                    self.log.error(f"  [BindingDB] TSV 缺少关键列：{missing}")
                    return

                # 预计算 assay 列索引
                assay_map = [
                    (atype, idx[cname], unit)
                    for atype, cname, unit in _ASSAY_COLS
                    if cname in idx
                ]

                def get(row, col_name, default=""):
                    i = idx.get(col_name)
                    return row[i].strip() if i is not None and i < len(row) else default

                for row in reader:
                    if not row:
                        continue
                    total_rows += 1

                    inchi_key = get(row, _C_INCHI_KEY)
                    if not inchi_key:
                        continue

                    # UniProt：SwissProt Chain 1 优先，否则 TrEMBL Chain 1
                    uniprot = get(row, _C_UNIPROT_SW) or get(row, _C_UNIPROT_TR)
                    if not uniprot:
                        continue

                    # ligand
                    if inchi_key not in seen_ligs:
                        seen_ligs.add(inchi_key)
                        lig_batch.append((
                            inchi_key,
                            _str_or_none(get(row, _C_SMILES)),
                            _str_or_none(get(row, _C_NAME)),
                            _int_or_none(get(row, _C_PUBCHEM_CID)),
                            _str_or_none(get(row, _C_CHEMBL_LIGAND)),
                        ))

                    # target
                    if uniprot not in seen_tgts:
                        seen_tgts.add(uniprot)
                        tgt_batch.append((
                            uniprot,
                            _str_or_none(get(row, _C_TARGET_NAME)),
                            _str_or_none(get(row, _C_ORGANISM)),
                        ))

                    # 公共字段
                    _, ph   = _parse_value(get(row, _C_PH))
                    _, temp = _parse_value(get(row, _C_TEMP))
                    pmid    = _int_or_none(get(row, _C_PMID))
                    doi     = _str_or_none(get(row, _C_DOI))
                    source  = _str_or_none(get(row, _C_SOURCE))

                    # 展开各 assay 类型
                    for atype, cidx, unit in assay_map:
                        raw_val = row[cidx].strip() if cidx < len(row) else ""
                        qualifier, value = _parse_value(raw_val)
                        if value is None:
                            continue
                        mea_batch.append((
                            inchi_key, uniprot, atype,
                            value, unit, qualifier,
                            ph, temp, pmid, doi, source,
                        ))
                        total_meas += 1

                    # 分批写入
                    if len(mea_batch) >= _BATCH_SIZE:
                        with self.conn:
                            if lig_batch:
                                self.conn.executemany(lig_sql, lig_batch)
                                lig_batch = []
                            if tgt_batch:
                                self.conn.executemany(tgt_sql, tgt_batch)
                                tgt_batch = []
                            self.conn.executemany(mea_sql, mea_batch)
                            mea_batch = []
                        if total_rows % 500_000 == 0:
                            self.log.info(
                                f"    已处理 {total_rows:,} 行，测量值 {total_meas:,} 条..."
                            )

        # 最后一批
        with self.conn:
            if lig_batch:
                self.conn.executemany(lig_sql, lig_batch)
            if tgt_batch:
                self.conn.executemany(tgt_sql, tgt_batch)
            if mea_batch:
                self.conn.executemany(mea_sql, mea_batch)

        self.log.info(
            f"  扫描完成：{total_rows:,} 行 TSV → {total_meas:,} 条测量值"
        )
