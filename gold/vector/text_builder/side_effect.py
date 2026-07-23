"""
SideEffectTextBuilder：为 side_effects 集合生成 TextRecord。
"""
from __future__ import annotations

from typing import Iterator

from gold.vector.text_builder.base import BaseTextBuilder, TextRecord

_CYPHER = """
MATCH (se:SideEffect)
OPTIONAL MATCH (c:Compound)-[:HAS_SIDE_EFFECT]->(se)
RETURN
  se.meddra_cui AS meddra_cui,
  se.meddra_name AS name,
  count(DISTINCT c) AS drug_count,
  collect(DISTINCT c.pref_name)[0..5] AS drug_names
"""


class SideEffectTextBuilder(BaseTextBuilder):
    collection_name = "side_effects"

    def build(self) -> Iterator[TextRecord]:
        for rec in self.cypher_stream(_CYPHER, fetch_size=500):
            meddra_cui: str | None = rec.get("meddra_cui")
            name: str | None = rec.get("name")

            if not meddra_cui and not name:
                continue

            record_id = meddra_cui or name
            drug_count: int = rec.get("drug_count") or 0
            drug_names: list = rec.get("drug_names") or []

            sentences: list[str] = []

            # 主句
            if meddra_cui and name:
                sentences.append(f"{name}（MedDRA:{meddra_cui}）是一种药物副作用/不良反应。")
            elif name:
                sentences.append(f"{name}是一种药物副作用/不良反应。")
            else:
                sentences.append(f"MedDRA:{meddra_cui} 是一种药物副作用/不良反应。")

            if drug_count:
                parts: list[str] = [f"已报告该副作用的药物数：{drug_count}种"]
                if drug_names:
                    parts.append(f"，包括：{self.join_names(drug_names)}。")
                else:
                    parts.append("。")
                sentences.append("".join(parts))

            text = "\n".join(sentences)

            payload: dict = {
                "meddra_cui": meddra_cui,
                "name": name,
            }

            yield TextRecord(id=str(record_id), text=text, payload=payload)
