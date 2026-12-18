#!/usr/bin/env python3
"""Phase 25 Research: Full-Permission (Zero-Leverage 1.0x) Multi-Engine Pursuit of Sharpe >= 1.50.

STRICTLY OFFLINE RESEARCH ONLY:
  - NEVER modifies frozen 1.0x long-only X16_THERM or production US-50000-001 ledgers!
  - NEVER enables options/crypto/overnight execution in broker_executor.py!
  - Strictly 1.0x ZERO LEVERAGE across every single engine and multi-engine assembly (sum(w) <= 1.00).
  - Strictly SINGLE-SHOT LOCKED HOLDOUT (IS: 2017-2021 vs Holdout: 2022-2026) — zero retuning!

Engines Evaluated:
  Anchors:
    X16_THERM             : Frozen 1.0x production benchmark
    X16_ENTROPY20         : Active shadow champion (10Y Sharpe 1.237)
  New Unlocked Permissions (Zero Leverage):
    E1A_VRP_BS_PUTWRITE   : Cash-secured 5%-OTM SPY Put-Write gated by real ^VIX/^VIX3M contango
                            (Black-Scholes daily MTM w/ 1.08x skew & 150bps option spread; clearly labeled model)
    E1B_VRP_REAL_ETF      : 100% Real ETF Volatility Risk Premia (SVXY/VIXM/SHY gated by ^VIX/^VIX3M, 20bps slip)
    E2_CRYPTO_TREND       : 100% Real BTC-USD + ETH-USD dual-trend vol-targeted satellite (35bps slip)
    E3_SEC_PEAD_EVENT     : 100% Official SEC EDGAR PIT Post-Earnings Announcement Drift (15d hold, 20bps slip)
    E4_OVERNIGHT_DRIFT    : 100% Real SPY+QQQ Regime-Gated Overnight Close->Open Drift (4bps MOC/MOO auction)
  1.0x Multi-Engine Assemblies (sum(weights) == 1.00):
    P25_REAL_3E_FIXED     : 100% Real Market Assets ONLY (55% X16_ENTROPY20 + 18% E1B_VRP_ETF + 12% E2_CRYPTO + 15% E3_PEAD)
    P25_REAL_4E_FIXED     : 100% Real Market Assets + Overnight (48% X16_ENTROPY20 + 14% E1B + 12% E2 + 12% E3 + 14% E4)
    P25_REAL_INVVOL_RP    : Causal Rolling 126d Inverse-Vol Risk Parity across 4 Real-Asset Engines (X16_ENT20, E1B, E2, E3)
    P25_BS_4E_FIXED       : Institutional Desk w/ BS Put-Write (50% X16_ENTROPY20 + 22% E1A_VRP_BS + 13% E2 + 15% E3)
    P25_BS_5E_ALL_PERMS   : All 5 Permissions Unlevered (42% X16_ENTROPY20 + 20% E1A + 12% E2 + 12% E3 + 14% E4)
    P25_BS_INVVOL_RP      : Causal Rolling 126d Inverse-Vol Risk Parity across 5 Engines (X16_ENT20, E1A, E2, E3, E4)
"""
from __future__ import annotations

import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.build_strategy_history_tearsheets import ETF_10Y_CACHE, load_merged_multiyear_panel
from scripts.research_phase21_pit_earnings_ou_combo import _stats, simulate_daily_shadow_returns

DATA_DIR = ROOT / "dashboard" / "data"
EXTRAS_CACHE = ROOT / "research_phase25_extras_cache.csv"
SEC_PIT_CSV = DATA_DIR / "sec_pit_fundamentals.csv"
REPORT_MD = ROOT / "docs" / "PHASE25_FULL_PERMISSION_150_REPORT.md"
OUT_JSON = DATA_DIR / "phase25_full_permission_research.json"

IS_END = pd.Timestamp("2021-12-31")
OOS_START = pd.Timestamp("2022-01-03")


def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _bs_put_price(S: float, K: float, T: float, r: float, sigma: float) -> float:
    """Exact Black-Scholes European Put price."""
    if T <= 1e-6 or sigma <= 1e-6:
        return max(0.0, K - S)
    sqT = math.sqrt(T)
    d1 = (math.log(max(S, 1e-8) / max(K, 1e-8)) + (r + 0.5 * sigma * sigma) * T) / (sigma * sqT)
    d2 = d1 - sigma * sqT
    return max(0.0, K * math.exp(-r * T) * _norm_cdf(-d2) - S * _norm_cdf(-d1))


def load_extras_panel(dates: pd.DatetimeIndex) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Load cached ^VIX3M, SVXY, VIXM, BTC-USD, ETH-USD aligned strictly causally to US trading dates."""
    if not EXTRAS_CACHE.exists():
        raise FileNotFoundError(f"Missing {EXTRAS_CACHE}; run cache fetch first.")
    df = pd.read_csv(EXTRAS_CACHE)
    df["Date"] = pd.to_datetime(df["Date"])
    close_p = df.pivot_table(index="Date", columns="Ticker", values="Close", aggfunc="last").sort_index()
    open_p = df.pivot_table(index="Date", columns="Ticker", values="Open", aggfunc="last").sort_index()
    # Forward-fill weekend crypto prices strictly backward-looking onto US trading days
    close_al = close_p.reindex(dates, method="ffill")
    open_al = open_p.reindex(dates, method="ffill")
    return close_al, open_al


def load_etf_open_close(dates: pd.DatetimeIndex) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Load SPY & QQQ real daily Open & Close from research_etf_10y_cache.csv."""
    df = pd.read_csv(ETF_10Y_CACHE)
    df["Date"] = pd.to_datetime(df["Date"])
    c = df.pivot_table(index="Date", columns="Ticker", values="Close", aggfunc="last").sort_index().reindex(dates).ffill()
    o = df.pivot_table(index="Date", columns="Ticker", values="Open", aggfunc="last").sort_index().reindex(dates).ffill()
    return c, o


def simulate_e1a_vrp_bs_putwrite(
    etf_close: pd.DataFrame,
    vix: pd.Series,
    vix3m: pd.Series,
    irx_pct: pd.Series,
    start_idx: int,
) -> Tuple[pd.Series, Dict[str, Any]]:
    """E1A: Cash-Secured 5%-OTM 21d SPY Put-Write gated by real ^VIX/^VIX3M contango (1.0x unlevered)."""
    dates = etf_close.index
    spy = etf_close["SPY"].ffill().to_numpy(dtype=float)
    spy_sma50 = etf_close["SPY"].ffill().rolling(50).mean().to_numpy(dtype=float)
    vx = vix.reindex(dates).ffill().fillna(18.0).to_numpy(dtype=float)
    vx3 = vix3m.reindex(dates).ffill().fillna(20.0).to_numpy(dtype=float)
    rf = (irx_pct.reindex(dates).ffill().fillna(3.0).to_numpy(dtype=float) / 100.0)

    OPT_SPREAD = 0.015  # Conservative 150 bps bid-ask spread on option premium
    SKEW_MULT = 1.08    # Realistic 5% OTM SPY put IV skew above ATM VIX
    DTE_INIT = 21       # Monthly cycle (21 trading days)

    active = False
    K = 0.0
    dte = 0
    qty = 0.0           # Contracts per $1 equity (= 1.0 / K for 100% cash-secured!)
    prev_opt_val = 0.0
    trades = 0
    stops = 0
    active_days = 0

    rets, sim_d = [], []
    for t in range(start_idx, len(dates)):
        rf_t = max(0.0, rf[t])
        r_day = rf_t / 252.0  # 100% cash collateral always earns T-Bill rate!

        if active:
            active_days += 1
            dte -= 1
            tau = max(dte, 0) / 252.0
            sig = max(0.08, (vx[t] / 100.0) * SKEW_MULT)
            cur_opt_val = _bs_put_price(spy[t], K, tau, rf_t, sig) if dte > 0 else max(0.0, K - spy[t])
            # Short put P&L = qty * (prev_opt_val - cur_opt_val)
            opt_pnl = qty * (prev_opt_val - cur_opt_val)
            ratio = vx[t] / max(vx3[t], 1.0)
            stop_hit = (dte > 0) and ((ratio > 1.04) or (spy[t] < 0.97 * K))
            if dte <= 0:
                # Cash settle at expiry (zero spread if OTM, small assignment slip if ITM)
                if cur_opt_val > 0:
                    opt_pnl -= qty * cur_opt_val * 0.005
                active = False
            elif stop_hit:
                # Buy back short put paying ask spread
                opt_pnl -= qty * cur_opt_val * OPT_SPREAD
                active = False
                stops += 1
            else:
                prev_opt_val = cur_opt_val
            r_day += opt_pnl

        rets.append(max(-0.35, r_day))
        sim_d.append(dates[t])

        # Strictly causal entry decision at close of day t for exposure starting t -> t+1
        if not active and t < len(dates) - 1:
            ratio = vx[t] / max(vx3[t], 1.0)
            if ratio < 0.96 and vx[t] < 28.0 and math.isfinite(spy_sma50[t]) and spy[t] > spy_sma50[t]:
                K = 0.95 * spy[t]
                dte = DTE_INIT
                qty = 1.0 / K  # 100% cash-secured (1.0x max notional = zero leverage!)
                sig = max(0.08, (vx[t] / 100.0) * SKEW_MULT)
                fair = _bs_put_price(spy[t], K, dte / 252.0, rf_t, sig)
                # Receive fair * (1 - OPT_SPREAD) -> effectively starting liability = fair + spread cost
                prev_opt_val = fair * (1.0 - OPT_SPREAD)
                active = True
                trades += 1

    return pd.Series(rets, index=pd.DatetimeIndex(sim_d)), {
        "pricing_mode": "Black-Scholes VIX-calibrated 5% OTM Put-Write (150bps opt spread, 1.08x skew)",
        "total_cycles": trades,
        "tail_stops_fired": stops,
        "pct_days_invested": round(100.0 * active_days / max(len(rets), 1), 1),
    }


def simulate_e1b_vrp_real_etf(
    etf_close: pd.DataFrame,
    extras_close: pd.DataFrame,
    vix: pd.Series,
    irx_pct: pd.Series,
    start_idx: int,
) -> Tuple[pd.Series, Dict[str, Any]]:
    """E1B: 100% Real Exchange-Traded Volatility ETF Engine (SVXY / VIXM / SHY, 20bps slip, ZERO synthetic pricing)."""
    dates = etf_close.index
    spy = etf_close["SPY"].ffill()
    spy_sma50 = spy.rolling(50).mean().to_numpy(dtype=float)
    spy_arr = spy.to_numpy(dtype=float)
    svxy = extras_close["SVXY"].ffill().to_numpy(dtype=float)
    vixm = extras_close["VIXM"].ffill().to_numpy(dtype=float)
    shy = etf_close["SHY"].ffill().to_numpy(dtype=float)
    vx = vix.reindex(dates).ffill().fillna(18.0).to_numpy(dtype=float)
    vx3 = extras_close["^VIX3M"].ffill().fillna(20.0).to_numpy(dtype=float)

    w = {"SHY": 1.0}
    pending: Optional[Dict[str, float]] = None
    rets, sim_d = [], []
    svxy_days, vixm_days = 0, 0

    for t in range(start_idx - 1, len(dates)):
        slip = 0.0
        if pending is not None:
            to = 0.5 * sum(abs(pending.get(k, 0.0) - w.get(k, 0.0)) for k in set(pending) | set(w))
            slip = -to * (20.0 / 10000.0)
            w = dict(pending)
            pending = None

        if t >= start_idx:
            g = 0.0
            if w.get("SVXY", 0.0) > 0:
                g += w["SVXY"] * (svxy[t] / svxy[t - 1] - 1.0)
                svxy_days += 1
            if w.get("VIXM", 0.0) > 0:
                g += w["VIXM"] * (vixm[t] / vixm[t - 1] - 1.0)
                vixm_days += 1
            if w.get("SHY", 0.0) > 0:
                g += w["SHY"] * (shy[t] / shy[t - 1] - 1.0)
            rets.append(max(-0.45, (1.0 + slip) * (1.0 + g) - 1.0))
            sim_d.append(dates[t])

        if t < len(dates) - 1:
            ratio = vx[t] / max(vx3[t], 1.0)
            if ratio < 0.92 and vx[t] < 22.0 and math.isfinite(spy_sma50[t]) and spy_arr[t] > spy_sma50[t]:
                tgt = {"SVXY": 0.25, "SHY": 0.75}
            elif ratio > 1.05:
                tgt = {"VIXM": 0.25, "SHY": 0.75}
            else:
                tgt = {"SHY": 1.0}
            if tgt != w:
                pending = tgt

    return pd.Series(rets, index=pd.DatetimeIndex(sim_d)), {
        "pricing_mode": "100% Real ETF Closes (SVXY / VIXM / SHY, 20bps slip)",
        "svxy_days_pct": round(100.0 * svxy_days / max(len(rets), 1), 1),
        "vixm_days_pct": round(100.0 * vixm_days / max(len(rets), 1), 1),
    }


def simulate_e2_crypto_trend(
    extras_close: pd.DataFrame,
    irx_pct: pd.Series,
    start_idx: int,
) -> Tuple[pd.Series, Dict[str, Any]]:
    """E2: 100% Real BTC-USD & ETH-USD Dual-Trend Vol-Targeted Unlevered Satellite (35bps slip)."""
    dates = extras_close.index
    coins = ["BTC-USD", "ETH-USD"]
    P = extras_close[coins].to_numpy(dtype=float)
    rf = (irx_pct.reindex(dates).ffill().fillna(3.0).to_numpy(dtype=float) / 100.0) / 252.0

    w = {c: 0.0 for c in coins}
    pending: Optional[Dict[str, float]] = None
    rets, sim_d = [], []
    avg_exp = []

    for t in range(start_idx - 1, len(dates)):
        slip = 0.0
        if pending is not None:
            to = 0.5 * sum(abs(pending.get(k, 0.0) - w.get(k, 0.0)) for k in coins)
            slip = -to * (35.0 / 10000.0)
            w = dict(pending)
            pending = None

        if t >= start_idx:
            g = 0.0
            inv = 0.0
            for j, c in enumerate(coins):
                wj = w.get(c, 0.0)
                if wj > 0 and math.isfinite(P[t, j]) and math.isfinite(P[t - 1, j]) and P[t - 1, j] > 0:
                    g += wj * (P[t, j] / P[t - 1, j] - 1.0)
                    inv += wj
            cash_w = max(0.0, 1.0 - inv)
            g += cash_w * max(0.0, rf[t])
            rets.append(max(-0.45, (1.0 + slip) * (1.0 + g) - 1.0))
            sim_d.append(dates[t])
            avg_exp.append(inv)

        # Weekly rebalance (every 5 trading days) OR immediate breakdown exit daily!
        if t < len(dates) - 1 and t >= 55:
            tgt = {c: 0.0 for c in coins}
            rebal_day = ((t - (start_idx - 1)) % 5 == 0)
            for j, c in enumerate(coins):
                win = P[t - 50 : t + 1, j]
                if not np.all(np.isfinite(win)) or win[-1] <= 0:
                    continue
                sma50 = float(np.mean(win))
                r21 = win[-1] / win[-22] - 1.0
                if win[-1] > sma50 and r21 > 0.0:
                    if rebal_day or w[c] == 0.0:
                        dr = win[-31:][1:] / win[-31:][:-1] - 1.0
                        vol30 = float(np.std(dr)) * math.sqrt(252.0)
                        tgt[c] = float(min(0.50, 0.20 / max(vol30, 0.25)))
                    else:
                        tgt[c] = w[c]
                else:
                    tgt[c] = 0.0
            if any(abs(tgt[c] - w[c]) > 0.02 for c in coins):
                pending = tgt

    return pd.Series(rets, index=pd.DatetimeIndex(sim_d)), {
        "pricing_mode": "100% Real BTC-USD + ETH-USD daily closes (35bps slip)",
        "avg_crypto_weight_pct": round(100.0 * float(np.mean(avg_exp)), 1) if avg_exp else 0.0,
    }


def simulate_e3_sec_pead_event(
    close_stk: pd.DataFrame,
    irx_pct: pd.Series,
    start_idx: int,
    hold_days: int = 15,
) -> Tuple[pd.Series, Dict[str, Any]]:
    """E3: 100% Official SEC EDGAR PIT Post-Earnings Announcement Drift (T+1 causal, 20bps slip)."""
    dates = close_stk.index
    tickers = list(close_stk.columns)
    col_i = {tk: i for i, tk in enumerate(tickers)}
    P = close_stk.to_numpy(dtype=float)
    rf = (irx_pct.reindex(dates).ffill().fillna(3.0).to_numpy(dtype=float) / 100.0) / 252.0

    # Index official SEC filings strictly by first US trading date >= FiledDate
    events_by_day: Dict[int, List[Tuple[str, float]]] = {}
    if SEC_PIT_CSV.exists():
        sec = pd.read_csv(SEC_PIT_CSV)
        sec["FiledDate"] = pd.to_datetime(sec["FiledDate"], errors="coerce")
        sec["SUE_YOY"] = pd.to_numeric(sec["SUE_YOY"], errors="coerce")
        sec = sec.dropna(subset=["Ticker", "FiledDate", "SUE_YOY"])
        d_arr = dates.to_numpy()
        for row in sec.itertuples(index=False):
            if row.Ticker not in col_i or row.SUE_YOY < 0.10:
                continue
            pos = int(np.searchsorted(d_arr, np.datetime64(row.FiledDate), side="left"))
            if start_idx - 1 <= pos < len(dates) - 1:
                events_by_day.setdefault(pos, []).append((row.Ticker, float(row.SUE_YOY)))

    # Active positions: ticker -> (entry_price, days_remaining)
    active: Dict[str, Tuple[float, int]] = {}
    weights: Dict[str, float] = {}
    pending: Optional[Dict[str, float]] = None
    rets, sim_d = [], []
    total_events = 0
    avg_inv = []

    for t in range(start_idx - 1, len(dates)):
        slip = 0.0
        if pending is not None:
            to = 0.5 * sum(abs(pending.get(k, 0.0) - weights.get(k, 0.0)) for k in set(pending) | set(weights))
            slip = -to * (20.0 / 10000.0)
            weights = dict(pending)
            pending = None

        if t >= start_idx:
            g = 0.0
            inv = 0.0
            for tk, wj in weights.items():
                ci = col_i.get(tk)
                if ci is not None and wj > 0 and math.isfinite(P[t, ci]) and math.isfinite(P[t - 1, ci]) and P[t - 1, ci] > 0:
                    g += wj * (P[t, ci] / P[t - 1, ci] - 1.0)
                    inv += wj
            g += max(0.0, 1.0 - inv) * max(0.0, rf[t])
            rets.append(max(-0.35, (1.0 + slip) * (1.0 + g) - 1.0))
            sim_d.append(dates[t])
            avg_inv.append(inv)

        if t < len(dates) - 1 and t >= 55:
            changed = False
            # Decrement remaining hold days & apply -10% hard stop
            for tk in list(active.keys()):
                epx, rem = active[tk]
                ci = col_i[tk]
                c_now = P[t, ci]
                rem -= 1
                if rem <= 0 or (math.isfinite(c_now) and epx > 0 and c_now / epx - 1.0 <= -0.10):
                    del active[tk]
                    changed = True
                else:
                    active[tk] = (epx, rem)

            # Check new official SEC PIT earnings surprises filed on day t
            for tk, sue in events_by_day.get(t, []):
                ci = col_i[tk]
                win = P[t - 50 : t + 1, ci]
                if not (math.isfinite(win[-1]) and math.isfinite(win[-6]) and win[-6] > 0 and win[-1] > 10.0):
                    continue
                sma50 = float(np.nanmean(win))
                r5 = win[-1] / win[-6] - 1.0
                # Positive SUE (>= +10% YoY) + confirmed positive post-filing price breakout (> +2% & > SMA50)
                if r5 >= 0.02 and win[-1] > sma50:
                    active[tk] = (float(win[-1]), hold_days)
                    total_events += 1
                    changed = True

            if changed:
                n_act = len(active)
                if n_act == 0:
                    pending = {}
                else:
                    per_w = min(0.10, 1.0 / n_act)
                    pending = {tk: per_w for tk in active}

    return pd.Series(rets, index=pd.DatetimeIndex(sim_d)), {
        "pricing_mode": "100% Official SEC EDGAR PIT FiledDate SUE >= +10% + 5d Breakout (15d hold, 20bps slip)",
        "total_pead_entries": total_events,
        "avg_equity_invested_pct": round(100.0 * float(np.mean(avg_inv)), 1) if avg_inv else 0.0,
    }


def simulate_e4_overnight_drift(
    etf_close_full: pd.DataFrame,
    etf_open_full: pd.DataFrame,
    vix: pd.Series,
    irx_pct: pd.Series,
    start_idx: int,
    rt_cost_bps: float = 4.0,
) -> Tuple[pd.Series, Dict[str, Any]]:
    """E4: Regime-Gated Overnight Close->Open Drift on 50% SPY + 50% QQQ (IBKR MOC/MOO auction)."""
    dates = etf_close_full.index
    spy_c = etf_close_full["SPY"].ffill().to_numpy(dtype=float)
    spy_o = etf_open_full["SPY"].ffill().to_numpy(dtype=float)
    qqq_c = etf_close_full["QQQ"].ffill().to_numpy(dtype=float)
    qqq_o = etf_open_full["QQQ"].ffill().to_numpy(dtype=float)
    spy_sma100 = etf_close_full["SPY"].ffill().rolling(100).mean().to_numpy(dtype=float)
    vx = vix.reindex(dates).ffill().fillna(18.0).to_numpy(dtype=float)
    rf = (irx_pct.reindex(dates).ffill().fillna(3.0).to_numpy(dtype=float) / 100.0) / 252.0

    rets, sim_d = [], []
    nights = 0
    for t in range(start_idx, len(dates)):
        # Signal evaluated strictly at day t-1 close -> overnight gap Close[t-1] -> Open[t]
        active = (t - 1 >= 100) and math.isfinite(spy_sma100[t - 1]) and (spy_c[t - 1] > spy_sma100[t - 1]) and (vx[t - 1] < 24.0)
        if active and spy_c[t - 1] > 0 and qqq_c[t - 1] > 0:
            gap_spy = spy_o[t] / spy_c[t - 1] - 1.0
            gap_qqq = qqq_o[t] / qqq_c[t - 1] - 1.0
            # Plus daytime T-bill carry (~0.5 day, conservatively 0 since intraday cash sits uninvested)
            r_day = 0.5 * gap_spy + 0.5 * gap_qqq - (rt_cost_bps / 10000.0)
            nights += 1
        else:
            r_day = max(0.0, rf[t])
        rets.append(max(-0.25, r_day))
        sim_d.append(dates[t])

    return pd.Series(rets, index=pd.DatetimeIndex(sim_d)), {
        "pricing_mode": f"100% Real SPY+QQQ Close->Next Open ({rt_cost_bps:.0f}bps MOC/MOO round-trip)",
        "active_nights_pct": round(100.0 * nights / max(len(rets), 1), 1),
    }


def build_causal_invvol_rp(series_map: Dict[str, pd.Series], min_w: float = 0.08, max_w: float = 0.65, lookback: int = 126, rebal: int = 21) -> Tuple[pd.Series, Dict[str, float]]:
    """Strictly causal rolling 126d inverse-volatility Risk Parity summing to exact 1.00x (ZERO leverage)."""
    names = list(series_map.keys())
    df = pd.DataFrame({k: series_map[k] for k in names}).dropna()
    R = df.to_numpy(dtype=float)
    T, K = R.shape
    w = np.full(K, 1.0 / K)
    out = np.zeros(T)
    w_hist = []
    for t in range(T):
        if t >= lookback and (t - lookback) % rebal == 0:
            vols = np.std(R[t - lookback : t], axis=0) * math.sqrt(252.0)
            inv = 1.0 / np.maximum(vols, 0.035)
            w_raw = inv / np.sum(inv)
            w_raw = np.clip(w_raw, min_w, max_w)
            w = w_raw / np.sum(w_raw)
        out[t] = float(np.dot(w, R[t]))
        w_hist.append(w.copy())
    avg_w = {names[j]: round(100.0 * float(np.mean([x[j] for x in w_hist])), 1) for j in range(K)}
    return pd.Series(out, index=df.index), avg_w


def run_phase25_tournament() -> Dict[str, Any]:
    t0 = time.time()
    print("[1/4] Loading 10Y S&P 500 + ETF + ^VIX3M/SVXY/VIXM/BTC/ETH + Official SEC EDGAR PIT data...")
    close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, _, sectors = load_merged_multiyear_panel()
    dates = etf_close.index
    start_idx = min(252, max(200, len(dates) // 5))
    rf_d = (irx_pct / 100.0) / 252.0

    extras_close, _ = load_extras_panel(dates)
    etf_c_full, etf_o_full = load_etf_open_close(dates)

    print("[2/4] Simulating Frozen Long-Only Anchors (X16_THERM & X16_ENTROPY20)...")
    r_x16 = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X16_THERM", start_idx)
    r_ent20 = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X16_ENTROPY20", start_idx)

    print("[3/4] Simulating 5 Unlocked-Permission Zero-Leverage Engines...")
    r_e1a, d_e1a = simulate_e1a_vrp_bs_putwrite(etf_close, vix_series, extras_close["^VIX3M"], irx_pct, start_idx)
    r_e1b, d_e1b = simulate_e1b_vrp_real_etf(etf_close, extras_close, vix_series, irx_pct, start_idx)
    r_e2, d_e2 = simulate_e2_crypto_trend(extras_close, irx_pct, start_idx)
    r_e3, d_e3 = simulate_e3_sec_pead_event(close_stk, irx_pct, start_idx, hold_days=15)
    r_e4, d_e4 = simulate_e4_overnight_drift(etf_c_full, etf_o_full, vix_series, irx_pct, start_idx, rt_cost_bps=4.0)
    r_e4_10, _ = simulate_e4_overnight_drift(etf_c_full, etf_o_full, vix_series, irx_pct, start_idx, rt_cost_bps=10.0)

    # Align common 10-year index
    idx = (
        r_x16.index.intersection(r_ent20.index)
        .intersection(r_e1a.index)
        .intersection(r_e1b.index)
        .intersection(r_e2.index)
        .intersection(r_e3.index)
        .intersection(r_e4.index)
    )
    r_x16, r_ent20 = r_x16.loc[idx], r_ent20.loc[idx]
    r_e1a, r_e1b = r_e1a.loc[idx], r_e1b.loc[idx]
    r_e2, r_e3, r_e4, r_e4_10 = r_e2.loc[idx], r_e3.loc[idx], r_e4.loc[idx], r_e4_10.loc[idx]
    r_spy = etf_close["SPY"].pct_change().fillna(0.0).reindex(idx)

    # 1.0x ZERO-LEVERAGE Multi-Engine Assemblies (all weights strictly sum to 1.00!)
    r_real_3e = 0.55 * r_ent20 + 0.18 * r_e1b + 0.12 * r_e2 + 0.15 * r_e3
    r_real_4e = 0.48 * r_ent20 + 0.14 * r_e1b + 0.12 * r_e2 + 0.12 * r_e3 + 0.14 * r_e4
    r_real_rp, avg_w_real_rp = build_causal_invvol_rp({"X16_ENT20": r_ent20, "E1B_VRP_ETF": r_e1b, "E2_CRYPTO": r_e2, "E3_PEAD": r_e3})
    r_bs_4e = 0.50 * r_ent20 + 0.22 * r_e1a + 0.13 * r_e2 + 0.15 * r_e3
    r_bs_5e = 0.42 * r_ent20 + 0.20 * r_e1a + 0.12 * r_e2 + 0.12 * r_e3 + 0.14 * r_e4
    r_bs_rp, avg_w_bs_rp = build_causal_invvol_rp({"X16_ENT20": r_ent20, "E1A_VRP_BS": r_e1a, "E2_CRYPTO": r_e2, "E3_PEAD": r_e3, "E4_OVERNIGHT": r_e4})
    r_real_rp_5e, avg_w_real_rp5 = build_causal_invvol_rp({"X16_ENT20": r_ent20, "E1B_VRP_ETF": r_e1b, "E2_CRYPTO": r_e2, "E3_PEAD": r_e3, "E4_OVERNIGHT": r_e4})

    print("[4/4] Evaluating IS (2017-2021) vs SINGLE-SHOT LOCKED HOLDOUT (2022-2026)...")
    is_m = idx <= IS_END
    oos_m = idx >= OOS_START

    # Correlation matrix across individual engines on Holdout
    eng_df = pd.DataFrame({"X16_ENT20": r_ent20, "E1A_VRP_BS": r_e1a, "E1B_VRP_ETF": r_e1b, "E2_CRYPTO": r_e2, "E3_PEAD": r_e3, "E4_OVN": r_e4})
    corr_mat = eng_df.loc[oos_m].corr().round(3).to_dict()

    tracks = [
        ("X16_THERM", "【现役冻结基准】1.0x 纯多头主策略", r_x16, True, True, {"gross": "1.00x"}),
        ("X16_ENTROPY20", "【现役赛马冠军】1.0x 纯多头 + 20% 谱熵腿", r_ent20, True, True, {"gross": "1.00x"}),
        ("E1A_VRP_BS_PUTWRITE", "【单引擎·期权模型】现金担保 5% OTM SPY 卖Put (VIX正基差)", r_e1a, False, False, d_e1a),
        ("E1B_VRP_REAL_ETF", "【单引擎·100%真实ETF】SVXY/VIXM/SHY 波动率期限结构", r_e1b, False, True, d_e1b),
        ("E2_CRYPTO_TREND", "【单引擎·100%真实加密】BTC+ETH 趋势轻仓 (35bps滑点)", r_e2, False, True, d_e2),
        ("E3_SEC_PEAD_EVENT", "【单引擎·100%真实财报】官方 SEC PIT 财报跳空 15日漂移", r_e3, False, True, d_e3),
        ("E4_OVERNIGHT_4BPS", "【单引擎·100%真实隔夜】SPY+QQQ 盘后隔夜漂移 (4bps集合竞价)", r_e4, False, True, d_e4),
        ("E4_OVERNIGHT_10BPS", "【敏感性压测】SPY+QQQ 隔夜漂移 (10bps高滑点压测)", r_e4_10, False, True, {"rt_cost_bps": 10.0}),
        ("P25_REAL_3E_FIXED", "【1.0x真实资产合体A】55% ENT20 + 18% 真实VRP + 12% BTC + 15% PEAD", r_real_3e, False, True, {"gross": "1.00x"}),
        ("P25_REAL_4E_FIXED", "【1.0x真实资产合体B】48% ENT20 + 14% VRP + 12% BTC + 12% PEAD + 14% 隔夜", r_real_4e, False, True, {"gross": "1.00x"}),
        ("P25_REAL_INVVOL_4E", "【1.0x真实资产风险平价】因果126日反波动率(ENT20+真实VRP+BTC+PEAD)", r_real_rp, False, True, {"avg_weights_pct": avg_w_real_rp}),
        ("P25_REAL_INVVOL_5E", "【1.0x真实全权限风险平价】因果126日反波动率(ENT20+真实VRP+BTC+PEAD+隔夜)", r_real_rp_5e, False, True, {"avg_weights_pct": avg_w_real_rp5}),
        ("P25_BS_4E_FIXED", "【1.0x机构台合体A】50% ENT20 + 22% BS卖Put + 13% BTC + 15% PEAD", r_bs_4e, False, False, {"gross": "1.00x"}),
        ("P25_BS_5E_ALL_PERMS", "【1.0x机构台合体B】42% ENT20 + 20% BS卖Put + 12% BTC + 12% PEAD + 14% 隔夜", r_bs_5e, False, False, {"gross": "1.00x"}),
        ("P25_BS_INVVOL_5E", "【1.0x机构全权限风险平价】因果126日反波动率(ENT20+BS卖Put+BTC+PEAD+隔夜)", r_bs_rp, False, False, {"avg_weights_pct": avg_w_bs_rp}),
    ]

    rows = []
    for tid, desc, ser, is_b, all_real, diag in tracks:
        st_is = _stats(ser.loc[is_m], rf_d)
        st_oos = _stats(ser.loc[oos_m], rf_d)
        st_10y = _stats(ser, rf_d)
        st_22 = _stats(ser.loc["2022-01-03":"2022-12-30"], rf_d)
        beta_spy = round(float(np.cov(ser.loc[oos_m], r_spy.loc[oos_m])[0, 1] / max(float(np.var(r_spy.loc[oos_m])), 1e-10)), 3)
        corr_x16 = round(float(ser.loc[oos_m].corr(r_x16.loc[oos_m])), 3)
        rows.append({
            "id": tid, "name_zh": desc, "is_benchmark": is_b,
            "all_real_market_prices": all_real,
            "beta_vs_spy_oos": beta_spy, "corr_x16_oos": corr_x16,
            "stress_2022_pct": st_22["return_pct"],
            "is_2017_2021": st_is, "oos_2022_2026": st_oos, "full_2017_2026": st_10y,
            "diagnostics": diag,
        })
        tag = "REAL" if all_real else "BS-M"
        print(
            f"  [{tag}] {tid:<21} | corr={corr_x16:5.2f} | IS SR={st_is['sharpe']:5.3f} MDD={st_is['mdd_pct']:6.1f}% | "
            f"OOS CAGR={st_oos['cagr_pct']:+5.1f}% SR={st_oos['sharpe']:5.3f} MDD={st_oos['mdd_pct']:6.1f}% Cal={st_oos['calmar']:5.2f} | "
            f"2022={st_22['return_pct']:+5.1f}% | 10Y SR={st_10y['sharpe']:5.3f} MDD={st_10y['mdd_pct']:6.1f}%"
        )

    payload = {
        "schema": "phase25_full_permission_150.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "strictly_offline_research": True,
        "zero_leverage_enforced": True,
        "oos_engine_correlation_matrix": corr_mat,
        "tracks": rows,
    }
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# Phase 25：全权限（零杠杆 1.0x）多引擎冲击夏普 1.50+ 离线终极实验报告",
        "",
        "> **⚠️ 严格离线研究声明**：全部组合严格遵守 **`1.0x` 零杠杆**（权重之和 = `100%`，期权卖方为 `100%` 现金担保）；**绝不修改**实盘冻结策略 `X16_THERM` 或任何生产下单代码。",
        "> **透明披露**：实验明确区分 **`100% 真实交易所价格`（`SVXY/VIXM`、`BTC/ETH`、官方 `SEC EDGAR PIT`、`SPY/QQQ Open-Close`）** 与 **Black-Scholes `^VIX/^VIX3M` 理论期权定价模型（`E1A`）**。",
        "",
        "## 一、单引擎与 1.0x 多引擎合体：IS (2017–2021) vs 锁死留出集 (2022–2026) 单次终考",
        "",
        "| 数据属性 | 策略 | 与 X16 相关性 | IS 夏普 / 回撤 | **Holdout 年化 / 夏普 / 回撤 / Calmar** | 2022 熊市 | **10 年夏普 / 最大回撤** |",
        "| :---: | :--- | :---: | :---: | :---: | :---: | :---: |",
    ]
    for r in rows:
        i, o, f10 = r["is_2017_2021"], r["oos_2022_2026"], r["full_2017_2026"]
        tag = "真实价格" if r["all_real_market_prices"] else "BS期权模型"
        lines.append(
            f"| {tag} | **{r['id']}** | {r['corr_x16_oos']:.2f} | {i['sharpe']:.3f} / {i['mdd_pct']:.1f}% | "
            f"**{o['cagr_pct']:+.1f}% / {o['sharpe']:.3f} / {o['mdd_pct']:.1f}% / {o['calmar']:.2f}** | {r['stress_2022_pct']:+.1f}% | **{f10['sharpe']:.3f} / {f10['mdd_pct']:.1f}%** |"
        )
    REPORT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[DONE] Saved {REPORT_MD} & {OUT_JSON} in {time.time()-t0:.1f}s")
    return payload


if __name__ == "__main__":
    run_phase25_tournament()
