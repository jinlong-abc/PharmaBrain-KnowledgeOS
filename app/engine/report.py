"""
ReportEngine：实体档案生成器。

工作流程：
  1. LLM 从用户问题提取生物医学实体（名称 + 类型）
  2. 向量检索定位 KG 节点，获取 entity_id
  3. KG 图遍历获取所有邻居关系（按 path_name 分组）
  4. 银层全量查询（按 GROUP 分组）
  5. 调用 export_report() 生成结构化 Word 文档
"""
from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass, field

from app.llm.base import BaseLLMProvider
from app.retriever.vector import VectorRetriever
from app.retriever.graph import GraphRetriever
from app.retriever.silver import SilverRetriever

log = logging.getLogger(__name__)

# Qdrant 集合名 → KG 节点标签（用于图遍历）
_COLLECTION_TO_LABEL = {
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
}

# Qdrant 集合名 → 银层扩展实体类型（与 silver_extensions/*.md 文件名对应）
_COLLECTION_TO_SILVER = {
    "adcs":            "ADC",
    "compounds":       "Compound",
    "clinical_trials": "ClinicalTrial",
    "variants":        "Variant",
}

_EXTRACT_SYSTEM = """从用户问题中识别所有生物医学实体名称，返回JSON：
{"entities": [{"name": "英文标准名称", "type": "ADC|Protein|Disease|Compound|ClinicalTrial|Variant|Other"}]}

规则：
- 只提取问题中明确提及的实体，不要推断关联实体
- 若问题本身就是一个实体名称（如直接输入药物名），将其识别出来
- 商品名可保留（如 Enhertu），但优先输出通用名（Trastuzumab deruxtecan）
- 只返回 JSON，不要其他内容
"""


@dataclass
class EntityReport:
    """单个实体的档案数据。"""
    name:         str
    entity_type:  str
    entity_id:    str
    score:        float
    kg_neighbors: dict[str, list[dict]] = field(default_factory=dict)
    silver_data:  dict[str, list[dict]] = field(default_factory=dict)


@dataclass
class ReportResult:
    """整份报告的数据容器。"""
    question:    str
    entities:    list[EntityReport] = field(default_factory=list)
    duration_ms: int = 0
    word_path:   str = ""
    error:       str = ""


class ReportEngine:

    def __init__(self, llm: BaseLLMProvider, vector: VectorRetriever):
        self._llm    = llm
        self._vector = vector
        self._graph  = GraphRetriever()
        self._silver = SilverRetriever()

    async def generate(self, question: str, session_ctx=None) -> ReportResult:
        """
        session_ctx: SessionContext | None
          - 若 LLM 未从 question 提取到实体，从 session_ctx 中取最近实体作为兜底
          - 生成完成后将实体写回 session_ctx
        """
        t0 = time.monotonic()
        result = ReportResult(question=question)

        # Step 1：LLM 提取实体
        entities_raw = await self._extract_entities(question)

        # 兜底：从会话历史取最近实体
        if not entities_raw and session_ctx is not None:
            last = session_ctx.get_latest_entity()
            if last:
                log.info(f"实体提取为空，使用会话历史兜底：{last.name}")
                entities_raw = [{"name": last.name, "type": last.entity_type}]

        if not entities_raw:
            result.error = "未能从问题中识别到生物医学实体"
            result.duration_ms = int((time.monotonic() - t0) * 1000)
            return result

        # Step 2：逐实体处理
        for ent in entities_raw:
            hits = self._vector.search(ent["name"], top_k=1)
            if not hits:
                log.info(f"向量检索未命中实体: {ent['name']}")
                continue
            best = hits[0]
            er = EntityReport(
                name=ent["name"],
                entity_type=_COLLECTION_TO_LABEL.get(best.collection, best.collection),
                entity_id=best.id,
                score=best.score,
            )
            # Step 3：KG 图遍历
            er.kg_neighbors = self._collect_kg(best.id, er.entity_type)
            # Step 4：银层全量数据
            silver_type = _COLLECTION_TO_SILVER.get(best.collection)
            if silver_type:
                er.silver_data = self._collect_silver(silver_type, best.id, ent["name"])
            result.entities.append(er)

        if not result.entities:
            result.error = "在知识图谱中未找到相关实体"
        else:
            # Step 5：生成 Word
            from app.export.exporter import export_report
            result.word_path = export_report(result)

            # 将本次实体写回 session_ctx
            if session_ctx is not None:
                from app.memory.extractor import update_from_report
                update_from_report(session_ctx, result)
                session_ctx.add_turn(
                    question=question,
                    strategy_used="report",
                    entity_names=[er.name for er in result.entities],
                )

        result.duration_ms = int((time.monotonic() - t0) * 1000)
        return result

    # ── 内部方法 ─────────────────────────────────────────────────────

    async def _extract_entities(self, question: str) -> list[dict]:
        messages = [
            {"role": "system", "content": _EXTRACT_SYSTEM},
            {"role": "user",   "content": question},
        ]
        raw = await self._llm.chat(messages)
        try:
            text = raw.text.strip()
            m = re.search(r"\{.*\}", text, re.DOTALL)
            return json.loads(m.group() if m else text).get("entities", [])
        except Exception as e:
            log.warning(f"实体提取解析失败: {e}，原始输出: {raw.text[:200]}")
            return []

    def _collect_kg(self, entity_id: str, entity_type: str) -> dict[str, list[dict]]:
        """图遍历，返回 {关系名称: [邻居节点属性]}。"""
        try:
            results = self._graph.expand(entity_id, entity_type)
            return {
                gr.path_name: [n.props for n in gr.neighbors]
                for gr in results if gr.neighbors
            }
        except Exception as e:
            log.warning(f"KG 图遍历失败 ({entity_type}/{entity_id}): {e}")
            return {}

    def _collect_silver(
        self,
        entity_type: str,
        link_value:  str,
        name_value:  str,
    ) -> dict[str, list[dict]]:
        """银层全量查询，返回 {GROUP名称: [行]}，过滤空结果和错误。"""
        ext = self._silver._extensions.get(entity_type)
        if not ext:
            return {}
        all_rows = self._silver.execute_groups(
            entity_type, link_value, name_value, ext.groups
        )
        return {
            k: v for k, v in all_rows.items()
            if v and "_error" not in v[0]
        }
