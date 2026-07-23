"""
SubcellularLocation 节点导出器。

来源：uniprot.db — annotations 表，type='LOCATION'
输出：csv/nodes/subcellular_locations.csv

节点设计参考：after_silver/按节点整理分析/05_SubcellularLocation节点.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseNodeExporter


_SQL = """
    SELECT DISTINCT value AS location_name
    FROM annotations
    WHERE type = 'LOCATION'
      AND value IS NOT NULL
"""


def _split_locations(raw: str) -> list[str]:
    """
    将 UniProt LOCATION annotation 拆分为单个亚细胞定位名列表。
    例如：
      "Nucleus. Cytoplasm {ECO:0000269}. Note=..."
      → ["Nucleus", "Cytoplasm"]
    """
    # 去除 Note= 后缀
    if " Note=" in raw:
        raw = raw.split(" Note=")[0]
    # 按 '. ' 拆分多个定位
    parts = raw.split(". ")
    results = []
    for part in parts:
        part = part.strip()
        if not part:
            continue
        # 去除 {ECO...} 证据码
        if "{" in part:
            part = part.split("{")[0].strip()
        part = part.rstrip(".").strip()
        if part:
            results.append(part)
    return results


class SubcellularLocationExporter(BaseNodeExporter):
    node_label = "SubcellularLocation"
    output_file = "subcellular_locations.csv"
    silver_db = "uniprot"

    def header(self) -> list[str]:
        return [
            ":ID(SubcellularLocation)",
            "location_name",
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
                raw = r["location_name"] or ""
                for name in _split_locations(raw):
                    if not name or name in seen:
                        continue
                    seen.add(name)
                    yield [
                        name,   # :ID
                        name,
                        "SubcellularLocation",
                    ]
