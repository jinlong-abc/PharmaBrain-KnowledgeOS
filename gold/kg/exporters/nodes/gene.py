"""
Gene 节点导出器。

来源：uniprot.db — 从有 Ensembl xref 的蛋白质中派生 Gene 节点
输出：csv/nodes/genes.csv

节点设计参考：after_silver/按节点整理分析/02_Gene节点.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseNodeExporter


_SQL = """
    SELECT DISTINCT
        x_ens.external_id  AS ensembl_gene_id,
        p.gene_name        AS hgnc_symbol,
        x_entrez.external_id AS entrez_id
    FROM proteins p
    LEFT JOIN xrefs x_ens
        ON p.accession = x_ens.accession AND x_ens.db_name = 'Ensembl'
    LEFT JOIN xrefs x_entrez
        ON p.accession = x_entrez.accession AND x_entrez.db_name = 'GeneID'
    WHERE p.entry_type = 'UniProtKB reviewed (Swiss-Prot)'
      AND p.organism LIKE '%Homo sapiens%'
      AND x_ens.external_id IS NOT NULL
"""


class GeneExporter(BaseNodeExporter):
    node_label = "Gene"
    output_file = "genes.csv"
    silver_db = "uniprot"

    def header(self) -> list[str]:
        return [
            ":ID(Gene)",
            "ensembl_gene_id",
            "hgnc_symbol",
            "entrez_id",
            ":LABEL",
        ]

    def rows(self) -> Iterator[list]:
        cur = self.db("uniprot").execute(_SQL)
        seen: set[str] = set()
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                ensembl_gene_id = r["ensembl_gene_id"]
                if ensembl_gene_id in seen:
                    continue
                seen.add(ensembl_gene_id)
                yield [
                    ensembl_gene_id,           # :ID
                    ensembl_gene_id,
                    r["hgnc_symbol"] or "",
                    r["entrez_id"] or "",
                    "Gene",
                ]
