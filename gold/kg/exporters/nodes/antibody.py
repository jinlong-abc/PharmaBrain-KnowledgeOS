"""
Antibody 节点导出器。

来源 A：therasabdab.db — antibodies 表（治疗性抗体）
来源 B：sabdab.db — structures + chain_pairs 表（结构数据库）
输出：csv/nodes/antibodies.csv

节点设计参考：after_silver/按节点整理分析/14_Antibody节点.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseNodeExporter


_THERA_SQL = """
    SELECT id, inn_name, format, heavy_chain_isotype,
           light_chain_isotype, source_species,
           highest_phase, est_status, conditions_approved,
           conditions_active, year_recommended
    FROM antibodies
"""

# One row per pdb_id — take first chain pair via MIN(cp.id)
_SABDAB_SQL = """
    SELECT
        s.pdb_id,
        s.compound,
        cp.heavy_subclass,
        cp.light_subclass
    FROM structures s
    LEFT JOIN chain_pairs cp ON s.pdb_id = cp.pdb_id
        AND cp.id = (
            SELECT MIN(cp2.id) FROM chain_pairs cp2
            WHERE cp2.pdb_id = s.pdb_id
        )
"""


class AntibodyExporter(BaseNodeExporter):
    node_label = "Antibody"
    output_file = "antibodies.csv"
    silver_db = "therasabdab"

    def header(self) -> list[str]:
        return [
            ":ID(Antibody)",
            "antibody_id",
            "name",
            "antibody_type",
            "heavy_chain_isotype",
            "heavy_v_gene",
            "light_v_gene",
            "highest_phase",
            "est_status",
            "conditions_approved",
            "conditions_active",
            "year_recommended:int",
            "source_db",
            ":LABEL",
        ]

    def _thera_rows(self) -> Iterator[list]:
        cur = self.db("therasabdab").execute(_THERA_SQL)
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                node_id = f"THERA:{r['id']}"
                yr = r["year_recommended"]
                yield [
                    node_id,
                    node_id,
                    r["inn_name"] or "",
                    r["format"] or "",
                    r["heavy_chain_isotype"] or "",
                    "",     # heavy_v_gene not available in TheraSAbDab
                    "",     # light_v_gene not available in TheraSAbDab
                    r["highest_phase"] or "",
                    r["est_status"] or "",
                    r["conditions_approved"] or "",
                    r["conditions_active"] or "",
                    yr if yr is not None else "",
                    "TheraSAbDab",
                    "Antibody",
                ]

    def _sabdab_rows(self) -> Iterator[list]:
        cur = self.db("sabdab").execute(_SABDAB_SQL)
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                pdb_id = r["pdb_id"]
                node_id = f"SABDAB:{pdb_id}"
                yield [
                    node_id,
                    node_id,
                    r["compound"] or "",
                    "structural",
                    "",     # heavy_chain_isotype not available
                    r["heavy_subclass"] or "",
                    r["light_subclass"] or "",
                    "SAbDab",
                    "Antibody",
                ]

    def rows(self) -> Iterator[list]:
        yield from self._thera_rows()
        yield from self._sabdab_rows()
