"""
指代消解：检测问题中的代词/指代词，调用 LLM 将其替换为具体实体名。

设计原则：
- 先用触发词表快速判断，不命中直接跳过（节省 LLM 调用）
- 命中时做一次轻量 LLM 调用，只传实体列表 + 用户问题
- LLM 无需改写时原样返回问题，保证幂等
"""
from __future__ import annotations

import logging

from app.memory.session import SessionContext
from app.llm.base import BaseLLMProvider

log = logging.getLogger(__name__)

# 触发词：出现这些词时才做指代消解
COREFERENCE_TRIGGERS = {
    "它", "这个", "该", "此", "这种", "这款", "上述",
    "上面提到的", "刚才说的", "这个药", "这个靶点", "这个疾病",
    "上面那个", "前面那个", "之前说的", "同一个",
    "再查一次", "换成", "同样的查询", "也查一下",
}

_RESOLVE_SYSTEM = """你是一个指代消解助手。根据会话中已出现的实体列表，将用户问题中的代词或指代词替换为具体实体名称。

规则：
- 若问题中有明确代词（它/这个/该/此/上述等），替换为最合适的实体名
- 若无需改写（问题已足够明确），原样返回问题文本
- 只返回改写后的问题文本，不要任何解释或其他内容
"""


def needs_resolution(question: str) -> bool:
    """快速判断问题是否含指代词，不含则跳过 LLM 调用。"""
    return any(trigger in question for trigger in COREFERENCE_TRIGGERS)


async def resolve(
    question: str,
    ctx:      SessionContext,
    llm:      BaseLLMProvider,
) -> str:
    """
    若问题含指代词且 ctx 有历史实体，调用 LLM 做改写。
    否则直接返回原问题。
    """
    if not needs_resolution(question):
        return question

    recent = ctx.get_recent_entities(5)
    if not recent:
        return question

    entity_text = ctx.to_context_text(5)
    messages = [
        {"role": "system", "content": _RESOLVE_SYSTEM},
        {"role": "user",   "content": f"{entity_text}\n\n用户问题：{question}"},
    ]

    try:
        resp = await llm.chat(messages)
        resolved = resp.text.strip()
        if resolved and resolved != question:
            log.info(f"指代消解: '{question}' → '{resolved}'")
        return resolved or question
    except Exception as e:
        log.warning(f"指代消解失败，使用原问题: {e}")
        return question
