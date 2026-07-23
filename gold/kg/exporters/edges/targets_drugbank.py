"""
TargetsDrugBank 边导出器：Compound → Protein（DrugBank 靶点）。

来源：drugbank.drug_targets WHERE known_action='yes' AND organism='Humans'
drugbank_id → InChIKey 映射：
  drug_targets.drugbank_id
  → external_identifiers WHERE resource='ChEMBL' → identifier (chembl_id)
  → chembl.compounds WHERE chembl_id → standard_inchi_key

跳过无法映射到 InChIKey 的记录。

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

_TARGETS_SQL = """
    SELECT drugbank_id, uniprot_id, actions, known_action
    FROM drug_targets
    WHERE known_action = 'yes'
      AND organism = 'Humans'
      AND uniprot_id IS NOT NULL
"""


class TargetsDrugBankExporter(BaseEdgeExporter):
    edge_type = "TARGETS"
    output_file = "targets_drugbank.csv"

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
        """Build {drugbank_id: inchi_key} via DrugBank→ChEMBL→InChIKey."""
        # Step 1: drugbank_id → chembl_id
        cur = self.db("drugbank").execute(_EXT_ID_SQL)
        db_to_chembl: dict[str, str] = {}
        for row in cur.fetchall():
            db_to_chembl[row[0]] = row[1]
        self.log.info(f"Loaded {len(db_to_chembl):,} DrugBank→ChEMBL mappings")

        # Step 2: chembl_id → inchi_key
        cur = self.db("chembl").execute(_CHEMBL_INCHI_SQL)
        chembl_to_inchi: dict[str, str] = {}
        for row in cur.fetchall():
            chembl_to_inchi[row[0]] = row[1]
        self.log.info(f"Loaded {len(chembl_to_inchi):,} ChEMBL→InChIKey mappings")

        # Combine
        result: dict[str, str] = {}
        for db_id, chembl_id in db_to_chembl.items():
            inchi = chembl_to_inchi.get(chembl_id)
            if inchi:
                result[db_id] = inchi
        self.log.info(f"Final DrugBank→InChIKey map: {len(result):,} entries")
        return result

    def rows(self) -> Iterator[list]:
        db_to_inchi = self._load_drugbank_inchikey_map()

        cur = self.db("drugbank").execute(_TARGETS_SQL)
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
                    "TARGETS",
                    actions,
                    known_action,
                    "DrugBank",
                ]
