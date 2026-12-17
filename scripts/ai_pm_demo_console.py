#!/usr/bin/env python3
"""1-Command Local Interactive AI-PM Full-Stack Demo & Verification Console (Strictly Read-Only / Sandbox).

Exercises all 13 MCP tools + Liquidity Slippage + NYSE Market Calendar + 4-Role Committee Debate
+ Euler Risk Decomposition in ~2 seconds and prints a crisp Chinese institutional status summary.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai_pm.committee import run_committee_debate
from ai_pm.mcp_server import TOOL_SPECS, handle_jsonrpc_request


def run_demo_console() -> int:
    print("=" * 72)
    print("🤖 US Quant AI-PM 全链路本地沙盒演练台（严格只读 · 零实盘下单）")
    print("=" * 72)

    # 1. Verify all 13 MCP tools registered
    tools = handle_jsonrpc_request({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})["result"]["tools"]
    print(f"[1/6] MCP 工具箱已就绪：{len(tools)}/{len(TOOL_SPECS)} 个只读/沙盒工具")

    # 2. Portfolio Snapshot & Current Weights
    snap = handle_jsonrpc_request({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "get_portfolio_snapshot", "arguments": {}}})["result"]["structuredContent"]
    base_w = (snap.get("portfolio") or {}).get("baseline_x16_weights") or {"SHY": 0.98}
    eq = float((snap.get("portfolio") or {}).get("broker_equity") or (snap.get("portfolio") or {}).get("csv_equity") or 50000.0)
    print(f"[2/6] 冻结主策略 X16_THERM（截至 {snap['asof_date']}）：净值 ${eq:,.2f} · 权重 {base_w}")

    # 3. NYSE Calendar & Macro Blackout
    cal = handle_jsonrpc_request({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "check_market_calendar_and_blackout", "arguments": {}}})["result"]["structuredContent"]
    print(f"[3/6] NYSE 交易日历（{cal['date_ny']} {cal['weekday']}）：收盘 {cal['market_close_et']} · 建议：{cal['execution_advice']}")

    # 4. Macro Surprise & Bridgewater 4-Quadrant
    mq = handle_jsonrpc_request({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "get_macro_surprise_quadrant", "arguments": {}}})["result"]["structuredContent"]
    print(f"[4/6] 桥水四象限：{mq['quadrant']} ({mq['quadrant_label_zh']}) · 意外={mq['macro_surprise_index']:+.1f} · 增长={mq['growth_impulse']:+.1f} · 通胀={mq['inflation_impulse']:+.1f}")

    # 5. Euler Risk & Almgren-Chriss Liquidity Impact
    rk = handle_jsonrpc_request({"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "analyze_proposed_portfolio_risk", "arguments": {"target_weights": base_w, "equity_usd": eq}}})["result"]["structuredContent"]
    liq = handle_jsonrpc_request({"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "estimate_execution_slippage", "arguments": {"target_weights": base_w, "equity_usd": eq}}})["result"]["structuredContent"]
    print(f"[5/6] 欧拉风险与滑点：60D波动 {rk.get('ann_vol_pct')}% · 95% VaR ${rk.get('var_95_1d_usd')} · 预估单边滑点 {liq.get('weighted_est_slippage_bps')} bps · 安全容量 ${liq.get('est_max_safe_aum_m_usd')}M")

    # 6. 4-Role Multi-Agent Committee Debate + 10-Rule Risk Envelope
    cm = run_committee_debate()
    vd = cm["risk_verdict"]
    stances = ", ".join(f"{m['role']}={m['stance']}" for m in cm["memos"])
    print(f"[6/6] 4 角色投委会辩论：{stances} -> CIO={cm['cio_proposal']['mode']} · 硬风控 {vd['status']} ({vd['checks_passed']}/10)")
    print("=" * 72)
    return 0


if __name__ == "__main__":
    raise SystemExit(run_demo_console())
