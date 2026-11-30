"""Unified AI router: DeepSeek official API only (deepseek-flash)."""
from __future__ import annotations

import os

from ai_provider import (MODEL_ID, MODEL_VERSION, generate_text, generate_json,
                         extract_json_object, DeepSeekClient)

GPT_MODEL = os.getenv("GPT_MODEL", MODEL_ID)
CLAUDE_AUDIT_MODEL = os.getenv("CLAUDE_AUDIT_MODEL", MODEL_ID)


def _available() -> bool:
    return bool(os.getenv("DEEPSEEK_API_KEY"))


def gpt_native_available() -> bool:
    return _available()


def claude_available() -> bool:
    return _available()


def gpt_generate_text(prompt=None, *, model=None, max_tokens=None, system=None, **kwargs):
    model = model or GPT_MODEL
    if model != MODEL_ID:
        raise RuntimeError(f"模型锁定失败：只允许 {MODEL_ID}")
    return generate_text(prompt or "", model=MODEL_ID, max_tokens=max_tokens or 2000, system=system)


def claude_generate_text(prompt=None, *, model=None, max_tokens=None, system=None, **kwargs):
    model = model or CLAUDE_AUDIT_MODEL
    if model != MODEL_ID:
        raise RuntimeError(f"模型锁定失败：只允许 {MODEL_ID}")
    return generate_text(prompt or "", model=MODEL_ID, max_tokens=max_tokens or 1800, system=system)


def gpt_generate_json(prompt, *, required_keys=None, max_tokens=2000, **kwargs):
    return generate_json(prompt, model=MODEL_ID, max_tokens=max_tokens, required_keys=required_keys)


__all__ = ["GPT_MODEL", "CLAUDE_AUDIT_MODEL", "MODEL_ID", "MODEL_VERSION",
           "gpt_generate_text", "claude_generate_text", "gpt_generate_json",
           "extract_json_object", "gpt_native_available", "claude_available", "DeepSeekClient"]
