"""
LLM 工厂：根据 provider 名称返回对应实例。
"""
from __future__ import annotations

from .base import BaseLLMProvider, LLMConfig
from .openai_compat import OpenAICompatProvider
from .claude import ClaudeProvider

# DeepSeek、Qwen、OpenAI 均使用 OpenAI 兼容接口
_OPENAI_COMPAT_BASES = {
    "deepseek": "https://api.deepseek.com",
    "qwen":     "https://dashscope.aliyuncs.com/compatible-mode/v1",
    "openai":   None,  # 官方地址，不需要指定
}

_DEFAULT_MODELS = {
    "deepseek": "deepseek-chat",
    "qwen":     "qwen-max",
    "openai":   "gpt-4o",
    "claude":   "claude-sonnet-4-6",
}


def create_llm(
    provider: str,
    api_key: str,
    model: str | None = None,
    **kwargs,
) -> BaseLLMProvider:
    """
    provider: "deepseek" | "qwen" | "openai" | "claude"
    model:    不填则使用各 provider 的默认模型
    """
    provider = provider.lower()
    resolved_model = model or _DEFAULT_MODELS.get(provider, "")

    if provider == "claude":
        config = LLMConfig(
            provider=provider,
            api_key=api_key,
            model=resolved_model,
            **kwargs,
        )
        return ClaudeProvider(config)

    if provider in _OPENAI_COMPAT_BASES:
        config = LLMConfig(
            provider=provider,
            api_key=api_key,
            model=resolved_model,
            base_url=_OPENAI_COMPAT_BASES[provider],
            **kwargs,
        )
        return OpenAICompatProvider(config)

    raise ValueError(f"不支持的 LLM 提供商：{provider!r}，可选：deepseek / qwen / openai / claude")
