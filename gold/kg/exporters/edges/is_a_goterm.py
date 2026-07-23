"""
IsAGOTerm 边导出器：GOTerm → GOTerm（GO 本体层级）。

来源：go.term_relations (child_id → parent_id)

边设计参考：KG全局边设计.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseEdgeExporter

_SQL = """
    SELECT child_id, parent_id, relation_type
    FROM term_relations
    WHERE child_id IS NOT NULL AND parent_id IS NOT NULL
"""


class IsAGOTermExporter(BaseEdgeExporter):
    edge_type = "IS_A"
    output_file = "is_a_goterm.csv"

    def header(self) -> list[str]:
        return [
            ":START_ID(GOTerm)",
            ":END_ID(GOTerm)",
            ":TYPE",
            "relation_type",
            "source_db",
        ]

    def rows(self) -> Iterator[list]:
        cur = self.db("go").execute(_SQL)
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                child_id = r[0]
                parent_id = r[1]
                relation_type = r[2] or ""
                yield [child_id, parent_id, "IS_A", relation_type, "GO"]
