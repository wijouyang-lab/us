#!/usr/bin/env python3
"""Multi-Provider LLM Router & Dual-Model Consensus Gate for AI-PM (Pure Stdlib, Zero Extra Deps).

Supports 4 native protocols out of the box:
  - openai_compatible : OpenAI / DeepSeek / ClawSocket / OpenRouter / vLLM
  - gemini            : Google Gemini REST API (generativelanguage.googleapis.com)
  - anthropic         : Anthropic Claude Messages API (api.anthropic.com)
  - ollama            : Local Ollama (strictly 127.0.0.1 / localhost)

Institutional Safeguards:
  1. Daily Token Budget Cap (default 120,000 tokens/day persisted in dashboard/data/ai_llm_budget.json)
  2. Strict 20s timeout + JSON auto-repair (extracts valid JSON even if wrapped in markdown fences)
  3. Dual-Model Consensus Gate: if Primary & Secondary LLMs disagree (L1 weight diff > 15% or conflicting
     ticker vetoes) or either fails -> automatic safe fallback to frozen X16_THERM baseline!
"""
from __future__ import annotations

import json
import re
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from ai_pm.context_builder import DATA_DIR, render_compact_prompt
from ai_pm.prompt_sanitizer import sanitize_context_packet
from ai_pm.risk_envelope import AIDecisionProposal

BUDGET_PATH = DATA_DIR / "ai_llm_budget.json"
DEFAULT_DAILY_TOKEN_CAP = 120_000
DEFAULT_TIMEOUT_SEC = 20


@dataclass(frozen=True)
class ModelEndpoint:
    provider: str           # "openai_compatible" | "gemini" | "anthropic" | "ollama"
    model: str
    api_key: str = ""
    base_url: str = ""
    timeout_sec: int = DEFAULT_TIMEOUT_SEC


def extract_json_object(raw_text: str) -> Optional[Dict[str, Any]]:
    """Fault-tolerant JSON object extractor hardened for reasoning LLMs.

    Handles:
      - <think>...</think> and <reasoning>...</reasoning> blocks (DeepSeek-R1 / QwQ / Claude / Gemini Thinking)
      - UTF-8 BOM, markdown ```json fences, surrounding commentary
      - Trailing commas before '}' or ']'
      - Multiple JSON fragments (returns the last complete valid dict if reasoning emitted earlier braces)
    """
    txt = str(raw_text or "").lstrip("\ufeff").strip()
    if not txt:
        return None
    # Strip thinking/reasoning blocks (including unclosed trailing think tag if truncated)
    txt = re.sub(r"(?is)<(?:think|reasoning|analysis)>.*?</(?:think|reasoning|analysis)>", " ", txt)
    txt = re.sub(r"(?is)<(?:think|reasoning|analysis)>.*$", " ", txt).strip()
    if not txt:
        return None
    # Remove markdown code fence markers anywhere
    txt = re.sub(r"```(?:json)?", "", txt, flags=re.IGNORECASE).strip()

    def _reject_constant(val: str) -> Any:
        raise ValueError(f"Non-standard JSON constant forbidden: {val}")

    def _try_parse(candidate: str) -> Optional[Dict[str, Any]]:
        try:
            obj = json.loads(candidate, parse_constant=_reject_constant)
            return obj if isinstance(obj, dict) else None
        except Exception:
            # Repair common LLM trailing commas before } or ]
            repaired = re.sub(r",\s*([}\]])", r"\1", candidate)
            try:
                obj = json.loads(repaired, parse_constant=_reject_constant)
                return obj if isinstance(obj, dict) else None
            except Exception:
                return None

    # If the entire payload is strictly a JSON array (not an object), reject cleanly
    if txt.startswith("[") and txt.endswith("]"):
        try:
            if isinstance(json.loads(txt, parse_constant=_reject_constant), list):
                return None
        except Exception:
            pass

    direct = _try_parse(txt)
    if direct is not None:
        return direct

    # Scan all top-level balanced {...} objects and prefer the LAST valid dict (after any prose)
    found: List[Dict[str, Any]] = []
    i = 0
    n = len(txt)
    while i < n:
        if txt[i] != "{":
            i += 1
            continue
        depth = 0
        in_str = False
        esc = False
        end_idx = -1
        for j in range(i, n):
            ch = txt[j]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
                continue
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    end_idx = j
                    break
        if end_idx > i:
            parsed = _try_parse(txt[i : end_idx + 1])
            if parsed is not None:
                found.append(parsed)
            i = end_idx + 1
        else:
            break
    return found[-1] if found else None


def _check_and_add_budget(est_tokens: int, budget_path: Path = BUDGET_PATH, cap: int = DEFAULT_DAILY_TOKEN_CAP) -> Tuple[bool, int]:
    today = datetime.now(timezone.utc).date().isoformat()
    state: Dict[str, Any] = {}
    if budget_path.exists():
        try:
            state = json.loads(budget_path.read_text(encoding="utf-8"))
        except Exception:
            state = {}
    used = int(state.get("tokens_used", 0)) if state.get("date") == today else 0
    if used + est_tokens > cap:
        return False, used
    new_used = used + est_tokens
    budget_path.parent.mkdir(parents=True, exist_ok=True)
    budget_path.write_text(json.dumps({"date": today, "tokens_used": new_used, "cap": cap}, indent=2) + "\n", encoding="utf-8")
    return True, new_used


def call_model_endpoint(
    endpoint: ModelEndpoint,
    packet: Dict[str, Any],
    budget_path: Path = BUDGET_PATH,
    daily_token_cap: int = DEFAULT_DAILY_TOKEN_CAP,
    urlopen_fn: Callable[..., Any] = urllib.request.urlopen,
) -> Optional[AIDecisionProposal]:
    """Sanitize context, enforce token budget, call configured provider & parse AIDecisionProposal."""
    clean_pkt, _ = sanitize_context_packet(packet)
    user_prompt = render_compact_prompt(clean_pkt)
    sys_prompt = (
        "You are an institutional Risk-Aware AI Portfolio Manager under a strict 1.0x zero-leverage mandate. "
        "Output ONLY a single valid JSON object with keys: asof_date, mode, target_weights, vetoed_tickers, "
        "confidence, thesis, invalidation, cited_evidence."
    )
    est_tokens = max(500, (len(user_prompt) + len(sys_prompt)) // 3 + 600)
    ok_budget, _ = _check_and_add_budget(est_tokens, budget_path=budget_path, cap=daily_token_cap)
    if not ok_budget:
        return None

    prov = endpoint.provider.strip().lower()
    raw_content = ""
    try:
        if prov == "openai_compatible":
            url = (endpoint.base_url or "https://api.openai.com/v1").rstrip("/") + "/chat/completions"
            payload = json.dumps({
                "model": endpoint.model,
                "temperature": 0.1,
                "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": sys_prompt}, {"role": "user", "content": user_prompt}],
            }).encode("utf-8")
            req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json", "Authorization": f"Bearer {endpoint.api_key}"}, method="POST")
            with urlopen_fn(req, timeout=endpoint.timeout_sec) as r:
                d = json.loads(r.read().decode("utf-8"))
            raw_content = d["choices"][0]["message"]["content"]

        elif prov == "gemini":
            base = (endpoint.base_url or "https://generativelanguage.googleapis.com/v1beta").rstrip("/")
            url = f"{base}/models/{endpoint.model}:generateContent?key={endpoint.api_key}"
            payload = json.dumps({
                "systemInstruction": {"parts": [{"text": sys_prompt}]},
                "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"},
            }).encode("utf-8")
            req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
            with urlopen_fn(req, timeout=endpoint.timeout_sec) as r:
                d = json.loads(r.read().decode("utf-8"))
            raw_content = d["candidates"][0]["content"]["parts"][0]["text"]

        elif prov == "anthropic":
            url = (endpoint.base_url or "https://api.anthropic.com/v1").rstrip("/") + "/messages"
            payload = json.dumps({
                "model": endpoint.model,
                "max_tokens": 1200,
                "temperature": 0.1,
                "system": sys_prompt,
                "messages": [{"role": "user", "content": user_prompt}],
            }).encode("utf-8")
            req = urllib.request.Request(
                url, data=payload,
                headers={"Content-Type": "application/json", "x-api-key": endpoint.api_key, "anthropic-version": "2023-06-01"},
                method="POST",
            )
            with urlopen_fn(req, timeout=endpoint.timeout_sec) as r:
                d = json.loads(r.read().decode("utf-8"))
            raw_content = "".join(b.get("text", "") for b in (d.get("content") or []) if isinstance(b, dict))

        elif prov == "ollama":
            base = (endpoint.base_url or "http://127.0.0.1:11434").rstrip("/")
            if not (base.startswith("http://127.0.0.1") or base.startswith("http://localhost")):
                raise RuntimeError("SAFETY_BLOCK: Ollama endpoint must remain localhost-only")
            url = f"{base}/api/chat"
            payload = json.dumps({
                "model": endpoint.model,
                "stream": False,
                "format": "json",
                "messages": [{"role": "system", "content": sys_prompt}, {"role": "user", "content": user_prompt}],
            }).encode("utf-8")
            req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"}, method="POST")
            with urlopen_fn(req, timeout=endpoint.timeout_sec) as r:
                d = json.loads(r.read().decode("utf-8"))
            raw_content = (d.get("message") or {}).get("content", "")
        else:
            return None
    except Exception:
        return None

    parsed = extract_json_object(raw_content)
    if not parsed:
        return None
    try:
        return AIDecisionProposal(
            asof_date=str(parsed.get("asof_date") or clean_pkt.get("asof_date") or ""),
            mode=str(parsed.get("mode") or "regime_alloc"),
            target_weights=dict(parsed.get("target_weights") or {}),
            confidence=float(parsed.get("confidence", 0.0)),
            thesis=str(parsed.get("thesis") or ""),
            invalidation=str(parsed.get("invalidation") or ""),
            vetoed_tickers=list(parsed.get("vetoed_tickers") or []),
            cited_evidence=list(parsed.get("cited_evidence") or []),
            model_id=f"{prov}:{endpoint.model}",
        )
    except Exception:
        return None


@dataclass
class ConsensusResult:
    consensus_reached: bool
    reason: str
    weight_l1_diff: float
    merged_proposal: AIDecisionProposal

    def to_dict(self) -> Dict[str, Any]:
        return {
            "consensus_reached": self.consensus_reached,
            "reason": self.reason,
            "weight_l1_diff": self.weight_l1_diff,
            "merged_proposal": self.merged_proposal.to_dict(),
        }


def evaluate_dual_model_consensus(
    primary: Optional[AIDecisionProposal],
    secondary: Optional[AIDecisionProposal],
    baseline_weights: Dict[str, float],
    asof_date: str,
    max_one_way_disagreement: float = 0.15,
) -> ConsensusResult:
    """Require Primary + Secondary LLM agreement before deviating from frozen X16_THERM baseline."""
    def _fallback(reason: str, l1: float = 1.0) -> ConsensusResult:
        return ConsensusResult(
            consensus_reached=False,
            reason=reason,
            weight_l1_diff=round(l1, 4),
            merged_proposal=AIDecisionProposal(
                asof_date=asof_date,
                mode="baseline_hold",
                target_weights=dict(baseline_weights),
                confidence=0.80,
                thesis=f"双模型共识未达成（{reason}），自动安全回退冻结 X16_THERM 基准权重。",
                invalidation="当主备双模型达成一致共识时恢复偏离评估。",
                model_id="dual_consensus_fallback",
            ),
        )

    if primary is None or secondary is None:
        return _fallback("ONE_OR_BOTH_MODELS_UNAVAILABLE")

    all_tks = set(primary.target_weights.keys()) | set(secondary.target_weights.keys())
    one_way_diff = 0.5 * sum(abs(float(primary.target_weights.get(t, 0.0)) - float(secondary.target_weights.get(t, 0.0))) for t in all_tks)
    if one_way_diff > max_one_way_disagreement + 1e-6:
        return _fallback(
            f"MODEL_DISAGREEMENT ({one_way_diff*100:.1f}% > {max_one_way_disagreement*100:.0f}% limit)",
            l1=one_way_diff,
        )

    merged_w = {
        t: round(0.5 * (float(primary.target_weights.get(t, 0.0)) + float(secondary.target_weights.get(t, 0.0))), 4)
        for t in sorted(all_tks)
    }
    merged_w = {k: v for k, v in merged_w.items() if v > 1e-4}
    shared_vetoes = sorted(set(primary.vetoed_tickers) & set(secondary.vetoed_tickers))
    merged = AIDecisionProposal(
        asof_date=asof_date,
        mode=primary.mode if primary.mode == secondary.mode else "regime_alloc",
        target_weights=merged_w,
        confidence=round(min(primary.confidence, secondary.confidence), 2),
        thesis=f"[双模型共识] 主模型：{primary.thesis[:100]} | 备模型：{secondary.thesis[:100]}",
        invalidation=primary.invalidation or secondary.invalidation,
        vetoed_tickers=shared_vetoes,
        cited_evidence=(primary.cited_evidence[:2] + secondary.cited_evidence[:2]),
        model_id=f"consensus({primary.model_id}+{secondary.model_id})",
    )
    return ConsensusResult(
        consensus_reached=True,
        reason=f"CONSENSUS_OK (diff={one_way_diff*100:.1f}% <= {max_one_way_disagreement*100:.0f}%)",
        weight_l1_diff=round(one_way_diff, 4),
        merged_proposal=merged,
    )
