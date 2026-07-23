"""
TargetsAntibody 边导出器：Antibody → Protein（TheraSAbDab 治疗性抗体靶点）。

来源：therasabdab.targets WHERE uniprot_id IS NOT NULL AND uniprot_id != ''
Antibody :ID = 'THERA:' + str(antibody_id)（antibody_id 为 targets.antibody_id FK）
Protein :ID = uniprot_id

注：约 89% 行的 uniprot_id 为 NULL，仅约 11% 行实际产出。

边设计参考：KG全局边设计.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseEdgeExporter

_SQL = """
    SELECT antibody_id, uniprot_id, target_name
    FROM targets
    WHERE uniprot_id IS NOT NULL AND uniprot_id != ''
"""


class TargetsAntibodyExporter(BaseEdgeExporter):
    edge_type = "TARGETS"
    output_file = "targets_antibody.csv"

    def header(self) -> list[str]:
        return [
            ":START_ID(Antibody)",
            ":END_ID(Protein)",
            ":TYPE",
            "target_name",
            "source_db",
        ]

    def rows(self) -> Iterator[list]:
        cur = self.db("therasabdab").execute(_SQL)
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                antibody_id = r[0]
                uniprot_id = r[1]
                target_name = r[2] or ""
                if not antibody_id or not uniprot_id:
                    continue
                antibody_node_id = "THERA:" + str(antibody_id)
                yield [antibody_node_id, uniprot_id, "TARGETS", target_name, "TheraSAbDab"]
