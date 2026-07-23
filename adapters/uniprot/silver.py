"""
UniProt 银层 Adapter

输入：铜层 page_NNNN.json.gz 文件列表
输出：uniprot.db（SQLite）中的 4 张星型表

表结构：
  proteins     — 主表，每个 accession 一行，含序列、EC number 等核心字段
  annotations  — 子表，压平 comments（功能注释、亚细胞定位、疾病）+ keywords
  xrefs        — 子表，交叉引用（ChEMBL / PDB / Ensembl / AlphaFold 等）
  features     — 子表，序列特征坐标（结构域、活性位点、变异位点等）
"""
import gzip
import logging
from pathlib import Path

import ijson

from core.base_silver import BaseSilver


class UniProtSilver(BaseSilver):

    def __init__(self, db_path: Path, logger: logging.Logger):
        super().__init__(db_path, logger)

    # ------------------------------------------------------------------ #
    # 建表                                                                 #
    # ------------------------------------------------------------------ #

    def _init_tables(self):
        with self.conn:
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS proteins (
                    accession    TEXT PRIMARY KEY,
                    entry_type   TEXT,
                    gene_name    TEXT,
                    protein_name TEXT,
                    organism     TEXT,
                    ec_number    TEXT,
                    sequence     TEXT,
                    seq_length   INTEGER,
                    mass_dalton  INTEGER,
                    version_tag  TEXT,
                    updated_at   TEXT DEFAULT (strftime('%Y-%m-%dT%H:%M:%S', 'now'))
                )
            """)
            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS annotations (
                    id         INTEGER PRIMARY KEY AUTOINCREMENT,
                    accession  TEXT NOT NULL,
                    type       TEXT NOT NULL,
                    value      TEXT NOT NULL,
                    FOREIGN KEY(accession) REFERENCES proteins(accession)
                )
            """)
            self.conn.execute("CREATE INDEX IF NOT EXISTS idx_ann_acc  ON annotations(accession)")
            self.conn.execute("CREATE INDEX IF NOT EXISTS idx_ann_type ON annotations(type)")

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS xrefs (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    accession   TEXT NOT NULL,
                    db_name     TEXT NOT NULL,
                    external_id TEXT NOT NULL,
                    properties  TEXT,
                    FOREIGN KEY(accession) REFERENCES proteins(accession)
                )
            """)
            self.conn.execute("CREATE INDEX IF NOT EXISTS idx_xref_acc    ON xrefs(accession)")
            self.conn.execute("CREATE INDEX IF NOT EXISTS idx_xref_db_id  ON xrefs(db_name, external_id)")

            self.conn.execute("""
                CREATE TABLE IF NOT EXISTS features (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    accession   TEXT NOT NULL,
                    type        TEXT NOT NULL,
                    description TEXT,
                    start_pos   INTEGER,
                    end_pos     INTEGER,
                    FOREIGN KEY(accession) REFERENCES proteins(accession)
                )
            """)
            self.conn.execute("CREATE INDEX IF NOT EXISTS idx_feat_acc  ON features(accession)")
            self.conn.execute("CREATE INDEX IF NOT EXISTS idx_feat_type ON features(type)")

    # ------------------------------------------------------------------ #
    # 主入口                                                               #
    # ------------------------------------------------------------------ #

    # reviewed_only=True  → 只入库 SwissProt 人工审核蛋白（~2 万条，高质量）
    # reviewed_only=False → 全部入库（SwissProt + TrEMBL，~8 万条）
    def run(
        self,
        file_paths: list[Path],
        version_tag: str,
        force: bool = False,
        reviewed_only: bool = True,
    ):
        if not force:
            count = self.conn.execute(
                "SELECT COUNT(*) FROM proteins WHERE version_tag=?", (version_tag,)
            ).fetchone()[0]
            if count > 0:
                self.log.info(
                    f"银层 [UniProt] 已有 {count} 条蛋白质（version={version_tag}），跳过重建。"
                    " 如需重建请使用 --force-silver。"
                )
                return

        filter_desc = "仅 SwissProt reviewed" if reviewed_only else "全部（SwissProt + TrEMBL）"
        self.log.info(f"银层 [UniProt] 处理 {file_paths[0].name}，过滤策略：{filter_desc}")
        total_p = total_a = total_x = total_f = 0

        for path in file_paths:
            p, a, x, f = self._process_file(path, version_tag, reviewed_only)
            total_p += p
            total_a += a
            total_x += x
            total_f += f

        self.log.info("银层 [UniProt] 入库完毕：")
        self.log.info(f"  蛋白质主表：  {total_p:>6} 条")
        self.log.info(f"  生物学注释：  {total_a:>6} 条")
        self.log.info(f"  交叉引用：    {total_x:>6} 条")
        self.log.info(f"  序列特征：    {total_f:>6} 条")

    # ------------------------------------------------------------------ #
    # 文件处理                                                             #
    # ------------------------------------------------------------------ #

    # UniProt entryType 字段值：
    #   "UniProtKB reviewed (Swiss-Prot)"   → 人工审核
    #   "UniProtKB unreviewed (TrEMBL)"     → 计算预测
    _REVIEWED_TYPE = "UniProtKB reviewed (Swiss-Prot)"

    _BATCH_SIZE = 500  # 每批提交一次事务，控制内存峰值

    def _process_file(
        self, path: Path, version_tag: str, reviewed_only: bool
    ) -> tuple[int, int, int, int]:
        """
        用 ijson 流式解析 .json.gz，逐条读取 results 数组中的每个 entry。
        每 BATCH_SIZE 条提交一次事务，内存峰值约等于一批数据量，与文件总大小无关。
        """
        total_p = total_a = total_x = total_f = skipped = 0
        proteins, annotations, xrefs, features = [], [], [], []

        with gzip.open(path, "rb") as f:
            for entry in ijson.items(f, "results.item"):
                acc = entry.get("primaryAccession")
                if not acc:
                    continue
                if reviewed_only and entry.get("entryType") != self._REVIEWED_TYPE:
                    skipped += 1
                    continue

                proteins.append(self._parse_protein(entry, version_tag))
                annotations.extend(self._parse_annotations(acc, entry))
                xrefs.extend(self._parse_xrefs(acc, entry))
                features.extend(self._parse_features(acc, entry))

                if len(proteins) >= self._BATCH_SIZE:
                    self._batch_write(proteins, annotations, xrefs, features)
                    total_p += len(proteins)
                    total_a += len(annotations)
                    total_x += len(xrefs)
                    total_f += len(features)
                    self.log.info(f"  已处理 {total_p} 条...")
                    proteins, annotations, xrefs, features = [], [], [], []

        # 最后一批
        if proteins:
            self._batch_write(proteins, annotations, xrefs, features)
            total_p += len(proteins)
            total_a += len(annotations)
            total_x += len(xrefs)
            total_f += len(features)

        if skipped:
            self.log.info(f"  跳过 TrEMBL unreviewed 条目：{skipped} 条")

        return total_p, total_a, total_x, total_f

    # ------------------------------------------------------------------ #
    # 解析方法                                                             #
    # ------------------------------------------------------------------ #

    def _parse_protein(self, entry: dict, version_tag: str) -> tuple:
        acc = entry["primaryAccession"]

        gene_name = ""
        if genes := entry.get("genes"):
            gene_name = genes[0].get("geneName", {}).get("value", "")

        recommended = (
            entry.get("proteinDescription", {}).get("recommendedName", {})
        )
        protein_name = recommended.get("fullName", {}).get("value", "")

        # EC Number：连接蛋白与生化反应的逻辑桥梁（ID 不随蛋白名称变化）
        ec_numbers = recommended.get("ecNumbers", [])
        ec_number = "; ".join(e.get("value", "") for e in ec_numbers)

        organism = entry.get("organism", {}).get("scientificName", "")
        seq = entry.get("sequence", {})

        return (
            acc,
            entry.get("entryType", ""),
            gene_name,
            protein_name,
            organism,
            ec_number,
            seq.get("value", ""),
            seq.get("length", 0),
            seq.get("molWeight", 0),
            version_tag,
        )

    def _parse_annotations(self, acc: str, entry: dict) -> list[tuple]:
        rows = []
        for comment in entry.get("comments", []):
            c_type = comment.get("commentType", "")
            if c_type == "SUBCELLULAR LOCATION":
                for loc in comment.get("subcellularLocations", []):
                    if val := loc.get("location", {}).get("value"):
                        rows.append((acc, "LOCATION", val))
            elif c_type == "DISEASE":
                if disease_id := comment.get("disease", {}).get("diseaseId"):
                    rows.append((acc, "DISEASE", disease_id))
            elif texts := comment.get("texts"):
                for text in texts:
                    if val := text.get("value"):
                        rows.append((acc, c_type, val))

        for kw in entry.get("keywords", []):
            if name := kw.get("name"):
                rows.append((acc, "KEYWORD", name))

        return rows

    def _parse_xrefs(self, acc: str, entry: dict) -> list[tuple]:
        rows = []
        for xref in entry.get("uniProtKBCrossReferences", []):
            db = xref.get("database", "")
            ext_id = xref.get("id", "")
            props = "; ".join(
                f"{p.get('key')}={p.get('value')}"
                for p in xref.get("properties", [])
            )
            rows.append((acc, db, ext_id, props or None))
        return rows

    def _parse_features(self, acc: str, entry: dict) -> list[tuple]:
        rows = []
        for feat in entry.get("features", []):
            loc = feat.get("location", {})
            rows.append((
                acc,
                feat.get("type", ""),
                feat.get("description", ""),
                loc.get("start", {}).get("value"),
                loc.get("end", {}).get("value"),
            ))
        return rows

    # ------------------------------------------------------------------ #
    # 批量写入（每页一次事务）                                              #
    # ------------------------------------------------------------------ #

    def _batch_write(
        self,
        proteins: list,
        annotations: list,
        xrefs: list,
        features: list,
    ):
        acc_list = [(p[0],) for p in proteins]

        with self.conn:
            # 主表：upsert（ON CONFLICT 覆盖更新）
            self.conn.executemany("""
                INSERT INTO proteins
                    (accession, entry_type, gene_name, protein_name, organism,
                     ec_number, sequence, seq_length, mass_dalton, version_tag)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(accession) DO UPDATE SET
                    entry_type   = excluded.entry_type,
                    gene_name    = excluded.gene_name,
                    protein_name = excluded.protein_name,
                    organism     = excluded.organism,
                    ec_number    = excluded.ec_number,
                    sequence     = excluded.sequence,
                    seq_length   = excluded.seq_length,
                    mass_dalton  = excluded.mass_dalton,
                    version_tag  = excluded.version_tag,
                    updated_at   = strftime('%Y-%m-%dT%H:%M:%S', 'now')
            """, proteins)

            # 子表：先删后插（保证 1:N 关系干净，无历史冗余）
            self.conn.executemany("DELETE FROM annotations WHERE accession=?", acc_list)
            self.conn.executemany("DELETE FROM xrefs      WHERE accession=?", acc_list)
            self.conn.executemany("DELETE FROM features   WHERE accession=?", acc_list)

            if annotations:
                self.conn.executemany(
                    "INSERT INTO annotations (accession, type, value) VALUES (?, ?, ?)",
                    annotations,
                )
            if xrefs:
                self.conn.executemany(
                    "INSERT INTO xrefs (accession, db_name, external_id, properties) VALUES (?, ?, ?, ?)",
                    xrefs,
                )
            if features:
                self.conn.executemany(
                    "INSERT INTO features (accession, type, description, start_pos, end_pos) VALUES (?, ?, ?, ?, ?)",
                    features,
                )
