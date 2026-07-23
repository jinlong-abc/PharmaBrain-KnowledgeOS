"""
从 QueryResult / ReportResult 中提取实体，写入 SessionContext。

提取优先级：
  1. ReportResult.entities（最精确，有 entity_id 和 entity_type）
  2. QueryResult.raw_data 中的向量命中信息（_node_type / collection 字段）
  3. TemplateEngine params（模板参数里的实体名）
  4. 以上都没有时跳过，不做额外 LLM 调用
"""
from __future__ import annotations

import logging

from app.memory.session import SessionContext

log = logging.getLogger(__name__)


def update_from_report(ctx: SessionContext, report_result) -> None:
    """从 ReportResult 提取实体（最精确）。"""
    for er in getattr(report_result, "entities", []):
        ctx.add_entity(
            name=er.name,
            entity_type=er.entity_type,
            entity_id=er.entity_id,
        )


def update_from_query(
    ctx:           SessionContext,
    question:      str,
    strategy_used: str,
    raw_data:      list[dict],
    template_params: dict | None = None,
    vector_hits=None,                   # list[VectorHit] | None
) -> None:
    """从 QueryResult 相关信息提取实体并更新 ctx。"""
    collected_names: list[str] = []

    # 优先级 1：向量命中（图遍历策略会传入）
    if vector_hits:
        for hit in vector_hits[:3]:
            name = _name_from_payload(hit.payload)
            if name:
                entity_type = _collection_to_type(hit.collection)
                ctx.add_entity(name=name, entity_type=entity_type, entity_id=hit.id)
                collected_names.append(name)

    # 优先级 2：模板参数
    if template_params and not collected_names:
        for key, val in template_params.items():
            if isinstance(val, str) and val:
                entity_type = _param_key_to_type(key)
                ctx.add_entity(name=val, entity_type=entity_type)
                collected_names.append(val)

    # 优先级 3：raw_data 里的 _node_type / collection 字段（向量策略）
    if not collected_names and raw_data:
        seen: set[str] = set()
        for row in raw_data[:5]:
            name = _name_from_payload(row)
            if name and name not in seen:
                seen.add(name)
                entity_type = row.get("_node_type", row.get("collection", "Unknown"))
                ctx.add_entity(name=name, entity_type=entity_type)
                collected_names.append(name)

    ctx.add_turn(
        question=question,
        strategy_used=strategy_used,
        entity_names=collected_names,
    )


# ── 内部工具 ──────────────────────────────────────────────────────

_NAME_FIELDS = ("name", "pref_name", "gene_name", "protein_name",
                "adc_id", "nct_id", "title", "term_id")


def _name_from_payload(payload: dict) -> str:
    for field in _NAME_FIELDS:
        val = payload.get(field)
        if val and isinstance(val, str):
            return val.strip()
    return ""


def _collection_to_type(collection: str) -> str:
    return {
        "adcs":            "ADC",
        "proteins":        "Protein",
        "compounds":       "Compound",
        "diseases":        "Disease",
        "antibodies":      "Antibody",
        "clinical_trials": "ClinicalTrial",
        "variants":        "Variant",
        "pathways":        "Pathway",
        "go_terms":        "GOTerm",
        "side_effects":    "SideEffect",
    }.get(collection, collection)


def _param_key_to_type(key: str) -> str:
    key_lower = key.lower()
    if "gene" in key_lower or "protein" in key_lower:
        return "Protein"
    if "disease" in key_lower:
        return "Disease"
    if "drug" in key_lower or "compound" in key_lower:
        return "Compound"
    if "adc" in key_lower:
        return "ADC"
    if "trial" in key_lower or "nct" in key_lower:
        return "ClinicalTrial"
    return "Unknown"
