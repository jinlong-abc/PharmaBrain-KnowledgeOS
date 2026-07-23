"""
AssociatedWithOT 边导出器：Protein → Disease（OpenTargets 靶点-疾病关联）。

来源：opentargets.associations WHERE overall_score >= 0.05
映射：target_id（ENSG...）→ UniProt accession
  via uniprot.xrefs WHERE db_name='OpenTargets'（UniProt 官方收录了 OT 的 ENSG 交叉引用）
Disease :ID = 归一化后的 EFO ID（EFO:XXXXXXX 格式）

边设计参考：KG全局边设计.md
"""
from typing import Iterator

from gold.kg.exporters.base import BaseEdgeExporter

_ENSG_TO_UNIPROT_SQL = """
    SELECT external_id AS ensg_id, accession AS uniprot_id
    FROM xrefs
    WHERE db_name = 'OpenTargets'
      AND external_id IS NOT NULL
      AND accession IS NOT NULL
"""

_SQL = """
    SELECT target_id, disease_id, overall_score, genetic_score, literature_score
    FROM associations
    WHERE overall_score >= 0.05
      AND target_id IS NOT NULL
      AND disease_id IS NOT NULL
"""


class AssociatedWithOTExporter(BaseEdgeExporter):
    edge_type = "ASSOCIATED_WITH"
    output_file = "associated_with_ot.csv"

    def header(self) -> list[str]:
        return [
            ":START_ID(Protein)",
            ":END_ID(Disease)",
            ":TYPE",
            "overall_score:float",
            "genetic_score:float",
            "literature_score:float",
            "source_db",
        ]

    @staticmethod
    def _normalize_ot_disease_id(raw: str) -> str | None:
        """
        OpenTargets disease_id 格式为 EFO_0000618 → 归一化为 EFO:0000618。
        跳过 GO_、DOID_ 等无法映射到 Disease 节点的 ID。
        """
        if not raw:
            return None
        if raw.startswith("EFO_"):
            return "EFO:" + raw[4:]
        return None

    def rows(self) -> Iterator[list]:
        # ENSG → UniProt 映射（来自 UniProt 官方 OpenTargets xref）
        self.log.info("加载 ENSG→UniProt 映射（OpenTargets xref）...")
        ensg_map: dict[str, str] = {}
        for row in self.db("uniprot").execute(_ENSG_TO_UNIPROT_SQL).fetchall():
            ensg_map[row[0]] = row[1]
        self.log.info(f"  ENSG→UniProt: {len(ensg_map):,} 条")

        cur = self.db("opentargets").execute(_SQL)
        seen: set[tuple] = set()
        while True:
            batch = cur.fetchmany(self.BATCH_SIZE)
            if not batch:
                break
            for r in batch:
                ensg_id = r[0]
                uniprot_id = ensg_map.get(ensg_id)
                if not uniprot_id:
                    continue
                disease_id = self._normalize_ot_disease_id(r[1] or "")
                if not disease_id:
                    continue
                overall_score = r[2] or ""
                genetic_score = r[3] or ""
                literature_score = r[4] or ""
                key = (uniprot_id, disease_id)
                if key in seen:
                    continue
                seen.add(key)
                yield [
                    uniprot_id,
                    disease_id,
                    "ASSOCIATED_WITH",
                    overall_score,
                    genetic_score,
                    literature_score,
                    "OpenTargets",
                ]
