"""
OpenAI 兼容接口提供商（DeepSeek、Qwen、ChatGPT 均使用此实现）。

DeepSeek 和 Qwen 都兼容 OpenAI SDK，只需切换 base_url 和 api_key。
"""
from __future__ import annotations

from openai import AsyncOpenAI

from .base import BaseLLMProvider, LLMConfig, LLMResponse


class OpenAICompatProvider(BaseLLMProvider):

    def __init__(self, config: LLMConfig):
        super().__init__(config)

    async def chat(self, messages: list[dict]) -> LLMResponse:
        async with AsyncOpenAI(
            api_key=self.config.api_key,
            base_url=self.config.base_url,
        ) as client:
            resp = await client.chat.completions.create(
                model=self.config.model,
                messages=messages,
                temperature=self.config.temperature,
                max_tokens=self.config.max_tokens,
            )
        usage = resp.usage
        return LLMResponse(
            text=resp.choices[0].message.content or "",
            tokens_in=usage.prompt_tokens if usage else 0,
            tokens_out=usage.completion_tokens if usage else 0,
        )
