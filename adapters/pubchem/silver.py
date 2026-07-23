"""
PubChem 银层 Adapter

三张表：

  compounds (cid, inchikey, preferred_name)
      来源：CID-InChI-Key.gz + CID-Title.gz
      过滤：仅保留 unichem.db 中 src_id=22（PubChem）的 CID，
            覆盖已知药用化合物子集（~500万），丢弃大量工业/农药化合物。
      意义：CID 是整个 PubChem 银层的主键，其他表通过 cid 关联。
            InChIKey 是跨库结构标识符，连接 ChEMBL/UniChem/PDB。

  synonyms (id, cid, name, name_lower)
      来源：CID-Synonym-filtered.gz
      过滤：仅保留 compounds 表中存在的 CID（UniChem 已知药用 CID）
      意义：核心名称查找表，用于 ClinicalTrials 药物干预名称 → CID 桥接。
            name_lower 是小写规范化名称，用于大小写不敏感匹配。

  mesh_pharmacology (cid, mesh_heading, mesh_heading_lower)
      来源：CID-MeSH（未压缩，~3MB）
      过滤：不过滤（全量，约 30K 行，小文件）
      意义：PubChem 的 MeSH 药理学分类（如 "Anti-Infective Agents"），
            与 ClinicalTrials browse_interventions 中的 MeSH 标注配合，
            实现基于药理学类别的靶点发现。

设计说明：
  - compounds 只存 unichem 已知 CID → 大幅压缩体积（~500万 vs ~1亿 CID）
  - synonyms 行数估计 ~3000万（每个 CID 平均 6 个同义词）
    过滤后约 ~3000万 × (已知CID占比≈5%) ≈ ~150万行
  - 未建 name→cid 反查索引（INDEX ON synonyms(name_lower)），
    由银层建表时添加，Agent 查询时直接 LIKE 或精确匹配。
"""
import gzip
import logging
import sqlite3
from pathlib import Path
from typing import Optional

from core.base_silver import BaseSilver

_BATCH = 50_000


class PubChemSilver(BaseSilver):

    def __init__(self, db_path: Path, logger: logging.Logger,
                 unichem_db: Optional[Path] = None):
        """
        unichem_db: unichem.db 路径（用于过滤 CID 子集）。
                    如果为 None 或文件不存在，则不过滤（全量导入，体积约 2-3 GB）。
        """
        self.unichem_db = unichem_db
        super().__init__(db_path, logger)

    def _init_tables(self):
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS compounds (
                cid            INTEGER PRIMARY KEY,
                inchikey       TEXT,
                preferred_name TEXT
            )
        """)
        self.conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_compounds_inchikey
            ON compounds (inchikey)
        """)

        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS synonyms (
                id         INTEGER PRIMARY KEY AUTOINCREMENT,
                cid        INTEGER NOT NULL,
                name       TEXT    NOT NULL,
                name_lower TEXT    NOT NULL
            )
        """)
        # 精确匹配索引（ClinicalTrials name_lower 完全匹配）
        self.conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_synonyms_name_lower
            ON synonyms (name_lower)
        """)
        # CID → synonyms 反查索引
        self.conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_synonyms_cid
            ON synonyms (cid)
        """)

        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS mesh_pharmacology (
                cid               INTEGER NOT NULL,
                mesh_heading      TEXT    NOT NULL,
                mesh_heading_lower TEXT   NOT NULL,
                PRIMARY KEY (cid, mesh_heading)
            )
        """)
        self.conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_mesh_pharm_heading
            ON mesh_pharmacology (mesh_heading_lower)
        """)
        self.conn.commit()

    def run(self, file_paths: list[Path], version_tag: str, force: bool = False):
        if force:
            self.log.info("银层 [PubChem] force=True，清空已有数据...")
            self.conn.execute("DELETE FROM mesh_pharmacology")
            self.conn.execute("DELETE FROM synonyms")
            self.conn.execute("DELETE FROM compounds")
            self.conn.commit()

        # 检查 compounds 是否已有数据
        if not force:
            cnt = self.conn.execute(
                "SELECT COUNT(*) FROM compounds"
            ).fetchone()[0]
            if cnt > 0:
                self.log.info(
                    f"银层 [PubChem] 已有 {cnt:,} 条 compounds，跳过（使用 --force 重建）"
                )
                return

        # 文件路径索引
        file_map: dict[str, Path] = {p.name: p for p in file_paths}

        # Step 1：加载 UniChem 已知 CID 过滤集
        known_cids = self._load_unichem_cids()
        if known_cids:
            self.log.info(
                f"银层 [PubChem] 将使用 UniChem 过滤（{len(known_cids):,} 个已知药用 CID）"
            )
        else:
            self.log.warning(
                "银层 [PubChem] 未找到 UniChem 过滤集，将导入全量 CID（体积较大）"
            )

        # Step 2：从 CID-InChI-Key.gz 构建 compounds（仅 inchikey 字段）
        inchikey_path = file_map.get("CID-InChI-Key.gz")
        if inchikey_path:
            self._load_inchikey(inchikey_path, known_cids)
        else:
            self.log.warning("银层 [PubChem] 未找到 CID-InChI-Key.gz，compounds 将无 InChIKey")

        # Step 3：从 CID-Title.gz 补全 preferred_name
        title_path = file_map.get("CID-Title.gz")
        if title_path:
            self._load_titles(title_path)
        else:
            self.log.warning("银层 [PubChem] 未找到 CID-Title.gz，preferred_name 将为空")

        # Step 4：从 CID-Synonym-filtered.gz 构建 synonyms
        # 注意：直接用 known_cids 过滤，不依赖 compounds 表（InChIKey 可能未下完）
        syn_path = file_map.get("CID-Synonym-filtered.gz")
        if syn_path:
            self._load_synonyms(syn_path, known_cids)
        else:
            self.log.warning("银层 [PubChem] 未找到 CID-Synonym-filtered.gz，synonyms 为空")

        # Step 5：从 CID-MeSH 构建 mesh_pharmacology
        mesh_path = file_map.get("CID-MeSH")
        if mesh_path:
            self._load_mesh(mesh_path)
        else:
            self.log.warning("银层 [PubChem] 未找到 CID-MeSH，mesh_pharmacology 为空")

        # 汇总统计
        n_comp = self.conn.execute("SELECT COUNT(*) FROM compounds").fetchone()[0]
        n_syn  = self.conn.execute("SELECT COUNT(*) FROM synonyms").fetchone()[0]
        n_mesh = self.conn.execute("SELECT COUNT(*) FROM mesh_pharmacology").fetchone()[0]
        self.log.info(
            f"银层 [PubChem] 完成："
            f"compounds={n_comp:,}, synonyms={n_syn:,}, mesh_pharmacology={n_mesh:,}"
        )

    # ------------------------------------------------------------------ #
    # 内部方法                                                              #
    # ------------------------------------------------------------------ #

    def _load_unichem_cids(self) -> set[int]:
        """
        从 unichem.db 读取 src_id=22（PubChem）的全部 CID 作为过滤集。
        unichem.db 中 PubChem CID 存储在 xrefs.external_id 列（TEXT），需转 int。
        返回 set[int]；unichem.db 不可用时返回空集合。
        """
        if not self.unichem_db or not Path(self.unichem_db).exists():
            return set()
        try:
            self.log.info("银层 [PubChem] 读取 UniChem CID 过滤集（src_id=22）...")
            uc = sqlite3.connect(self.unichem_db)
            # unichem xrefs 列名：uci / src_id / external_id / assignment
            cursor = uc.execute(
                "SELECT DISTINCT external_id FROM xrefs WHERE src_id = 22"
            )
            cids: set[int] = set()
            for (v,) in cursor:
                try:
                    cids.add(int(v))
                except (ValueError, TypeError):
                    pass
            uc.close()
            self.log.info(f"  UniChem src_id=22 共 {len(cids):,} 个 CID")
            return cids
        except Exception as e:
            self.log.warning(f"  读取 UniChem 失败: {e}")
            return set()

    def _load_inchikey(self, path: Path, known_cids: set[int]):
        """
        解析 CID-InChI-Key.gz，每行：CID<TAB>InChIKey
        INSERT OR IGNORE，因为 compounds 可能已有部分行。
        """
        self.log.info(f"银层 [PubChem] 解析 {path.name}...")
        batch: list[tuple] = []
        inserted = skipped = 0

        with gzip.open(path, "rt", encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.rstrip("\n")
                if not line:
                    continue
                parts = line.split("\t", 1)
                if len(parts) != 2:
                    continue
                try:
                    cid = int(parts[0])
                except ValueError:
                    continue
                inchikey = parts[1].strip()

                if known_cids and cid not in known_cids:
                    skipped += 1
                    continue

                batch.append((cid, inchikey))
                if len(batch) >= _BATCH:
                    self.conn.executemany(
                        "INSERT OR IGNORE INTO compounds (cid, inchikey) VALUES (?, ?)",
                        batch,
                    )
                    self.conn.commit()
                    inserted += len(batch)
                    batch.clear()
                    if inserted % 500_000 == 0:
                        self.log.info(f"  compounds 已插入 {inserted:,}（跳过 {skipped:,}）")

        if batch:
            self.conn.executemany(
                "INSERT OR IGNORE INTO compounds (cid, inchikey) VALUES (?, ?)",
                batch,
            )
            self.conn.commit()
            inserted += len(batch)

        self.log.info(
            f"  CID-InChI-Key 完成：插入 {inserted:,} 行，跳过 {skipped:,} 行"
        )

    def _load_titles(self, path: Path):
        """
        解析 CID-Title.gz，每行：CID<TAB>title
        UPDATE compounds SET preferred_name=? WHERE cid=?
        只更新 compounds 已存在的行（其余 CID 在过滤阶段已排除）。
        """
        self.log.info(f"银层 [PubChem] 解析 {path.name}（首选名称）...")
        batch: list[tuple] = []
        updated = skipped = 0

        # 获取 compounds 中的 CID 集合（避免每行执行 SELECT）
        self.log.info("  预加载 compounds CID 集合...")
        known = set(
            r[0] for r in self.conn.execute("SELECT cid FROM compounds")
        )
        self.log.info(f"  预加载完成：{len(known):,} 个 CID")

        with gzip.open(path, "rt", encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.rstrip("\n")
                if not line:
                    continue
                parts = line.split("\t", 1)
                if len(parts) != 2:
                    continue
                try:
                    cid = int(parts[0])
                except ValueError:
                    continue
                title = parts[1].strip()

                if cid not in known:
                    skipped += 1
                    continue

                batch.append((title, cid))
                if len(batch) >= _BATCH:
                    self.conn.executemany(
                        "UPDATE compounds SET preferred_name=? WHERE cid=?",
                        batch,
                    )
                    self.conn.commit()
                    updated += len(batch)
                    batch.clear()
                    if updated % 500_000 == 0:
                        self.log.info(f"  preferred_name 已更新 {updated:,}")

        if batch:
            self.conn.executemany(
                "UPDATE compounds SET preferred_name=? WHERE cid=?",
                batch,
            )
            self.conn.commit()
            updated += len(batch)

        self.log.info(f"  CID-Title 完成：更新 {updated:,} 行，跳过 {skipped:,} 行")

    def _load_synonyms(self, path: Path, known_cids: set[int]):
        """
        解析 CID-Synonym-filtered.gz，每行：CID<TAB>synonym
        过滤策略（优先级从高到低）：
          1. known_cids 非空（来自 UniChem）→ 直接用，不依赖 compounds 表
          2. known_cids 为空 + compounds 有数据 → 从 compounds 表加载
          3. 两者均空 → 跳过（避免把 116M 行全量导入）
        """
        self.log.info(f"银层 [PubChem] 解析 {path.name}（同义词）...")

        # 检查是否已有数据
        cnt = self.conn.execute("SELECT COUNT(*) FROM synonyms").fetchone()[0]
        if cnt > 0:
            self.log.info(f"  synonyms 已有 {cnt:,} 行，跳过（--force 重建）")
            return

        # 确定过滤集
        if known_cids:
            known = known_cids
            self.log.info(f"  使用 UniChem 过滤集：{len(known):,} 个 CID")
        else:
            self.log.info("  UniChem 过滤集为空，尝试从 compounds 表加载...")
            known = set(
                r[0] for r in self.conn.execute("SELECT cid FROM compounds")
            )
            self.log.info(f"  compounds 表：{len(known):,} 个 CID")

        if not known:
            self.log.warning("  过滤集为空，跳过 synonyms 导入（避免 116M 行全量写入）")
            return

        batch: list[tuple] = []
        inserted = skipped = 0

        with gzip.open(path, "rt", encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.rstrip("\n")
                if not line:
                    continue
                parts = line.split("\t", 1)
                if len(parts) != 2:
                    continue
                try:
                    cid = int(parts[0])
                except ValueError:
                    continue
                name = parts[1].strip()
                if not name:
                    continue

                if cid not in known:
                    skipped += 1
                    continue

                batch.append((cid, name, name.lower()))
                if len(batch) >= _BATCH:
                    self.conn.executemany(
                        "INSERT OR IGNORE INTO synonyms (cid, name, name_lower) VALUES (?, ?, ?)",
                        batch,
                    )
                    self.conn.commit()
                    inserted += len(batch)
                    batch.clear()
                    if inserted % 1_000_000 == 0:
                        self.log.info(
                            f"  synonyms 已插入 {inserted:,}（跳过 {skipped:,}）"
                        )

        if batch:
            self.conn.executemany(
                "INSERT OR IGNORE INTO synonyms (cid, name, name_lower) VALUES (?, ?, ?)",
                batch,
            )
            self.conn.commit()
            inserted += len(batch)

        self.log.info(
            f"  CID-Synonym 完成：插入 {inserted:,} 行，跳过 {skipped:,} 行"
        )

    def _load_mesh(self, path: Path):
        """
        解析 CID-MeSH（未压缩），每行：CID<TAB>MeSH_heading
        全量导入（不过滤），约 30K 行，体积极小。
        """
        self.log.info(f"银层 [PubChem] 解析 {path.name}（MeSH 药理学分类）...")

        cnt = self.conn.execute(
            "SELECT COUNT(*) FROM mesh_pharmacology"
        ).fetchone()[0]
        if cnt > 0:
            self.log.info(f"  mesh_pharmacology 已有 {cnt:,} 行，跳过")
            return

        batch: list[tuple] = []
        inserted = 0

        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.rstrip("\n")
                if not line:
                    continue
                parts = line.split("\t", 1)
                if len(parts) != 2:
                    continue
                try:
                    cid = int(parts[0])
                except ValueError:
                    continue
                heading = parts[1].strip()
                if not heading:
                    continue

                batch.append((cid, heading, heading.lower()))
                if len(batch) >= _BATCH:
                    self.conn.executemany(
                        """INSERT OR IGNORE INTO mesh_pharmacology
                           (cid, mesh_heading, mesh_heading_lower) VALUES (?, ?, ?)""",
                        batch,
                    )
                    self.conn.commit()
                    inserted += len(batch)
                    batch.clear()

        if batch:
            self.conn.executemany(
                """INSERT OR IGNORE INTO mesh_pharmacology
                   (cid, mesh_heading, mesh_heading_lower) VALUES (?, ?, ?)""",
                batch,
            )
            self.conn.commit()
            inserted += len(batch)

        self.log.info(f"  CID-MeSH 完成：插入 {inserted:,} 行")
