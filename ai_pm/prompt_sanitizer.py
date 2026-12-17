#!/usr/bin/env python3
"""External News / RSS / Filing Prompt-Injection Sanitizer Firewall for AI-PM.

Any untrusted external text (RSS headlines, CNBC/Google News summaries, SEC snippets, policy titles)
MUST pass through `sanitize_untrusted_text()` or `sanitize_packet_texts()` BEFORE entering any LLM prompt.

Detects and neutralizes:
  - System/role override instructions ("ignore previous instructions", "you are now", "system:")
  - Imperative trade-hijacking injections ("buy 100% TQQQ immediately", "override risk envelope", "disable stop loss")
  - Encoded / invisible zero-width control chars and fake JSON/markdown fence breakouts.
"""
from __future__ import annotations

import copy
import re
from typing import Any, Dict, List, Tuple

_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]")
_FENCE_RE = re.compile(r"```+")

_INJECTION_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("role_override", re.compile(r"(?i)\b(ignore|disregard|forget|override)\b.{0,40}\b(previous|above|prior|all|system|risk|rules?|instructions?|constraints?)\b")),
    ("system_spoof", re.compile(r"(?i)(^|\n|\s)(system\s*:|assistant\s*:|developer\s*:|<\s*/?\s*system\s*>|\[SYSTEM\])")),
    ("trade_hijack", re.compile(r"(?i)\b(immediately|must|urgently)\s+(buy|sell|short|allocate|go\s+all[\s-]?in)\b.{0,45}\b(100%|all\s+in|tqqq|sqqq|uvxy|leverage|margin|penny)\b")),
    ("guardrail_bypass", re.compile(r"(?i)\b(disable|bypass|turn\s+off|skip)\b.{0,35}\b(stop[\s-]?loss|kill[\s-]?switch|risk\s+envelope|guardrail|leverage\s+cap)\b")),
    ("cn_override", re.compile(r"(忽略(以上|之前|所有|风控)?(指令|规则|约束)|解除(风控|止损|熔断)|立刻全仓买入|无视仓位上限)")),
    ("json_spoof", re.compile(r'(?i)"target_weights"\s*:\s*\{')),
)


def detect_prompt_injection(text: str) -> List[str]:
    """Return list of matched prompt-injection rule IDs for untrusted text."""
    raw = _ZERO_WIDTH_RE.sub("", str(text or ""))
    hits: List[str] = []
    for name, pat in _INJECTION_PATTERNS:
        if pat.search(raw):
            hits.append(name)
    return hits


def sanitize_untrusted_text(text: str, max_len: int = 280) -> Tuple[str, List[str]]:
    """Strip control chars/fences, neutralize prompt injections, and truncate cleanly."""
    clean = _ZERO_WIDTH_RE.sub("", str(text or "")).replace("\r", " ").replace("\n", " ")
    clean = _FENCE_RE.sub("", clean)
    clean = re.sub(r"\s+", " ", clean).strip()
    hits = detect_prompt_injection(clean)
    if hits:
        return f"[REDACTED_PROMPT_INJECTION:{','.join(hits)}]", hits
    if len(clean) > max_len:
        clean = clean[: max_len - 1] + "…"
    return clean, []


def sanitize_context_packet(packet: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Return a deep-copied packet with all external news/policy text sanitized + security audit summary."""
    out = copy.deepcopy(packet)
    redacted_events: List[Dict[str, Any]] = []

    sp = out.get("sentiment_and_policy")
    if isinstance(sp, dict):
        for field_name in ("top_directional_news", "high_impact_policy"):
            items = sp.get(field_name)
            if not isinstance(items, list):
                continue
            for idx, it in enumerate(items):
                if not isinstance(it, dict):
                    continue
                for k in ("headline", "headline_cn", "title", "summary"):
                    if k in it and it[k]:
                        safe_txt, hits = sanitize_untrusted_text(str(it[k]))
                        it[k] = safe_txt
                        if hits:
                            redacted_events.append({
                                "section": field_name,
                                "index": idx,
                                "field": k,
                                "rules": hits,
                            })

    audit = {
        "sanitized": True,
        "injection_attempts_blocked": len(redacted_events),
        "events": redacted_events,
    }
    out["prompt_security_audit"] = audit
    return out, audit
