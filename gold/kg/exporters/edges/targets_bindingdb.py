"""
TargetsBindingDB 边导出器：Compound → Protein（BindingDB 结合数据）。

来源：bindingdb.measurements
过滤：target_uniprot IS NOT NULL, ligand_inchi_key IS NOT NULL,
       value_nm > 0 AND value_nm < 100000（过滤极端离群值）。

边设计参考：KG全局边设计.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseEdgeExporter

_SQL = """
    SELECT ligand_inchi_key, target_uniprot, assay_type, value_nm
    FROM measurements
    WHERE target_uniprot IS NOT NULL
      AND ligand_inchi_key IS NOT NULL
      AND value_nm IS NOT NULL
      AND value_nm > 0
      AND value_nm < 100000
"""


class TargetsBindingDBExporter(BaseEdgeExporter):
    edge_type = "TARGETS"
    output_file = "targets_bindingdb.csv"

    def header(self) -> list[str]:
        return [
            ":START_ID(Compound)",
            ":END_ID(Protein)",
            ":TYPE",
            "activity_type",
            "activity_value:float",
            "activity_unit",
            "source_db",
        ]

    def rows(self) -> Iterator[list]:
        cur = self.db("bindingdb").execute(_SQL)
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                inchi_key = r[0]
                uniprot_id = r[1]
                assay_type = r[2] or ""
                value_nm = r[3] or ""
                yield [
                    inchi_key,
                    uniprot_id,
                    "TARGETS",
                    assay_type,
                    value_nm,
                    "nM",
                    "BindingDB",
                ]
