"""
Studies 边导出器：ClinicalTrial → Disease（ClinicalTrials.gov 疾病关联）。

来源：clinicaltrials.mesh_terms WHERE mesh_category='Conditions'
mesh_term（文本）→ Disease :ID 映射：
  ontology.terms WHERE source='MeSH' → {name.lower(): term_id}
  term_id 格式如 'MESH:D001943'

注：mesh_terms 仅有文本名称，无直接 ID，需按名称与本体匹配，覆盖率取决于文本一致性。

边设计参考：KG全局边设计.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseEdgeExporter

_MESH_TERMS_SQL = """
    SELECT name, term_id
    FROM terms
    WHERE source = 'MeSH'
      AND name IS NOT NULL
      AND term_id IS NOT NULL
"""

_STUDIES_SQL = """
    SELECT nct_id, mesh_term
    FROM mesh_terms
    WHERE mesh_category = 'condition'
      AND nct_id IS NOT NULL
      AND mesh_term IS NOT NULL
"""


class StudiesExporter(BaseEdgeExporter):
    edge_type = "STUDIES"
    output_file = "studies.csv"

    def header(self) -> list[str]:
        return [
            ":START_ID(ClinicalTrial)",
            ":END_ID(Disease)",
            ":TYPE",
            "source_db",
        ]

    def rows(self) -> Iterator[list]:
        self.log.info("Loading MeSH term name → Disease term_id mapping from ontology...")
        mesh_name_to_id: dict[str, str] = {}
        cur = self.db("ontology").execute(_MESH_TERMS_SQL)
        for row in cur.fetchall():
            name = row[0]
            term_id = row[1]
            if name and term_id:
                mesh_name_to_id[name.lower()] = term_id
        self.log.info(f"Loaded {len(mesh_name_to_id):,} MeSH name→Disease ID mappings")

        cur = self.db("clinicaltrials").execute(_STUDIES_SQL)
        seen = set()
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                nct_id = r[0]
                mesh_term = r[1]
                disease_id = mesh_name_to_id.get(mesh_term.lower() if mesh_term else "")
                if not disease_id:
                    continue
                key = (nct_id, disease_id)
                if key in seen:
                    continue
                seen.add(key)
                yield [nct_id, disease_id, "STUDIES", "ClinicalTrials"]
