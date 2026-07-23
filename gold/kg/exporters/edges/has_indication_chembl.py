"""
HasIndicationChEMBL 边导出器：Compound → Disease（ChEMBL 药物适应症）。

来源：chembl.drug_indications JOIN compounds ON molecule_chembl_id = chembl_id
过滤：efo_id IS NOT NULL（Disease :ID 为 EFO 格式）。

边设计参考：KG全局边设计.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseEdgeExporter

_SQL = """
    SELECT c.standard_inchi_key, di.efo_id, di.max_phase_for_ind
    FROM drug_indications di
    JOIN compounds c ON di.molecule_chembl_id = c.chembl_id
    WHERE di.efo_id IS NOT NULL
      AND c.standard_inchi_key IS NOT NULL
"""


class HasIndicationChEMBLExporter(BaseEdgeExporter):
    edge_type = "HAS_INDICATION"
    output_file = "has_indication_chembl.csv"

    def header(self) -> list[str]:
        return [
            ":START_ID(Compound)",
            ":END_ID(Disease)",
            ":TYPE",
            "max_phase:float",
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
                efo_id = r[1]
                max_phase = r[2] or ""
                key = (inchi_key, efo_id)
                if key in seen:
                    continue
                seen.add(key)
                yield [inchi_key, efo_id, "HAS_INDICATION", max_phase, "ChEMBL"]
