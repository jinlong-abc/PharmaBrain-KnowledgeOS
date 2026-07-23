"""
LLM 提供商基类。所有提供商实现此接口。
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class LLMConfig:
    provider: str
    api_key: str
    model: str
    base_url: str | None = None
    temperature: float = 0.2
    max_tokens: int = 4096


@dataclass
class LLMResponse:
    text: str
    tokens_in: int = 0
    tokens_out: int = 0


class BaseLLMProvider(ABC):

    def __init__(self, config: LLMConfig):
        self.config = config

    @abstractmethod
    async def chat(self, messages: list[dict]) -> LLMResponse:
        """
        messages: [{"role": "system"|"user"|"assistant", "content": "..."}]
        返回：LLMResponse（含文本和 token 计数）
        """

    async def complete(self, prompt: str) -> LLMResponse:
        """单轮 prompt 快捷方式。"""
        return await self.chat([{"role": "user", "content": prompt}])
