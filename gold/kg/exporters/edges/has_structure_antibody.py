"""
HasStructureAntibody 边导出器：Antibody → PDBEntry（SAbDab 结构）。

来源：sabdab.structures（每条记录代表一个抗体 PDB 结构）
Antibody :ID = 'SABDAB:' + pdb_id
PDBEntry :ID = pdb_id

边设计参考：KG全局边设计.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseEdgeExporter

_SQL = """
    SELECT pdb_id
    FROM structures
    WHERE pdb_id IS NOT NULL
"""


class HasStructureAntibodyExporter(BaseEdgeExporter):
    edge_type = "HAS_STRUCTURE"
    output_file = "has_structure_antibody.csv"

    def header(self) -> list[str]:
        return [
            ":START_ID(Antibody)",
            ":END_ID(PDBEntry)",
            ":TYPE",
            "source_db",
        ]

    def rows(self) -> Iterator[list]:
        cur = self.db("sabdab").execute(_SQL)
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                pdb_id = r[0]
                if not pdb_id:
                    continue
                antibody_id = "SABDAB:" + pdb_id
                yield [antibody_id, pdb_id, "HAS_STRUCTURE", "SAbDab"]
