"""
PathwayTextBuilder：为 pathways 集合生成 TextRecord。
"""
from __future__ import annotations

from typing import Iterator

from gold.vector.config import SILVER_KEGG_DB
from gold.vector.text_builder.base import BaseTextBuilder, TextRecord

_CYPHER = """
MATCH (pw:Pathway)
OPTIONAL MATCH (p:Protein)-[:PARTICIPATES_IN]->(pw)
RETURN
  pw.pathway_id AS pathway_id,
  pw.name AS name,
  pw.source AS source,
  count(DISTINCT p) AS protein_count
"""


class PathwayTextBuilder(BaseTextBuilder):
    collection_name = "pathways"

    def _query_kegg_description(self, pathway_id: str | None) -> str:
        """从 KEGG 银层查询通路描述，仅对 KEGG 通路有效。"""
        if not pathway_id:
            return ""
        conn = self.silver_db(SILVER_KEGG_DB)
        row = conn.execute(
            "SELECT description FROM pathways WHERE kegg_id = ?",
            (pathway_id,),
        ).fetchone()
        if row is None:
            return ""
        return row["description"] or ""

    def build(self) -> Iterator[TextRecord]:
        for rec in self.cypher_stream(_CYPHER, fetch_size=500):
            pathway_id: str | None = rec.get("pathway_id")
            if not pathway_id:
                continue

            name: str | None = rec.get("name")
            source: str | None = rec.get("source")
            protein_count: int = rec.get("protein_count") or 0

            sentences: list[str] = []

            # 主句
            header_parts: list[str] = [pathway_id]
            if source:
                header_parts.append(source)
            if name:
                sentences.append(f"{name}（{'，'.join(header_parts)}）通路。")
            else:
                sentences.append(f"{'，'.join(header_parts)}通路。")

            # KEGG 描述（仅 KEGG 来源通路有意义）
            kegg_desc = self._query_kegg_description(pathway_id)
            if kegg_desc:
                sentences.append(self.trunc(kegg_desc, 250))

            if protein_count:
                sentences.append(f"参与蛋白数：{protein_count}个。")

            text = "\n".join(sentences)

            payload: dict = {
                "pathway_id": pathway_id,
                "name": name,
                "source": source,
            }

            yield TextRecord(id=str(pathway_id), text=text, payload=payload)
