"""
GermlineGene 节点导出器。

来源：imgt.db — germline_genes 表
输出：csv/nodes/germline_genes.csv

节点设计参考：after_silver/按节点整理分析/17_GermlineGene节点.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseNodeExporter


_SQL = """
    SELECT id, allele, gene, gene_family, chain_type,
           region, functional, nt_length, imgt_accession
    FROM germline_genes
"""


class GermlineGeneExporter(BaseNodeExporter):
    node_label = "GermlineGene"
    output_file = "germline_genes.csv"
    silver_db = "imgt"

    def header(self) -> list[str]:
        return [
            ":ID(GermlineGene)",
            "allele",
            "gene",
            "gene_family",
            "chain_type",
            "region_type",
            "functionality",
            "nt_length:int",
            "imgt_accession",
            ":LABEL",
        ]

    def rows(self) -> Iterator[list]:
        cur = self.db("imgt").execute(_SQL)
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                allele = r["allele"]
                nt_length = r["nt_length"]
                yield [
                    allele,             # :ID — allele is the unique identifier
                    allele,
                    r["gene"] or "",
                    r["gene_family"] or "",
                    r["chain_type"] or "",
                    r["region"] or "",
                    r["functional"] or "",
                    nt_length if nt_length is not None else "",
                    r["imgt_accession"] or "",
                    "GermlineGene",
                ]
