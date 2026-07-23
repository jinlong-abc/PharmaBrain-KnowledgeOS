"""
ADCTextBuilder：为 adcs 集合生成 TextRecord。

银层补充：启动时预加载 SILVER_ADCDB_DB 中的 payload mechanism 字典
（adc_id → mechanism），通过 LEFT JOIN 处理 payload_id 可能为 NULL 的情况。
"""
from __future__ import annotations

from typing import Iterator

from gold.vector.config import SILVER_ADCDB_DB
from gold.vector.text_builder.base import BaseTextBuilder, TextRecord

_CYPHER = """
MATCH (a:ADC)
OPTIONAL MATCH (a)-[:HAS_INDICATION]->(d:Disease)
RETURN
  a.adc_id AS adc_id,
  a.name AS name,
  a.drug_status AS drug_status,
  collect(DISTINCT d.name)[0..4] AS indication_names
"""

_MECHANISM_SQL = """
SELECT a.adc_id, p.mechanism
FROM adcs a
LEFT JOIN payloads p ON a.payload_id = p.payload_id
WHERE p.mechanism IS NOT NULL
"""


class ADCTextBuilder(BaseTextBuilder):
    collection_name = "adcs"

    def _load_mechanism_map(self) -> dict[str, str]:
        """预加载 adc_id -> mechanism 映射。"""
        conn = self.silver_db(SILVER_ADCDB_DB)
        rows = conn.execute(_MECHANISM_SQL).fetchall()
        result: dict[str, str] = {}
        for row in rows:
            adc_id = row["adc_id"]
            mechanism = row["mechanism"]
            if adc_id and mechanism:
                result[str(adc_id)] = mechanism
        return result

    def build(self) -> Iterator[TextRecord]:
        self.log.info("预加载 ADC 载药机制数据...")
        mechanism_map = self._load_mechanism_map()
        self.log.info("ADC mechanism 共 %d 条记录。", len(mechanism_map))

        for rec in self.cypher_stream(_CYPHER, fetch_size=500):
            adc_id: str | None = rec.get("adc_id")
            name: str | None = rec.get("name")

            if not adc_id and not name:
                continue

            record_id = adc_id or name
            drug_status: str | None = rec.get("drug_status")
            indication_names: list = rec.get("indication_names") or []

            mechanism: str = mechanism_map.get(str(record_id), "") if record_id else ""

            sentences: list[str] = []

            # 主句
            display_name = name or adc_id
            id_part = f"（{adc_id}）" if adc_id and name else ""
            status_part = f"，状态：{drug_status}。" if drug_status else "。"
            sentences.append(f"{display_name}{id_part}是一种ADC（抗体偶联药物）{status_part}")

            if mechanism:
                sentences.append(f"载药机制：{self.trunc(mechanism, 200)}")

            if indication_names:
                sentences.append(f"适应症：{self.join_names(indication_names)}。")

            text = "\n".join(sentences)

            payload: dict = {
                "adc_id": adc_id,
                "name": name,
                "drug_status": drug_status,
            }

            yield TextRecord(id=str(record_id), text=text, payload=payload)
