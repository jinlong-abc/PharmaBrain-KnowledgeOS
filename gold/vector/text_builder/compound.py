"""
CompoundTextBuilder：为 compounds 集合生成 TextRecord。
"""
from __future__ import annotations

from typing import Iterator

from gold.vector.config import SILVER_DRUGBANK_DB
from gold.vector.text_builder.base import BaseTextBuilder, TextRecord

_CYPHER = """
MATCH (c:Compound)
WHERE c.pref_name IS NOT NULL
OPTIONAL MATCH (c)-[:TARGETS]->(p:Protein)
OPTIONAL MATCH (c)-[:HAS_INDICATION]->(d:Disease)
RETURN
  c.standard_inchi_key AS inchi_key,
  c.chembl_id AS chembl_id,
  c.pref_name AS pref_name,
  c.max_phase AS max_phase,
  c.molecule_type AS molecule_type,
  collect(DISTINCT p.gene_name)[0..6] AS target_genes,
  collect(DISTINCT d.name)[0..5] AS indication_names
"""

_MAX_PHASE_LABEL: dict = {
    0: "临床前",
    0.5: "早期I期",
    1: "I期",
    2: "II期",
    3: "III期",
    4: "已上市",
}


def _phase_label(max_phase) -> str:
    if max_phase is None:
        return "未知"
    try:
        return _MAX_PHASE_LABEL.get(float(max_phase), "未知")
    except (TypeError, ValueError):
        return "未知"


class CompoundTextBuilder(BaseTextBuilder):
    collection_name = "compounds"

    def _load_drugbank(self) -> dict[str, dict]:
        """一次性加载 drugbank.drugs 的 name -> {description, indication, mechanism}。"""
        conn = self.silver_db(SILVER_DRUGBANK_DB)
        rows = conn.execute(
            "SELECT name, description, indication, mechanism FROM drugs"
        ).fetchall()
        result: dict[str, dict] = {}
        for row in rows:
            name = row["name"]
            if name:
                result[name.lower()] = {
                    "description": row["description"] or "",
                    "indication": row["indication"] or "",
                    "mechanism": row["mechanism"] or "",
                }
        return result

    def build(self) -> Iterator[TextRecord]:
        self.log.info("预加载 DrugBank 数据...")
        drugbank_map = self._load_drugbank()
        self.log.info("DrugBank 共 %d 条记录。", len(drugbank_map))

        for rec in self.cypher_stream(_CYPHER, fetch_size=500):
            inchi_key: str | None = rec.get("inchi_key")
            chembl_id: str | None = rec.get("chembl_id")
            pref_name: str | None = rec.get("pref_name")

            if not pref_name:
                continue

            # 用 inchi_key 优先作为 ID，fallback chembl_id，再 fallback pref_name
            record_id = inchi_key or chembl_id or pref_name

            max_phase = rec.get("max_phase")
            molecule_type: str | None = rec.get("molecule_type")
            target_genes: list = rec.get("target_genes") or []
            indication_names: list = rec.get("indication_names") or []

            # DrugBank 查询
            db_info = drugbank_map.get(pref_name.lower(), {})
            db_description: str = db_info.get("description", "")
            db_indication: str = db_info.get("indication", "")
            db_mechanism: str = db_info.get("mechanism", "")

            sentences: list[str] = []

            # 主句
            phase_str = _phase_label(max_phase)
            if molecule_type:
                sentences.append(
                    f"{pref_name}（{chembl_id}）是一种{molecule_type}，临床阶段：{phase_str}。"
                )
            else:
                sentences.append(
                    f"{pref_name}（{chembl_id}），临床阶段：{phase_str}。"
                )

            if db_description:
                sentences.append(self.trunc(db_description, 200))

            if db_indication:
                sentences.append(f"适应症（DrugBank）：{self.trunc(db_indication, 150)}")

            if db_mechanism:
                sentences.append(f"作用机制：{self.trunc(db_mechanism, 200)}")

            parts: list[str] = []
            if target_genes:
                parts.append(f"靶向蛋白：{self.join_names(target_genes)}。")
            if indication_names:
                parts.append(f"批准适应症：{self.join_names(indication_names)}。")
            if parts:
                sentences.append("".join(parts))

            text = "\n".join(sentences)

            payload: dict = {
                "inchi_key": inchi_key,
                "chembl_id": chembl_id,
                "pref_name": pref_name,
                "max_phase": max_phase,
                "molecule_type": molecule_type,
            }

            yield TextRecord(id=str(record_id), text=text, payload=payload)
