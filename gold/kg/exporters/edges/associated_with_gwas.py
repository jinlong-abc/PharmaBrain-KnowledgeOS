"""
AssociatedWithGWAS 边导出器：Variant → Disease（GWAS 关联）。

来源：gwas.associations WHERE p_value < 5e-8 AND efo_id IS NOT NULL
Variant :ID = 'GWAS:' + str(assoc_id)
Disease :ID = efo_id（已为 EFO: 格式）

边设计参考：KG全局边设计.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseEdgeExporter

_SQL = """
    SELECT assoc_id, efo_id, p_value, pvalue_mlog, or_beta, trait_name
    FROM associations
    WHERE p_value < 5e-8
      AND efo_id IS NOT NULL
      AND efo_id != ''
"""


class AssociatedWithGWASExporter(BaseEdgeExporter):
    edge_type = "ASSOCIATED_WITH"
    output_file = "associated_with_gwas.csv"

    def header(self) -> list[str]:
        return [
            ":START_ID(Variant)",
            ":END_ID(Disease)",
            ":TYPE",
            "p_value:float",
            "pvalue_mlog:float",
            "or_beta:float",
            "trait_name",
            "source_db",
        ]

    def rows(self) -> Iterator[list]:
        cur = self.db("gwas").execute(_SQL)
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                assoc_id = r[0]
                efo_id = r[1]
                p_value = r[2] or ""
                pvalue_mlog = r[3] or ""
                or_beta = r[4] or ""
                trait_name = r[5] or ""
                variant_id = "GWAS:" + str(assoc_id)
                yield [
                    variant_id,
                    efo_id,
                    "ASSOCIATED_WITH",
                    p_value,
                    pvalue_mlog,
                    or_beta,
                    trait_name,
                    "GWAS",
                ]
