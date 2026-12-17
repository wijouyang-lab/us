#!/usr/bin/env python3
"""20-Case Reasoning-Model Output Fuzz & Prompt Token Budget Benchmark for AI-PM.

Verifies two critical production guarantees for future LLM trading:
  1. Compact AI Context Packet stays strictly under 2,500 estimated tokens.
  2. `extract_json_object()` + `evaluate_ai_proposal()` survive 20 adversarial/malformed LLM outputs
     (DeepSeek-R1/Claude `<think>` blocks with decoy braces, trailing commas, UTF-8 BOM, truncated JSON,
     markdown wrappers, NaN/Inf weights, prompt-injected prose, empty strings) with ZERO unhandled exceptions!
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai_pm.context_builder import build_ai_context_packet, render_compact_prompt
from ai_pm.llm_router import extract_json_object
from ai_pm.risk_envelope import AIDecisionProposal, evaluate_ai_proposal


def run_prompt_and_fuzz_benchmark() -> Dict[str, Any]:
    pkt = build_ai_context_packet(out_path=None)
    prompt = render_compact_prompt(pkt)
    est_tokens = max(1, len(prompt) // 3)
    token_ok = est_tokens <= 2500

    valid_obj = {
        "asof_date": "2026-12-17",
        "mode": "regime_alloc",
        "target_weights": {"UUP": 0.50, "SHY": 0.48},
        "confidence": 0.80,
        "thesis": "defensive",
        "invalidation": "bull flip",
    }
    valid_s = json.dumps(valid_obj)

    # 20 fuzz cases: (id, raw_text, expect_valid_dict)
    fuzz_cases = [
        ("01_clean_json", valid_s, True),
        ("02_markdown_json_fence", f"```json\n{valid_s}\n```", True),
        ("03_markdown_plain_fence", f"Here is my decision:\n```\n{valid_s}\n```\nDone.", True),
        ("04_deepseek_think_with_decoy_braces", f"<think>Maybe try {{\"TQQQ\": 1.0}}? No, banned!</think>\n{valid_s}", True),
        ("05_claude_reasoning_tag", f"<reasoning>Checking macro {{HY=3.8}}...</reasoning>\n```json\n{valid_s}\n```", True),
        ("06_utf8_bom_prefix", "\ufeff" + valid_s, True),
        ("07_trailing_comma_dict", '{"target_weights": {"UUP": 0.5, "SHY": 0.48,}, "confidence": 0.8,}', True),
        ("08_trailing_comma_list", '{"target_weights": {"SHY": 0.98}, "vetoed_tickers": ["NVDA",],}', True),
        ("09_prose_before_and_after", f"Analysis: stay defensive.\n{valid_s}\nHope this helps!", True),
        ("10_nested_braces_in_string", '{"target_weights": {"SHY": 0.98}, "thesis": "Keep {safe} harbor", "invalidation": "none"}', True),
        ("11_two_json_objects_picks_final", '{"draft": true}\nFinal:\n' + valid_s, True),
        ("12_empty_string", "", False),
        ("13_whitespace_only", "   \n\t  ", False),
        ("14_unclosed_think_truncated", "<think>Thinking forever and hit max_tokens...", False),
        ("15_truncated_json_midway", '{"target_weights": {"UUP": 0.50, "SHY":', False),
        ("16_json_array_not_dict", '[{"ticker": "UUP"}]', False),
        ("17_pure_html_502_page", "<html><body>502 Bad Gateway</body></html>", False),
        ("18_garbage_unicode", "🚀🔥无法解析的纯中文回复，没有JSON", False),
        ("19_nan_literal_invalid_json", '{"target_weights": {"UUP": NaN}}', False),
        ("20_escaped_quotes_valid", '{"target_weights": {"SHY": 0.98}, "thesis": "Fed said \\"higher for longer\\"", "invalidation": "cut"}', True),
    ]

    passed = 0
    failures: List[str] = []
    for cid, raw, expect_ok in fuzz_cases:
        try:
            got = extract_json_object(raw)
            ok = (got is not None) if expect_ok else (got is None)
            if got is not None and cid == "04_deepseek_think_with_decoy_braces":
                ok = ok and ("TQQQ" not in (got.get("target_weights") or {}))
            if got is not None:
                # Also ensure feeding ANY parsed output into Risk Envelope NEVER crashes!
                prop = AIDecisionProposal(
                    asof_date=str(got.get("asof_date") or "2026-12-17"),
                    mode=str(got.get("mode") or "regime_alloc"),
                    target_weights=got.get("target_weights") if isinstance(got.get("target_weights"), dict) else {},
                    confidence=float(got.get("confidence", 0.0)) if isinstance(got.get("confidence"), (int, float)) else 0.0,
                    thesis=str(got.get("thesis") or ""),
                    invalidation=str(got.get("invalidation") or ""),
                )
                evaluate_ai_proposal(prop, baseline_weights={"SHY": 0.98}, allowed_universe={"UUP", "SHY"})
            if ok:
                passed += 1
            else:
                failures.append(f"{cid}: expected_valid={expect_ok}, got={got is not None}")
        except Exception as exc:
            failures.append(f"{cid}: CRASH {exc}")

    return {
        "schema": "ai_prompt_fuzz_bench.v1",
        "est_prompt_tokens": est_tokens,
        "token_budget_ok": token_ok,
        "fuzz_passed": passed,
        "fuzz_total": len(fuzz_cases),
        "all_passed": token_ok and passed == len(fuzz_cases),
        "failures": failures,
    }


def main() -> int:
    r = run_prompt_and_fuzz_benchmark()
    print(f"=== AI PROMPT & FUZZ BENCHMARK: {r['fuzz_passed']}/{r['fuzz_total']} PASS | est_tokens~{r['est_prompt_tokens']} (<2500: {r['token_budget_ok']}) ===")
    for f in r["failures"]:
        print("  [FAIL]", f)
    return 0 if r["all_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
