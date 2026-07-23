"""
ProteinTextBuilder：为 proteins 集合生成 TextRecord。

性能策略：避免多 OPTIONAL MATCH 笛卡尔积爆炸。
  - 4 个邻居关系分别用独立聚合查询预加载为 dict
  - 主循环只 MATCH (p:Protein) 拉核心字段，逐条流式读取
"""
from __future__ import annotations

import logging
from typing import Iterator

from gold.vector.config import SILVER_OPENTARGETS_DB
from gold.vector.text_builder.base import BaseTextBuilder, TextRecord

log = logging.getLogger(__name__)

# ── 核心字段（无邻居）─────────────────────────────────────────────────────────
_CYPHER_CORE = """
MATCH (p:Protein)
RETURN
  p.uniprot_id        AS uniprot_id,
  p.gene_name         AS gene_name,
  p.protein_name      AS protein_name,
  p.organism          AS organism,
  p.function_text     AS function_text,
  p.ensembl_gene_id   AS ensembl_gene_id,
  p.tier              AS tier
"""

# ── 邻居聚合（独立查询，避免笛卡尔积）────────────────────────────────────────
_CYPHER_LOCATIONS = """
MATCH (p:Protein)-[:LOCATED_IN]->(loc:SubcellularLocation)
RETURN p.uniprot_id AS uid, collect(loc.location_name)[0..5] AS vals
"""
_CYPHER_GO = """
MATCH (p:Protein)-[:ANNOTATED_WITH]->(go:GOTerm)
RETURN p.uniprot_id AS uid, collect(go.name)[0..8] AS vals
"""
_CYPHER_PATHWAYS = """
MATCH (p:Protein)-[:PARTICIPATES_IN]->(pw:Pathway)
RETURN p.uniprot_id AS uid, collect(pw.name)[0..5] AS vals
"""
_CYPHER_DRUGS = """
MATCH (c:Compound)-[:TARGETS]->(p:Protein)
RETURN p.uniprot_id AS uid, collect(DISTINCT c.pref_name)[0..6] AS vals
"""


class ProteinTextBuilder(BaseTextBuilder):
    collection_name = "proteins"

    # ── 预加载邻居 dict ────────────────────────────────────────────────────

    def _load_neighbor_map(self, cypher: str, label: str) -> dict[str, list]:
        self.log.info(f"  预加载 {label}...")
        result: dict[str, list] = {}
        for rec in self.cypher_stream(cypher, fetch_size=1000):
            uid = rec.get("uid")
            vals = rec.get("vals") or []
            if uid and vals:
                result[uid] = vals
        self.log.info(f"  {label}: {len(result):,} 个蛋白有数据")
        return result

    # ── OpenTargets 富文本 ────────────────────────────────────────────────

    def _query_opentargets(self, gene_name: str | None) -> tuple[str, str]:
        if not gene_name:
            return "", ""
        conn = self.silver_db(SILVER_OPENTARGETS_DB)
        row = conn.execute(
            "SELECT description, approved_name FROM targets WHERE symbol = ?",
            (gene_name,),
        ).fetchone()
        if row is None:
            return "", ""
        return (row["approved_name"] or ""), (row["description"] or "")

    # ── 主入口 ────────────────────────────────────────────────────────────

    def build(self) -> Iterator[TextRecord]:
        # 1. 预加载邻居关系（各自独立聚合，无笛卡尔积）
        loc_map  = self._load_neighbor_map(_CYPHER_LOCATIONS, "亚细胞定位")
        go_map   = self._load_neighbor_map(_CYPHER_GO,        "GO Terms")
        pw_map   = self._load_neighbor_map(_CYPHER_PATHWAYS,  "通路")
        drug_map = self._load_neighbor_map(_CYPHER_DRUGS,     "靶向药物")

        # 2. 流式遍历所有蛋白（仅核心字段）
        for rec in self.cypher_stream(_CYPHER_CORE, fetch_size=500):
            uniprot_id: str | None = rec.get("uniprot_id")
            if not uniprot_id:
                continue

            gene_name    = rec.get("gene_name")
            protein_name = rec.get("protein_name")
            organism     = rec.get("organism")
            function_text = rec.get("function_text")
            ensembl_gene_id = rec.get("ensembl_gene_id")
            tier = rec.get("tier")

            locations     = loc_map.get(uniprot_id, [])
            go_terms      = go_map.get(uniprot_id, [])
            pathway_names = pw_map.get(uniprot_id, [])
            drug_names    = drug_map.get(uniprot_id, [])

            ot_approved_name, ot_description = self._query_opentargets(gene_name)

            sentences: list[str] = []

            if gene_name and organism and protein_name:
                sentences.append(
                    f'{gene_name}（{uniprot_id}）是{organism}的蛋白质，全名"{protein_name}"。'
                )
            elif gene_name and protein_name:
                sentences.append(
                    f'{gene_name}（{uniprot_id}）蛋白质，全名"{protein_name}"。'
                )
            else:
                sentences.append(f"UniProt:{uniprot_id}。")

            if ot_approved_name:
                sentences.append(ot_approved_name)

            if ot_description:
                sentences.append(self.trunc(ot_description, 300))

            if function_text:
                sentences.append(f"功能：{self.trunc(function_text, 300)}")

            parts: list[str] = []
            if pathway_names:
                parts.append(f"参与通路：{self.join_names(pathway_names)}。")
            if drug_names:
                parts.append(f"已知靶向药物：{self.join_names(drug_names)}。")
            if parts:
                sentences.append("".join(parts))

            parts2: list[str] = []
            if locations:
                parts2.append(f"亚细胞定位：{self.join_names(locations)}。")
            if go_terms:
                parts2.append(f"GO功能分类：{self.join_names(go_terms)}。")
            if parts2:
                sentences.append("".join(parts2))

            if ensembl_gene_id:
                sentences.append(f"编码基因：{ensembl_gene_id}。")

            text = "\n".join(sentences)

            payload: dict = {
                "uniprot_id": uniprot_id,
                "gene_name": gene_name,
                "protein_name": protein_name,
                "organism": organism,
                "tier": tier,
            }

            yield TextRecord(id=str(uniprot_id), text=text, payload=payload)
