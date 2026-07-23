"""
AMP（抗菌肽）节点导出器。

来源：dramp.db — dramp_sequences 表（全量导出为 AMP 节点）
输出：csv/nodes/amps.csv

有 UniProt 对应的 AMP 在 Neo4j 导入时可通过 MERGE 与 Protein 节点合并；
此处直接导出所有记录，has_uniprot 字段供下游处理使用。

节点设计参考：after_silver/按节点整理分析/16_AMP节点.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseNodeExporter


_SQL = """
    SELECT dramp_id, sequence, length, name, uniprot,
           family, gene, source, activity, pdb_id,
           hemolytic_activity, linear_cyclic
    FROM dramp_sequences
"""


class AMPExporter(BaseNodeExporter):
    node_label = "AMP"
    output_file = "amps.csv"
    silver_db = "dramp"

    def header(self) -> list[str]:
        return [
            ":ID(AMP)",
            "dramp_id",
            "name",
            "sequence",
            "length:int",
            "source_organism",
            "activity_types",
            "linear_cyclic",
            "hemolytic_activity",
            "has_uniprot:boolean",
            ":LABEL",
        ]

    def rows(self) -> Iterator[list]:
        cur = self.db("dramp").execute(_SQL)
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                length = r["length"]
                uniprot = r["uniprot"]
                has_uniprot = "1" if (uniprot and str(uniprot).strip()) else "0"
                yield [
                    r["dramp_id"],      # :ID
                    r["dramp_id"],
                    r["name"] or "",
                    r["sequence"] or "",
                    length if length is not None else "",
                    r["source"] or "",
                    r["activity"] or "",
                    r["linear_cyclic"] or "",
                    r["hemolytic_activity"] or "",
                    has_uniprot,
                    "AMP",
                ]
