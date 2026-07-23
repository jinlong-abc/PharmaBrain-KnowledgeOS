"""
ParticipatesInReactome 边导出器：Protein → Pathway（Reactome）。

来源：reactome.protein_pathways (uniprot_acc → pathway_id)
仅限 UniProt reviewed Swiss-Prot 蛋白。

边设计参考：KG全局边设计.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseEdgeExporter

_HUMAN_ACCESSION_SQL = """
    SELECT DISTINCT accession
    FROM proteins
    WHERE entry_type = 'UniProtKB reviewed (Swiss-Prot)'
"""

_PATHWAY_SQL = """
    SELECT uniprot_acc, pathway_id, evidence_code
    FROM protein_pathways
"""


class ParticipatesInReactomeExporter(BaseEdgeExporter):
    edge_type = "PARTICIPATES_IN"
    output_file = "participates_in_reactome.csv"

    def header(self) -> list[str]:
        return [
            ":START_ID(Protein)",
            ":END_ID(Pathway)",
            ":TYPE",
            "evidence_code",
            "source_db",
        ]

    def rows(self) -> Iterator[list]:
        reviewed_accs = {
            r[0]
            for r in self.db("uniprot").execute(_HUMAN_ACCESSION_SQL).fetchall()
        }
        self.log.info(f"Loaded {len(reviewed_accs):,} reviewed UniProt accessions")

        cur = self.db("reactome").execute(_PATHWAY_SQL)
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                acc = r[0]
                if not acc or acc not in reviewed_accs:
                    continue
                pathway_id = r[1]
                if not pathway_id:
                    continue
                evidence_code = r[2] or ""
                yield [acc, pathway_id, "PARTICIPATES_IN", evidence_code, "Reactome"]
