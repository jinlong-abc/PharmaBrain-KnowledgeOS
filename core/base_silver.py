"""
银层基类 (Base Silver Layer)

职责：提供 SQLite 连接管理和通用批量写入工具。
不包含任何表结构定义或数据解析逻辑——这些由各 Adapter 实现。
"""
import logging
import sqlite3
from pathlib import Path


class BaseSilver:
    def __init__(self, db_path: Path, logger: logging.Logger):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.log = logger

        self.conn = sqlite3.connect(self.db_path)
        # WAL 模式：写入时不阻塞读取，适合未来 Agent 并发查询
        self.conn.execute("PRAGMA journal_mode=WAL")
        # NORMAL 模式：在速度和安全性之间取得平衡
        self.conn.execute("PRAGMA synchronous=NORMAL")

        self._init_tables()

    def close(self):
        self.conn.close()

    # ------------------------------------------------------------------ #
    # 子类必须实现                                                          #
    # ------------------------------------------------------------------ #

    def _init_tables(self):
        """建表（IF NOT EXISTS），子类实现。"""
        raise NotImplementedError

    def run(self, file_paths: list[Path], version_tag: str, force: bool = False):
        """
        解析铜层文件并写入银层数据库。
        force=True 时忽略已有数据，强制重建（用于表结构变更后）。
        """
        raise NotImplementedError
