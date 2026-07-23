"""
HasSideEffect 边导出器：Compound → SideEffect（SIDER）。

来源：sider.side_effects (cid=PubChem CID, meddra_cui)
CID → InChIKey 映射：
  drugcentral.drugs JOIN drugcentral.xrefs WHERE id_type='PUBCHEM_CID'
  → {cid: inchikey}

跳过 CID 不在映射字典或 meddra_cui 为 NULL 的行。

边设计参考：KG全局边设计.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseEdgeExporter

_CID_MAP_SQL = """
    SELECT x.identifier AS cid, d.inchikey
    FROM drugs d
    JOIN xrefs x ON d.struct_id = x.struct_id
    WHERE x.id_type = 'PUBCHEM_CID'
      AND d.inchikey IS NOT NULL
      AND x.identifier IS NOT NULL
"""

_SIDER_SQL = """
    SELECT cid, meddra_cui
    FROM side_effects
    WHERE meddra_cui IS NOT NULL
      AND cid IS NOT NULL
"""


class HasSideEffectExporter(BaseEdgeExporter):
    edge_type = "HAS_SIDE_EFFECT"
    output_file = "has_side_effect.csv"

    def header(self) -> list[str]:
        return [
            ":START_ID(Compound)",
            ":END_ID(SideEffect)",
            ":TYPE",
            "source_db",
        ]

    def rows(self) -> Iterator[list]:
        self.log.info("Loading PubChem CID → InChIKey mapping from DrugCentral...")
        cid_to_inchi: dict[str, str] = {}
        cur = self.db("drugcentral").execute(_CID_MAP_SQL)
        for row in cur.fetchall():
            cid = str(row[0])
            inchi = row[1]
            if cid and inchi:
                cid_to_inchi[cid] = inchi
        self.log.info(f"Loaded {len(cid_to_inchi):,} CID→InChIKey mappings")

        cur = self.db("sider").execute(_SIDER_SQL)
        seen = set()
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                cid = str(r[0])
                meddra_cui = r[1]
                if not cid or not meddra_cui:
                    continue
                inchi_key = cid_to_inchi.get(cid)
                if not inchi_key:
                    continue
                key = (inchi_key, meddra_cui)
                if key in seen:
                    continue
                seen.add(key)
                yield [inchi_key, meddra_cui, "HAS_SIDE_EFFECT", "SIDER"]
