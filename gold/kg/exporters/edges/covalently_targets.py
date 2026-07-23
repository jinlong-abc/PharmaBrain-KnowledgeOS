"""
CovalentlyTargets 边导出器：Compound → Protein（CovBinderInPDB 共价结合数据）。

来源：covbinderinpdb.cov_modifications
  JOIN cov_binders ON cov_modifications.ccd_code = cov_binders.ccd_code
Compound :ID = cov_binders.inchikey（约 99% 为 NULL，仅发出非 NULL 行）。
Protein :ID = cov_modifications.target_uniprot。

边设计参考：KG全局边设计.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseEdgeExporter

_SQL = """
    SELECT
        cb.inchikey,
        cm.target_uniprot,
        cm.residue_type,
        cm.residue_number,
        cb.reactive_group,
        cm.pdb_id,
        cm.modification_type
    FROM cov_modifications cm
    JOIN cov_binders cb ON cm.ccd_code = cb.ccd_code
    WHERE cm.target_uniprot IS NOT NULL
      AND cb.inchikey IS NOT NULL
"""


class CovalentlyTargetsExporter(BaseEdgeExporter):
    edge_type = "COVALENTLY_TARGETS"
    output_file = "covalently_targets.csv"

    def header(self) -> list[str]:
        return [
            ":START_ID(Compound)",
            ":END_ID(Protein)",
            ":TYPE",
            "residue_type",
            "residue_number",
            "reactive_group",
            "pdb_id",
            "modification_type",
            "source_db",
        ]

    def rows(self) -> Iterator[list]:
        cur = self.db("covbinderinpdb").execute(_SQL)
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                inchi_key = r[0]
                uniprot_id = r[1]
                if not inchi_key or not uniprot_id:
                    continue
                yield [
                    inchi_key,
                    uniprot_id,
                    "COVALENTLY_TARGETS",
                    r[2] or "",
                    r[3] or "",
                    r[4] or "",
                    r[5] or "",
                    r[6] or "",
                    "CovBinderInPDB",
                ]
