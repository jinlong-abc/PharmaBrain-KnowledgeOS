"""
UsesGermline 边导出器：Antibody → GermlineGene（SAbDab → IMGT）。

来源：sabdab.chain_pairs WHERE heavy_subclass IS NOT NULL OR light_subclass IS NOT NULL
Antibody :ID = 'SABDAB:' + pdb_id
GermlineGene :ID = allele（从 IMGT 按 gene_family 选取代表性等位基因）

映射：imgt.germline_genes GROUP BY gene_family → MIN(allele)
  {gene_family: representative_allele}
heavy_subclass / light_subclass 对应 gene_family 字段。

每行按链类型（heavy/light）分别产出一条边。

边设计参考：KG全局边设计.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseEdgeExporter

_GERMLINE_MAP_SQL = """
    SELECT gene_family, MIN(allele) AS allele
    FROM germline_genes
    WHERE gene_family IS NOT NULL AND allele IS NOT NULL
    GROUP BY gene_family
"""

_CHAIN_SQL = """
    SELECT pdb_id, heavy_subclass, light_subclass
    FROM chain_pairs
    WHERE heavy_subclass IS NOT NULL OR light_subclass IS NOT NULL
"""


class UsesGermlineExporter(BaseEdgeExporter):
    edge_type = "USES_GERMLINE"
    output_file = "uses_germline.csv"

    def header(self) -> list[str]:
        return [
            ":START_ID(Antibody)",
            ":END_ID(GermlineGene)",
            ":TYPE",
            "chain_type",
            "subclass",
            "source_db",
        ]

    def rows(self) -> Iterator[list]:
        self.log.info("Loading IMGT gene_family → representative allele mapping...")
        family_to_allele: dict[str, str] = {}
        cur = self.db("imgt").execute(_GERMLINE_MAP_SQL)
        for row in cur.fetchall():
            gene_family = row[0]
            allele = row[1]
            if gene_family and allele:
                family_to_allele[gene_family] = allele
        self.log.info(f"Loaded {len(family_to_allele):,} gene_family→allele mappings")

        cur = self.db("sabdab").execute(_CHAIN_SQL)
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                pdb_id = r[0]
                heavy_subclass = r[1]
                light_subclass = r[2]
                antibody_id = "SABDAB:" + pdb_id

                if heavy_subclass:
                    allele = family_to_allele.get(heavy_subclass)
                    if allele:
                        yield [
                            antibody_id, allele, "USES_GERMLINE",
                            "heavy", heavy_subclass, "SAbDab→IMGT"
                        ]

                if light_subclass:
                    allele = family_to_allele.get(light_subclass)
                    if allele:
                        yield [
                            antibody_id, allele, "USES_GERMLINE",
                            "light", light_subclass, "SAbDab→IMGT"
                        ]
