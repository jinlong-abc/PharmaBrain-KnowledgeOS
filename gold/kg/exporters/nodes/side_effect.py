"""
SideEffect 节点导出器。

来源：sider.db — side_effects 表，按 meddra_cui 去重
输出：csv/nodes/side_effects.csv

节点设计参考：after_silver/按节点整理分析/10_SideEffect节点.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseNodeExporter


_SQL = """
    SELECT DISTINCT meddra_cui, meddra_name
    FROM side_effects
    WHERE meddra_cui IS NOT NULL
      AND meddra_cui != ''
"""


class SideEffectExporter(BaseNodeExporter):
    node_label = "SideEffect"
    output_file = "side_effects.csv"
    silver_db = "sider"

    def header(self) -> list[str]:
        return [
            ":ID(SideEffect)",
            "meddra_cui",
            "meddra_name",
            ":LABEL",
        ]

    def rows(self) -> Iterator[list]:
        cur = self.db("sider").execute(_SQL)
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                yield [
                    r["meddra_cui"],    # :ID
                    r["meddra_cui"],
                    r["meddra_name"] or "",
                    "SideEffect",
                ]
