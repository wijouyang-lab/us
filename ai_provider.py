"""DeepSeek official API provider. The only permitted AI model is deepseek-flash."""
from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

API_URL = "https://api.deepseek.com/chat/completions"
MODEL_ID = "deepseek-flash"
MODEL_VERSION = "DeepSeek-V4.1-Flash-1017"
API_KEY_ENV = "DEEPSEEK_API_KEY"
_MODEL_USAGE: dict[str, dict] = {}
_CURRENT_CONTEXT = None


def set_context(context: str) -> None:
    global _CURRENT_CONTEXT
    _CURRENT_CONTEXT = context


def record_ai_usage(context: str, *, actual_model, requested_model, protocol="chat", success=True, error=None) -> None:
    _MODEL_USAGE[context or "unknown"] = {
        "model": actual_model or "UNKNOWN",
        "requested": requested_model or MODEL_ID,
        "provider_upstream_model": actual_model or "UNKNOWN",
        "protocol": protocol,
        "success": bool(success),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "error": error,
    }


def record_model_usage(context, model, requested, fallback=False):
    record_ai_usage(context, actual_model=model, requested_model=requested, success=True)


def write_model_usage(data_dir, context: str) -> None:
    rec = _MODEL_USAGE.get(context)
    if not rec:
        return
    path = Path(data_dir) / "dashboard" / "data" / "model_usage.json"
    existing = {}
    if path.exists():
        try:
            existing = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            existing = {}
    existing[context] = rec
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(existing, ensure_ascii=False, indent=2), encoding="utf-8")


def get_model_usage() -> dict:
    return dict(_MODEL_USAGE)


class _Response:
    def __init__(self, text: str, model: str, finish_reason: str | None = None, raw=None):
        self.output_text = text or ""
        self.content = []
        self.model = model or "UNKNOWN"
        self.finish_reason = finish_reason
        self.raw = raw


class _Stream:
    def __init__(self, client, kwargs):
        self.client = client
        self.kwargs = kwargs
        self.text_stream: list[str] = []

    def __enter__(self):
        text = self.client._generate(**self.kwargs)
        self.text_stream = [text]
        return self

    def __exit__(self, *exc):
        return False


class _Messages:
    def __init__(self, client):
        self.client = client

    def create(self, **kwargs):
        return self.client._response(**kwargs)

    def stream(self, **kwargs):
        return _Stream(self.client, kwargs)


class DeepSeekClient:
    def __init__(self, api_key=None, base_url=None, timeout=120, retries=2, **_):
        self.api_key = api_key or os.environ.get(API_KEY_ENV)
        self.base_url = "https://api.deepseek.com"
        self.timeout = int(timeout)
        self.retries = max(1, int(retries))
        self.messages = _Messages(self)
        self.available_models = [MODEL_ID]
        self.last_model_used = MODEL_ID
        self.last_upstream_model = None
        self.last_protocol = None
        self.last_model_fallback = False

    def preflight(self, model=MODEL_ID):
        ok = self._clean(model) == MODEL_ID and bool(self.api_key)
        return {"requested": model, "exact_available": ok, "matched": MODEL_ID if ok else None,
                "available_count": 1, "available_preview": [MODEL_ID]}

    def live_probe(self, model=MODEL_ID):
        if not self.api_key:
            return {"ok": False, "error": "DEEPSEEK_API_KEY missing"}
        try:
            r = self.messages.create(model=MODEL_ID, max_tokens=4,
                                     messages=[{"role": "user", "content": "Reply OK"}])
            return {"ok": bool(r.output_text), "model": r.model, "protocol": "chat"}
        except Exception as exc:
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}

    @staticmethod
    def _clean(model):
        return str(model or "").strip()

    def _response(self, model=MODEL_ID, **kwargs):
        text = self._generate(model=model, **kwargs)
        return _Response(text, self.last_upstream_model or "UNKNOWN")

    def _generate(self, model=MODEL_ID, messages=None, max_tokens=None, **kwargs):
        if not self.api_key:
            raise RuntimeError("DEEPSEEK_API_KEY 未配置，AI 调用停止")
        if self._clean(model) != MODEL_ID:
            raise RuntimeError(f"模型锁定失败：只允许 {MODEL_ID}，收到 {model}")
        payload = {"model": MODEL_ID, "messages": messages or [], "temperature": 0.2}
        if max_tokens:
            payload["max_tokens"] = int(max_tokens)
        last = None
        for attempt in range(1, self.retries + 1):
            try:
                resp = requests.post(API_URL, headers={"Authorization": f"Bearer {self.api_key}",
                                      "Content-Type": "application/json"}, json=payload,
                                     timeout=(10, self.timeout))
                if resp.status_code in {429, 500, 502, 503, 504} and attempt < self.retries:
                    time.sleep(2 ** (attempt - 1))
                    continue
                if not resp.ok:
                    raise RuntimeError(f"DeepSeek HTTP {resp.status_code}: {resp.text[:800]}")
                data = resp.json()
                self.last_upstream_model = data.get("model") or "UNKNOWN"
                self.last_model_used = self.last_upstream_model
                self.last_protocol = "chat"
                choice = (data.get("choices") or [{}])[0]
                text = (choice.get("message") or {}).get("content") or ""
                if not str(text).strip():
                    raise RuntimeError("DeepSeek 返回空内容")
                if choice.get("finish_reason") == "length":
                    raise RuntimeError("DeepSeek 输出被截断（finish_reason=length）")
                record_ai_usage(_CURRENT_CONTEXT or "unknown", actual_model=self.last_upstream_model,
                                requested_model=MODEL_ID, protocol="chat", success=True)
                return str(text).strip()
            except Exception as exc:
                last = exc
                record_ai_usage(_CURRENT_CONTEXT or "unknown", actual_model="UNKNOWN",
                                requested_model=MODEL_ID, protocol="chat", success=False,
                                error=f"{type(exc).__name__}: {exc}")
                if attempt >= self.retries:
                    break
        raise RuntimeError(f"DeepSeek 调用失败（模型={MODEL_ID}，未切换模型）：{type(last).__name__}: {last}")


def _client():
    return DeepSeekClient()


def generate_text(prompt: str, *, model=MODEL_ID, max_tokens=2000, system=None) -> str:
    messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
    return _client()._generate(model=model, messages=messages, max_tokens=max_tokens)


def extract_json_object(text: str):
    if not text:
        return None
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except Exception:
        return None


def generate_json(prompt: str, *, model=MODEL_ID, max_tokens=2000, required_keys=None) -> dict:
    obj = extract_json_object(generate_text(prompt, model=model, max_tokens=max_tokens))
    if not isinstance(obj, dict):
        raise ValueError("AI JSON 解析失败")
    missing = [k for k in (required_keys or []) if k not in obj]
    if missing:
        raise ValueError(f"AI JSON 缺少字段: {missing}")
    return obj


def validate_response(text: str, required_keys=None) -> dict:
    if not str(text or "").strip():
        return {"ok": False, "error": "empty"}
    if required_keys:
        obj = extract_json_object(text)
        if not isinstance(obj, dict):
            return {"ok": False, "error": "invalid_json"}
        missing = [k for k in required_keys if k not in obj]
        if missing:
            return {"ok": False, "error": f"missing:{missing}"}
    return {"ok": True, "error": None}
