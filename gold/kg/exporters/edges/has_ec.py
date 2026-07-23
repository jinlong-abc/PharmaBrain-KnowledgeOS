"""
HasEC 边导出器：Protein → ECNumber。

来源：uniprot.proteins WHERE ec_number IS NOT NULL
多值 EC 号以 '; ' 分隔。

边设计参考：KG全局边设计.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseEdgeExporter

_EC_SQL = """
    SELECT accession, ec_number
    FROM proteins
    WHERE ec_number IS NOT NULL AND ec_number != ''
"""


class HasECExporter(BaseEdgeExporter):
    edge_type = "HAS_EC"
    output_file = "has_ec.csv"

    def header(self) -> list[str]:
        return [
            ":START_ID(Protein)",
            ":END_ID(ECNumber)",
            ":TYPE",
            "source_db",
        ]

    def rows(self) -> Iterator[list]:
        cur = self.db("uniprot").execute(_EC_SQL)
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                acc = r[0]
                ec_raw = r[1] or ""
                for ec in ec_raw.split("; "):
                    ec = ec.strip()
                    if ec:
                        yield [acc, ec, "HAS_EC", "UniProt"]
