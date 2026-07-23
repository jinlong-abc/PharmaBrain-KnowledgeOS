"""
InteractsWithPPI 边导出器：Protein → Protein（STRING PPI）。

来源：string.interactions WHERE combined_score >= 400
需先将 string_id 映射到 UniProt accession：
  string.protein_aliases WHERE source='UniProt_AC' → {string_id: uniprot_id}

大表（~13M 行）使用 fetchmany(BATCH_SIZE) 分批处理。

边设计参考：KG全局边设计.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseEdgeExporter

_ALIAS_SQL = """
    SELECT string_id, alias
    FROM protein_aliases
    WHERE source = 'UniProt_AC'
      AND alias IS NOT NULL
"""

_PPI_SQL = """
    SELECT protein_a, protein_b, combined_score,
           score_experiments, score_database, score_textmining, score_coexpression
    FROM interactions
    WHERE combined_score >= 400
"""


class InteractsWithPPIExporter(BaseEdgeExporter):
    edge_type = "INTERACTS_WITH"
    output_file = "interacts_with_ppi.csv"

    def header(self) -> list[str]:
        return [
            ":START_ID(Protein)",
            ":END_ID(Protein)",
            ":TYPE",
            "combined_score:int",
            "experiments_score:int",
            "database_score:int",
            "textmining_score:int",
            "coexpression_score:int",
            "source_db",
        ]

    def rows(self) -> Iterator[list]:
        self.log.info("Loading STRING → UniProt alias mapping...")
        alias_map: dict[str, str] = {}
        cur = self.db("string").execute(_ALIAS_SQL)
        for row in cur.fetchall():
            string_id = row[0]
            uniprot_id = row[1]
            if string_id and uniprot_id:
                alias_map[string_id] = uniprot_id
        self.log.info(f"Loaded {len(alias_map):,} STRING→UniProt mappings")

        cur = self.db("string").execute(_PPI_SQL)
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                prot_a = r[0]
                prot_b = r[1]
                uid_a = alias_map.get(prot_a)
                uid_b = alias_map.get(prot_b)
                if not uid_a or not uid_b:
                    continue
                yield [
                    uid_a,
                    uid_b,
                    "INTERACTS_WITH",
                    r[2] or "",
                    r[3] or "",
                    r[4] or "",
                    r[5] or "",
                    r[6] or "",
                    "STRING",
                ]
