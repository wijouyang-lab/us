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


def _daily_returns_series(nav_points: List[Dict[str, object]]) -> pd.Series:
    """Convert nav_points [{date, nav}] into a clean daily return Series indexed by ISO date."""
    if not nav_points or len(nav_points) < 2:
        return pd.Series(dtype=float)
    by_d: Dict[str, float] = {}
    for pt in nav_points:
        d = str(pt.get("date") or "")[:10]
        v = float(pt.get("nav") or 0.0)
        if d and v > 0:
            by_d[d] = v
    if len(by_d) < 2:
        return pd.Series(dtype=float)
    s = pd.Series(by_d).sort_index()
    return s.pct_change().dropna()


def compute_quantstats_metrics(
    sid: str,
    nav_points: List[Dict[str, object]],
    spy_rets: pd.Series,
    exact_summary: Optional[Dict[str, object]] = None,
    rf_annual: float = 0.04,
) -> Dict[str, object]:
    """Pure-NumPy QuantStats-grade institutional risk metrics (auto-scaled to actual sampling cadence)."""
    rets = _daily_returns_series(nav_points)
    if len(rets) < 5:
        return {"id": sid, "sessions": int(len(rets))}
    r = rets.to_numpy(dtype=float)
    n = len(r)
    # Estimate true annualization factor from actual calendar dates (e.g. ~52/yr for weekly-sampled nav_points, ~252/yr for daily)
    try:
        d0 = date.fromisoformat(str(rets.index[0])[:10])
        d1 = date.fromisoformat(str(rets.index[-1])[:10])
        span_years = max(0.08, (d1 - d0).days / 365.25)
        ppy = float(np.clip(n / span_years, 12.0, 252.0))
    except Exception:
        ppy = 52.0

    rf_p = rf_annual / ppy
    ex = r - rf_p
    ex_sum = exact_summary or {}
    cum = float(ex_sum["ytd_return_pct"]) / 100.0 if ex_sum.get("ytd_return_pct") is not None else float(np.prod(1.0 + r) - 1.0)
    ann_ret = float((1.0 + cum) ** (1.0 / max(0.25, span_years)) - 1.0) if (cum > -0.99 and "span_years" in locals()) else cum
    vol = float(np.std(r, ddof=1) * np.sqrt(ppy)) if n > 1 else 0.0
    sharpe = (
        float(ex_sum["ytd_sharpe"])
        if ex_sum.get("ytd_sharpe") is not None
        else (float((np.mean(ex) / np.std(r, ddof=1)) * np.sqrt(ppy)) if (n > 1 and np.std(r, ddof=1) > 1e-12) else 0.0)
    )

    # Downside deviation for Sortino
    down = np.minimum(0.0, ex)
    down_std = float(np.sqrt(np.mean(down ** 2)) * np.sqrt(ppy))
    sortino = float((np.mean(ex) * ppy) / down_std) if down_std > 1e-12 else 0.0

    # Max Drawdown & Calmar (prefer exact daily MDD from shadow race when available)
    eq = np.cumprod(1.0 + r)
    pk = np.maximum.accumulate(eq)
    dd = eq / pk - 1.0
    mdd = float(ex_sum["ytd_mdd_pct"]) / 100.0 if ex_sum.get("ytd_mdd_pct") is not None else float(np.min(dd))
    calmar = float(ann_ret / abs(mdd)) if abs(mdd) > 1e-9 else 0.0

    # Omega ratio (threshold = period rf)
    gains = float(np.sum(np.maximum(0.0, ex)))
    losses = float(np.sum(np.maximum(0.0, -ex)))
    omega = float(gains / losses) if losses > 1e-12 else 9.99

    # Tail ratio (95th / |5th| percentile)
    p95 = float(np.percentile(r, 95))
    p05 = float(np.percentile(r, 5))
    tail_ratio = float(abs(p95) / abs(p05)) if abs(p05) > 1e-12 else 0.0

    # Historical 95% Period VaR & CVaR (Expected Shortfall)
    var_95 = p05
    tail_r = r[r <= p05]
    cvar_95 = float(np.mean(tail_r)) if len(tail_r) else var_95

    # Profit factor, win period rate, max consecutive losing periods
    pos_sum = float(np.sum(r[r > 0]))
    neg_sum = float(abs(np.sum(r[r < 0])))
    profit_factor = float(pos_sum / neg_sum) if neg_sum > 1e-12 else 9.99
    win_pct = float(np.mean(r > 0) * 100.0)
    max_consec_loss = 0
    cur_loss = 0
    for v in r:
        if v < 0:
            cur_loss += 1
            if cur_loss > max_consec_loss:
                max_consec_loss = cur_loss
        else:
            cur_loss = 0

    # Beta & Annualized Alpha vs SPY
    beta = None
    alpha_ann = None
    if len(spy_rets) >= 5:
        aligned = pd.concat([rets.rename("s"), spy_rets.rename("m")], axis=1).dropna()
        if len(aligned) >= 5:
            var_m = float(np.var(aligned["m"].to_numpy(dtype=float), ddof=1))
            if var_m > 1e-12:
                cov = float(np.cov(aligned["s"].to_numpy(dtype=float), aligned["m"].to_numpy(dtype=float), ddof=1)[0, 1])
                beta = round(cov / var_m, 3)
                mean_s = float(aligned["s"].mean())
                mean_m = float(aligned["m"].mean())
                alpha_ann = round(((mean_s - rf_p) - beta * (mean_m - rf_p)) * ppy * 100.0, 2)

    return {
        "id": sid,
        "periods": n,
        "cadence": "weekly" if ppy < 100 else "daily",
        "ytd_return_pct": round(cum * 100.0, 2),
        "ytd_mdd_pct": round(mdd * 100.0, 2),
        "ann_vol_pct": round(vol * 100.0, 2),
        "sharpe": round(sharpe, 3),
        "sortino": round(sortino, 2),
        "calmar": round(calmar, 2),
        "omega": round(min(9.99, omega), 2),
        "tail_ratio": round(tail_ratio, 2),
        "var_95_pct": round(var_95 * 100.0, 2),
        "cvar_95_pct": round(cvar_95 * 100.0, 2),
        "profit_factor": round(min(9.99, profit_factor), 2),
        "win_period_pct": round(win_pct, 1),
        "max_consec_loss": int(max_consec_loss),
        "best_period_pct": round(float(np.max(r)) * 100.0, 2),
        "worst_period_pct": round(float(np.min(r)) * 100.0, 2),
        "beta_vs_spy": beta,
        "alpha_ann_pct": alpha_ann,
    }


def compute_correlation_matrix(series_map: Dict[str, List[Dict[str, object]]]) -> Dict[str, object]:
    """Compute pairwise daily-return Pearson correlation matrix across core strategies + SPY."""
    cols: Dict[str, pd.Series] = {}
    for sid, pts in series_map.items():
        s = _daily_returns_series(pts)
        if len(s) >= 5:
            cols[sid] = s
    if len(cols) < 2:
        return {"labels": [], "matrix": []}
    df = pd.DataFrame(cols).dropna(how="all")
    labels = list(df.columns)
    corr = df.corr()
    mat: List[List[Optional[float]]] = []
    for r_lbl in labels:
        row: List[Optional[float]] = []
        for c_lbl in labels:
            v = corr.loc[r_lbl, c_lbl]
            row.append(round(float(v), 2) if pd.notna(v) else None)
        mat.append(row)
    return {"labels": labels, "matrix": mat}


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

    # 1. Monthly Returns Heatmap (Elite-30 active champions + Frozen Live X16_THERM)
    champ_id = "P63_C1_SEC_APEX_1X" if "P63_C1_SEC_APEX_1X" in by_id else ("X15_APEX" if "X15_APEX" in by_id else "X16_THERM_AR")
    monthly_series = {
        "P63_C1_SEC_APEX_1X": _monthly_returns_from_nav((by_id.get(champ_id) or {}).get("nav_points") or []),
        "X16_THERM": _monthly_returns_from_nav((by_id.get("X16_THERM") or {}).get("nav_points") or []),
        "X16_THERM_IBIT5": _monthly_returns_from_nav((by_id.get("X16_THERM_IBIT5") or {}).get("nav_points") or []),
        "SPY": _monthly_returns_from_nav(spy.get("nav_points") or []),
    }
    all_months = sorted({ym for mp in monthly_series.values() for ym in mp.keys()})

    # 2. Underwater Drawdown Curves
    underwater = {
        "P63_C1_SEC_APEX_1X": _underwater_from_nav((by_id.get(champ_id) or {}).get("nav_points") or []),
        "X16_THERM": _underwater_from_nav((by_id.get("X16_THERM") or {}).get("nav_points") or []),
        "X16_THERM_AR": _underwater_from_nav((by_id.get("X16_THERM_AR") or {}).get("nav_points") or []),
        "SPY": _underwater_from_nav(spy.get("nav_points") or []),
    }

    # 2b. Institutional QuantStats Risk Metrics & Correlation Matrix
    spy_rets = _daily_returns_series(spy.get("nav_points") or [])
    qs_ids = ["X16_THERM", "X16_THERM_AR", "P63_C1_SEC_APEX_1X", "P55_C1_APEX_US_1X", "P63_C3B_SEC_CPPI20", "SPY"]
    qs_series_map: Dict[str, List[Dict[str, object]]] = {}
    for qid in qs_ids:
        pts = (spy.get("nav_points") or []) if qid == "SPY" else ((by_id.get(qid) or {}).get("nav_points") or [])
        if pts:
            qs_series_map[qid] = pts
    quantstats_metrics = [
        compute_quantstats_metrics(
            qid,
            pts,
            spy_rets,
            exact_summary=spy if qid == "SPY" else (by_id.get(qid) or {}),
        )
        for qid, pts in qs_series_map.items()
    ]
    correlation_matrix = compute_correlation_matrix(qs_series_map)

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
        _summary_row("P63_C1_SEC_APEX_1X", by_id.get(champ_id) or {}, monthly_series["P63_C1_SEC_APEX_1X"]),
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
        "quantstats_metrics": quantstats_metrics,
        "correlation_matrix": correlation_matrix,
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
