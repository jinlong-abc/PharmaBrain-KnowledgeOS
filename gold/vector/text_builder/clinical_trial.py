"""
ClinicalTrialTextBuilder：为 clinical_trials 集合生成 TextRecord。

注意：ClinicalTrial 节点量约 44 万，使用 fetch_size=1000 流式读取。
"""
from __future__ import annotations

from typing import Iterator

from gold.vector.text_builder.base import BaseTextBuilder, TextRecord

_CYPHER = """
MATCH (ct:ClinicalTrial)
OPTIONAL MATCH (ct)-[:STUDIES]->(d:Disease)
OPTIONAL MATCH (c:Compound)-[:TESTED_IN]->(ct)
RETURN
  ct.nct_id AS nct_id,
  ct.title AS title,
  ct.status AS status,
  ct.phase AS phase,
  ct.enrollment AS enrollment,
  ct.start_date AS start_date,
  collect(DISTINCT d.name)[0..4] AS condition_names,
  collect(DISTINCT c.pref_name)[0..4] AS intervention_names
"""


class ClinicalTrialTextBuilder(BaseTextBuilder):
    collection_name = "clinical_trials"

    def build(self) -> Iterator[TextRecord]:
        for rec in self.cypher_stream(_CYPHER, fetch_size=1000):
            nct_id: str | None = rec.get("nct_id")
            if not nct_id:
                continue

            title: str | None = rec.get("title")
            status: str | None = rec.get("status")
            phase: str | None = rec.get("phase")
            enrollment = rec.get("enrollment")
            start_date: str | None = rec.get("start_date")
            condition_names: list = rec.get("condition_names") or []
            intervention_names: list = rec.get("intervention_names") or []

            sentences: list[str] = []

            # 主句
            title_part = f"：{title}" if title else ""
            sentences.append(f"临床试验 {nct_id}{title_part}。")

            # 状态/阶段/入组
            meta_parts: list[str] = []
            if status:
                meta_parts.append(f"状态：{status}")
            if phase:
                meta_parts.append(f"阶段：{phase}")
            if enrollment is not None:
                meta_parts.append(f"入组人数：{enrollment}")
            if meta_parts:
                sentences.append("，".join(meta_parts) + "。")

            if condition_names:
                sentences.append(f"适应症：{self.join_names(condition_names)}。")

            if intervention_names:
                sentences.append(f"干预药物：{self.join_names(intervention_names)}。")

            if start_date:
                sentences.append(f"开始日期：{start_date}。")

            text = "\n".join(sentences)

            payload: dict = {
                "nct_id": nct_id,
                "title": title,
                "status": status,
                "phase": phase,
            }

            yield TextRecord(id=str(nct_id), text=text, payload=payload)
