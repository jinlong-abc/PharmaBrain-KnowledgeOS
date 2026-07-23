"""
SessionContext：会话级短期记忆。

存储当前会话中出现过的生物医学实体，供 Cypher 生成、模板匹配、
指代消解等步骤使用。纯内存，不持久化。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class MentionedEntity:
    """本会话中出现过的一个实体。"""
    name:         str               # 标准名称，如 Trastuzumab deruxtecan
    entity_type:  str               # ADC / Protein / Disease / Compound ...
    entity_id:    str = ""          # KG 节点 ID（向量命中后填充）
    aliases:      list[str] = field(default_factory=list)   # 本会话中出现的别名
    last_turn:    int = 0           # 最后一次被提及的轮次（越大越近）


@dataclass
class TurnSummary:
    """每轮对话的摘要（供日后扩展，当前只记录基本信息）。"""
    turn_id:       int
    question:      str
    strategy_used: str
    entity_names:  list[str] = field(default_factory=list)


class SessionContext:
    """单个用户会话的上下文容器。"""

    def __init__(self, session_id: str):
        self.session_id:   str = session_id
        self.entities:     list[MentionedEntity] = []
        self.turns:        list[TurnSummary] = []
        self.last_active:  datetime = datetime.now()
        self._turn_count:  int = 0

    # ── 实体管理 ──────────────────────────────────────────────────

    def add_entity(
        self,
        name:        str,
        entity_type: str,
        entity_id:   str = "",
        aliases:     Optional[list[str]] = None,
    ) -> None:
        """添加或更新实体。若同名实体已存在则合并别名、更新 ID 和轮次。"""
        self.last_active = datetime.now()
        name = name.strip()
        if not name:
            return

        existing = self._find(name)
        if existing:
            if entity_id and not existing.entity_id:
                existing.entity_id = entity_id
            for a in (aliases or []):
                if a and a not in existing.aliases and a != existing.name:
                    existing.aliases.append(a)
            existing.last_turn = self._turn_count
        else:
            self.entities.append(MentionedEntity(
                name=name,
                entity_type=entity_type,
                entity_id=entity_id,
                aliases=list(aliases or []),
                last_turn=self._turn_count,
            ))

    def get_latest_entity(self) -> Optional[MentionedEntity]:
        """返回最近一次提及的实体，没有则返回 None。"""
        if not self.entities:
            return None
        return max(self.entities, key=lambda e: e.last_turn)

    def get_recent_entities(self, n: int = 5) -> list[MentionedEntity]:
        """返回最近 n 个实体（按提及轮次倒序）。"""
        return sorted(self.entities, key=lambda e: e.last_turn, reverse=True)[:n]

    def add_turn(self, question: str, strategy_used: str, entity_names: list[str]) -> None:
        self._turn_count += 1
        self.last_active = datetime.now()
        self.turns.append(TurnSummary(
            turn_id=self._turn_count,
            question=question,
            strategy_used=strategy_used,
            entity_names=entity_names,
        ))

    # ── 注入 prompt 用的文本 ──────────────────────────────────────

    def to_context_text(self, n: int = 5) -> str:
        """
        生成注入 Cypher/模板 prompt 的实体背景文本。
        格式紧凑，尽量少占 token。
        """
        recent = self.get_recent_entities(n)
        if not recent:
            return ""
        lines = ["[会话实体背景]", "本会话中已出现以下实体（按最近提及排序）："]
        for e in recent:
            alias_str = f"，别名: {', '.join(e.aliases)}" if e.aliases else ""
            id_str = f"，ID: {e.entity_id}" if e.entity_id else ""
            lines.append(f"- {e.name}（{e.entity_type}{id_str}{alias_str}）")
        return "\n".join(lines)

    # ── 内部 ──────────────────────────────────────────────────────

    def _find(self, name: str) -> Optional[MentionedEntity]:
        """按名称或别名查找已存在的实体（大小写不敏感）。"""
        name_lower = name.lower()
        for e in self.entities:
            if e.name.lower() == name_lower:
                return e
            if any(a.lower() == name_lower for a in e.aliases):
                return e
        return None
