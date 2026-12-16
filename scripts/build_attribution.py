#!/usr/bin/env python3
"""Institutional Performance Attribution, Underwater Drawdown & Position Risk Builder.

Read-only on production CSVs. Generates dashboard/data/attribution.json for performance.html:
  - 2026 Monthly Returns Heatmap (X15_APEX, X16_THERM, X16_THERM_IBIT5, SPY)
  - Underwater Drawdown Curve (sampled dates aligned across X15_APEX, X16_THERM, SPY)
  - Per-Position Stop-Cushion & Risk Exposure Table
  - CSV vs Alpaca Paper Fill-Slippage Attribution Ledger
"""
from __future__ import annotations

import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import mom_stop12_5 as m


def _monthly_returns_from_nav(nav_points: List[Dict[str, object]]) -> Dict[str, float]:
    """Compute calendar month returns (%) from sampled NAV points."""
    if not nav_points:
        return {}
    by_month_end: Dict[str, float] = {}
    for pt in nav_points:
        d = str(pt.get("date") or "")
        v = float(pt.get("nav") or 0.0)
        if len(d) >= 7 and v > 0:
            by_month_end[d[:7]] = v
    months = sorted(by_month_end.keys())
    out: Dict[str, float] = {}
    prev_nav = 50000.0
    for ym in months:
        cur = by_month_end[ym]
        out[ym] = round((cur / prev_nav - 1.0) * 100.0, 2) if prev_nav > 0 else 0.0
        prev_nav = cur
    return out


def _underwater_from_nav(nav_points: List[Dict[str, object]]) -> List[Dict[str, object]]:
    out: List[Dict[str, object]] = []
    peak = 50000.0
    for pt in nav_points:
        d = str(pt.get("date") or "")
        v = float(pt.get("nav") or 0.0)
        if not d or v <= 0:
            continue
        peak = max(peak, v)
        dd = (v / peak - 1.0) * 100.0
        out.append({"date": d, "dd_pct": round(dd, 2), "nav": round(v, 2)})
    return out


def build_attribution(root: Path = ROOT, out_path: Optional[Path] = None) -> Dict[str, object]:
    dash_p = root / "dashboard" / "data" / "mom_stop12_5.json"
    race_p = root / "dashboard" / "data" / "x11_shadow_race.json"
    audit_p = root / "dashboard" / "data" / "reconcile_audit.json"
    pos_p = root / "mom_stop12_5_positions.csv"
    target = out_path or (root / "dashboard" / "data" / "attribution.json")

    dash = json.loads(dash_p.read_text(encoding="utf-8")) if dash_p.exists() else {}
    race = json.loads(race_p.read_text(encoding="utf-8")) if race_p.exists() else {}
    audit = json.loads(audit_p.read_text(encoding="utf-8")) if audit_p.exists() else {}

    by_id = {s["id"]: s for s in race.get("strategies", []) if isinstance(s, dict) and s.get("id")}
    spy = race.get("spy_benchmark") or {}
    asof_str = str(race.get("asof_date") or dash.get("signals", {}).get("asof_date") or date.today().isoformat())
    try:
        asof_d = date.fromisoformat(asof_str[:10])
    except Exception:
        asof_d = date.today()

    # 1. Monthly Returns Heatmap
    monthly_series = {
        "X15_APEX": _monthly_returns_from_nav((by_id.get("X15_APEX") or {}).get("nav_points") or []),
        "X16_THERM": _monthly_returns_from_nav((by_id.get("X16_THERM") or {}).get("nav_points") or []),
        "X16_THERM_IBIT5": _monthly_returns_from_nav((by_id.get("X16_THERM_IBIT5") or {}).get("nav_points") or []),
        "SPY": _monthly_returns_from_nav(spy.get("nav_points") or []),
    }
    all_months = sorted({ym for mp in monthly_series.values() for ym in mp.keys()})

    # 2. Underwater Drawdown Curves
    underwater = {
        "X15_APEX": _underwater_from_nav((by_id.get("X15_APEX") or {}).get("nav_points") or []),
        "X16_THERM": _underwater_from_nav((by_id.get("X16_THERM") or {}).get("nav_points") or []),
        "SPY": _underwater_from_nav(spy.get("nav_points") or []),
    }

    # 3. Per-Position Stop-Cushion & Risk Transparency
    positions_risk: List[Dict[str, object]] = []
    if pos_p.exists():
        pdf = pd.read_csv(pos_p)
        if len(pdf):
            op = pdf[pdf["status"].astype(str).str.upper() == "OPEN"] if "status" in pdf.columns else pdf
            for _, r in op.iterrows():
                tk = str(r.get("ticker") or "").strip().upper()
                if not tk:
                    continue
                is_etf = tk in m.X11_ETF_SET
                ep = float(r.get("entry_price") or 0.0)
                lp = float(r.get("last_price") or ep)
                sp = float(r.get("stop_price") or 0.0)
                sh = float(r.get("shares") or 0.0)
                mv = float(r.get("market_value") or (sh * lp))
                pnl = float(r.get("unrealized_pnl") or 0.0)
                wt = float(r.get("weight_pct") or 0.0)
                ed_str = str(r.get("entry_date") or "")[:10]
                try:
                    hold_days = max(0, (asof_d - date.fromisoformat(ed_str)).days)
                except Exception:
                    hold_days = 0
                cushion_pct = round((lp / sp - 1.0) * 100.0, 2) if (sp > 0 and lp > 0) else None
                ret_pct = round((lp / ep - 1.0) * 100.0, 2) if ep > 0 else 0.0
                positions_risk.append({
                    "ticker": tk,
                    "asset_type": "MACRO/HAVEN ETF" if is_etf else "US EQUITY",
                    "shares": round(sh, 2),
                    "entry_date": ed_str,
                    "hold_days": hold_days,
                    "entry_price": round(ep, 2),
                    "last_price": round(lp, 2),
                    "return_pct": ret_pct,
                    "market_value": round(mv, 2),
                    "weight_pct": round(wt, 2),
                    "unrealized_pnl": round(pnl, 2),
                    "stop_price": round(sp, 2) if sp > 0 else None,
                    "stop_cushion_pct": cushion_pct,
                    "broker_hard_stop_price": None if is_etf else round(ep * 0.85, 2),
                })

    # 4. Summary KPI Comparison
    def _summary_row(sid: str, obj: Dict[str, object], m_map: Dict[str, float]) -> Dict[str, object]:
        m_vals = list(m_map.values())
        win_m = sum(1 for v in m_vals if v > 0)
        return {
            "id": sid,
            "ytd_return_pct": obj.get("ytd_return_pct"),
            "ytd_sharpe": obj.get("ytd_sharpe"),
            "ytd_mdd_pct": obj.get("ytd_mdd_pct"),
            "win_months": f"{win_m}/{len(m_vals)}" if m_vals else "—",
            "best_month_pct": max(m_vals) if m_vals else None,
            "worst_month_pct": min(m_vals) if m_vals else None,
        }

    summary = [
        _summary_row("X15_APEX", by_id.get("X15_APEX") or {}, monthly_series["X15_APEX"]),
        _summary_row("X16_THERM", by_id.get("X16_THERM") or {}, monthly_series["X16_THERM"]),
        _summary_row("X16_THERM_IBIT5", by_id.get("X16_THERM_IBIT5") or {}, monthly_series["X16_THERM_IBIT5"]),
        _summary_row("SPY", spy, monthly_series["SPY"]),
    ]

    payload = {
        "schema": 1,
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "asof_date": asof_str,
        "regime": dash.get("regime", "UNKNOWN"),
        "summary": summary,
        "months": all_months,
        "monthly_returns_pct": monthly_series,
        "underwater_curves": underwater,
        "positions_risk": positions_risk,
        "reconcile_tickers": (audit.get("position_parity") or {}).get("tickers") or [],
        "reconcile_summary": {
            "health_status": audit.get("health_status"),
            "equity_parity": audit.get("equity_parity") or {},
            "weighted_slippage_bps": (audit.get("position_parity") or {}).get("weighted_slippage_bps"),
            "rolling_health": audit.get("rolling_health") or {},
            "live_readiness_gates": audit.get("live_readiness_gates") or {},
        },
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return payload


def main() -> int:
    res = build_attribution()
    print(f"[Attribution] asof={res['asof_date']} months={len(res['months'])} positions={len(res['positions_risk'])} reconcile={len(res['reconcile_tickers'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
