"""
HasStructureProtein 边导出器：Protein → PDBEntry。

来源：pdb.chain_uniprot (uniprot_id → pdb_id)
使用 sp_beg/sp_end 作为 UniProt 序列覆盖范围。

边设计参考：KG全局边设计.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseEdgeExporter

_SQL = """
    SELECT uniprot_id, pdb_id, chain_id, sp_beg, sp_end
    FROM chain_uniprot
    WHERE uniprot_id IS NOT NULL
      AND pdb_id IS NOT NULL
"""


class HasStructureProteinExporter(BaseEdgeExporter):
    edge_type = "HAS_STRUCTURE"
    output_file = "has_structure_protein.csv"

    def header(self) -> list[str]:
        return [
            ":START_ID(Protein)",
            ":END_ID(PDBEntry)",
            ":TYPE",
            "chain_id",
            "uniprot_start:int",
            "uniprot_end:int",
            "source_db",
        ]

    def rows(self) -> Iterator[list]:
        cur = self.db("pdb").execute(_SQL)
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                uniprot_id = r[0]
                pdb_id = r[1]
                chain_id = r[2] or ""
                sp_beg = r[3] or ""
                sp_end = r[4] or ""
                yield [
                    uniprot_id,
                    pdb_id,
                    "HAS_STRUCTURE",
                    chain_id,
                    sp_beg,
                    sp_end,
                    "SIFTS",
                ]
