"""
Compound 节点导出器。

来源：chembl.db — compounds 表，过滤无 InChIKey 的条目
输出：csv/nodes/compounds.csv

节点设计参考：after_silver/按节点整理分析/08_Compound节点.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseNodeExporter


_SQL = """
    SELECT chembl_id, pref_name, max_phase, molecule_type,
           canonical_smiles, standard_inchi_key
    FROM compounds
    WHERE standard_inchi_key IS NOT NULL
      AND standard_inchi_key != ''
"""


class CompoundExporter(BaseNodeExporter):
    node_label = "Compound"
    output_file = "compounds.csv"
    silver_db = "chembl"

    def header(self) -> list[str]:
        return [
            ":ID(Compound)",
            "standard_inchi_key",
            "chembl_id",
            "pref_name",
            "max_phase:float",
            "molecule_type",
            "smiles",
            ":LABEL",
        ]

    def rows(self) -> Iterator[list]:
        cur = self.db("chembl").execute(_SQL)
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                inchikey = r["standard_inchi_key"]
                max_phase = r["max_phase"]
                yield [
                    inchikey,               # :ID
                    inchikey,
                    r["chembl_id"] or "",
                    r["pref_name"] or "",
                    max_phase if max_phase is not None else "",
                    r["molecule_type"] or "",
                    r["canonical_smiles"] or "",
                    "Compound",
                ]
