#!/usr/bin/env python3
"""US IRS 30-Day Wash-Sale Tax Guard & Short/Long-Term Realized Gain Tracker (MCP Tool #15).

Protects future US taxable real-money accounts (IBKR / Alpaca) from inadvertently triggering
IRS Section 1091 Wash-Sale disallowances by scanning recent closed losing sales within 30 calendar days.
"""
from __future__ import annotations

import csv
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_TXNS_CSV = ROOT / "mom_stop12_5_transactions.csv"

# Non-substantially-identical ETF substitutes (informational only for tax-loss awareness)
WASH_SALE_PROXIES: Dict[str, str] = {
    "SPY": "VTI 或 VTV（宽基不同指数代理）",
    "QQQ": "XLK 或 VGT（科技板块代理）",
    "SHY": "SGOV 或 BIL（不同期限超短国债 ETF）",
    "UUP": "SHY（美元现金短债代理）",
    "GLD": "IAU / GLDM（注意同追踪黄金现货，实盘请咨询税务顾问）",
    "TLT": "IEF（不同久期国债）",
}


def check_wash_sale_risk(
    candidate_tickers: Optional[Iterable[str]] = None,
    asof_date: Optional[str] = None,
    txns_csv: Path = DEFAULT_TXNS_CSV,
    wash_window_days: int = 30,
) -> Dict[str, Any]:
    """Scan realized SELL transactions for losses within the last 30 calendar days."""
    today = date.fromisoformat(str(asof_date)[:10]) if asof_date else datetime.now(timezone.utc).date()
    cands = {str(t).strip().upper() for t in (candidate_tickers or ()) if str(t).strip()}

    # Track FIFO-like average cost basis per ticker to identify realized loss sales
    avg_cost: Dict[str, float] = {}
    held_sh: Dict[str, float] = {}
    recent_loss_sales: Dict[str, Dict[str, Any]] = {}
    realized_gain_total = 0.0
    realized_loss_total = 0.0

    if txns_csv.exists():
        with open(txns_csv, encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                tk = str(row.get("ticker") or row.get("Ticker") or "").strip().upper()
                act = str(row.get("action") or row.get("Action") or "").strip().upper()
                dt_s = str(row.get("execution_date") or row.get("Date") or "")[:10]
                if not tk or not dt_s:
                    continue
                try:
                    sh = float(row.get("shares") or row.get("Shares") or 0.0)
                    px = float(row.get("price") or row.get("Price") or 0.0)
                    dt = date.fromisoformat(dt_s)
                except Exception:
                    continue
                if sh <= 0 or px <= 0:
                    continue

                if act == "BUY":
                    old_sh = held_sh.get(tk, 0.0)
                    old_c = avg_cost.get(tk, px)
                    new_sh = old_sh + sh
                    avg_cost[tk] = ((old_sh * old_c) + (sh * px)) / new_sh
                    held_sh[tk] = new_sh
                elif act == "SELL":
                    basis = avg_cost.get(tk, px)
                    pnl = (px - basis) * sh
                    if pnl >= 0:
                        realized_gain_total += pnl
                    else:
                        realized_loss_total += pnl
                        days_ago = (today - dt).days
                        if 0 <= days_ago <= wash_window_days:
                            prev = recent_loss_sales.get(tk)
                            if prev is None or dt_s > prev["loss_sale_date"]:
                                recent_loss_sales[tk] = {
                                    "ticker": tk,
                                    "loss_sale_date": dt_s,
                                    "days_since_sale": days_ago,
                                    "days_remaining_in_window": wash_window_days - days_ago,
                                    "realized_loss_usd": round(pnl, 2),
                                    "suggested_proxy": WASH_SALE_PROXIES.get(tk, "等待 30 天冷静期结束或切换同板块不同标的"),
                                }
                    held_sh[tk] = max(0.0, held_sh.get(tk, 0.0) - sh)

    blocked_cands = [recent_loss_sales[t] for t in sorted(cands) if t in recent_loss_sales]
    return {
        "schema": "ai_wash_sale_guard.v1",
        "asof_date": today.isoformat(),
        "wash_window_days": wash_window_days,
        "active_wash_sale_tickers": sorted(recent_loss_sales.keys()),
        "active_wash_sale_details": list(recent_loss_sales.values()),
        "candidate_conflicts": blocked_cands,
        "has_candidate_conflict": len(blocked_cands) > 0,
        "cumulative_realized_gain_usd": round(realized_gain_total, 2),
        "cumulative_realized_loss_usd": round(realized_loss_total, 2),
        "net_realized_pnl_usd": round(realized_gain_total + realized_loss_total, 2),
    }
