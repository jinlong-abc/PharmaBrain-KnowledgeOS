"""
TransportedBy 边导出器：Compound → Protein（DrugBank 药物转运体）。

来源：drugbank.drug_transporters WHERE uniprot_id IS NOT NULL AND organism='Humans'
drugbank_id → InChIKey 映射同 targets_drugbank.py。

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

_TRANSPORTERS_SQL = """
    SELECT drugbank_id, uniprot_id, actions, known_action
    FROM drug_transporters
    WHERE uniprot_id IS NOT NULL
      AND organism = 'Humans'
"""


class TransportedByExporter(BaseEdgeExporter):
    edge_type = "TRANSPORTED_BY"
    output_file = "transported_by.csv"

    def header(self) -> list[str]:
        return [
            ":START_ID(Compound)",
            ":END_ID(Protein)",
            ":TYPE",
            "actions",
            "known_action",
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

        cur = self.db("drugbank").execute(_TRANSPORTERS_SQL)
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                db_id = r[0]
                inchi_key = db_to_inchi.get(db_id)
                if not inchi_key:
                    continue
                uniprot_id = r[1] or ""
                if not uniprot_id:
                    continue
                actions = r[2] or ""
                known_action = r[3] or ""
                yield [
                    inchi_key,
                    uniprot_id,
                    "TRANSPORTED_BY",
                    actions,
                    known_action,
                    "DrugBank",
                ]
