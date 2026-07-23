"""
DiseaseTextBuilder：为 diseases 集合生成 TextRecord。
"""
from __future__ import annotations

from typing import Iterator

from gold.vector.text_builder.base import BaseTextBuilder, TextRecord

_CYPHER = """
MATCH (d:Disease)
OPTIONAL MATCH (v:Variant)-[:CAUSES]->(d)
OPTIONAL MATCH (ct:ClinicalTrial)-[:STUDIES]->(d)
OPTIONAL MATCH (c:Compound)-[:HAS_INDICATION]->(d)
RETURN
  d.term_id AS term_id,
  d.name AS name,
  d.ontology_source AS ontology_source,
  d.definition AS definition,
  count(DISTINCT v) AS variant_count,
  count(DISTINCT ct) AS trial_count,
  count(DISTINCT c) AS drug_count
"""


class DiseaseTextBuilder(BaseTextBuilder):
    collection_name = "diseases"

    def build(self) -> Iterator[TextRecord]:
        for rec in self.cypher_stream(_CYPHER, fetch_size=500):
            term_id: str | None = rec.get("term_id")
            if not term_id:
                continue

            name: str | None = rec.get("name")
            ontology_source: str | None = rec.get("ontology_source")
            definition: str | None = rec.get("definition")
            variant_count: int = rec.get("variant_count") or 0
            trial_count: int = rec.get("trial_count") or 0
            drug_count: int = rec.get("drug_count") or 0

            sentences: list[str] = []

            # 主句
            header_parts: list[str] = [term_id]
            if ontology_source:
                header_parts.append(f"来源：{ontology_source}")
            if name:
                sentences.append(
                    f"{name}（{'，'.join(header_parts)}）。"
                )
            else:
                sentences.append(f"{'，'.join(header_parts)}。")

            if definition:
                sentences.append(f"定义：{self.trunc(definition, 300)}")

            # 统计句（只要有任意计数就输出）
            stat_parts: list[str] = []
            if variant_count:
                stat_parts.append(f"相关致病变异：{variant_count}个")
            if trial_count:
                stat_parts.append(f"临床试验：{trial_count}项")
            if drug_count:
                stat_parts.append(f"相关药物：{drug_count}种")
            if stat_parts:
                sentences.append("，".join(stat_parts) + "。")

            text = "\n".join(sentences)

            payload: dict = {
                "term_id": term_id,
                "name": name,
                "ontology_source": ontology_source,
            }

            yield TextRecord(id=str(term_id), text=text, payload=payload)
