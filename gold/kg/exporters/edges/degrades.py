"""
DegradesPROTAC 边导出器：Compound → Protein（PROTAC-DB 降解剂数据）。

来源：protacdb.protac_bioactivities JOIN protacs ON protac_id
Compound :ID = protacs.inchikey（过滤 WHERE inchikey IS NOT NULL）
Protein :ID = protac_bioactivities.uniprot_id（过滤 WHERE uniprot_id IS NOT NULL）

边设计参考：KG全局边设计.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseEdgeExporter

_SQL = """
    SELECT
        p.inchikey,
        pb.uniprot_id,
        pb.dc50_nm,
        pb.dmax_pct,
        pb.e3_ligase
    FROM protac_bioactivities pb
    JOIN protacs p ON pb.protac_id = p.protac_id
    WHERE p.inchikey IS NOT NULL
      AND pb.uniprot_id IS NOT NULL
"""


class DegradesPROTACExporter(BaseEdgeExporter):
    edge_type = "DEGRADES"
    output_file = "degrades_protacdb.csv"

    def header(self) -> list[str]:
        return [
            ":START_ID(Compound)",
            ":END_ID(Protein)",
            ":TYPE",
            "dc50_nm:float",
            "dmax_pct:float",
            "e3_ligase",
            "source_db",
        ]

    def rows(self) -> Iterator[list]:
        cur = self.db("protacdb").execute(_SQL)
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                inchi_key = r[0]
                uniprot_id = r[1]
                dc50 = r[2] or ""
                dmax = r[3] or ""
                e3_ligase = r[4] or ""
                yield [
                    inchi_key,
                    uniprot_id,
                    "DEGRADES",
                    dc50,
                    dmax,
                    e3_ligase,
                    "PROTAC-DB",
                ]
