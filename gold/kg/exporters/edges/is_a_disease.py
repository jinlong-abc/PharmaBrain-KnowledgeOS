"""
IsADisease 边导出器：Disease → Disease（疾病本体层级）。

来源：ontology.hierarchy (child_id → parent_id)
涵盖 EFO、MONDO、MeSH 等疾病本体的层级关系。

边设计参考：KG全局边设计.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseEdgeExporter

_SQL = """
    SELECT child_id, parent_id, relation_type
    FROM hierarchy
    WHERE child_id IS NOT NULL AND parent_id IS NOT NULL
"""


class IsADiseaseExporter(BaseEdgeExporter):
    edge_type = "IS_A"
    output_file = "is_a_disease.csv"

    def header(self) -> list[str]:
        return [
            ":START_ID(Disease)",
            ":END_ID(Disease)",
            ":TYPE",
            "relation_type",
            "source_db",
        ]

    def rows(self) -> Iterator[list]:
        from gold.kg.exporters.nodes.disease import _normalize_disease_id
        cur = self.db("ontology").execute(_SQL)
        seen = set()
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                child_id = _normalize_disease_id(r[0] or "")
                parent_id = _normalize_disease_id(r[1] or "")
                if not child_id or not parent_id:
                    continue
                relation_type = r[2] or ""
                key = (child_id, parent_id)
                if key in seen:
                    continue
                seen.add(key)
                yield [child_id, parent_id, "IS_A", relation_type, "Ontology"]
