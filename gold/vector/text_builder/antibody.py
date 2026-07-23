"""
AntibodyTextBuilder：为 antibodies 集合生成 TextRecord。
"""
from __future__ import annotations

from typing import Iterator

from gold.vector.text_builder.base import BaseTextBuilder, TextRecord

_CYPHER = """
MATCH (ab:Antibody)
OPTIONAL MATCH (ab)-[:TARGETS]->(p:Protein)
RETURN
  ab.antibody_id AS antibody_id,
  ab.name AS name,
  ab.antibody_type AS antibody_type,
  ab.heavy_chain_isotype AS heavy_chain_isotype,
  ab.source_db AS source_db,
  collect(DISTINCT p.gene_name)[0..5] AS target_genes,
  collect(DISTINCT p.protein_name)[0..3] AS target_proteins
"""


class AntibodyTextBuilder(BaseTextBuilder):
    collection_name = "antibodies"

    def build(self) -> Iterator[TextRecord]:
        for rec in self.cypher_stream(_CYPHER, fetch_size=500):
            antibody_id: str | None = rec.get("antibody_id")
            name: str | None = rec.get("name")

            if not antibody_id and not name:
                continue

            record_id = antibody_id or name
            antibody_type: str | None = rec.get("antibody_type")
            heavy_chain_isotype: str | None = rec.get("heavy_chain_isotype")
            source_db: str | None = rec.get("source_db")
            target_genes: list = rec.get("target_genes") or []
            target_proteins: list = rec.get("target_proteins") or []

            sentences: list[str] = []

            # 主句
            display_name = name or antibody_id
            id_part = f"（{antibody_id}）" if antibody_id else ""
            type_part = f"是一种{antibody_type}抗体" if antibody_type else "是一种抗体"
            db_part = f"，来源数据库：{source_db}。" if source_db else "。"
            sentences.append(f"{display_name}{id_part}{type_part}{db_part}")

            if heavy_chain_isotype:
                sentences.append(f"重链同型：{heavy_chain_isotype}。")

            if target_genes or target_proteins:
                gene_str = self.join_names(target_genes) if target_genes else ""
                prot_str = self.join_names(target_proteins) if target_proteins else ""
                if gene_str and prot_str:
                    sentences.append(f"靶向蛋白：{gene_str}（{prot_str}）。")
                elif gene_str:
                    sentences.append(f"靶向蛋白：{gene_str}。")
                elif prot_str:
                    sentences.append(f"靶向蛋白：{prot_str}。")

            text = "\n".join(sentences)

            payload: dict = {
                "antibody_id": antibody_id,
                "name": name,
                "antibody_type": antibody_type,
                "source_db": source_db,
            }

            yield TextRecord(id=str(record_id), text=text, payload=payload)
