"""
Encodes 边导出器：Gene → Protein。

来源：uniprot.xrefs WHERE db_name='Ensembl'
accession = Protein :ID，external_id = Gene :ID (Ensembl gene ID)。
仅限人类 reviewed Swiss-Prot 蛋白。

is_canonical 默认 true（银层不含亚型信息）。

边设计参考：KG全局边设计.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseEdgeExporter

_SQL = """
    SELECT x.external_id AS ensembl_gene_id, p.accession AS uniprot_id
    FROM xrefs x
    JOIN proteins p ON x.accession = p.accession
    WHERE x.db_name = 'Ensembl'
      AND p.entry_type = 'UniProtKB reviewed (Swiss-Prot)'
      AND p.organism LIKE '%Homo sapiens%'
      AND x.external_id IS NOT NULL
"""


class EncodesExporter(BaseEdgeExporter):
    edge_type = "ENCODES"
    output_file = "encodes.csv"

    def header(self) -> list[str]:
        return [
            ":START_ID(Gene)",
            ":END_ID(Protein)",
            ":TYPE",
            "is_canonical:boolean",
            "source_db",
        ]

    def rows(self) -> Iterator[list]:
        cur = self.db("uniprot").execute(_SQL)
        seen = set()
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                ensembl_id = r[0]
                uniprot_id = r[1]
                if not ensembl_id or not uniprot_id:
                    continue
                key = (ensembl_id, uniprot_id)
                if key in seen:
                    continue
                seen.add(key)
                yield [ensembl_id, uniprot_id, "ENCODES", "true", "UniProt"]
