"""
向量检索器：在 Qdrant 中做语义相似度搜索。

支持：
- 单集合检索
- 多集合并行检索（返回合并排序结果）
- 按 payload 字段过滤
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass

from qdrant_client import QdrantClient
from sentence_transformers import SentenceTransformer

from app.config import get_config

# 所有可用集合及其主要 ID 字段（用于结果展示）
COLLECTIONS = {
    "proteins":        "_id",   # uniprot_id
    "compounds":       "_id",   # inchi_key / chembl_id
    "diseases":        "_id",   # term_id
    "go_terms":        "_id",
    "pathways":        "_id",
    "side_effects":    "_id",
    "antibodies":      "_id",
    "clinical_trials": "_id",
    "variants":        "_id",
    "adcs":            "_id",
}


@dataclass
class VectorHit:
    collection: str
    score: float
    id: str          # 原始字符串 ID
    payload: dict


class VectorRetriever:

    def __init__(
        self,
        model: SentenceTransformer,
        qdrant: QdrantClient | None = None,
    ):
        self.model = model
        cfg = get_config()
        self.qdrant = qdrant or QdrantClient(
            host=cfg["qdrant"]["host"],
            port=cfg["qdrant"]["port"],
        )
        self._top_k: int = cfg["retrieval"]["vector_top_k"]

    def _embed(self, text: str) -> list[float]:
        return self.model.encode(
            text,
            normalize_embeddings=True,
            show_progress_bar=False,
        ).tolist()

    def search(
        self,
        query: str,
        collections: list[str] | None = None,
        top_k: int | None = None,
        filters: dict | None = None,
    ) -> list[VectorHit]:
        """
        在指定集合中搜索，返回按相似度降序排列的结果。

        collections: 不填则搜所有集合
        filters:     payload 字段过滤，如 {"organism": "Homo sapiens"}
        """
        cols = collections or list(COLLECTIONS.keys())
        k = top_k or self._top_k
        vec = self._embed(query)

        qdrant_filter = None
        if filters:
            from qdrant_client.models import Filter, FieldCondition, MatchValue
            conditions = [
                FieldCondition(key=field, match=MatchValue(value=val))
                for field, val in filters.items()
            ]
            qdrant_filter = Filter(must=conditions)

        hits: list[VectorHit] = []
        for col in cols:
            try:
                response = self.qdrant.query_points(
                    collection_name=col,
                    query=vec,
                    limit=k,
                    query_filter=qdrant_filter,
                    with_payload=True,
                )
                for r in response.points:
                    hits.append(VectorHit(
                        collection=col,
                        score=r.score,
                        id=r.payload.get("_id", str(r.id)),
                        payload=r.payload,
                    ))
            except Exception:
                # 集合不存在或暂未就绪，跳过
                continue

        hits.sort(key=lambda h: h.score, reverse=True)
        return hits

    def search_one_collection(
        self,
        query: str,
        collection: str,
        top_k: int | None = None,
    ) -> list[VectorHit]:
        """单集合检索快捷方法。"""
        return self.search(query, collections=[collection], top_k=top_k)
