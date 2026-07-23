"""
HasDependency 边导出器：CellLine → Gene（DepMap 基因依赖性）。

来源：depmap.gene_effect WHERE effect_score <= -0.5
CellLine :ID = model_id（如 ACH-000001）
Gene :ID = ensembl_gene_id（通过 gene_symbol → Ensembl ID 映射）

映射字典：uniprot.xrefs + proteins
  SELECT p.gene_name, x.external_id
  FROM proteins p JOIN xrefs x ON p.accession=x.accession
  WHERE x.db_name='Ensembl' AND p.entry_type='UniProtKB reviewed (Swiss-Prot)'
    AND p.organism LIKE '%Homo sapiens%'
  → {gene_name.upper(): ensembl_gene_id}

边设计参考：KG全局边设计.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseEdgeExporter

_GENE_MAP_SQL = """
    SELECT p.gene_name, x.external_id
    FROM proteins p
    JOIN xrefs x ON p.accession = x.accession
    WHERE x.db_name = 'Ensembl'
      AND p.entry_type = 'UniProtKB reviewed (Swiss-Prot)'
      AND p.organism LIKE '%Homo sapiens%'
      AND p.gene_name IS NOT NULL
      AND x.external_id IS NOT NULL
"""

_DEPMAP_SQL = """
    SELECT model_id, gene_symbol, effect_score
    FROM gene_effect
    WHERE effect_score <= -0.5
      AND model_id IS NOT NULL
      AND gene_symbol IS NOT NULL
"""


class HasDependencyExporter(BaseEdgeExporter):
    edge_type = "HAS_DEPENDENCY"
    output_file = "has_dependency.csv"

    def header(self) -> list[str]:
        return [
            ":START_ID(CellLine)",
            ":END_ID(Gene)",
            ":TYPE",
            "gene_effect:float",
            "source_db",
        ]

    def rows(self) -> Iterator[list]:
        self.log.info("Loading gene_symbol → Ensembl ID mapping from UniProt...")
        gene_to_ensembl: dict[str, str] = {}
        cur = self.db("uniprot").execute(_GENE_MAP_SQL)
        for row in cur.fetchall():
            gene_name = row[0]
            ensembl_id = row[1]
            if gene_name and ensembl_id:
                gene_to_ensembl[gene_name.upper()] = ensembl_id
        self.log.info(f"Loaded {len(gene_to_ensembl):,} gene symbol→Ensembl mappings")

        cur = self.db("depmap").execute(_DEPMAP_SQL)
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                model_id = r[0]
                gene_symbol = r[1]
                effect_score = r[2] or ""
                ensembl_id = gene_to_ensembl.get(gene_symbol.upper() if gene_symbol else "")
                if not ensembl_id:
                    continue
                yield [model_id, ensembl_id, "HAS_DEPENDENCY", effect_score, "DepMap"]
