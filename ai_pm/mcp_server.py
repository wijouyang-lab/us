#!/usr/bin/env python3
"""Standard MCP (Model Context Protocol, JSON-RPC 2.0 stdio) & Function-Calling Tool Server for AI-PM.

Exposes 8 strictly read-only / sandboxed institutional research & pre-trade tools to ANY external AI Agent
(Claude Desktop / Antigravity / Gemini / OpenAI Function Calling / custom agents):
  1. get_portfolio_snapshot      : Current CSV + Alpaca Paper equity, positions, stop cushions & reconcile health
  2. get_macro_crisis_radar      : Fed Net Liquidity, HY OAS, 10Y-2Y curve, VIX/VIX3M, Kritzman AR & regime
  3. xray_stock                  : Deep X-Ray on any S&P 500 leader (momentum, vol, 20d stop, Form 4, earnings)
  4. check_earnings_and_form4    : 14-day earnings minefield & SEC Form 4 insider buying/selling summary
  5. simulate_whatif_crash       : Instant What-If stress simulation on current portfolio under custom shocks
  6. dry_run_risk_envelope       : Pre-validate a proposed target_weights dict against all 10 hard guardrails
  7. read_decision_journal       : Retrieve past AI Shadow PM decisions + episodic memory lessons
  8. submit_shadow_proposal      : Submit a candidate proposal strictly to the isolated AI Shadow PM sandbox

Physical Isolation Guarantee:
  ZERO broker execution tools exist in this server. It is structurally impossible for an MCP client
  to place real or live-paper broker orders or mutate frozen X16_THERM CSV files.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import mom_stop12_5 as m
from ai_pm.context_builder import DATA_DIR, build_ai_context_packet
from ai_pm.memory_retriever import build_episodic_memory
from ai_pm.risk_envelope import AIDecisionProposal, DEFENSIVE_ETF_SET, evaluate_ai_proposal
from ai_pm.shadow_pm import JOURNAL_PATH, run_ai_shadow_cycle


def _read_json(name: str) -> Dict[str, Any]:
    p = DATA_DIR / name
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def tool_get_portfolio_snapshot(_args: Dict[str, Any]) -> Dict[str, Any]:
    pkt = build_ai_context_packet(out_path=None)
    return {"asof_date": pkt["asof_date"], "portfolio": pkt["portfolio"], "frozen_strategy": "X16_THERM"}


def tool_get_macro_crisis_radar(_args: Dict[str, Any]) -> Dict[str, Any]:
    pkt = build_ai_context_packet(out_path=None)
    return {
        "asof_date": pkt["asof_date"],
        "macro_and_crisis": pkt["macro_and_crisis"],
        "sentiment_summary": {
            "news_bullish_count": pkt["sentiment_and_policy"]["news_bullish_count"],
            "news_bearish_count": pkt["sentiment_and_policy"]["news_bearish_count"],
            "news_net_tilt": pkt["sentiment_and_policy"]["news_net_tilt"],
        },
    }


def tool_xray_stock(args: Dict[str, Any]) -> Dict[str, Any]:
    tk = str(args.get("ticker") or "").strip().upper()
    if not tk:
        return {"error": "ticker is required"}
    ldr = _read_json("sp500_leaders.json")
    sec = _read_json("sec_smart_money.json")
    found = None
    for lst_k in ("x16_candidates", "bear_resilient"):
        for it in (ldr.get(lst_k) or []):
            if str(it.get("ticker") or "").upper() == tk:
                found = it
                break
        if found:
            break
    f4 = [x for x in (sec.get("form4_insiders") or []) if str(x.get("ticker") or "").upper() == tk][:6]
    return {
        "ticker": tk,
        "in_sp500_leaders_shortlist": found is not None,
        "metrics": found or {},
        "recent_form4": f4,
    }


def tool_check_earnings_and_form4(args: Dict[str, Any]) -> Dict[str, Any]:
    pkt = build_ai_context_packet(out_path=None)
    tk_filter = str(args.get("ticker") or "").strip().upper()
    mine = pkt["catalysts_14d"]["earnings_minefield_14d"]
    f4 = pkt["smart_money_form4"]
    if tk_filter:
        mine = [x for x in mine if x.get("ticker") == tk_filter]
        f4 = {tk_filter: f4[tk_filter]} if tk_filter in f4 else {}
    return {"asof_date": pkt["asof_date"], "earnings_minefield_14d": mine, "form4_summary": f4}


def tool_simulate_whatif_crash(args: Dict[str, Any]) -> Dict[str, Any]:
    eq_shock = float(args.get("equity_shock_pct", -15.0)) / 100.0
    etf_shock = float(args.get("non_cash_etf_shock_pct", -8.0)) / 100.0
    vix = float(args.get("vix_level", 38.0))
    bp = _read_json("broker_paper.json")
    acct_eq = float((bp.get("account") or {}).get("equity") or 50000.0)
    raw_pnl = 0.0
    capped_pnl = 0.0
    stops_fired: List[str] = []
    cash_ex = {"SHY", "SGOV", "BIL", "SHV"}
    for p in (bp.get("positions") or []):
        sym = str(p.get("symbol") or "").upper()
        mv = float(p.get("market_value") or 0.0)
        if sym in cash_ex:
            d_c = mv * (0.004 if vix >= 40 else 0.001)
            raw_pnl += d_c
            capped_pnl += d_c
            continue
        is_etf = bool(p.get("is_etf")) or (sym in m.X11_ETF_SET)
        shk = etf_shock if is_etf else eq_shock
        cap = -0.10 if is_etf else -0.15
        raw_pnl += mv * shk
        capped_pnl += mv * max(shk, cap)
        if shk < cap:
            stops_fired.append(f"{sym} ({int(cap * 100)}% GTC hard stop)")
    return {
        "base_equity": round(acct_eq, 2),
        "raw_pnl_usd": round(raw_pnl, 2),
        "protected_pnl_usd": round(capped_pnl, 2),
        "saved_by_hard_stops_usd": round(capped_pnl - raw_pnl, 2),
        "post_shock_equity": round(acct_eq + capped_pnl, 2),
        "macro_shock_freeze_triggered": bool(eq_shock <= -0.03 or vix >= 35.0),
        "stops_fired": stops_fired,
    }


def tool_dry_run_risk_envelope(args: Dict[str, Any]) -> Dict[str, Any]:
    pkt = build_ai_context_packet(out_path=None)
    base_w = (pkt.get("portfolio") or {}).get("baseline_x16_weights") or {"SHY": 0.98}
    prop = AIDecisionProposal(
        asof_date=pkt["asof_date"],
        mode=str(args.get("mode") or "regime_alloc"),
        target_weights=dict(args.get("target_weights") or {}),
        confidence=float(args.get("confidence", 0.75)),
        thesis=str(args.get("thesis") or "MCP dry-run pre-trade check"),
        invalidation=str(args.get("invalidation") or "Breach 20d stop or crisis red"),
        model_id="mcp_dry_run",
    )
    allowed = set(m.X11_ETF_SET) | set(base_w.keys()) | DEFENSIVE_ETF_SET | {
        str(c.get("ticker") or "").upper() for c in (pkt.get("candidate_shortlist") or []) if c.get("ticker")
    }
    e_map = {str(e.get("ticker") or "").upper(): int(e.get("days_until", 99)) for e in pkt["catalysts_14d"]["earnings_minefield_14d"]}
    v = evaluate_ai_proposal(
        proposal=prop,
        baseline_weights=base_w,
        allowed_universe=allowed,
        etf_set=m.X11_ETF_SET,
        earnings_days_map=e_map,
        insider_form4_map=pkt["smart_money_form4"],
    )
    return v.to_dict()


def tool_read_decision_journal(args: Dict[str, Any]) -> Dict[str, Any]:
    limit = max(1, min(30, int(args.get("limit", 10))))
    mem = build_episodic_memory(journal_path=JOURNAL_PATH, max_lessons=limit)
    return mem


def tool_submit_shadow_proposal(args: Dict[str, Any]) -> Dict[str, Any]:
    """Submits a proposal strictly into the isolated AI Shadow PM sandbox (NEVER live broker)."""
    prop = AIDecisionProposal(
        asof_date=str(args.get("asof_date") or ""),
        mode=str(args.get("mode") or "regime_alloc"),
        target_weights=dict(args.get("target_weights") or {}),
        confidence=float(args.get("confidence", 0.75)),
        thesis=str(args.get("thesis") or ""),
        invalidation=str(args.get("invalidation") or ""),
        vetoed_tickers=list(args.get("vetoed_tickers") or []),
        cited_evidence=list(args.get("cited_evidence") or []),
        model_id=str(args.get("model_id") or "mcp_external_agent"),
    )
    snap = run_ai_shadow_cycle(proposer_fn=lambda _pkt: prop)
    return {
        "isolated_shadow_only": True,
        "verdict": snap["latest_decision"]["verdict"],
        "final_weights": snap["latest_decision"]["final_weights"],
        "deviation_vs_x16_pct": snap["latest_decision"]["deviation_vs_x16_pct"],
    }


def tool_fetch_sec_8k_alerts(args: Dict[str, Any]) -> Dict[str, Any]:
    """Read cached official SEC EDGAR Form 8-K material corporate events (optionally filtered by ticker)."""
    d = _read_json("sec_8k_alerts.json")
    tk = str(args.get("ticker") or "").strip().upper()
    evs = list(d.get("events") or [])
    if tk:
        evs = [e for e in evs if str(e.get("ticker") or "").upper() == tk]
    return {
        "generated_at": d.get("generated_at"),
        "critical_count": sum(1 for e in evs if e.get("severity") == "critical"),
        "events": evs[:15],
    }


def tool_get_macro_surprise_quadrant(_args: Dict[str, Any]) -> Dict[str, Any]:
    from ai_pm.macro_surprise_engine import compute_macro_surprise_quadrant
    return compute_macro_surprise_quadrant(data_dir=DATA_DIR, out_path=None)


def tool_analyze_proposed_portfolio_risk(args: Dict[str, Any]) -> Dict[str, Any]:
    from ai_pm.portfolio_risk_analyzer import analyze_portfolio_risk
    tw = dict(args.get("target_weights") or {})
    eq = float(args.get("equity_usd", 50000.0))
    lb = int(args.get("lookback_days", 60))
    return analyze_portfolio_risk(target_weights=tw, equity_usd=eq, lookback_days=lb)


def tool_estimate_execution_slippage(args: Dict[str, Any]) -> Dict[str, Any]:
    from ai_pm.liquidity_impact import estimate_execution_slippage
    tw = dict(args.get("target_weights") or {})
    eq = float(args.get("equity_usd", 50000.0))
    return estimate_execution_slippage(target_weights=tw, equity_usd=eq)


def tool_check_market_calendar_and_blackout(args: Dict[str, Any]) -> Dict[str, Any]:
    from ai_pm.market_calendar import check_market_calendar_and_blackout
    td = args.get("target_date")
    return check_market_calendar_and_blackout(target_date=str(td) if td else None, data_dir=DATA_DIR)


def tool_audit_ai_calibration_and_bias(_args: Dict[str, Any]) -> Dict[str, Any]:
    from ai_pm.calibration_auditor import audit_ai_calibration
    return audit_ai_calibration(journal_path=JOURNAL_PATH)


def tool_check_wash_sale_risk(args: Dict[str, Any]) -> Dict[str, Any]:
    from ai_pm.tax_wash_sale_guard import check_wash_sale_risk
    cands = args.get("candidate_tickers") or []
    asof = args.get("asof_date")
    return check_wash_sale_risk(candidate_tickers=cands, asof_date=str(asof) if asof else None)


def tool_get_options_and_sector_research(args: Dict[str, Any]) -> Dict[str, Any]:
    """Read live options structure (IV/PCR/Skew/Call-Put Wall/Max Pain) & institutional AI sector/stock research."""
    tk = str(args.get("ticker") or "").strip().upper()
    opt = _read_json("options_intel.json")
    res = _read_json("ai_sector_stock_research.json")
    if tk:
        sec_hit = next((s for s in (res.get("sectors") or []) if str(s.get("ticker") or "").upper() == tk), None)
        st_hit = (res.get("stocks_by_ticker") or {}).get(tk)
        return {
            "ticker": tk,
            "opex": opt.get("opex") or {},
            "options": (opt.get("tickers") or {}).get(tk),
            "sector_research": sec_hit,
            "stock_research": st_hit,
        }
    return {
        "asof_date": res.get("asof_date") or opt.get("asof_date"),
        "analyst_engine": res.get("analyst_engine"),
        "opex": opt.get("opex") or {},
        "market_options_pulse": opt.get("summary") or {},
        "news_sector_catalysts": res.get("news_sector_catalysts") or {},
        "executive_brief_zh": res.get("executive_brief_zh"),
        "top_sectors": (res.get("sectors") or [])[:5],
        "top_stocks": (res.get("stocks") or [])[:5],
    }


TOOL_SPECS: List[Dict[str, Any]] = [
    {"name": "get_portfolio_snapshot", "description": "Read current X16_THERM & Alpaca Paper equity, holdings, stop cushions & reconcile status.", "inputSchema": {"type": "object", "properties": {}}},
    {"name": "get_macro_crisis_radar", "description": "Read Fed Net Liquidity, HY OAS, 10Y-2Y curve, VIX/VIX3M, Kritzman AR & news sentiment.", "inputSchema": {"type": "object", "properties": {}}},
    {"name": "xray_stock", "description": "Inspect momentum, volatility, 20d stop & SEC Form 4 insider trades for a stock ticker.", "inputSchema": {"type": "object", "properties": {"ticker": {"type": "string"}}, "required": ["ticker"]}},
    {"name": "check_earnings_and_form4", "description": "Check 14-day earnings minefield warnings and SEC Form 4 insider buying/selling.", "inputSchema": {"type": "object", "properties": {"ticker": {"type": "string"}}}},
    {"name": "simulate_whatif_crash", "description": "Simulate portfolio P&L and hard-stop triggers under custom equity/ETF/VIX crash shocks.", "inputSchema": {"type": "object", "properties": {"equity_shock_pct": {"type": "number"}, "non_cash_etf_shock_pct": {"type": "number"}, "vix_level": {"type": "number"}}}},
    {"name": "dry_run_risk_envelope", "description": "Pre-validate proposed target_weights against all 10 deterministic compliance guardrails.", "inputSchema": {"type": "object", "properties": {"target_weights": {"type": "object"}, "confidence": {"type": "number"}, "thesis": {"type": "string"}, "invalidation": {"type": "string"}}, "required": ["target_weights"]}},
    {"name": "read_decision_journal", "description": "Read historical AI Shadow PM decisions and episodic win/loss memory lessons.", "inputSchema": {"type": "object", "properties": {"limit": {"type": "integer"}}}},
    {"name": "submit_shadow_proposal", "description": "Submit a proposal strictly to the isolated AI Shadow PM sandbox (zero live execution).", "inputSchema": {"type": "object", "properties": {"target_weights": {"type": "object"}, "confidence": {"type": "number"}, "thesis": {"type": "string"}, "invalidation": {"type": "string"}, "mode": {"type": "string"}}, "required": ["target_weights", "confidence", "thesis", "invalidation"]}},
    {"name": "fetch_sec_8k_alerts", "description": "Read official SEC EDGAR Form 8-K material disclosures (Item 4.02 restatements, 5.02 exec departures, 2.02 earnings).", "inputSchema": {"type": "object", "properties": {"ticker": {"type": "string"}}}},
    {"name": "get_macro_surprise_quadrant", "description": "Compute US Macro Economic Surprise Index (-100..+100) and Bridgewater 4-Quadrant regime (Goldilocks/Reflation/Stagflation/Slowdown).", "inputSchema": {"type": "object", "properties": {}}},
    {"name": "analyze_proposed_portfolio_risk", "description": "Compute 60d covariance volatility, 95% VaR/CVaR, SPY beta, high-correlation pair warnings & exact Euler risk contributions for proposed target_weights.", "inputSchema": {"type": "object", "properties": {"target_weights": {"type": "object"}, "equity_usd": {"type": "number"}, "lookback_days": {"type": "integer"}}, "required": ["target_weights"]}},
    {"name": "estimate_execution_slippage", "description": "Almgren-Chriss square-root market impact, 20d ADV liquidity, execution mode (limit/twap2/reject) & safe AUM capacity estimator.", "inputSchema": {"type": "object", "properties": {"target_weights": {"type": "object"}, "equity_usd": {"type": "number"}}, "required": ["target_weights"]}},
    {"name": "check_market_calendar_and_blackout", "description": "Check NYSE full holidays, 13:00 ET early-close half-days (MOC cutoff 12:45 ET) & FOMC/CPI/NFP high-volatility blackout windows.", "inputSchema": {"type": "object", "properties": {"target_date": {"type": "string"}}}},
    {"name": "audit_ai_calibration_and_bias", "description": "Compute AI Brier confidence calibration, overconfidence gap, bear/bull tilt & turnover drag from decision journal.", "inputSchema": {"type": "object", "properties": {}}},
    {"name": "check_wash_sale_risk", "description": "Scan realized losing sales within the past 30 calendar days to warn of IRS Section 1091 wash-sale conflicts before buying.", "inputSchema": {"type": "object", "properties": {"candidate_tickers": {"type": "array", "items": {"type": "string"}}, "asof_date": {"type": "string"}}}},
    {"name": "get_options_and_sector_research", "description": "Read live options positioning (ATM IV, PCR, IV Skew, Put/Call Wall, Max Pain, OpEx) and multi-factor AI institutional research for 11 GICS sector ETFs & S&P 500 leaders.", "inputSchema": {"type": "object", "properties": {"ticker": {"type": "string"}}}},
]

TOOL_HANDLERS: Dict[str, Callable[[Dict[str, Any]], Dict[str, Any]]] = {
    "get_portfolio_snapshot": tool_get_portfolio_snapshot,
    "get_macro_crisis_radar": tool_get_macro_crisis_radar,
    "xray_stock": tool_xray_stock,
    "check_earnings_and_form4": tool_check_earnings_and_form4,
    "simulate_whatif_crash": tool_simulate_whatif_crash,
    "dry_run_risk_envelope": tool_dry_run_risk_envelope,
    "read_decision_journal": tool_read_decision_journal,
    "submit_shadow_proposal": tool_submit_shadow_proposal,
    "fetch_sec_8k_alerts": tool_fetch_sec_8k_alerts,
    "get_macro_surprise_quadrant": tool_get_macro_surprise_quadrant,
    "analyze_proposed_portfolio_risk": tool_analyze_proposed_portfolio_risk,
    "estimate_execution_slippage": tool_estimate_execution_slippage,
    "check_market_calendar_and_blackout": tool_check_market_calendar_and_blackout,
    "audit_ai_calibration_and_bias": tool_audit_ai_calibration_and_bias,
    "check_wash_sale_risk": tool_check_wash_sale_risk,
    "get_options_and_sector_research": tool_get_options_and_sector_research,
}


def handle_jsonrpc_request(req: Dict[str, Any]) -> Dict[str, Any]:
    """Process one MCP JSON-RPC 2.0 message cleanly (testable offline without stdio loops)."""
    rid = req.get("id")
    method = str(req.get("method") or "")
    params = req.get("params") or {}

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": rid,
            "result": {
                "protocolVersion": "2024-11-05",
                "serverInfo": {"name": "us-quant-ai-pm-mcp", "version": "1.0.0"},
                "capabilities": {"tools": {}},
            },
        }
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": rid, "result": {"tools": TOOL_SPECS}}
    if method == "tools/call":
        name = str(params.get("name") or "")
        args = params.get("arguments") or {}
        fn = TOOL_HANDLERS.get(name)
        if fn is None:
            return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"Unknown tool: {name}"}}
        try:
            out = fn(args)
            return {
                "jsonrpc": "2.0",
                "id": rid,
                "result": {"content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False)}], "structuredContent": out},
            }
        except Exception as exc:
            return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32000, "message": str(exc)}}
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"Unsupported method: {method}"}}


def serve_stdio() -> int:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
            resp = handle_jsonrpc_request(req)
        except Exception as exc:
            resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}}
        sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
        sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(serve_stdio())
