"""
CellLine 节点导出器。

来源：depmap.db — cell_lines 表，过滤非癌症细胞系
输出：csv/nodes/cell_lines.csv

节点设计参考：after_silver/按节点整理分析/13_CellLine节点.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseNodeExporter


_SQL = """
    SELECT model_id, cell_line_name, primary_disease, lineage, lineage_subtype
    FROM cell_lines
    WHERE primary_disease IS NOT NULL
      AND primary_disease != 'Non-Cancerous'
"""


class CellLineExporter(BaseNodeExporter):
    node_label = "CellLine"
    output_file = "cell_lines.csv"
    silver_db = "depmap"

    def header(self) -> list[str]:
        return [
            ":ID(CellLine)",
            "depmap_id",
            "cell_line_name",
            "primary_disease",
            "lineage",
            "lineage_subtype",
            ":LABEL",
        ]

    def rows(self) -> Iterator[list]:
        cur = self.db("depmap").execute(_SQL)
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                model_id = r["model_id"]
                yield [
                    model_id,           # :ID
                    model_id,
                    r["cell_line_name"] or "",
                    r["primary_disease"] or "",
                    r["lineage"] or "",
                    r["lineage_subtype"] or "",
                    "CellLine",
                ]
