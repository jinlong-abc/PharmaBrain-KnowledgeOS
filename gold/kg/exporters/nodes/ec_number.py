"""
ECNumber 节点导出器。

来源：uniprot.db — proteins 表，ec_number 字段（可能含多个，以 '; ' 分隔）
输出：csv/nodes/ec_numbers.csv

节点设计参考：after_silver/按节点整理分析/06_ECNumber节点.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseNodeExporter


_SQL = """
    SELECT ec_number
    FROM proteins
    WHERE ec_number IS NOT NULL
      AND ec_number != ''
      AND entry_type = 'UniProtKB reviewed (Swiss-Prot)'
"""


class ECNumberExporter(BaseNodeExporter):
    node_label = "ECNumber"
    output_file = "ec_numbers.csv"
    silver_db = "uniprot"

    def header(self) -> list[str]:
        return [
            ":ID(ECNumber)",
            "ec_number",
            "enzyme_class:int",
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
                raw = r["ec_number"] or ""
                # ec_number field may contain multiple values separated by '; '
                for ec in raw.split(";"):
                    ec = ec.strip()
                    if not ec or ec in seen:
                        continue
                    seen.add(ec)
                    # enzyme_class = first digit segment
                    try:
                        enzyme_class = int(ec.split(".")[0])
                    except (ValueError, IndexError):
                        enzyme_class = ""
                    yield [
                        ec,             # :ID
                        ec,
                        enzyme_class,
                        "ECNumber",
                    ]
