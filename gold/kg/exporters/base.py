"""
Gold层 KG 导出基类。

所有节点/边导出器继承此类，统一处理：
- SQLite 连接管理
- CSV 分批写入（大表不撑爆内存）
- 进度日志
- 幂等（输出文件已存在时可选跳过或覆盖）
"""
import csv
import sqlite3
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Iterator

from config.settings import SILVER_DIR, GOLD_KG_CSV_DIR
from core.logger import get_logger


class BaseNodeExporter(ABC):
    """节点导出器基类，输出到 gold/kg/csv/nodes/<name>.csv"""

    # 子类必须定义
    node_label: str        # Neo4j 标签，如 "Protein"
    output_file: str       # 输出文件名，如 "proteins.csv"
    silver_db: str         # 依赖的银层数据库文件名，如 "uniprot.db"

    BATCH_SIZE = 10_000

    def __init__(self, force: bool = False):
        self.force = force
        self.log = get_logger(f"gold.nodes.{self.node_label}")
        self.out_path = GOLD_KG_CSV_DIR / "nodes" / self.output_file
        self._dbs: dict[str, sqlite3.Connection] = {}

    # ------------------------------------------------------------------
    # 数据库连接
    # ------------------------------------------------------------------

    def db(self, name: str) -> sqlite3.Connection:
        """懒加载 SQLite 连接，name 为 silver_db 文件名（不含 .db）"""
        if name not in self._dbs:
            path = SILVER_DIR / f"{name}.db"
            if not path.exists():
                raise FileNotFoundError(f"银层数据库不存在：{path}")
            conn = sqlite3.connect(str(path))
            conn.row_factory = sqlite3.Row
            self._dbs[name] = conn
        return self._dbs[name]

    def close(self):
        for conn in self._dbs.values():
            conn.close()
        self._dbs.clear()

    # ------------------------------------------------------------------
    # 抽象方法（子类实现）
    # ------------------------------------------------------------------

    @abstractmethod
    def header(self) -> list[str]:
        """返回 CSV 表头，首列必须是 Neo4j :ID 列，末列必须是 :LABEL"""

    @abstractmethod
    def rows(self) -> Iterator[list]:
        """逐行产出数据，与 header() 列数一致"""

    # ------------------------------------------------------------------
    # 运行
    # ------------------------------------------------------------------

    def run(self) -> int:
        if self.out_path.exists() and not self.force:
            self.log.info(f"已存在，跳过：{self.out_path.name}（--force 强制重建）")
            return 0

        self.out_path.parent.mkdir(parents=True, exist_ok=True)
        count = 0

        with open(self.out_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(self.header())
            for row in self.rows():
                writer.writerow(row)
                count += 1
                if count % self.BATCH_SIZE == 0:
                    self.log.info(f"  已导出 {count:,} 行...")

        self.log.info(f"✓ {self.node_label} 节点导出完成：{count:,} 行 → {self.out_path.name}")
        return count


class BaseEdgeExporter(ABC):
    """边导出器基类，输出到 gold/kg/csv/edges/<name>.csv"""

    edge_type: str         # Neo4j 关系类型，如 "TARGETS"
    output_file: str       # 输出文件名，如 "targets_chembl.csv"

    BATCH_SIZE = 50_000

    def __init__(self, force: bool = False):
        self.force = force
        self.log = get_logger(f"gold.edges.{self.edge_type}")
        self.out_path = GOLD_KG_CSV_DIR / "edges" / self.output_file
        self._dbs: dict[str, sqlite3.Connection] = {}

    def db(self, name: str) -> sqlite3.Connection:
        if name not in self._dbs:
            path = SILVER_DIR / f"{name}.db"
            if not path.exists():
                raise FileNotFoundError(f"银层数据库不存在：{path}")
            conn = sqlite3.connect(str(path))
            conn.row_factory = sqlite3.Row
            self._dbs[name] = conn
        return self._dbs[name]

    def close(self):
        for conn in self._dbs.values():
            conn.close()
        self._dbs.clear()

    @abstractmethod
    def header(self) -> list[str]:
        """首列 :START_ID(NodeLabel)，次列 :END_ID(NodeLabel)，第三列 :TYPE"""

    @abstractmethod
    def rows(self) -> Iterator[list]:
        pass

    def run(self) -> int:
        if self.out_path.exists() and not self.force:
            self.log.info(f"已存在，跳过：{self.out_path.name}（--force 强制重建）")
            return 0

        self.out_path.parent.mkdir(parents=True, exist_ok=True)
        count = 0

        with open(self.out_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(self.header())
            for row in self.rows():
                writer.writerow(row)
                count += 1
                if count % self.BATCH_SIZE == 0:
                    self.log.info(f"  已导出 {count:,} 行...")

        self.log.info(f"✓ {self.edge_type} 边导出完成：{count:,} 行 → {self.out_path.name}")
        return count
