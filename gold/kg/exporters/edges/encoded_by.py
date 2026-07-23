"""
EncodedBy 边导出器：AMP → Protein（DRAMP 抗菌肽与 UniProt 蛋白关联）。

来源：dramp.dramp_sequences WHERE uniprot IS NOT NULL AND uniprot != ''
AMP :ID = dramp_id
Protein :ID = uniprot

边设计参考：KG全局边设计.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseEdgeExporter

_SQL = """
    SELECT dramp_id, uniprot
    FROM dramp_sequences
    WHERE uniprot IS NOT NULL AND uniprot != ''
"""


class EncodedByExporter(BaseEdgeExporter):
    edge_type = "ENCODED_BY"
    output_file = "encoded_by.csv"

    def header(self) -> list[str]:
        return [
            ":START_ID(AMP)",
            ":END_ID(Protein)",
            ":TYPE",
            "source_db",
        ]

    def rows(self) -> Iterator[list]:
        cur = self.db("dramp").execute(_SQL)
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                dramp_id = r[0]
                uniprot_id = r[1]
                if not dramp_id or not uniprot_id:
                    continue
                yield [dramp_id, uniprot_id, "ENCODED_BY", "DRAMP"]
