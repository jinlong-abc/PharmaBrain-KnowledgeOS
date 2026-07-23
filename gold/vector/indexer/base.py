"""
BaseIndexer：Embedding + Qdrant upsert 基类。

流程：
  text_builder.build()
      → 批量 encode（sentence-transformers）
      → qdrant_client.upsert()
"""
from __future__ import annotations

import logging
import time
import uuid
from typing import Iterator

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance, VectorParams,
    PointStruct, UpdateStatus,
)
from sentence_transformers import SentenceTransformer

from gold.vector.config import (
    QDRANT_HOST, QDRANT_PORT, QDRANT_TIMEOUT,
    EMBED_MODEL_NAME, EMBED_VECTOR_SIZE, EMBED_BATCH_SIZE, EMBED_MAX_LENGTH,
)
from gold.vector.text_builder.base import BaseTextBuilder, TextRecord


class BaseIndexer:

    def __init__(
        self,
        builder: BaseTextBuilder,
        *,
        qdrant: QdrantClient | None = None,
        model: SentenceTransformer | None = None,
    ):
        self.builder = builder
        self.collection = builder.collection_name
        self.log = logging.getLogger(f"vector.index.{self.collection}")

        self.qdrant = qdrant or QdrantClient(
            host=QDRANT_HOST, port=QDRANT_PORT, timeout=QDRANT_TIMEOUT
        )
        self.model = model or SentenceTransformer(EMBED_MODEL_NAME)

    # ── 集合管理 ───────────────────────────────────────────────────────────

    def _ensure_collection(self, force: bool = False):
        exists = self.qdrant.collection_exists(self.collection)
        if exists and force:
            self.log.info(f"删除旧集合 {self.collection}...")
            self.qdrant.delete_collection(self.collection)
            exists = False
        if not exists:
            self.log.info(f"创建集合 {self.collection}（dim={EMBED_VECTOR_SIZE}）")
            self.qdrant.create_collection(
                collection_name=self.collection,
                vectors_config=VectorParams(
                    size=EMBED_VECTOR_SIZE,
                    distance=Distance.COSINE,
                ),
            )

    # ── 批量 embed + upsert ────────────────────────────────────────────────

    def _encode(self, texts: list[str]) -> list[list[float]]:
        return self.model.encode(
            texts,
            batch_size=EMBED_BATCH_SIZE,
            normalize_embeddings=True,
            show_progress_bar=False,
        ).tolist()

    @staticmethod
    def _to_point_id(str_id: str) -> str:
        """将任意字符串 ID 确定性地映射为 UUID（Qdrant 要求 UUID 或无符号整数）。"""
        return str(uuid.uuid5(uuid.NAMESPACE_URL, str_id))

    def _upsert_batch(self, records: list[TextRecord]):
        texts = [r.text for r in records]
        vectors = self._encode(texts)
        points = [
            PointStruct(
                id=self._to_point_id(r.id),
                vector=v,
                payload={**r.payload, "_id": r.id},  # 原始字符串 ID 存入 payload
            )
            for r, v in zip(records, vectors)
        ]
        result = self.qdrant.upsert(
            collection_name=self.collection,
            points=points,
            wait=True,
        )
        if result.status != UpdateStatus.COMPLETED:
            self.log.warning(f"Upsert 状态异常：{result.status}")

    # ── 主入口 ─────────────────────────────────────────────────────────────

    def run(
        self,
        force: bool = False,
        batch_size: int = 256,
        limit: int = 0,
        dry_run: bool = False,
    ) -> int:
        """
        force:      重建集合（删除旧数据）
        batch_size: 每批 upsert 的条目数
        limit:      只处理前 N 条（调试用，0=全量）
        dry_run:    只构建文本，不 embed 不入库
        """
        if not dry_run:
            self._ensure_collection(force=force)

        total = 0
        batch: list[TextRecord] = []
        t0 = time.time()

        for record in self.builder.build():
            if dry_run:
                print(f"[{record.id}] {record.text[:120]}")
                total += 1
                if limit and total >= limit:
                    break
                continue

            batch.append(record)
            if len(batch) >= batch_size:
                self._upsert_batch(batch)
                total += len(batch)
                self.log.info(f"  已索引 {total:,} 条...")
                batch.clear()

            if limit and total >= limit:
                break

        if batch and not dry_run:
            self._upsert_batch(batch)
            total += len(batch)

        elapsed = time.time() - t0
        self.log.info(
            f"✓ {self.collection} 完成：{total:,} 条，耗时 {elapsed:.1f}s"
        )
        return total
