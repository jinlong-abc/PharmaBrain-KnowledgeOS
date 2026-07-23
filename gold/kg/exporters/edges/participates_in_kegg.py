"""
ParticipatesInKEGG 边导出器：Protein → Pathway（KEGG）。

来源：kegg.pathway_genes JOIN kegg.gene_xrefs WHERE db_name='uniprot'
pathway_genes.gene_id = gene_xrefs.kegg_gene_id，external_id = UniProt accession。

边设计参考：KG全局边设计.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseEdgeExporter

_JOIN_SQL = """
    SELECT pg.pathway_id, x.external_id AS uniprot_acc
    FROM pathway_genes pg
    JOIN gene_xrefs x ON pg.gene_id = x.kegg_gene_id
    WHERE x.db_name = 'uniprot'
      AND pg.pathway_id IS NOT NULL
      AND x.external_id IS NOT NULL
"""


class ParticipatesInKEGGExporter(BaseEdgeExporter):
    edge_type = "PARTICIPATES_IN"
    output_file = "participates_in_kegg.csv"

    def header(self) -> list[str]:
        return [
            ":START_ID(Protein)",
            ":END_ID(Pathway)",
            ":TYPE",
            "source_db",
        ]

    def rows(self) -> Iterator[list]:
        cur = self.db("kegg").execute(_JOIN_SQL)
        seen = set()
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                pathway_id = r[0]
                acc = r[1]
                key = (acc, pathway_id)
                if key in seen:
                    continue
                seen.add(key)
                yield [acc, pathway_id, "PARTICIPATES_IN", "KEGG"]
