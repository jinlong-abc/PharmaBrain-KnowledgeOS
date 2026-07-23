"""
Causes 边导出器：Variant → Disease（ClinVar 致病变异）。

来源：clinvar.variant_conditions WHERE clinsig_simple >= 4（Pathogenic/Likely pathogenic）
Variant :ID = 'ClinVar:' + str(variation_id)
Disease :ID 映射（覆盖率有限）：
  - condition_source='MeSH' → 'MESH:' + condition_id
  - 其他来源（OMIM, MedGen 等）暂跳过（无可靠 ID 格式对应 Disease 节点）

注：coverage 受限于 condition ID 格式差异，仅 MeSH 来源可直接映射。

边设计参考：KG全局边设计.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseEdgeExporter

_SQL = """
    SELECT variation_id, condition_name, condition_id, condition_source, clinical_significance
    FROM variant_conditions
    WHERE clinical_significance IN ('Pathogenic', 'Likely pathogenic', 'Pathogenic/Likely pathogenic')
      AND condition_id IS NOT NULL
      AND condition_source IS NOT NULL
"""


class CausesExporter(BaseEdgeExporter):
    edge_type = "CAUSES"
    output_file = "causes.csv"

    def header(self) -> list[str]:
        return [
            ":START_ID(Variant)",
            ":END_ID(Disease)",
            ":TYPE",
            "clinical_significance",
            "condition_name",
            "source_db",
        ]

    def rows(self) -> Iterator[list]:
        cur = self.db("clinvar").execute(_SQL)
        seen = set()
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                variation_id = r[0]
                condition_name = r[1] or ""
                condition_id_raw = r[2] or ""
                clinical_significance = r[4] or ""
                variant_id = "ClinVar:" + str(variation_id)

                # condition_id may be comma-separated multi-source IDs
                # e.g. "MONDO:MONDO:0013342,MedGen:C3150901,OMIM:613647"
                # Try to extract a usable Disease :ID in priority order: MONDO > MeSH
                disease_id = None
                for part in condition_id_raw.split(","):
                    part = part.strip()
                    if part.startswith("MONDO:MONDO:"):
                        # Fix double-prefix: MONDO:MONDO:0013342 → MONDO:0013342
                        disease_id = part[6:]  # strip leading 'MONDO:'
                        break
                    if part.startswith("MONDO:"):
                        disease_id = part
                        break

                if not disease_id:
                    continue

                key = (variant_id, disease_id)
                if key in seen:
                    continue
                seen.add(key)
                yield [
                    variant_id,
                    disease_id,
                    "CAUSES",
                    clinical_significance,
                    condition_name,
                    "ClinVar",
                ]
