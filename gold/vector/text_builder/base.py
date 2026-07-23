"""
BaseTextBuilder：所有文本生成器的抽象基类。

每个子类负责一个 Qdrant 集合，实现：
  - collection_name: str
  - build() -> Iterator[TextRecord]

TextRecord = {
    "id":      str,           # Qdrant point ID（= KG 节点主键）
    "text":    str,           # 用于 embedding 的自然语言文本
    "payload": dict,          # 存入 Qdrant 的结构化字段（供过滤/展示）
}
"""
from __future__ import annotations

import sqlite3
import logging
from abc import ABC, abstractmethod
from typing import Iterator

from neo4j import GraphDatabase

from gold.vector.config import NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD

log = logging.getLogger(__name__)


class TextRecord:
    __slots__ = ("id", "text", "payload")

    def __init__(self, id: str, text: str, payload: dict):
        self.id = id
        self.text = text
        self.payload = payload

    def __repr__(self):
        return f"TextRecord(id={self.id!r}, text={self.text[:60]!r}...)"


class BaseTextBuilder(ABC):
    collection_name: str   # 子类必须定义

    def __init__(self):
        self._driver = None
        self._silver_conns: dict[str, sqlite3.Connection] = {}
        self.log = logging.getLogger(f"vector.text.{self.collection_name}")

    # ── Neo4j ──────────────────────────────────────────────────────────────

    @property
    def neo4j(self):
        if self._driver is None:
            self._driver = GraphDatabase.driver(
                NEO4J_URI, auth=(NEO4J_USER, NEO4J_PASSWORD)
            )
        return self._driver

    def cypher(self, query: str, params: dict | None = None) -> list[dict]:
        with self.neo4j.session() as session:
            result = session.run(query, params or {})
            return [dict(r) for r in result]

    def cypher_stream(self, query: str, params: dict | None = None,
                      fetch_size: int = 500) -> Iterator[dict]:
        """流式读取大结果集，避免一次性加载入内存。"""
        with self.neo4j.session() as session:
            result = session.run(query, params or {}, fetch_size=fetch_size)
            for record in result:
                yield dict(record)

    # ── 银层 SQLite ────────────────────────────────────────────────────────

    def silver_db(self, path) -> sqlite3.Connection:
        key = str(path)
        if key not in self._silver_conns:
            conn = sqlite3.connect(key)
            conn.row_factory = sqlite3.Row
            self._silver_conns[key] = conn
        return self._silver_conns[key]

    # ── 工具方法 ───────────────────────────────────────────────────────────

    @staticmethod
    def join_names(names: list, limit: int = 8, sep: str = "、") -> str:
        """列表转中文枚举字符串，超出 limit 个加省略。"""
        if not names:
            return ""
        names = [n for n in names if n]
        if len(names) > limit:
            return sep.join(names[:limit]) + f" 等{len(names)}个"
        return sep.join(names)

    @staticmethod
    def trunc(text: str | None, max_chars: int = 300) -> str:
        if not text:
            return ""
        text = text.strip()
        return text[:max_chars] + ("…" if len(text) > max_chars else "")

    # ── 主入口 ─────────────────────────────────────────────────────────────

    @abstractmethod
    def build(self) -> Iterator[TextRecord]:
        """生成该集合所有 TextRecord，由 Indexer 消费。"""

    def close(self):
        if self._driver:
            self._driver.close()
            self._driver = None
        for conn in self._silver_conns.values():
            conn.close()
        self._silver_conns.clear()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
