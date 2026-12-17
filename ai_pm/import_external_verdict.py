#!/usr/bin/env python3
"""Zero-API-Cost External Web-Chat AI Verdict Importer & Arena Enroller.

Closes the $0-API-spend loop with ai_desk.html:
  1. Copy today's ~400-token sanitized prompt from ai_desk.html.
  2. Paste into Gemini / Claude / DeepSeek / ChatGPT web chat ($0 API fee).
  3. Feed the raw reply (even with <think> blocks or markdown fences) into this CLI:
       python ai_pm/import_external_verdict.py --contestant GEMINI_WEB --text '{...}'
     or:
       python ai_pm/import_external_verdict.py --contestant CLAUDE_WEB --file reply.txt
  4. Deterministically audits all 10 hard Risk Envelope rules against today's
     sanitized ai_context_packet.json, prints exact weight diffs vs frozen X16_THERM,
     and optionally enrolls/scores the model on the $50,000 Multi-Model Shadow Arena!

Strictly isolated shadow sandbox: NEVER modifies X16_THERM or touches live brokers.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import mom_stop12_5 as m
from ai_pm.context_builder import DATA_DIR, build_ai_context_packet
from ai_pm.llm_router import extract_json_object
from ai_pm.model_arena import ARENA_JSON, run_model_arena_cycle
from ai_pm.risk_envelope import AIDecisionProposal, DEFENSIVE_ETF_SET, evaluate_ai_proposal
from ai_pm.shadow_pm import PRICE_CSV


def sanitize_contestant_id(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", (name or "EXTERNAL_WEB_AI").strip().upper()).strip("_")
    return (cleaned or "EXTERNAL_WEB_AI")[:32]


def import_and_audit_external_verdict(
    raw_reply: str,
    contestant_id: str = "GEMINI_WEB",
    data_dir: Path = DATA_DIR,
    price_csv: Path = PRICE_CSV,
    arena_json: Path = ARENA_JSON,
    enroll_arena: bool = False,
) -> Dict[str, Any]:
    """Parse raw external LLM output, run 10-rule Risk Envelope, compute diff & optionally update Arena."""
    cid = sanitize_contestant_id(contestant_id)
    pkt = build_ai_context_packet(data_dir=data_dir, out_path=None)
    asof = str(pkt.get("asof_date") or "")
    base_w = (pkt.get("portfolio") or {}).get("baseline_x16_weights") or {"SHY": 0.98}

    parsed = extract_json_object(raw_reply)
    if not isinstance(parsed, dict):
        return {
            "schema": "external_verdict_audit.v1",
            "contestant_id": cid,
            "asof_date": asof,
            "parse_ok": False,
            "error": "Could not extract a valid JSON object from reply.",
            "verdict": None,
            "weight_diff": [],
            "enrolled_in_arena": False,
        }

    raw_tw = parsed.get("target_weights")
    tw_clean: Dict[str, float] = {}
    if isinstance(raw_tw, dict):
        for k, v in raw_tw.items():
            try:
                tw_clean[str(k).upper().strip()] = float(v)
            except (TypeError, ValueError):
                pass

    try:
        conf = float(parsed.get("confidence", 0.0))
    except (TypeError, ValueError):
        conf = 0.0

    proposal = AIDecisionProposal(
        asof_date=asof,
        mode=str(parsed.get("mode") or "external_web_verdict")[:40],
        target_weights=tw_clean,
        confidence=conf,
        thesis=str(parsed.get("thesis") or "")[:400],
        invalidation=str(parsed.get("invalidation") or "")[:240],
        vetoed_tickers=[str(x).upper().strip() for x in (parsed.get("vetoed_tickers") or []) if x],
        model_id=f"web_chat:{cid.lower()}",
    )

    allowed = set(m.X11_ETF_SET) | set(base_w.keys()) | DEFENSIVE_ETF_SET | {
        str(c.get("ticker") or "").upper() for c in (pkt.get("candidate_shortlist") or []) if c.get("ticker")
    }
    sec_map = {
        str(c.get("ticker") or "").upper(): str(c.get("sector") or "Unknown")
        for c in (pkt.get("candidate_shortlist") or []) if c.get("ticker")
    }
    e_map = {
        str(e.get("ticker") or "").upper(): int(e.get("days_until", 99))
        for e in ((pkt.get("catalysts_14d") or {}).get("earnings_minefield_14d") or [])
    }
    macro = pkt.get("macro_and_crisis") or {}

    verdict = evaluate_ai_proposal(
        proposal=proposal,
        baseline_weights=base_w,
        allowed_universe=allowed,
        sector_map=sec_map,
        etf_set=set(m.X11_ETF_SET) | DEFENSIVE_ETF_SET,
        vix_level=macro.get("vix_close"),
        spy_day_change_pct=macro.get("spy_1d_pct"),
        crisis_overall_level=str(macro.get("crisis_overall_level") or "ok"),
        earnings_days_map=e_map,
        insider_form4_map=pkt.get("smart_money_form4") or {},
    )

    all_tks = sorted(set(base_w.keys()) | set(verdict.final_weights.keys()) | set(tw_clean.keys()))
    diff_rows = []
    for tk in all_tks:
        bw = round(float(base_w.get(tk, 0.0)) * 100.0, 2)
        pw = round(float(tw_clean.get(tk, 0.0)) * 100.0, 2)
        fw = round(float(verdict.final_weights.get(tk, 0.0)) * 100.0, 2)
        diff_rows.append({
            "ticker": tk,
            "baseline_pct": bw,
            "proposed_pct": pw,
            "final_pct": fw,
            "delta_pct": round(fw - bw, 2),
        })

    arena_entry = None
    if enroll_arena:
        ar = run_model_arena_cycle(
            data_dir=data_dir,
            price_csv=price_csv,
            arena_json=arena_json,
            extra_contestants={cid: (lambda _pkt, _prop=proposal: _prop)},
            use_env_llms=False,
        )
        for row in ar.get("leaderboard") or []:
            if row.get("contestant_id") == cid:
                arena_entry = row
                break

    return {
        "schema": "external_verdict_audit.v1",
        "contestant_id": cid,
        "asof_date": asof,
        "parse_ok": True,
        "proposal": proposal.to_dict(),
        "verdict": verdict.to_dict(),
        "weight_diff": diff_rows,
        "enrolled_in_arena": bool(enroll_arena and arena_entry is not None),
        "arena_standing": arena_entry,
    }


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Import & audit $0 external web-chat AI verdict into Shadow Arena")
    ap.add_argument("--contestant", default="GEMINI_WEB", help="Contestant ID (e.g., GEMINI_WEB, CLAUDE_WEB, DEEPSEEK_WEB)")
    ap.add_argument("--text", default="", help="Raw JSON or full web-chat reply text")
    ap.add_argument("--file", default="", help="Path to text file containing web-chat reply")
    ap.add_argument("--enroll-arena", action="store_true", help="Record contestant into $50K Multi-Model Shadow Arena")
    args = ap.parse_args(argv)

    raw = args.text
    if args.file:
        raw = Path(args.file).read_text(encoding="utf-8")
    elif not raw and not sys.stdin.isatty():
        raw = sys.stdin.read()

    if not raw.strip():
        print("Error: please provide --text, --file, or stdin reply text.")
        return 1

    res = import_and_audit_external_verdict(
        raw_reply=raw,
        contestant_id=args.contestant,
        enroll_arena=bool(args.enroll_arena),
    )
    print("=" * 72)
    print(f"⚡ 外部 AI 决议硬风控审计 [{res['contestant_id']}] · 截面 {res['asof_date']}")
    print("=" * 72)
    if not res["parse_ok"]:
        print(f"  [FAIL] 解析失败：{res['error']}")
        return 1
    vd = res["verdict"]
    print(f"  风控结论 : {vd['status']} ({vd['checks_passed']}/10 通过) | 回退={vd['fallback_triggered']}")
    if vd["violations"]:
        print(f"  违规拦截 : {'; '.join(vd['violations'])}")
    if vd["adjustments"]:
        print(f"  自动修正 : {'; '.join(vd['adjustments'])}")
    print("  仓位变化 (相对冻结 X16_THERM):")
    for r in res["weight_diff"]:
        print(f"    - {r['ticker']:<6} 基准 {r['baseline_pct']:5.1f}% -> 提议 {r['proposed_pct']:5.1f}% -> 终审 {r['final_pct']:5.1f}% ({r['delta_pct']:+5.1f}%)")
    if res["enrolled_in_arena"]:
        st = res["arena_standing"]
        print(f"  赛马记账 : ✅ 已记入 $50,000 多模型竞技场 | 净值 ${st['equity']:,.2f} ({st['return_pct']:+.2f}%) | 合规率 {st['compliance_rate_pct']}%")
    print("=" * 72)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
