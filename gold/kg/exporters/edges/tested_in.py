"""
TestedIn 边导出器：Compound → ClinicalTrial。

来源：chembl.nct_to_chembl JOIN compounds ON molecule_chembl_id = chembl_id
过滤：standard_inchi_key IS NOT NULL。

边设计参考：KG全局边设计.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseEdgeExporter

_SQL = """
    SELECT c.standard_inchi_key, n.nct_id
    FROM nct_to_chembl n
    JOIN compounds c ON n.molecule_chembl_id = c.chembl_id
    WHERE c.standard_inchi_key IS NOT NULL
      AND n.nct_id IS NOT NULL
"""


class TestedInExporter(BaseEdgeExporter):
    edge_type = "TESTED_IN"
    output_file = "tested_in.csv"

    def header(self) -> list[str]:
        return [
            ":START_ID(Compound)",
            ":END_ID(ClinicalTrial)",
            ":TYPE",
            "source_db",
        ]

    def rows(self) -> Iterator[list]:
        cur = self.db("chembl").execute(_SQL)
        seen = set()
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                inchi_key = r[0]
                nct_id = r[1]
                key = (inchi_key, nct_id)
                if key in seen:
                    continue
                seen.add(key)
                yield [inchi_key, nct_id, "TESTED_IN", "ChEMBL-NCT"]
