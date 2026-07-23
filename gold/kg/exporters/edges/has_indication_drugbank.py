"""
HasIndicationDrugBank 边导出器：Compound → Disease（DrugBank 药物分类/适应症）。

来源：drugbank.drug_categories（含 mesh_id 列）
Disease :ID = 'MESH:' + mesh_id（与 Disease 节点 MESH:D... 格式匹配）。
drugbank_id → InChIKey 映射同 targets_drugbank.py。

注：drug_categories 实际列：id, drugbank_id, category, mesh_id。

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

_CATEGORIES_SQL = """
    SELECT drugbank_id, mesh_id
    FROM drug_categories
    WHERE mesh_id IS NOT NULL AND mesh_id != ''
"""


class HasIndicationDrugBankExporter(BaseEdgeExporter):
    edge_type = "HAS_INDICATION"
    output_file = "has_indication_drugbank.csv"

    def header(self) -> list[str]:
        return [
            ":START_ID(Compound)",
            ":END_ID(Disease)",
            ":TYPE",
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

        cur = self.db("drugbank").execute(_CATEGORIES_SQL)
        seen = set()
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                db_id = r[0]
                mesh_id = r[1]
                inchi_key = db_to_inchi.get(db_id)
                if not inchi_key:
                    continue
                disease_id = "MeSH:" + mesh_id
                key = (inchi_key, disease_id)
                if key in seen:
                    continue
                seen.add(key)
                yield [inchi_key, disease_id, "HAS_INDICATION", "DrugBank"]
