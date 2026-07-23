"""
PDB 银层 Adapter

输入（来自铜层）：
  entries.idx               — PDB条目元数据索引（固定宽度格式，无表头）
  pdb_entry_type.txt        — 条目类型（prot/nuc/prot-nuc/carb）
  pdb_chain_uniprot.tsv.gz  — SIFTS：PDB chain → UniProt映射（有表头）
  components.cif.gz         — PDB化学成分字典（mmCIF格式，流式解析）
  cc-to-pdb.tss             — 配体 → PDB条目列表（可选）

输出：pdb.db 中的 4 张表：

  entries（PDB条目索引）
    pdb_id / title / deposited_date / resolution / method / entry_type / organism_raw
    约21万行。金层"有没有这个靶点的结构"的查询起点。

  chain_uniprot（PDB chain → UniProt 映射，SIFTS数据）
    id / pdb_id / chain_id / uniprot_id / res_beg / res_end / sp_beg / sp_end
    约70万行。核心桥接表，PDB结构→蛋白功能数据的唯一可靠通路。

  ligands（PDB化学成分字典）
    ccd_id / name / formula / formula_weight / smiles / inchi / inchikey / component_type
    约4万行。把PDB配体三字母码→InChIKey→ChEMBL/DrugCentral打通的唯一桥梁。

  entry_ligands（PDB条目 × 配体，来自cc-to-pdb.tss）
    id / pdb_id / ccd_id
    可选，cc-to-pdb.tss不可用时留空。

entries.idx 格式（固定宽度，参考 RCSB 文档）：
  字段宽度：IDCODE(7) HEADER(41) ACCESSION_DATE(10) COMPOUND(71) SOURCE(71) AUTHOR(71)
            RESOLUTION(7) EXPERIMENT_TYPE(...)
  注意：实际按空格分割更可靠，因为部分字段含内嵌空格，用 split 而非固定位置截取。

pdb_entry_type.txt 格式：
  每行：pdb_id  entry_type（空格/tab分隔，可能有表头行 "IDCODE  MOL_TYPE"）

SIFTS pdb_chain_uniprot.tsv.gz 表头（实际）：
  PDB  CHAIN  SP_PRIMARY  RES_BEG  RES_END  PDB_BEG  PDB_END  SP_BEG  SP_END

components.cif.gz 解析策略：
  mmCIF 格式，每个化学成分是一个 data_ 块。
  流式扫描，提取关键字段：
    _chem_comp.id             → ccd_id（3字母码）
    _chem_comp.name           → name
    _chem_comp.formula        → formula
    _chem_comp.formula_weight → formula_weight
    _chem_comp.type           → component_type
    _pdbx_chem_comp_descriptor.descriptor（SMILES_CANONICAL / InChI / InChIKey）

接驳：
  chain_uniprot.uniprot_id → uniprot.db proteins.accession（蛋白实体对齐）
  chain_uniprot.uniprot_id → drugcentral.db drug_target_interactions.uniprot_id
  ligands.inchikey → unichem.db xrefs（PDB配体→全库ID桥接）
  ligands.inchikey → chembl.db compounds.standard_inchi_key
  entry_ligands：共晶查询（某配体结合了哪些蛋白）
"""
import gzip
import logging
import re
from pathlib import Path

from core.base_silver import BaseSilver

_BATCH = 10_000


def _safe_float(s: str | None) -> float | None:
    if not s or not s.strip() or s.strip() in ("NULL", "N/A", ".", "?"):
        return None
    try:
        return float(s.strip())
    except ValueError:
        return None


def _safe_int(s: str | None) -> int | None:
    if not s or not s.strip() or s.strip() in ("NULL", "N/A", ".", "?"):
        return None
    try:
        return int(s.strip())
    except ValueError:
        return None


def _clean(s: str | None) -> str | None:
    """去除 mmCIF 字符串两端的引号和空白。"""
    if not s:
        return None
    s = s.strip()
    if s in (".", "?", ""):
        return None
    if (s.startswith('"') and s.endswith('"')) or \
       (s.startswith("'") and s.endswith("'")):
        s = s[1:-1].strip()
    return s if s else None


class PDBSilver(BaseSilver):

    def __init__(self, db_path: Path, logger: logging.Logger):
        super().__init__(db_path, logger)

    # ------------------------------------------------------------------ #
    # 建表                                                                 #
    # ------------------------------------------------------------------ #

    def _init_tables(self):
        with self.conn:
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS entries (
                    pdb_id        TEXT PRIMARY KEY,
                    title         TEXT,
                    deposited_date TEXT,
                    resolution    REAL,        -- Å；NMR 结构为 NULL
                    method        TEXT,        -- X-RAY DIFFRACTION / ELECTRON MICROSCOPY / ...
                    entry_type    TEXT,        -- prot / nuc / prot-nuc / carb
                    organism_raw  TEXT         -- SOURCE 字段原始文本
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_entries_method ON entries(method)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_entries_type ON entries(entry_type)"
            )

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS chain_uniprot (
                    id         INTEGER PRIMARY KEY AUTOINCREMENT,
                    pdb_id     TEXT NOT NULL,   -- → entries.pdb_id
                    chain_id   TEXT NOT NULL,
                    uniprot_id TEXT NOT NULL,   -- UniProt accession → uniprot.db
                    res_beg    INTEGER,         -- PDB 结构中起始残基（PDB编号）
                    res_end    INTEGER,
                    sp_beg     INTEGER,         -- UniProt 序列中对应起始位置
                    sp_end     INTEGER
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_cu_pdb ON chain_uniprot(pdb_id)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_cu_uniprot ON chain_uniprot(uniprot_id)"
            )

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS ligands (
                    ccd_id          TEXT PRIMARY KEY,  -- 3字母 PDB 化学成分码
                    name            TEXT,
                    formula         TEXT,
                    formula_weight  REAL,
                    smiles          TEXT,
                    inchi           TEXT,
                    inchikey        TEXT,
                    component_type  TEXT               -- NON-POLYMER / L-PEPTIDE LINKING / ...
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_lig_inchikey ON ligands(inchikey)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_lig_name ON ligands(name)"
            )

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS entry_ligands (
                    id      INTEGER PRIMARY KEY AUTOINCREMENT,
                    pdb_id  TEXT NOT NULL,   -- → entries.pdb_id
                    ccd_id  TEXT NOT NULL    -- → ligands.ccd_id
                )
            """)
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_el_pdb ON entry_ligands(pdb_id)"
            )
            self.conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_el_ccd ON entry_ligands(ccd_id)"
            )

    # ------------------------------------------------------------------ #
    # 主入口                                                               #
    # ------------------------------------------------------------------ #

    def run(self, file_paths: list[Path], version_tag: str, force: bool = False):
        if not force:
            count = self.conn.execute("SELECT COUNT(*) FROM entries").fetchone()[0]
            if count > 0:
                self.log.info(
                    f"银层 [PDB] 已有 {count:,} 条条目，跳过重建。使用 --force 强制重建。"
                )
                return

        by_name = {p.name: p for p in file_paths}

        # ① entries 表（entries.idx + pdb_entry_type.txt）
        entries_path = by_name.get("entries.idx")
        type_path = by_name.get("pdb_entry_type.txt")
        if entries_path:
            self._load_entries(entries_path, type_path)
        else:
            self.log.error("  [PDB] entries.idx 缺失，无法构建 entries 表")
            return

        # ② chain_uniprot 表（SIFTS）
        sifts_path = by_name.get("pdb_chain_uniprot.tsv.gz")
        if sifts_path:
            self._load_chain_uniprot(sifts_path)
        else:
            self.log.error("  [PDB] pdb_chain_uniprot.tsv.gz 缺失，chain_uniprot 表留空")

        # ③ ligands 表（components.cif.gz）
        cif_path = by_name.get("components.cif.gz")
        if cif_path:
            self._load_ligands(cif_path)
        else:
            self.log.error("  [PDB] components.cif.gz 缺失，ligands 表留空")

        # ④ entry_ligands 表（cc-to-pdb.tss，可选）
        cc2pdb_path = by_name.get("cc-to-pdb.tss")
        if cc2pdb_path:
            self._load_entry_ligands(cc2pdb_path)
        else:
            self.log.info("  [PDB] cc-to-pdb.tss 缺失，entry_ligands 表留空（可选）")

        for tbl in ("entries", "chain_uniprot", "ligands", "entry_ligands"):
            n = self.conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
            self.log.info(f"  {tbl:<20} {n:>10,} 条")

    # ------------------------------------------------------------------ #
    # ① entries                                                            #
    # ------------------------------------------------------------------ #

    def _load_entries(self, entries_path: Path, type_path: Path | None):
        """
        解析 entries.idx（固定宽度格式，实际用分割方式更健壮）。

        entries.idx 格式：
          行1：列标题（IDCODE, HEADER, ACCESSION DATE, ...）
          行2：分隔线
          行3+：数据行，各字段间至少1个空格

        每行结构（按实际观察）：
          col0: pdb_id（4字符）
          col1: HEADER 分类（40字符以内）
          col2: ACCESSION DATE（YYYY-MM-DD）
          col3: COMPOUND（描述）
          col4: SOURCE（物种）
          col5: AUTHOR
          col6: RESOLUTION（数字或空）
          col7: EXPERIMENT TYPE

        注意：COMPOUND / SOURCE 字段可能含空格，因此不能简单按空格分割。
              使用固定列宽截取更可靠。实测 entries.idx 的列宽：
              IDCODE[0:6] HEADER[6:46] DATE[46:56] COMPOUND[56:126]
              SOURCE[126:196] AUTHOR[196:266] RESOLUTION[266:273] EXPTYPE[273:]
        """
        self.log.info("  [PDB] 加载 entries.idx...")

        # 先读取类型映射（可选）
        type_map: dict[str, str] = {}
        if type_path and type_path.exists():
            with open(type_path, "r", encoding="utf-8", errors="replace") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.upper().startswith("IDCODE"):
                        continue
                    parts = line.split()
                    if len(parts) >= 2:
                        type_map[parts[0].upper()] = parts[1].lower()
            self.log.info(f"    类型映射：{len(type_map):,} 条")

        rows: list[tuple] = []
        total = skipped = 0

        with open(entries_path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                # entries.idx 是 Tab 分隔，列顺序：
                # 0:IDCODE  1:HEADER  2:DATE  3:COMPOUND  4:SOURCE  5:AUTHOR  6:RESOLUTION  7:EXPTYPE
                raw = line.rstrip("\n")
                if not raw or raw.startswith("---"):
                    skipped += 1
                    continue

                parts = raw.split("\t")
                pdb_id = parts[0].strip().upper()

                # 跳过表头行和非标准行
                if not pdb_id or len(pdb_id) != 4:
                    skipped += 1
                    continue
                if not (pdb_id[0].isdigit() or pdb_id[0].isalpha()):
                    skipped += 1
                    continue

                def col(i): return parts[i].strip() if i < len(parts) and parts[i].strip() else None

                header   = col(1)
                acc_date = col(2)   # MM/DD/YY 格式
                compound = col(3)
                source   = col(4)
                res_raw  = col(6)
                exptype  = col(7)

                resolution = _safe_float(res_raw)
                entry_type = type_map.get(pdb_id)

                rows.append((
                    pdb_id,
                    compound or header,   # title：优先用 COMPOUND，回退 HEADER
                    acc_date or None,
                    resolution,
                    exptype or None,
                    entry_type or None,
                    source or None,
                ))
                total += 1

                if len(rows) >= _BATCH:
                    with self.conn:
                        self.conn.executemany(
                            "INSERT OR IGNORE INTO entries "
                            "(pdb_id,title,deposited_date,resolution,method,"
                            "entry_type,organism_raw) VALUES (?,?,?,?,?,?,?)",
                            rows,
                        )
                    rows = []
                    if total % 50_000 == 0:
                        self.log.info(f"    已处理 {total:,} 行...")

        if rows:
            with self.conn:
                self.conn.executemany(
                    "INSERT OR IGNORE INTO entries "
                    "(pdb_id,title,deposited_date,resolution,method,"
                    "entry_type,organism_raw) VALUES (?,?,?,?,?,?,?)",
                    rows,
                )
        self.log.info(f"    entries: {total:,} 条（跳过 {skipped} 行非数据行）")

    # ------------------------------------------------------------------ #
    # ② chain_uniprot                                                      #
    # ------------------------------------------------------------------ #

    def _load_chain_uniprot(self, path: Path):
        """
        解析 SIFTS pdb_chain_uniprot.tsv.gz。

        表头：PDB  CHAIN  SP_PRIMARY  RES_BEG  RES_END  PDB_BEG  PDB_END  SP_BEG  SP_END
        注意：文件开头有注释行（以 # 开头），跳过。
        """
        self.log.info("  [PDB] 加载 pdb_chain_uniprot.tsv.gz（SIFTS）...")
        rows: list[tuple] = []
        total = 0

        open_fn = gzip.open if path.suffix == ".gz" else open
        with open_fn(path, "rt", encoding="utf-8", errors="replace") as f:
            header_seen = False
            col = {}
            for line in f:
                line = line.rstrip("\n")
                if line.startswith("#") or not line:
                    continue
                parts = line.split("\t")
                if not header_seen:
                    # 解析表头
                    col = {h.strip().upper(): i for i, h in enumerate(parts)}
                    header_seen = True
                    continue

                def g(name):
                    i = col.get(name)
                    if i is None or i >= len(parts):
                        return None
                    v = parts[i].strip()
                    return v if v and v != "null" else None

                pdb_id = (g("PDB") or "").upper()
                uniprot_id = g("SP_PRIMARY")
                if not pdb_id or not uniprot_id:
                    continue

                rows.append((
                    pdb_id,
                    g("CHAIN"),
                    uniprot_id,
                    _safe_int(g("RES_BEG")),
                    _safe_int(g("RES_END")),
                    _safe_int(g("SP_BEG")),
                    _safe_int(g("SP_END")),
                ))
                total += 1

                if len(rows) >= _BATCH:
                    with self.conn:
                        self.conn.executemany(
                            "INSERT INTO chain_uniprot "
                            "(pdb_id,chain_id,uniprot_id,res_beg,res_end,sp_beg,sp_end) "
                            "VALUES (?,?,?,?,?,?,?)",
                            rows,
                        )
                    rows = []
                    if total % 100_000 == 0:
                        self.log.info(f"    已处理 {total:,} 行...")

        if rows:
            with self.conn:
                self.conn.executemany(
                    "INSERT INTO chain_uniprot "
                    "(pdb_id,chain_id,uniprot_id,res_beg,res_end,sp_beg,sp_end) "
                    "VALUES (?,?,?,?,?,?,?)",
                    rows,
                )
        self.log.info(f"    chain_uniprot: {total:,} 条")

    # ------------------------------------------------------------------ #
    # ③ ligands（components.cif.gz，mmCIF 格式流式解析）                  #
    # ------------------------------------------------------------------ #

    def _load_ligands(self, path: Path):
        """
        流式解析 components.cif.gz（mmCIF 格式）。

        每个化学成分是一个 data_XXX 块（XXX = 3字母码）。
        提取的关键字段：
          单值字段（_chem_comp.xxx）：id / name / formula / formula_weight / type
          多值字段（_pdbx_chem_comp_descriptor loop_）：按 type 过滤取 SMILES / InChI / InChIKey

        解析策略：
          - 逐行扫描，用 data_ 标记 + 字段名识别区块
          - 不使用 mmCIF 解析库（避免将 3GB 解压内容载入内存）
          - SMILES/InChI/InChIKey 从 descriptor loop 的 type+descriptor 列组合提取
        """
        self.log.info("  [PDB] 加载 components.cif.gz（流式解析，可能需要几分钟）...")
        rows: list[tuple] = []
        total = 0

        open_fn = gzip.open if path.suffix == ".gz" else open
        with open_fn(path, "rt", encoding="utf-8", errors="replace") as f:
            # 当前成分的字段缓存
            cur: dict = {}
            in_descriptor_loop = False
            desc_cols: list[str] = []
            desc_buf: list[str] = []    # 当前行的 token 缓存（跨行字符串）
            in_multiline = False
            multiline_key = None

            def flush():
                """提交当前成分到 rows。"""
                nonlocal total
                ccd = cur.get("id")
                if not ccd:
                    return
                rows.append((
                    ccd,
                    cur.get("name"),
                    cur.get("formula"),
                    _safe_float(cur.get("formula_weight")),
                    cur.get("smiles"),
                    cur.get("inchi"),
                    cur.get("inchikey"),
                    cur.get("type"),
                ))
                total += 1

            for raw_line in f:
                line = raw_line.rstrip("\n")

                # --- 新的 data_ 块 ---
                if line.startswith("data_"):
                    flush()
                    cur = {"id": line[5:].strip()}
                    in_descriptor_loop = False
                    desc_cols = []
                    in_multiline = False
                    multiline_key = None
                    if total % 5000 == 0 and total > 0:
                        self.log.info(f"    已处理 {total:,} 个成分...")
                    if len(rows) >= _BATCH:
                        with self.conn:
                            self.conn.executemany(
                                "INSERT OR IGNORE INTO ligands "
                                "(ccd_id,name,formula,formula_weight,"
                                "smiles,inchi,inchikey,component_type) "
                                "VALUES (?,?,?,?,?,?,?,?)",
                                rows,
                            )
                        rows = []
                    continue

                # --- 多行字符串（; 开头/结尾）---
                if in_multiline:
                    if line.strip() == ";":
                        in_multiline = False
                        multiline_key = None
                    continue   # 多行内容暂不解析（SMILES/InChI不跨行）

                if line.startswith(";"):
                    in_multiline = True
                    continue

                # --- _chem_comp 单值字段 ---
                if line.startswith("_chem_comp."):
                    parts = line.split(None, 1)
                    key = parts[0][len("_chem_comp."):].lower()
                    val = _clean(parts[1]) if len(parts) > 1 else None
                    if key in ("id", "name", "formula", "formula_weight", "type"):
                        if val:
                            cur[key] = val
                    continue

                # --- descriptor loop 识别 ---
                if line.strip() == "loop_":
                    in_descriptor_loop = False
                    desc_cols = []
                    continue

                if line.startswith("_pdbx_chem_comp_descriptor."):
                    col_name = line.strip()[len("_pdbx_chem_comp_descriptor."):].lower()
                    desc_cols.append(col_name)
                    in_descriptor_loop = True
                    continue

                # --- descriptor loop 数据行 ---
                if in_descriptor_loop and desc_cols and not line.startswith("_"):
                    if line.startswith("#") or line.strip() == "":
                        in_descriptor_loop = False
                        continue
                    # 简单 token 分割（处理引号）
                    tokens = re.findall(r'"[^"]*"|\'[^\']*\'|\S+', line)
                    tokens = [t.strip("\"'") for t in tokens]
                    if len(tokens) >= len(desc_cols):
                        row_dict = dict(zip(desc_cols, tokens))
                        dtype = row_dict.get("type", "").upper()
                        desc = row_dict.get("descriptor", "")
                        prog = row_dict.get("program", "").upper()
                        if dtype == "SMILES_CANONICAL" and "OPENEYE" in prog:
                            cur["smiles"] = _clean(desc)
                        elif dtype == "INCHI" and not cur.get("inchi"):
                            cur["inchi"] = _clean(desc)
                        elif dtype == "INCHIKEY" and not cur.get("inchikey"):
                            cur["inchikey"] = _clean(desc)

            # 最后一个成分
            flush()

        if rows:
            with self.conn:
                self.conn.executemany(
                    "INSERT OR IGNORE INTO ligands "
                    "(ccd_id,name,formula,formula_weight,"
                    "smiles,inchi,inchikey,component_type) "
                    "VALUES (?,?,?,?,?,?,?,?)",
                    rows,
                )
        self.log.info(f"    ligands: {total:,} 条")

    # ------------------------------------------------------------------ #
    # ④ entry_ligands                                                      #
    # ------------------------------------------------------------------ #

    def _load_entry_ligands(self, path: Path):
        """
        解析 cc-to-pdb.tss。

        格式（每行）：
          CCD_CODE  PDB_ID1  PDB_ID2  PDB_ID3  ...（空格分隔，PDB_ID 数量不定）
        """
        self.log.info("  [PDB] 加载 cc-to-pdb.tss...")
        rows: list[tuple] = []
        total = 0

        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                parts = line.split()
                if len(parts) < 2:
                    continue
                ccd_id = parts[0].strip()
                for pdb_id in parts[1:]:
                    pdb_id = pdb_id.strip().upper()
                    if len(pdb_id) == 4:
                        rows.append((pdb_id, ccd_id))
                        total += 1

                if len(rows) >= _BATCH:
                    with self.conn:
                        self.conn.executemany(
                            "INSERT INTO entry_ligands (pdb_id, ccd_id) VALUES (?,?)",
                            rows,
                        )
                    rows = []

        if rows:
            with self.conn:
                self.conn.executemany(
                    "INSERT INTO entry_ligands (pdb_id, ccd_id) VALUES (?,?)",
                    rows,
                )
        self.log.info(f"    entry_ligands: {total:,} 条")
