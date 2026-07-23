"""
InteractsWithDDI 边导出器：Compound → Compound（DrugBank 药物-药物相互作用）。

来源：drugbank.drug_interactions
双向 drugbank_id → InChIKey 映射：
  external_identifiers WHERE resource='ChEMBL' → chembl.compounds → standard_inchi_key

跳过任一 drugbank_id 不在映射字典中的记录对。

边设计参考：KG全局边设计.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseEdgeExporter

_EXT_ID_SQL = """
    SELECT drugbank_id, identifier
    FROM external_identifiers
    WHERE resource = 'ChEMBL'
      AND identifier IS NOT NULL
"""

_CHEMBL_INCHI_SQL = """
    SELECT chembl_id, standard_inchi_key
    FROM compounds
    WHERE standard_inchi_key IS NOT NULL
"""

_DDI_SQL = """
    SELECT drugbank_id, target_drugbank_id, description
    FROM drug_interactions
    WHERE drugbank_id IS NOT NULL AND target_drugbank_id IS NOT NULL
"""


class InteractsWithDDIExporter(BaseEdgeExporter):
    edge_type = "INTERACTS_WITH"
    output_file = "interacts_with_ddi.csv"

    def header(self) -> list[str]:
        return [
            ":START_ID(Compound)",
            ":END_ID(Compound)",
            ":TYPE",
            "description",
            "source_db",
        ]

    def _load_drugbank_inchikey_map(self) -> dict[str, str]:
        cur = self.db("drugbank").execute(_EXT_ID_SQL)
        db_to_chembl: dict[str, str] = {}
        for row in cur.fetchall():
            db_to_chembl[row[0]] = row[1]

        cur = self.db("chembl").execute(_CHEMBL_INCHI_SQL)
        chembl_to_inchi: dict[str, str] = {}
        for row in cur.fetchall():
            chembl_to_inchi[row[0]] = row[1]

        result: dict[str, str] = {}
        for db_id, chembl_id in db_to_chembl.items():
            inchi = chembl_to_inchi.get(chembl_id)
            if inchi:
                result[db_id] = inchi
        self.log.info(f"DrugBank→InChIKey map: {len(result):,} entries")
        return result

    def rows(self) -> Iterator[list]:
        db_to_inchi = self._load_drugbank_inchikey_map()

        cur = self.db("drugbank").execute(_DDI_SQL)
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                db_id_a = r[0]
                db_id_b = r[1]
                description = r[2] or ""
                inchi_a = db_to_inchi.get(db_id_a)
                inchi_b = db_to_inchi.get(db_id_b)
                if not inchi_a or not inchi_b:
                    continue
                yield [inchi_a, inchi_b, "INTERACTS_WITH", description, "DrugBank-DDI"]
