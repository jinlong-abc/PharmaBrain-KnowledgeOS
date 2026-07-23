"""
PDBEntry 节点导出器。

来源：pdb.db — entries 表
输出：csv/nodes/pdb_entries.csv

节点设计参考：after_silver/按节点整理分析/11_PDBEntry节点.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseNodeExporter


_SQL = """
    SELECT pdb_id, title, deposited_date, resolution, method, organism_raw
    FROM entries
"""


class PDBEntryExporter(BaseNodeExporter):
    node_label = "PDBEntry"
    output_file = "pdb_entries.csv"
    silver_db = "pdb"

    def header(self) -> list[str]:
        return [
            ":ID(PDBEntry)",
            "pdb_id",
            "title",
            "deposition_date",
            "resolution_a:float",
            "method",
            "organism",
            ":LABEL",
        ]

    def rows(self) -> Iterator[list]:
        cur = self.db("pdb").execute(_SQL)
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                res = r["resolution"]
                yield [
                    r["pdb_id"],        # :ID
                    r["pdb_id"],
                    r["title"] or "",
                    r["deposited_date"] or "",
                    res if res is not None else "",
                    r["method"] or "",
                    r["organism_raw"] or "",
                    "PDBEntry",
                ]
