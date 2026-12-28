#!/usr/bin/env python3
"""Daily Forward-Tracking Paper Shadow Ledger for 60% X16_THERM + 40% Buffett Quality-Value.

100% CI-safe & strictly read-only alongside frozen live `X16_THERM`:
  - Never modifies `x15_engine.py`, `broker_executor.py`, or `mom_stop12_5_*.csv`.
  - Tracks a virtual $50,000 portfolio starting on the first trading day of 2026 (`2026-01-02`),
    combining:
      * 60% exact daily live returns of `X16_THERM` (from `dashboard/data/x11_shadow_race.json`)
      * 40% strictly causal quarterly-rebalanced Buffett Quality-Value Top-20 stock basket
        (computed from committed `quant_factor_price_history.csv` + `sec_pit_fundamentals.csv`
         + `sec_pit_accounting.csv` with 20 bps round-trip friction on quarterly rebalances)
  - Persists `dashboard/data/blend6040_shadow_ledger.json` for daily live forward verification
    in Strategy Lab & nightly GitHub Actions refresh.
"""
from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "dashboard" / "data"
OUT_JSON = DATA_DIR / "blend6040_shadow_ledger.json"

INITIAL_CAPITAL = 50000.0
RF_ANNUAL = 0.042
RF_DAILY = RF_ANNUAL / 252.0


def _zscore_cs(arr: np.ndarray) -> np.ndarray:
    ok = np.isfinite(arr)
    if ok.sum() < 10:
        return np.full_like(arr, np.nan)
    vals = arr[ok]
    med = float(np.median(vals))
    mad = float(np.median(np.abs(vals - med))) * 1.4826
    sd = mad if mad > 1e-9 else float(np.std(vals))
    if sd <= 1e-9:
        return np.full_like(arr, np.nan)
    return np.clip((arr - med) / sd, -3.5, 3.5)


def _pit_at(csv_path: Path, fields: List[str], asof_dt: pd.Timestamp) -> Dict[str, Dict[str, float]]:
    out: Dict[str, Dict[str, float]] = {}
    if not csv_path.exists():
        return out
    df = pd.read_csv(csv_path)
    df["dt"] = pd.to_datetime(df["FiledDate"], errors="coerce")
    df = df.dropna(subset=["Ticker", "dt"])
    df = df[df["dt"] < asof_dt].sort_values("dt")
    for tk, grp in df.groupby("Ticker"):
        last = grp.iloc[-1]
        rec: Dict[str, float] = {}
        for f in fields:
            if f in grp.columns and pd.notna(last[f]) and math.isfinite(float(last[f])):
                rec[f] = float(last[f])
        out[str(tk).strip().upper()] = rec
    return out


def _metrics(navs: np.ndarray, periods_per_year: float = 52.0) -> Dict[str, float]:
    if len(navs) < 3:
        return {"return_pct": 0.0, "sharpe": 0.0, "mdd_pct": 0.0, "vol_pct": 0.0}
    rets = navs[1:] / np.maximum(navs[:-1], 1e-9) - 1.0
    tot = float(navs[-1] / navs[0] - 1.0)
    rf_per = RF_ANNUAL / periods_per_year
    ex = rets - rf_per
    sd = float(np.std(ex, ddof=0))
    sr = float(np.mean(ex) / (sd + 1e-12) * math.sqrt(periods_per_year))
    vol = float(np.std(rets, ddof=0) * math.sqrt(periods_per_year))
    peaks = np.maximum.accumulate(navs)
    mdd = float(np.min(navs / peaks - 1.0))
    return {
        "return_pct": round(tot * 100.0, 2),
        "sharpe": round(sr, 3),
        "mdd_pct": round(mdd * 100.0, 2),
        "vol_pct": round(vol * 100.0, 2),
    }


def main() -> int:
    race_path = DATA_DIR / "x11_shadow_race.json"
    px_path = ROOT / "quant_factor_price_history.csv"
    if not race_path.exists() or not px_path.exists():
        print("[SKIP] Missing x11_shadow_race.json or quant_factor_price_history.csv")
        return 0

    race = json.loads(race_path.read_text(encoding="utf-8"))
    x16 = next((s for s in race.get("strategies", []) if s.get("id") == "X16_THERM"), None)
    if not x16 or not x16.get("nav_points"):
        print("[SKIP] X16_THERM nav_points missing")
        return 0

    x16_pts = x16["nav_points"]
    x16_s = pd.Series({pd.Timestamp(p["date"]): float(p["nav"]) for p in x16_pts}).sort_index()
    spy_pts = (race.get("benchmark") or {}).get("nav_points") or []
    spy_s = pd.Series({pd.Timestamp(p["date"]): float(p["nav"]) for p in spy_pts}).sort_index() if spy_pts else pd.Series(dtype=float)

    df = pd.read_csv(px_path)
    df["Date"] = pd.to_datetime(df["Date"])
    piv = df.pivot_table(index="Date", columns="Ticker", values="Close", aggfunc="last").sort_index()
    piv.columns = [str(c).strip().upper() for c in piv.columns]

    sp_sec: Dict[str, str] = {}
    sp_csv = ROOT / "sp500_constituents.csv"
    if sp_csv.exists():
        for _, r in pd.read_csv(sp_csv).iterrows():
            tk = str(r.get("Ticker", "")).strip().upper()
            if tk:
                sp_sec[tk] = str(r.get("Sector", "S&P 500")).strip()

    stk_cols = [c for c in piv.columns if (not sp_sec or c in sp_sec)]
    piv_stk = piv[stk_cols].ffill()
    vol126_df = piv_stk.pct_change().rolling(126, min_periods=80).std() * math.sqrt(252.0)

    # Preload SEC PIT CSVs once
    fund_df = pd.read_csv(DATA_DIR / "sec_pit_fundamentals.csv")
    fund_df["dt"] = pd.to_datetime(fund_df["FiledDate"], errors="coerce")
    acct_df = pd.read_csv(DATA_DIR / "sec_pit_accounting.csv")
    acct_df["dt"] = pd.to_datetime(acct_df["FiledDate"], errors="coerce")

    def _pick_buffett_top20(asof_dt: pd.Timestamp) -> Dict[str, float]:
        if asof_dt not in piv_stk.index:
            pos = piv_stk.index.searchsorted(asof_dt, side="right") - 1
            if pos < 0:
                return {}
            asof_dt = piv_stk.index[pos]
        px_row = piv_stk.loc[asof_dt].to_numpy(dtype=float)
        v_row = vol126_df.loc[asof_dt].to_numpy(dtype=float)

        f_sub = fund_df[fund_df["dt"] < asof_dt].sort_values("dt").drop_duplicates("Ticker", keep="last").set_index("Ticker")
        a_sub = acct_df[acct_df["dt"] < asof_dt].sort_values("dt").drop_duplicates("Ticker", keep="last").set_index("Ticker")

        gpa = np.array([float(f_sub.loc[c, "GPA"]) if c in f_sub.index and pd.notna(f_sub.loc[c, "GPA"]) else np.nan for c in stk_cols])
        cfq = np.array([float(f_sub.loc[c, "CFQ"]) if c in f_sub.index and pd.notna(f_sub.loc[c, "CFQ"]) else np.nan for c in stk_cols])
        acc = np.array([float(a_sub.loc[c, "SloanAccrual"]) if c in a_sub.index and pd.notna(a_sub.loc[c, "SloanAccrual"]) else np.nan for c in stk_cols])

        valid = np.isfinite(px_row) & (px_row > 8.0) & np.isfinite(v_row) & (v_row > 0.06)
        z_g = _zscore_cs(np.where(valid, gpa, np.nan))
        z_c = _zscore_cs(np.where(valid, cfq, np.nan))
        z_a = _zscore_cs(np.where(valid, acc, np.nan))
        z_lv = _zscore_cs(np.where(valid, -v_row, np.nan))
        has_f = np.isfinite(z_g) & np.isfinite(z_c)
        sc = np.where(
            valid & has_f,
            0.38 * np.nan_to_num(z_g) + 0.28 * np.nan_to_num(z_c)
            + 0.14 * np.nan_to_num(z_a) + 0.20 * np.nan_to_num(z_lv),
            np.nan,
        )
        ok = np.where(np.isfinite(sc))[0]
        picks = ok[np.argsort(-sc[ok])[:20]]
        return {stk_cols[int(i)]: 0.98 / len(picks) for i in picks} if len(picks) else {}

    # Simulate strict causal period-to-period mark across all 2026 X16_THERM valuation checkpoints
    # (automatically detects exact cadence: ~52 weekly or ~252 daily)
    dates_26 = x16_s.index
    x16_rets = x16_s.pct_change().fillna(0.0)
    span_days = max(1, (dates_26[-1] - dates_26[0]).days)
    periods_per_year = max(12.0, min(252.0, (len(dates_26) - 1) * 365.25 / span_days))
    rebal_step = max(1, int(round(periods_per_year / 4.0)))  # quarterly (~13 weekly or ~63 daily)

    # Reliable SPY series directly from quant_factor_price_history.csv (fallback to benchmark nav_points)
    spy_px = piv["SPY"].dropna() if "SPY" in piv.columns else pd.Series(dtype=float)

    cur_w: Dict[str, float] = {}
    rebal_events: List[Dict[str, Any]] = []
    nav_buf = INITIAL_CAPITAL
    nav_blend = INITIAL_CAPITAL
    nav_x16 = INITIAL_CAPITAL
    nav_spy = INITIAL_CAPITAL

    buf_nav_arr: List[float] = []
    blend_nav_arr: List[float] = []
    x16_nav_arr: List[float] = []
    spy_nav_arr: List[float] = []
    series_out: List[Dict[str, Any]] = []
    total_turnover = 0.0
    spy_p0 = float(spy_px.asof(dates_26[0])) if len(spy_px) and dates_26[0] >= spy_px.index[0] else None

    for idx_d, dt in enumerate(dates_26):
        cost_buf = 0.0
        if idx_d == 0 or (idx_d % rebal_step == 0):
            sig_dt = piv_stk.index[max(0, piv_stk.index.searchsorted(dt, side="left") - 1)]
            new_w = _pick_buffett_top20(sig_dt)
            all_k = set(cur_w.keys()) | set(new_w.keys())
            turn = sum(abs(new_w.get(k, 0.0) - cur_w.get(k, 0.0)) for k in all_k)
            if idx_d > 0:
                cost_buf = turn * 0.0010
                total_turnover += turn
            rebal_events.append({
                "date": str(dt.date()),
                "signal_date": str(sig_dt.date()),
                "stocks_count": len(new_w),
                "turnover_pct": round(turn * 100.0, 1),
                "top5": list(new_w.keys())[:5],
            })
            cur_w = new_w

        if idx_d > 0:
            prev_dt = dates_26[idx_d - 1]
            r_x = float(x16_rets.iloc[idx_d])
            p_prev = piv_stk.asof(prev_dt)
            p_curr = piv_stk.asof(dt)
            r_b_stk = 0.0
            for tk, w in cur_w.items():
                v0 = float(p_prev.get(tk, np.nan))
                v1 = float(p_curr.get(tk, np.nan))
                if math.isfinite(v0) and math.isfinite(v1) and v0 > 1.0:
                    r_b_stk += w * (v1 / v0 - 1.0)
            cash_w = max(0.0, 1.0 - sum(cur_w.values()))
            dt_frac = max(1, (dt - prev_dt).days) / 365.25
            r_b = r_b_stk + cash_w * (RF_ANNUAL * dt_frac) - cost_buf
            r_bl = 0.60 * r_x + 0.40 * r_b
            nav_x16 *= (1.0 + r_x)
            nav_buf *= (1.0 + r_b)
            nav_blend *= (1.0 + r_bl)
            if spy_p0 and len(spy_px):
                sp_now = float(spy_px.asof(dt))
                if math.isfinite(sp_now) and spy_p0 > 1.0:
                    nav_spy = INITIAL_CAPITAL * (sp_now / spy_p0)
            elif len(spy_s) and dt in spy_s.index:
                nav_spy = INITIAL_CAPITAL * float(spy_s.loc[dt] / spy_s.iloc[0])

        buf_nav_arr.append(nav_buf)
        blend_nav_arr.append(nav_blend)
        x16_nav_arr.append(nav_x16)
        spy_nav_arr.append(nav_spy)
        series_out.append({
            "date": str(dt.date()),
            "blend_nav": round(nav_blend, 2),
            "x16_nav": round(nav_x16, 2),
            "buffett_nav": round(nav_buf, 2),
            "spy_nav": round(nav_spy, 2),
        })

    m_blend = _metrics(np.array(blend_nav_arr), periods_per_year)
    m_x16 = _metrics(np.array(x16_nav_arr), periods_per_year)
    m_buf = _metrics(np.array(buf_nav_arr), periods_per_year)
    m_spy = _metrics(np.array(spy_nav_arr), periods_per_year)

    payload = {
        "schema": "blend6040_shadow_ledger.v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "asof_date": str(dates_26[-1].date()),
        "start_date": str(dates_26[0].date()),
        "sessions_tracked": len(dates_26),
        "initial_capital_usd": INITIAL_CAPITAL,
        "recipe_zh": "60% 现役冻结实盘 X16_THERM + 40% 巴菲特护城河质量价值 Top-20（季度低换手 · 1.0x 零杠杆）",
        "summary": {
            "blend_60_40": {"nav_usd": round(nav_blend, 2), **m_blend},
            "x16_therm_only": {"nav_usd": round(nav_x16, 2), **m_x16},
            "buffett_only": {"nav_usd": round(nav_buf, 2), **m_buf},
            "spy_benchmark": {"nav_usd": round(nav_spy, 2), **m_spy},
            "excess_vs_x16_pct": round(m_blend["return_pct"] - m_x16["return_pct"], 2),
            "excess_vs_spy_pct": round(m_blend["return_pct"] - m_spy["return_pct"], 2),
            "buffett_leg_annual_turnover_pct": round(total_turnover * 100.0, 1),
        },
        "rebalance_log": rebal_events,
        "nav_series": series_out,
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(
        f"[OK] 60/40 Shadow Ledger ({len(dates_26)} sessions, {dates_26[0].date()}..{dates_26[-1].date()}): "
        f"Blend ${nav_blend:,.2f} ({m_blend['return_pct']:+.2f}%, SR {m_blend['sharpe']:.2f}, MDD {m_blend['mdd_pct']:.2f}%) | "
        f"X16 ${nav_x16:,.2f} ({m_x16['return_pct']:+.2f}%) | Buffett ${nav_buf:,.2f} ({m_buf['return_pct']:+.2f}%) | "
        f"SPY ${nav_spy:,.2f} ({m_spy['return_pct']:+.2f}%)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
