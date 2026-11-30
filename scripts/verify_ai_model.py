#!/usr/bin/env python3
"""Safe official-DeepSeek verification. No production cache, no push."""
import json, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ai_provider import DeepSeekClient, MODEL_ID, MODEL_VERSION

if not os.environ.get("DEEPSEEK_API_KEY"):
    print(json.dumps({"status": "BLOCKED", "reason": "DEEPSEEK_API_KEY missing",
                      "requested_model": MODEL_ID, "model_version": MODEL_VERSION}, ensure_ascii=False))
    raise SystemExit(2)
client = DeepSeekClient()
r = client.messages.create(model=MODEL_ID, max_tokens=200,
    messages=[{"role": "user", "content": "Return exactly: {\"ok\":true}"}])
print(json.dumps({"requested_model": MODEL_ID, "actual_model": client.last_upstream_model or "UNKNOWN",
                  "text_present": bool(r.output_text), "model_version": MODEL_VERSION}, ensure_ascii=False))
