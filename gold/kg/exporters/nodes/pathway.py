"""
Pathway 节点导出器。

来源：kegg.db（pathways 表）+ reactome.db（pathways 表，跳过疾病通路）
输出：csv/nodes/pathways.csv

节点设计参考：after_silver/按节点整理分析/04_Pathway节点.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseNodeExporter


_KEGG_SQL = """
    SELECT kegg_id AS pathway_id, name, description
    FROM pathways
"""

_REACTOME_SQL = """
    SELECT pathway_id, name, summation AS description
    FROM pathways
    WHERE is_disease = 0 OR is_disease IS NULL
"""


class PathwayExporter(BaseNodeExporter):
    node_label = "Pathway"
    output_file = "pathways.csv"
    silver_db = "kegg"

    def header(self) -> list[str]:
        return [
            ":ID(Pathway)",
            "pathway_id",
            "name",
            "source",
            "description",
            ":LABEL",
        ]

    def rows(self) -> Iterator[list]:
        # KEGG rows first
        cur = self.db("kegg").execute(_KEGG_SQL)
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                pid = r["pathway_id"]
                yield [
                    pid,
                    pid,
                    r["name"] or "",
                    "KEGG",
                    r["description"] or "",
                    "Pathway",
                ]

        # Reactome rows second
        cur2 = self.db("reactome").execute(_REACTOME_SQL)
        while True:
            batch = cur2.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                pid = r["pathway_id"]
                yield [
                    pid,
                    pid,
                    r["name"] or "",
                    "Reactome",
                    r["description"] or "",
                    "Pathway",
                ]
