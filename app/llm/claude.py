"""
Claude (Anthropic) 提供商。
"""
from __future__ import annotations

import anthropic

from .base import BaseLLMProvider, LLMConfig, LLMResponse


class ClaudeProvider(BaseLLMProvider):

    def __init__(self, config: LLMConfig):
        super().__init__(config)

    async def chat(self, messages: list[dict]) -> LLMResponse:
        system = ""
        user_messages = []
        for m in messages:
            if m["role"] == "system":
                system = m["content"]
            else:
                user_messages.append(m)

        kwargs: dict = dict(
            model=self.config.model,
            max_tokens=self.config.max_tokens,
            messages=user_messages,
        )
        if system:
            kwargs["system"] = system

        async with anthropic.AsyncAnthropic(api_key=self.config.api_key) as client:
            resp = await client.messages.create(**kwargs)
        return LLMResponse(
            text=resp.content[0].text,
            tokens_in=resp.usage.input_tokens,
            tokens_out=resp.usage.output_tokens,
        )
