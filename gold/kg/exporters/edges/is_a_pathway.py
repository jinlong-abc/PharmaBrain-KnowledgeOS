"""
IsAPathway 边导出器：Pathway → Pathway（Reactome 通路层级）。

来源：reactome.pathway_relations (child_id → parent_id)

边设计参考：KG全局边设计.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseEdgeExporter

_SQL = """
    SELECT child_id, parent_id
    FROM pathway_relations
    WHERE child_id IS NOT NULL AND parent_id IS NOT NULL
"""


class IsAPathwayExporter(BaseEdgeExporter):
    edge_type = "IS_A"
    output_file = "is_a_pathway.csv"

    def header(self) -> list[str]:
        return [
            ":START_ID(Pathway)",
            ":END_ID(Pathway)",
            ":TYPE",
            "source_db",
        ]

    def rows(self) -> Iterator[list]:
        cur = self.db("reactome").execute(_SQL)
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                child_id = r[0]
                parent_id = r[1]
                yield [child_id, parent_id, "IS_A", "Reactome"]
