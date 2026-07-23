"""
LocatedIn 边导出器：Protein → SubcellularLocation。

来源：uniprot.annotations WHERE type='LOCATION'
location_name 归一化（同 subcellular_location.py 节点导出器）：
  - split on ' Note=' 取第一段
  - split on '{' 取第一段
  - strip 空白和末尾句点

边设计参考：KG全局边设计.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseEdgeExporter

_LOCATION_SQL = """
    SELECT accession, value
    FROM annotations
    WHERE type = 'LOCATION'
      AND value IS NOT NULL
"""


def _normalize_location(value: str) -> list[str]:
    """从 annotation value 中提取并归一化亚细胞定位名称列表。"""
    # Remove Notes section
    if " Note=" in value:
        value = value.split(" Note=")[0]
    # Multiple locations may be joined by '. '
    parts = value.split(". ")
    results = []
    for part in parts:
        part = part.strip()
        if not part:
            continue
        # Remove evidence codes in braces
        if "{" in part:
            part = part.split("{")[0]
        part = part.strip().rstrip(".")
        if part:
            results.append(part)
    return results


class LocatedInExporter(BaseEdgeExporter):
    edge_type = "LOCATED_IN"
    output_file = "located_in.csv"

    def header(self) -> list[str]:
        return [
            ":START_ID(Protein)",
            ":END_ID(SubcellularLocation)",
            ":TYPE",
            "source_db",
        ]

    def rows(self) -> Iterator[list]:
        cur = self.db("uniprot").execute(_LOCATION_SQL)
        seen = set()
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                acc = r[0]
                value = r[1] or ""
                locations = _normalize_location(value)
                for loc in locations:
                    key = (acc, loc)
                    if key in seen:
                        continue
                    seen.add(key)
                    yield [acc, loc, "LOCATED_IN", "UniProt"]
