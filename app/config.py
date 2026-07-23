"""
配置加载器：读取 config.yaml，展开 ${ENV_VAR} 占位符。
"""
from __future__ import annotations

import os
import re
from functools import lru_cache
from pathlib import Path

import yaml

_CONFIG_PATH = Path(__file__).parent / "config.yaml"
_ENV_PATTERN = re.compile(r"\$\{(\w+)\}")


def _expand_env(value: str) -> str:
    """将 ${VAR} 替换为环境变量值，找不到时返回空字符串。"""
    return _ENV_PATTERN.sub(lambda m: os.environ.get(m.group(1), ""), value)


def _expand_all(obj):
    if isinstance(obj, dict):
        return {k: _expand_all(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_expand_all(v) for v in obj]
    if isinstance(obj, str):
        return _expand_env(obj)
    return obj


@lru_cache(maxsize=1)
def get_config() -> dict:
    raw = yaml.safe_load(_CONFIG_PATH.read_text(encoding="utf-8"))
    return _expand_all(raw)


def get_llm_config(provider: str | None = None) -> dict:
    cfg = get_config()
    p = provider or cfg["llm"]["default_provider"]
    return {"provider": p, **cfg["llm"]["providers"][p]}
