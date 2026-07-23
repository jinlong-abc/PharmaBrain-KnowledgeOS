"""
VariantTextBuilder：为 variants 集合生成 TextRecord。

只处理 ClinVar 变异（source_db = 'ClinVar'）。
"""
from __future__ import annotations

from typing import Iterator

from gold.vector.text_builder.base import BaseTextBuilder, TextRecord

_CYPHER = """
MATCH (v:Variant {source_db: 'ClinVar'})
OPTIONAL MATCH (v)-[:CAUSES]->(d:Disease)
RETURN
  v.variant_id AS variant_id,
  v.rsid AS rsid,
  v.chromosome AS chromosome,
  v.position AS position,
  v.ref_allele AS ref_allele,
  v.alt_allele AS alt_allele,
  v.clinical_significance AS clinical_significance,
  v.review_status AS review_status,
  collect(DISTINCT d.name)[0..5] AS disease_names
"""


class VariantTextBuilder(BaseTextBuilder):
    collection_name = "variants"

    def build(self) -> Iterator[TextRecord]:
        for rec in self.cypher_stream(_CYPHER, fetch_size=500):
            variant_id: str | None = rec.get("variant_id")
            rsid: str | None = rec.get("rsid")

            if not variant_id and not rsid:
                continue

            record_id = variant_id or rsid
            chromosome: str | None = rec.get("chromosome")
            position = rec.get("position")
            ref_allele: str | None = rec.get("ref_allele")
            alt_allele: str | None = rec.get("alt_allele")
            clinical_significance: str | None = rec.get("clinical_significance")
            review_status: str | None = rec.get("review_status")
            disease_names: list = rec.get("disease_names") or []

            sentences: list[str] = []

            # 主句：位置信息
            rsid_part = rsid if rsid else str(record_id)
            loc_parts: list[str] = []
            if chromosome is not None:
                if position is not None:
                    loc_parts.append(f"染色体{chromosome}:{position}")
                else:
                    loc_parts.append(f"染色体{chromosome}")
            allele_part = ""
            if ref_allele and alt_allele:
                allele_part = f"，{ref_allele}>{alt_allele}"
            elif alt_allele:
                allele_part = f"，alt={alt_allele}"

            if loc_parts:
                sentences.append(f"变异 {rsid_part}（{''.join(loc_parts)}{allele_part}）。")
            else:
                sentences.append(f"变异 {rsid_part}。")

            # 临床意义 / 审核状态
            sig_parts: list[str] = []
            if clinical_significance:
                sig_parts.append(f"临床意义：{clinical_significance}")
            if review_status:
                sig_parts.append(f"审核状态：{review_status}")
            if sig_parts:
                sentences.append("，".join(sig_parts) + "。")

            if disease_names:
                sentences.append(f"相关疾病：{self.join_names(disease_names)}。")

            text = "\n".join(sentences)

            payload: dict = {
                "variant_id": variant_id,
                "rsid": rsid,
                "chromosome": chromosome,
                "clinical_significance": clinical_significance,
            }

            yield TextRecord(id=str(record_id), text=text, payload=payload)
