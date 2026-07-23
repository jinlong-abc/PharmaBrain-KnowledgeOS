"""
SAbDab 银层 Adapter

数据源：sabdab_summary_all.tsv（TSV，20,777 行，10,566 个唯一 PDB）

原始 TSV 的数据粒度：一行 = 一个 (pdb, Hchain, Lchain) 链对
  → 同一个 PDB 结构中多个抗体分子 → 多行（如对称性晶体单元中的多个 Fab）
  → 多抗原绑定 → antigen 系列字段用 " | " 分隔

四张表的设计逻辑：

  structures（10,566 行，一行一个 PDB）：
      存储整体结构质量和元数据。
      resolution / r_free / r_factor / method 是"晶体学属性"，不随链对变化。
      scfv / engineered 也是整体属性，同一 PDB 下所有链对一致。
      UNIQUE 约束：pdb_id，多行数据按首次出现去重。

  chain_pairs（19,979 行，一行一个 H+L 链对）：
      l_chain=NULL 代表 VHH 纳米抗体（无轻链，共 4,313 条）。
      heavy_subclass（IGHV3/IGHV1 等）是胚系家族级别，不是等位基因。
      light_ctype（Lambda/Kappa）是轻链类型，是重要免疫学分类依据。
      UNIQUE 约束：(pdb_id, h_chain)，同一 PDB 内重链链标识符唯一。

  antigens（~24,000 行，一行一个抗原实体）：
      从 chain_pair 的 antigen_* 字段 pipe-split 展开得到。
      antigen_name_lower 上建索引：金层查询"含 HER2 的晶体"时用 LIKE 匹配。
      pdb_id 字段冗余存储（反范式化）：避免查抗原时必须 JOIN chain_pairs。
      antigen_type 枚举：protein / peptide / Hapten / carbohydrate / nucleic-acid / NA
      antigen_het_name：仅对 Hapten/小分子有意义（3字母 CCD 码）。

  affinities（1,307 行，一行一个有亲和力测量的链对）：
      SAbDab 中约 6% 的结构有实验测量的亲和力数据（SPR/ITC 等）。
      单独建表：避免 chain_pairs 的 ~94% 行出现大量 NULL；
      查询语义清晰：有亲和力数据才 JOIN 此表，不需要的查询不受影响。
      affinity_nm：原始值 affinity 单位不一，转换为 nM 存储（原始值通常已是 nM）。

跨库索引与映射：

  pdb_id → pdb.db entries.pdb_id
      SAbDab 结构分辨率/方法 vs PDB 通用结构元数据（互补，PDB 库覆盖更多字段）

  pdb_id → therasabdab.db structures.pdb_id
      判断"这个结构是否有对应的治疗性抗体"（Thera-SAbDab 是 SAbDab 的治疗性子集）

  chain_pairs.heavy_subclass / light_subclass → imgt.db germline_genes.gene_id
      IGHV3 → IMGT IGHV3-x 系列基因，提供胚系家族注释

  pdb_id + antigen_chain → pdb.db chain_uniprot.pdb_id + chain_id → UniProt
      通过 SIFTS 映射获得抗原蛋白的 UniProt ID（最关键的间接索引）
      查询示例：找所有抗 HER2 的晶体结构 →
        antigens WHERE antigen_name_lower LIKE '%her2%'
        → chain_pair_id → chain_pairs.pdb_id
        → pdb.db chain_uniprot WHERE chain=antigen_chain → uniprot_id='P04626'

  antigens.antigen_name_lower → uniprot.db proteins.gene_name_lower（模糊靶点匹配）

  antigens.antigen_het_name → pdb.db ligands.ccd_id（Hapten 类抗原的化学结构）
"""
import csv
import logging
import re
from pathlib import Path
from typing import Optional

from core.base_silver import BaseSilver


def _parse_float(val: str) -> Optional[float]:
    """解析浮点数，'NA'/'None'/空字符串 → None。"""
    if not val or val.strip().upper() in ("NA", "NONE", "N/A", ""):
        return None
    try:
        return float(val.strip())
    except ValueError:
        return None


def _parse_bool(val: str) -> Optional[int]:
    """'True'/'False' → 1/0，其他 → None。"""
    v = (val or "").strip().lower()
    if v == "true":
        return 1
    if v == "false":
        return 0
    return None


def _parse_date(val: str) -> Optional[str]:
    """
    SAbDab 日期格式：MM/DD/YY（如 '03/11/26' = 2026-03-11）。
    转为 YYYY-MM-DD 存储。
    """
    if not val or val.strip().upper() in ("NA", "NONE", ""):
        return None
    parts = val.strip().split("/")
    if len(parts) != 3:
        return val.strip()
    mm, dd, yy = parts
    try:
        year = int(yy)
        year = (2000 + year) if year < 50 else (1900 + year)
        return f"{year:04d}-{int(mm):02d}-{int(dd):02d}"
    except ValueError:
        return val.strip()


def _split_pipe(val: str) -> list[str]:
    """'protein | protein' → ['protein', 'protein']。空值 → []。"""
    if not val or val.strip().upper() in ("NA", "NONE", ""):
        return []
    return [p.strip() for p in val.split("|") if p.strip()]


class SAbDabSilver(BaseSilver):

    def _init_tables(self):
        # ── structures ──────────────────────────────────────────────────
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS structures (
                pdb_id           TEXT PRIMARY KEY,
                deposition_date  TEXT,
                resolution_a     REAL,
                r_free           REAL,
                r_factor         REAL,
                method           TEXT,
                compound         TEXT,
                short_header     TEXT,
                scfv             INTEGER,
                engineered       INTEGER,
                pmid             TEXT
            )
        """)
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_sabdab_str_method "
            "ON structures (method)"
        )
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_sabdab_str_res "
            "ON structures (resolution_a)"
        )

        # ── chain_pairs ─────────────────────────────────────────────────
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS chain_pairs (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                pdb_id          TEXT    NOT NULL REFERENCES structures(pdb_id),
                h_chain         TEXT    NOT NULL,
                l_chain         TEXT,
                heavy_species   TEXT,
                light_species   TEXT,
                heavy_subclass  TEXT,
                light_subclass  TEXT,
                light_ctype     TEXT,
                UNIQUE (pdb_id, h_chain)
            )
        """)
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_sabdab_cp_pdb "
            "ON chain_pairs (pdb_id)"
        )
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_sabdab_cp_hsubclass "
            "ON chain_pairs (heavy_subclass)"
        )
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_sabdab_cp_species "
            "ON chain_pairs (heavy_species)"
        )

        # ── antigens ────────────────────────────────────────────────────
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS antigens (
                id                INTEGER PRIMARY KEY AUTOINCREMENT,
                chain_pair_id     INTEGER NOT NULL REFERENCES chain_pairs(id),
                pdb_id            TEXT    NOT NULL,
                antigen_chain     TEXT,
                antigen_type      TEXT,
                antigen_name      TEXT,
                antigen_name_lower TEXT,
                antigen_species   TEXT,
                antigen_het_name  TEXT
            )
        """)
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_sabdab_ag_pdb "
            "ON antigens (pdb_id)"
        )
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_sabdab_ag_name "
            "ON antigens (antigen_name_lower)"
        )
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_sabdab_ag_type "
            "ON antigens (antigen_type)"
        )

        # ── affinities ──────────────────────────────────────────────────
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS affinities (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                chain_pair_id   INTEGER NOT NULL REFERENCES chain_pairs(id),
                pdb_id          TEXT    NOT NULL,
                affinity_nm     REAL,
                delta_g_kcalmol REAL,
                method          TEXT,
                temperature_k   REAL
            )
        """)
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_sabdab_aff_pdb "
            "ON affinities (pdb_id)"
        )

        self.conn.commit()

    # ------------------------------------------------------------------ #

    def run(self, file_paths: list[Path], version_tag: str, force: bool = False):
        if force:
            self.log.info("银层 [SAbDab] force=True，清空已有数据...")
            for tbl in ("affinities", "antigens", "chain_pairs", "structures"):
                self.conn.execute(f"DELETE FROM {tbl}")
            self.conn.commit()

        n_existing = self.conn.execute(
            "SELECT COUNT(*) FROM structures"
        ).fetchone()[0]
        if n_existing > 0 and not force:
            self.log.info(
                f"银层 [SAbDab] 已有 {n_existing:,} 条 structures，"
                f"跳过（--force 重建）"
            )
            return

        tsv_path = next(
            (p for p in file_paths if p.name == "sabdab_summary_all.tsv"), None
        )
        if not tsv_path or not tsv_path.exists():
            self.log.error("银层 [SAbDab] 未找到 sabdab_summary_all.tsv，终止。")
            return

        self._load(tsv_path)

        n_str = self.conn.execute("SELECT COUNT(*) FROM structures").fetchone()[0]
        n_cp  = self.conn.execute("SELECT COUNT(*) FROM chain_pairs").fetchone()[0]
        n_ag  = self.conn.execute("SELECT COUNT(*) FROM antigens").fetchone()[0]
        n_aff = self.conn.execute("SELECT COUNT(*) FROM affinities").fetchone()[0]
        self.log.info(
            f"银层 [SAbDab] 完成："
            f"structures={n_str:,}, chain_pairs={n_cp:,}, "
            f"antigens={n_ag:,}, affinities={n_aff:,}"
        )

    # ------------------------------------------------------------------ #

    def _load(self, path: Path):
        self.log.info(f"银层 [SAbDab] 解析 {path.name}（{path.stat().st_size/1e6:.1f} MB）...")

        # ── 第一遍：收集 structures（按 pdb_id 去重，取首次出现行） ──────
        struct_rows: dict[str, tuple] = {}   # pdb_id → tuple
        raw_chain_rows: list[dict]    = []   # 原始行列表

        with open(path, encoding="utf-8", errors="replace") as f:
            reader = csv.DictReader(f, delimiter="\t")
            for row in reader:
                pdb = (row.get("pdb") or "").strip().upper()   # 全库统一大写
                if not pdb or len(pdb) != 4:
                    continue

                # structures：首次出现的行负责写结构元数据
                if pdb not in struct_rows:
                    struct_rows[pdb] = (
                        pdb,
                        _parse_date(row.get("date") or ""),
                        _parse_float(row.get("resolution") or ""),
                        _parse_float(row.get("r_free") or ""),
                        _parse_float(row.get("r_factor") or ""),
                        (row.get("method") or "").strip() or None,
                        (row.get("compound") or "").strip() or None,
                        (row.get("short_header") or "").strip() or None,
                        _parse_bool(row.get("scfv") or ""),
                        _parse_bool(row.get("engineered") or ""),
                        self._clean_pmid(row.get("pmid") or ""),
                    )

                raw_chain_rows.append(row)

        self.log.info(f"  唯一 PDB: {len(struct_rows):,}，总链对行: {len(raw_chain_rows):,}")

        # ── 批量插入 structures ─────────────────────────────────────────
        BATCH = 5000
        struct_list = list(struct_rows.values())
        for i in range(0, len(struct_list), BATCH):
            self.conn.executemany(
                """INSERT OR IGNORE INTO structures
                   (pdb_id, deposition_date, resolution_a, r_free, r_factor,
                    method, compound, short_header, scfv, engineered, pmid)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                struct_list[i:i+BATCH],
            )
        self.conn.commit()
        self.log.info(f"  structures 插入完成")

        # ── 第二遍：插入 chain_pairs ────────────────────────────────────
        # 构建 (pdb_id, h_chain) → chain_pair_id 的映射（插入后回查）
        cp_rows: list[tuple] = []
        seen_cp: set[tuple]  = set()  # (pdb_id, h_chain) 去重

        for row in raw_chain_rows:
            pdb     = (row.get("pdb") or "").strip().upper()   # 统一大写
            h_chain = (row.get("Hchain") or "").strip()
            l_raw   = (row.get("Lchain") or "").strip()
            l_chain = None if l_raw.upper() in ("NA", "NONE", "") else l_raw

            if not h_chain or (pdb, h_chain) in seen_cp:
                continue
            seen_cp.add((pdb, h_chain))

            cp_rows.append((
                pdb,
                h_chain,
                l_chain,
                (row.get("heavy_species") or "").strip() or None,
                (row.get("light_species") or "").strip() or None,
                self._clean_subclass(row.get("heavy_subclass") or ""),
                self._clean_subclass(row.get("light_subclass") or ""),
                self._clean_ctype(row.get("light_ctype") or ""),
            ))

        for i in range(0, len(cp_rows), BATCH):
            self.conn.executemany(
                """INSERT OR IGNORE INTO chain_pairs
                   (pdb_id, h_chain, l_chain, heavy_species, light_species,
                    heavy_subclass, light_subclass, light_ctype)
                   VALUES (?,?,?,?,?,?,?,?)""",
                cp_rows[i:i+BATCH],
            )
        self.conn.commit()
        self.log.info(f"  chain_pairs 插入完成：{len(cp_rows):,} 行")

        # ── 回查 chain_pair_id 映射 ─────────────────────────────────────
        cp_id_map: dict[tuple, int] = {}
        for cp_id, pdb_id, h_chain in self.conn.execute(
            "SELECT id, pdb_id, h_chain FROM chain_pairs"
        ):
            cp_id_map[(pdb_id, h_chain)] = cp_id
        self.log.info(f"  chain_pair_id 映射加载：{len(cp_id_map):,} 条")

        # ── 第三遍：插入 antigens + affinities ─────────────────────────
        ag_batch:  list[tuple] = []
        aff_batch: list[tuple] = []

        for row in raw_chain_rows:
            pdb     = (row.get("pdb") or "").strip().upper()   # 统一大写
            h_chain = (row.get("Hchain") or "").strip()
            cp_id   = cp_id_map.get((pdb, h_chain))
            if cp_id is None:
                continue

            # antigen：展开 pipe-delimited 多抗原
            ag_chains   = _split_pipe(row.get("antigen_chain") or "")
            ag_types    = _split_pipe(row.get("antigen_type") or "")
            ag_names    = _split_pipe(row.get("antigen_name") or "")
            ag_species  = _split_pipe(row.get("antigen_species") or "")
            ag_het      = _split_pipe(row.get("antigen_het_name") or "")

            # 以最长列为基准，短列补 None
            max_len = max(
                len(ag_chains), len(ag_types), len(ag_names),
                len(ag_species), len(ag_het),
                1,  # 至少保留一行（即使全为空）
            )

            def _get(lst, i):
                return lst[i] if i < len(lst) else None

            for i in range(max_len):
                chain_val   = _get(ag_chains, i)
                type_val    = _get(ag_types, i)
                name_val    = _get(ag_names, i)
                species_val = _get(ag_species, i)
                het_val     = _get(ag_het, i)

                # 跳过完全空行（全 NA/None）
                if (
                    (not chain_val or chain_val.upper() in ("NA", "NONE"))
                    and (not type_val or type_val.upper() in ("NA", "NONE"))
                    and (not name_val or name_val.upper() in ("NA", "NONE"))
                ):
                    continue

                ag_batch.append((
                    cp_id,
                    pdb,
                    chain_val if chain_val and chain_val.upper() not in ("NA", "NONE") else None,
                    type_val  if type_val  and type_val.upper()  not in ("NA", "NONE") else None,
                    name_val  if name_val  and name_val.upper()  not in ("NA", "NONE") else None,
                    name_val.lower() if name_val and name_val.upper() not in ("NA", "NONE") else None,
                    species_val if species_val and species_val.upper() not in ("NA", "NONE") else None,
                    het_val     if het_val     and het_val.upper()     not in ("NA", "NONE", "N/A") else None,
                ))

            # affinity
            aff_val  = _parse_float(row.get("affinity") or "")
            dg_val   = _parse_float(row.get("delta_g") or "")
            aff_meth = (row.get("affinity_method") or "").strip() or None
            temp_val = _parse_float(row.get("temperature") or "")

            if aff_val is not None or dg_val is not None:
                aff_batch.append((cp_id, pdb, aff_val, dg_val, aff_meth, temp_val))

        # 批量插入 antigens
        for i in range(0, len(ag_batch), BATCH):
            self.conn.executemany(
                """INSERT INTO antigens
                   (chain_pair_id, pdb_id, antigen_chain, antigen_type,
                    antigen_name, antigen_name_lower, antigen_species, antigen_het_name)
                   VALUES (?,?,?,?,?,?,?,?)""",
                ag_batch[i:i+BATCH],
            )
        self.conn.commit()
        self.log.info(f"  antigens 插入完成：{len(ag_batch):,} 行")

        # 批量插入 affinities
        for i in range(0, len(aff_batch), BATCH):
            self.conn.executemany(
                """INSERT INTO affinities
                   (chain_pair_id, pdb_id, affinity_nm, delta_g_kcalmol,
                    method, temperature_k)
                   VALUES (?,?,?,?,?,?)""",
                aff_batch[i:i+BATCH],
            )
        self.conn.commit()
        self.log.info(f"  affinities 插入完成：{len(aff_batch):,} 行")

    # ------------------------------------------------------------------ #

    @staticmethod
    def _clean_subclass(val: str) -> Optional[str]:
        """'IGHV3' → 'IGHV3'，'NA'/'None'/空 → None。"""
        v = (val or "").strip()
        return v if v and v.upper() not in ("NA", "NONE", "") else None

    @staticmethod
    def _clean_ctype(val: str) -> Optional[str]:
        """'Lambda'/'Kappa'/'NA' → 规范化。"""
        v = (val or "").strip()
        if v.lower() == "lambda":
            return "Lambda"
        if v.lower() == "kappa":
            return "Kappa"
        return None

    @staticmethod
    def _clean_pmid(val: str) -> Optional[str]:
        """提取数字 PMID，'None'/'NA'/'N/A' → None。"""
        v = (val or "").strip()
        if not v or v.upper() in ("NA", "NONE", "N/A"):
            return None
        # 有时包含多个 PMID 逗号分隔，保留原始字符串
        return v
