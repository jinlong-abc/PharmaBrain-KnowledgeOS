"""
GOTerm 节点导出器。

来源：go.db — terms 表，过滤已废弃条目
输出：csv/nodes/go_terms.csv

节点设计参考：after_silver/按节点整理分析/03_GOTerm节点.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseNodeExporter


_SQL = """
    SELECT go_id, name, namespace, definition
    FROM terms
    WHERE is_obsolete = 0
"""


class GOTermExporter(BaseNodeExporter):
    node_label = "GOTerm"
    output_file = "go_terms.csv"
    silver_db = "go"

    def header(self) -> list[str]:
        return [
            ":ID(GOTerm)",
            "go_id",
            "name",
            "namespace",
            "definition",
            ":LABEL",
        ]

    def rows(self) -> Iterator[list]:
        cur = self.db("go").execute(_SQL)
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                yield [
                    r["go_id"],        # :ID
                    r["go_id"],
                    r["name"] or "",
                    r["namespace"] or "",
                    r["definition"] or "",
                    "GOTerm",
                ]
