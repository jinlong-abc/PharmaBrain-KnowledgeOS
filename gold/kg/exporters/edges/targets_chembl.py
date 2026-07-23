"""
TargetsChEMBL 边导出器：Compound → Protein（ChEMBL 活性数据）。

来源：chembl.activities
  JOIN target_uniprot ON activities.target_chembl_id = target_uniprot.target_chembl_id
  JOIN compounds ON activities.molecule_chembl_id = compounds.chembl_id
过滤：confidence_score >= 4, standard_value IS NOT NULL, standard_relation = '='

注：chembl.target_uniprot 实际列名为 uniprot_accession（非 uniprot_id）。

大表（~10M 行）使用 fetchmany(BATCH_SIZE) 分批处理。

边设计参考：KG全局边设计.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseEdgeExporter

_SQL = """
    SELECT
        c.standard_inchi_key,
        tu.uniprot_accession,
        a.standard_type,
        a.standard_value,
        a.standard_units,
        a.standard_relation,
        a.assay_chembl_id,
        a.confidence_score
    FROM activities a
    JOIN target_uniprot tu ON a.target_chembl_id = tu.target_chembl_id
    JOIN compounds c ON a.molecule_chembl_id = c.chembl_id
    WHERE a.confidence_score >= 4
      AND a.standard_value IS NOT NULL
      AND a.standard_relation = '='
      AND c.standard_inchi_key IS NOT NULL
      AND tu.uniprot_accession IS NOT NULL
"""


class TargetsChEMBLExporter(BaseEdgeExporter):
    edge_type = "TARGETS"
    output_file = "targets_chembl.csv"

    def header(self) -> list[str]:
        return [
            ":START_ID(Compound)",
            ":END_ID(Protein)",
            ":TYPE",
            "activity_type",
            "activity_value:float",
            "activity_unit",
            "assay_id",
            "relation",
            "confidence_score:int",
            "source_db",
        ]

    def rows(self) -> Iterator[list]:
        cur = self.db("chembl").execute(_SQL)
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                inchi_key = r[0]
                uniprot_acc = r[1]
                std_type = r[2] or ""
                std_value = r[3] or ""
                std_units = r[4] or ""
                std_relation = r[5] or ""
                assay_id = r[6] or ""
                conf_score = r[7] or ""
                yield [
                    inchi_key,
                    uniprot_acc,
                    "TARGETS",
                    std_type,
                    std_value,
                    std_units,
                    assay_id,
                    std_relation,
                    conf_score,
                    "ChEMBL",
                ]
