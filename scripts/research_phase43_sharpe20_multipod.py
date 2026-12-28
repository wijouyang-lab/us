#!/usr/bin/env python3
"""Phase 43 Research: Institutional Multi-Pod Orthogonal Alpha Sprint (Pursuing True 10Y Sharpe >= 2.00).

STRICTLY OFFLINE RESEARCH ONLY:
  - NEVER modifies frozen 1.0x long-only X16_THERM or production US-50000-001 ledgers!
  - 100% REAL MARKET PRICES (Yahoo Finance OHLC for 33 ETFs/Indices/Crypto + 503 S&P 500 stocks).
  - Strict T+1 causal execution, 20 bps round-trip ETF/stock slippage (35 bps crypto), 75 bps/yr
    single-stock borrow, daily ^IRX risk-free subtraction, and ^IRX + 1.50%/yr margin financing
    on any Portable-Alpha track with gross exposure > 1.0x.
  - SINGLE-SHOT LOCKED HOLDOUT: IS (2017-01-03 .. 2021-12-31) vs Blind Holdout (2022-01-03 .. 2026-12-24).
    All admission gates and static weights are frozen STRICTLY on IS (2017-2021)!

9 Brand-New Orthogonal Structural Pods (Never Tested Together Before):
  M1_IBS_MEANREV_ETF     : Short-term IBS (<0.20) + RSI(2) (<15) mean-reversion on 14 liquid US ETFs (1.0x LO)
  M2_TURN_OF_MONTH       : Structural 401(k)/payroll Turn-of-the-Month flow [-1..+3] in SPY+QQQ + ^IRX cash (1.0x LO)
  M3_PENSION_REBAL_FLOW  : Month-end 60/40 pension rebalancing (SPY vs TLT/IEF spread) + ^IRX cash (1.0x LO)
  M4_ANTIBETA_MERGER_SHD : Real Alt Risk Premia (BTAL anti-beta + MNA merger arb + SRLN/FLOT floating loans, 1.0x LO)
  M5_VOL_MANAGED_MOM     : Moreira-Muir (2017 JF) Volatility-Managed Momentum + Gold core (1.0x LO)
  M6_BUYWRITE_VRP_GATE   : Strictly Gated Volatility Risk Premium (PBP BuyWrite + gated SVXY + crisis VIXM, 1.0x LO)
  M7_RESIDUAL_MOM_LS     : Blitz (2011) Idiosyncratic Residual Momentum Sector-Neutral L/S on 503 S&P stocks (1.0x L/S)
  M8_MULTI_HORIZON_CTA   : Moskowitz-Ooi-Pedersen Vol-Scaled Multi-Horizon Macro Trend (11 non-equity ETFs/BTC, 1.0x LO)
  M9_SECTOR_3D_REV_LO    : Cross-Sectional Sector ETF 3-Day Oversold Mean-Reversion in uptrend (1.0x LO)
"""
from __future__ import annotations

import json
import math
import sys
import time
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from scipy.stats import norm

warnings.filterwarnings("ignore", category=RuntimeWarning)

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.build_strategy_history_tearsheets import load_merged_multiyear_panel
from scripts.research_phase21_pit_earnings_ou_combo import _stats, simulate_daily_shadow_returns
from scripts.research_phase25_full_permission_150 import (
    IS_END,
    OOS_START,
    load_extras_panel,
    simulate_e2_crypto_trend,
)
from scripts.research_phase29_zero_leverage_all_perms_150 import (
    STOCK_BORROW_ANN,
    _simulate_gross1_ls_engine,
)
from scripts.research_phase38_online_meta_allocator import run_walkforward_meta, simulate_p34_pair

DATA_DIR = ROOT / "dashboard" / "data"
CACHE_CSV = ROOT / "research_phase43_multipod_cache.csv"
OUT_JSON = DATA_DIR / "phase43_sharpe20_multipod.json"
REPORT_MD = ROOT / "docs" / "PHASE43_SHARPE20_MULTIPOD_REPORT.md"


def load_ohlc_panel(dates: pd.DatetimeIndex) -> Dict[str, pd.DataFrame]:
    """Load cached real 10Y OHLC data aligned strictly to equity trading calendar."""
    if not CACHE_CSV.exists():
        raise FileNotFoundError(f"Missing cache {CACHE_CSV}")
    raw = pd.read_csv(CACHE_CSV, index_col=0, parse_dates=True)
    raw.index = pd.to_datetime(raw.index).tz_localize(None)
    raw = raw.sort_index()
    out: Dict[str, pd.DataFrame] = {}
    for fld in ("Open", "High", "Low", "Close"):
        cols = {c.split("__", 1)[1]: raw[c] for c in raw.columns if c.startswith(f"{fld}__")}
        df = pd.DataFrame(cols, index=raw.index)
        # Drop completely empty tickers (e.g. delisted PUTW)
        df = df.dropna(axis=1, how="all")
        out[fld] = df.reindex(dates).ffill()
    return out


def _sim_long_only_cash_rf(
    close_df: pd.DataFrame,
    irx_pct: pd.Series,
    weights_by_day: Dict[int, Dict[str, float]],
    start_idx: int,
    slippage_bps: float = 20.0,
    crypto_set: Optional[set] = None,
) -> Tuple[pd.Series, Dict[str, Any]]:
    """Strict causal T+1 long-only simulator (idle cash earns ^IRX T-bills, realistic round-trip slippage)."""
    crypto_set = crypto_set or {"BTC-USD", "ETH-USD"}
    dates = close_df.index
    cols = list(close_df.columns)
    col_i = {c: i for i, c in enumerate(cols)}
    P = close_df.to_numpy(dtype=float)
    rf_arr = irx_pct.reindex(dates).ffill().fillna(3.0).to_numpy(dtype=float) / 100.0

    w: Dict[str, float] = {}
    pending: Optional[Dict[str, float]] = None
    rets: List[float] = []
    sim_d: List[pd.Timestamp] = []
    tot_to = 0.0
    invested_days = 0

    for t in range(start_idx - 1, len(dates)):
        slip = 0.0
        if pending is not None:
            tgt = {k: max(0.0, float(v)) for k, v in pending.items() if float(v) > 1e-5 and k in col_i}
            tot = sum(tgt.values())
            if tot > 0.98:
                sc = 0.98 / tot
                tgt = {k: v * sc for k, v in tgt.items()}
            # Charge realistic one-way = half of round-trip on each side -> sum |dw| * (slippage_bps/2)
            # Wait: to stay CONSERVATIVE & match Phase 39 (_sim_long_only_etf charged to*slippage_bps where to=0.5*sum|dw|,
            # which equals full 20 bps round-trip per 100% replaced portfolio!):
            to = 0.5 * sum(abs(tgt.get(k, 0.0) - w.get(k, 0.0)) for k in set(tgt) | set(w))
            tot_to += to
            cry_to = 0.5 * sum(abs(tgt.get(k, 0.0) - w.get(k, 0.0)) for k in (set(tgt) | set(w)) & crypto_set)
            eq_to = max(0.0, to - cry_to)
            slip = -(eq_to * (slippage_bps / 10000.0) + cry_to * (35.0 / 10000.0))
            w = tgt
            pending = None

        if t >= start_idx:
            g = 0.0
            sum_w = 0.0
            for tk, wt in w.items():
                j = col_i[tk]
                p0, p1 = P[t - 1, j], P[t, j]
                if np.isfinite(p0) and np.isfinite(p1) and p0 > 0:
                    g += wt * (p1 / p0 - 1.0)
                    sum_w += wt
            if sum_w > 0.05:
                invested_days += 1
            cash_w = max(0.0, 1.0 - sum_w)
            g += cash_w * (rf_arr[t] / 252.0)
            rets.append(g + slip)
            sim_d.append(dates[t])

        if t in weights_by_day:
            pending = weights_by_day[t]

    s = pd.Series(rets, index=pd.DatetimeIndex(sim_d), dtype=float)
    yrs = max(1.0, len(s) / 252.0)
    return s, {
        "ann_turnover_pct": round(tot_to / yrs * 100.0, 1),
        "time_in_market_pct": round(invested_days / max(1, len(s)) * 100.0, 1),
    }


def _rsi2(close_arr: np.ndarray) -> np.ndarray:
    """Fast vectorized 2-period Wilder/simple RSI."""
    diff = np.diff(close_arr, axis=0, prepend=np.nan)
    up = np.where(diff > 0, diff, 0.0)
    dn = np.where(diff < 0, -diff, 0.0)
    # 2-day rolling mean
    avg_up = np.full_like(close_arr, np.nan)
    avg_dn = np.full_like(close_arr, np.nan)
    avg_up[2:] = 0.5 * (up[2:] + up[1:-1])
    avg_dn[2:] = 0.5 * (dn[2:] + dn[1:-1])
    rs = avg_up / np.maximum(avg_dn, 1e-9)
    return 100.0 - 100.0 / (1.0 + rs)


# =============================================================================
# Pod M1: Short-Term IBS + RSI(2) Mean-Reversion across 14 Liquid US ETFs
# =============================================================================
def sim_m1_ibs_meanrev_etf(
    ohlc: Dict[str, pd.DataFrame], irx_pct: pd.Series, start_idx: int, slippage_bps: float = 20.0
) -> Tuple[pd.Series, Dict[str, Any]]:
    univ = [t for t in ["SPY", "QQQ", "IWM", "DIA", "XLK", "XLF", "XLE", "XLV", "XLI", "XLY", "XLP", "XLU", "XLB", "GLD"]
            if t in ohlc["Close"].columns]
    C = ohlc["Close"][univ].to_numpy(dtype=float)
    H = ohlc["High"][univ].to_numpy(dtype=float)
    L = ohlc["Low"][univ].to_numpy(dtype=float)
    n_tot, n_a = C.shape
    rng = np.maximum(H - L, 1e-6)
    ibs = (C - L) / rng
    rsi2 = _rsi2(C)
    sma200 = pd.DataFrame(C).rolling(200, min_periods=180).mean().to_numpy(dtype=float)
    rv20 = pd.DataFrame(C).pct_change().rolling(20).std().to_numpy(dtype=float) * math.sqrt(252.0)

    held: Dict[int, int] = {}  # asset_idx -> days_held
    w_by_day: Dict[int, Dict[str, float]] = {}

    for t in range(max(205, start_idx - 1), n_tot - 1):
        # Exit rules: Close > prev High OR IBS > 0.72 OR held >= 5 days
        for j in list(held.keys()):
            held[j] += 1
            if (np.isfinite(C[t, j]) and np.isfinite(H[t - 1, j]) and C[t, j] > H[t - 1, j]) or (ibs[t, j] > 0.72) or (held[j] >= 5):
                del held[j]
        # Entry rules: Uptrend (C > SMA200) AND extreme short-term selloff (IBS < 0.18 AND RSI2 < 18)
        cands = []
        for j in range(n_a):
            if j in held:
                continue
            if np.isfinite(C[t, j]) and np.isfinite(sma200[t, j]) and C[t, j] > sma200[t, j]:
                if np.isfinite(ibs[t, j]) and np.isfinite(rsi2[t, j]) and ibs[t, j] < 0.18 and rsi2[t, j] < 18.0:
                    cands.append((ibs[t, j] + rsi2[t, j] / 100.0, j))
        cands.sort(key=lambda x: x[0])
        for _, j in cands:
            if len(held) < 4:
                held[j] = 0
        if held:
            # Inverse-vol sizing, capped at 24.5% per ETF (up to 98% total, idle sits in ^IRX)
            inv_v = {j: 1.0 / max(0.08, float(rv20[t, j]) if np.isfinite(rv20[t, j]) else 0.18) for j in held}
            tot_iv = sum(inv_v.values())
            w_by_day[t] = {univ[j]: min(0.245, 0.98 * (inv_v[j] / tot_iv)) for j in held}
        else:
            w_by_day[t] = {}
    return _sim_long_only_cash_rf(ohlc["Close"][univ], irx_pct, w_by_day, start_idx, slippage_bps=slippage_bps)


# =============================================================================
# Pod M2: Structural Turn-of-the-Month Payroll/401(k) Flow (Lakonishok-Smidt)
# =============================================================================
def sim_m2_turn_of_month(
    ohlc: Dict[str, pd.DataFrame], irx_pct: pd.Series, start_idx: int, slippage_bps: float = 20.0
) -> Tuple[pd.Series, Dict[str, Any]]:
    dates = ohlc["Close"].index
    vix = ohlc["Close"]["^VIX"].to_numpy(dtype=float) if "^VIX" in ohlc["Close"].columns else np.full(len(dates), 18.0)
    months = np.array([d.year * 12 + d.month for d in dates])
    # Trading day index within month (1-based) and days from month end (causal: calendar month check)
    # Note: knowing whether tomorrow is a new calendar month (next business day is next month) is a
    # 100% deterministic calendar fact known years in advance!
    day_in_month = np.zeros(len(dates), dtype=int)
    is_last_2_of_month = np.zeros(len(dates), dtype=bool)
    c = 0
    for i in range(len(dates)):
        if i == 0 or months[i] != months[i - 1]:
            c = 1
        else:
            c += 1
        day_in_month[i] = c
        # Calendar check: is dates[i] within last 2 US weekdays of its calendar month?
        d = dates[i]
        next_bday = d + pd.tseries.offsets.BDay(1)
        next2_bday = d + pd.tseries.offsets.BDay(2)
        if next_bday.month != d.month or next2_bday.month != d.month:
            is_last_2_of_month[i] = True

    w_by_day: Dict[int, Dict[str, float]] = {}
    for t in range(start_idx - 1, len(dates) - 1):
        # Signal at close of t executes at t+1! So if t is last-2 days OR first 2 days of month -> hold t+1
        active = bool(is_last_2_of_month[t] or day_in_month[t] <= 2)
        vx = float(vix[t]) if np.isfinite(vix[t]) else 18.0
        if active and vx < 34.0:
            scale = 0.98 if vx < 24.0 else 0.50
            w_by_day[t] = {"SPY": 0.50 * scale, "QQQ": 0.50 * scale}
        else:
            w_by_day[t] = {}
    return _sim_long_only_cash_rf(ohlc["Close"][["SPY", "QQQ"]], irx_pct, w_by_day, start_idx, slippage_bps=slippage_bps)


# =============================================================================
# Pod M3: Month-End 60/40 Pension Rebalancing Flow (SPY vs TLT/IEF)
# =============================================================================
def sim_m3_pension_rebal_flow(
    ohlc: Dict[str, pd.DataFrame], irx_pct: pd.Series, start_idx: int, slippage_bps: float = 20.0
) -> Tuple[pd.Series, Dict[str, Any]]:
    dates = ohlc["Close"].index
    spy = ohlc["Close"]["SPY"].to_numpy(dtype=float)
    tlt = ohlc["Close"]["TLT"].to_numpy(dtype=float)
    months = np.array([d.year * 12 + d.month for d in dates])

    month_start_idx = 0
    w_by_day: Dict[int, Dict[str, float]] = {}
    for t in range(start_idx - 1, len(dates) - 1):
        if t == 0 or months[t] != months[t - 1]:
            month_start_idx = t
        d = dates[t]
        b5 = d + pd.tseries.offsets.BDay(5)
        b1 = d + pd.tseries.offsets.BDay(1)
        # Active strictly during last 4 business days of month (excluding very last day's close -> enters T+1)
        in_window = (b5.month != d.month) and (b1.month == d.month)
        if in_window and t > month_start_idx and np.isfinite(spy[t]) and np.isfinite(spy[month_start_idx]) and np.isfinite(tlt[t]) and np.isfinite(tlt[month_start_idx]):
            r_spy = spy[t] / spy[month_start_idx] - 1.0
            r_tlt = tlt[t] / tlt[month_start_idx] - 1.0
            spread = r_spy - r_tlt
            if spread > 0.025:
                # Stocks crushed bonds MTD -> pensions buy bonds at month-end
                w_by_day[t] = {"IEF": 0.55, "TLT": 0.43}
            elif spread < -0.025:
                # Bonds crushed stocks MTD -> pensions buy equities at month-end
                w_by_day[t] = {"SPY": 0.98}
            else:
                w_by_day[t] = {}
        else:
            w_by_day[t] = {}
    return _sim_long_only_cash_rf(ohlc["Close"][["SPY", "TLT", "IEF"]], irx_pct, w_by_day, start_idx, slippage_bps=slippage_bps)


# =============================================================================
# Pod M4: Real Institutional Alternative Risk Premia (BTAL + MNA + SRLN + FLOT)
# =============================================================================
def sim_m4_antibeta_merger_shield(
    ohlc: Dict[str, pd.DataFrame], irx_pct: pd.Series, start_idx: int, slippage_bps: float = 20.0
) -> Tuple[pd.Series, Dict[str, Any]]:
    univ = ["BTAL", "MNA", "SRLN", "FLOT", "GLD"]
    spy = ohlc["Close"]["SPY"].to_numpy(dtype=float)
    vix = ohlc["Close"]["^VIX"].to_numpy(dtype=float)
    vix3m = ohlc["Close"]["^VIX3M"].to_numpy(dtype=float)
    spy_sma50 = pd.Series(spy).rolling(50).mean().to_numpy(dtype=float)
    spy_sma200 = pd.Series(spy).rolling(200).mean().to_numpy(dtype=float)
    gld = ohlc["Close"]["GLD"].to_numpy(dtype=float)
    gld_sma100 = pd.Series(gld).rolling(100).mean().to_numpy(dtype=float)

    w_by_day: Dict[int, Dict[str, float]] = {}
    for t in range(max(205, start_idx - 1), len(spy) - 1):
        if (t - (start_idx - 1)) % 5 != 0:
            continue
        vr = (vix[t] / max(vix3m[t], 1e-6)) if (np.isfinite(vix[t]) and np.isfinite(vix3m[t])) else 0.90
        stress = (spy[t] < spy_sma50[t]) or (vr > 0.97)
        deep_bear = (spy[t] < spy_sma200[t]) and (vr > 0.98)
        gld_up = np.isfinite(gld[t]) and np.isfinite(gld_sma100[t]) and gld[t] > gld_sma100[t]
        if deep_bear:
            w_by_day[t] = {"BTAL": 0.40, "MNA": 0.20, "FLOT": 0.23, "GLD": 0.15 if gld_up else 0.0}
        elif stress:
            w_by_day[t] = {"BTAL": 0.25, "MNA": 0.25, "SRLN": 0.23, "FLOT": 0.15, "GLD": 0.10 if gld_up else 0.0}
        else:
            w_by_day[t] = {"SRLN": 0.42, "MNA": 0.28, "FLOT": 0.18, "GLD": 0.10 if gld_up else 0.0}
    return _sim_long_only_cash_rf(ohlc["Close"][univ], irx_pct, w_by_day, start_idx, slippage_bps=slippage_bps)


# =============================================================================
# Pod M5: Moreira-Muir (2017 JF) Volatility-Managed Momentum + Gold Core
# =============================================================================
def sim_m5_vol_managed_mom(
    ohlc: Dict[str, pd.DataFrame], irx_pct: pd.Series, start_idx: int, slippage_bps: float = 20.0
) -> Tuple[pd.Series, Dict[str, Any]]:
    univ = ["QQQ", "SPY", "XLK", "XLV", "XLI", "XLF", "XLE", "XLU", "GLD"]
    C = ohlc["Close"][univ].to_numpy(dtype=float)
    n_tot, n_a = C.shape
    ret = pd.DataFrame(C).pct_change().to_numpy(dtype=float)
    rv20 = pd.DataFrame(ret).rolling(20).std().to_numpy(dtype=float) * math.sqrt(252.0)
    spy_rv20 = rv20[:, 1]  # SPY

    w_by_day: Dict[int, Dict[str, float]] = {}
    for t in range(max(135, start_idx - 1), n_tot - 1):
        if (t - (start_idx - 1)) % 5 != 0:
            continue
        scored = []
        for j in range(n_a):
            if np.isfinite(C[t, j]) and np.isfinite(C[t - 63, j]) and np.isfinite(C[t - 126, j]) and np.isfinite(rv20[t, j]):
                r63 = C[t, j] / C[t - 63, j] - 1.0
                r126 = C[t, j] / C[t - 126, j] - 1.0
                mom = 0.5 * r63 + 0.5 * r126
                if mom > 0.0:
                    scored.append((mom / max(rv20[t, j], 0.08), j, max(rv20[t, j], 0.08)))
        scored.sort(key=lambda x: -x[0])
        top = scored[:4]
        if not top:
            w_by_day[t] = {}
            continue
        # Moreira-Muir inverse-variance volatility management (target ~9.5% ann vol, capped at 0.98)
        cur_spy_vol = float(spy_rv20[t]) if np.isfinite(spy_rv20[t]) and spy_rv20[t] > 0.05 else 0.16
        # Capped inverse-vol multiplier (strong cut during vol spikes)
        gross_cap = min(0.98, 0.11 / max(cur_spy_vol, 0.08))
        inv_v = [1.0 / v for _, _, v in top]
        s_iv = sum(inv_v)
        w_by_day[t] = {univ[j]: gross_cap * (iv / s_iv) for (_, j, _), iv in zip(top, inv_v)}
    return _sim_long_only_cash_rf(ohlc["Close"][univ], irx_pct, w_by_day, start_idx, slippage_bps=slippage_bps)


# =============================================================================
# Pod M6: Strictly Gated Volatility Risk Premium + Crisis Convexity (PBP/SVXY/VIXM)
# =============================================================================
def sim_m6_buywrite_vrp_gate(
    ohlc: Dict[str, pd.DataFrame], irx_pct: pd.Series, start_idx: int, slippage_bps: float = 20.0
) -> Tuple[pd.Series, Dict[str, Any]]:
    univ = ["PBP", "SVXY", "VIXM", "SHY"]
    spy = ohlc["Close"]["SPY"].to_numpy(dtype=float)
    vix = ohlc["Close"]["^VIX"].to_numpy(dtype=float)
    vix3m = ohlc["Close"]["^VIX3M"].to_numpy(dtype=float)
    spy_sma50 = pd.Series(spy).rolling(50).mean().to_numpy(dtype=float)
    vix_sma5 = pd.Series(vix).rolling(5).mean().to_numpy(dtype=float)

    w_by_day: Dict[int, Dict[str, float]] = {}
    for t in range(max(60, start_idx - 1), len(spy) - 1):
        if (t - (start_idx - 1)) % 3 != 0:
            continue
        if not (np.isfinite(vix[t]) and np.isfinite(vix3m[t]) and np.isfinite(spy_sma50[t])):
            w_by_day[t] = {}
            continue
        vr = vix[t] / max(vix3m[t], 1e-6)
        if vr < 0.88 and vix[t] < 20.0 and spy[t] > spy_sma50[t] and vix[t] <= vix_sma5[t] * 1.05:
            # Clean steep contango + calm uptrend -> harvest VRP via PBP + bounded 18% SVXY
            w_by_day[t] = {"PBP": 0.60, "SVXY": 0.18, "SHY": 0.20}
        elif vr > 1.04 and spy[t] < spy_sma50[t]:
            # True term-structure inversion + downtrend -> convexity tail hedge
            w_by_day[t] = {"VIXM": 0.18, "SHY": 0.80}
        elif spy[t] > spy_sma50[t] and vr < 0.96:
            w_by_day[t] = {"PBP": 0.50, "SHY": 0.48}
        else:
            w_by_day[t] = {"SHY": 0.98}
    return _sim_long_only_cash_rf(ohlc["Close"][univ], irx_pct, w_by_day, start_idx, slippage_bps=slippage_bps)


# =============================================================================
# Pod M7: Blitz (2011) Residual Momentum Sector-Neutral L/S on 503 S&P Stocks
# =============================================================================
def sim_m7_residual_mom_ls(
    close_stk: pd.DataFrame, irx_pct: pd.Series, sectors: Dict[str, str], start_idx: int, slippage_bps: float = 20.0
) -> Tuple[pd.Series, Dict[str, Any]]:
    cols = list(close_stk.columns)
    P = close_stk.to_numpy(dtype=float)
    n_tot, n_stk = P.shape
    R1 = np.full_like(P, np.nan)
    ok = np.isfinite(P[1:]) & np.isfinite(P[:-1]) & (P[:-1] > 1.0)
    R1[1:] = np.where(ok, P[1:] / np.where(ok, P[:-1], 1.0) - 1.0, np.nan)

    sec_groups: Dict[str, np.ndarray] = {}
    for j, tk in enumerate(cols):
        sec = sectors.get(tk)
        if sec:
            sec_groups.setdefault(sec, []).append(j)
    valid_secs = {s: np.array(idxs, dtype=int) for s, idxs in sec_groups.items() if len(idxs) >= 12}

    w_by_day: Dict[int, Dict[str, float]] = {}
    for t in range(max(260, start_idx - 1), n_tot - 1):
        if (t - (start_idx - 1)) % 21 != 0:
            continue
        # 126-day daily return window excluding last 10 days (skip short-term reversal!)
        R_win = R1[t - 135 : t - 9]  # 126 sessions
        mkt = np.nanmean(R_win, axis=1)
        if np.isnan(mkt).mean() > 0.1:
            w_by_day[t] = {}
            continue
        mkt_c = np.nan_to_num(mkt, nan=0.0)
        mkt_var = float(np.var(mkt_c)) + 1e-8

        longs, shorts = [], []
        for sec, idxs in valid_secs.items():
            sub = R_win[:, idxs]
            p_now = P[t, idxs]
            valid_m = np.isfinite(p_now) & (p_now > 10.0) & (np.isfinite(sub).sum(axis=0) >= 110)
            if valid_m.sum() < 10:
                continue
            sub_v = np.nan_to_num(sub[:, valid_m], nan=0.0)
            v_idxs = idxs[valid_m]
            sec_avg = sub_v.mean(axis=1)
            # Regress each stock on market & sector orthogonal component
            s_orth = sec_avg - (np.dot(sec_avg, mkt_c) / (len(mkt_c) * mkt_var)) * mkt_c
            s_var = float(np.var(s_orth)) + 1e-8
            beta_m = (sub_v.T @ mkt_c) / (len(mkt_c) * mkt_var)
            beta_s = (sub_v.T @ s_orth) / (len(s_orth) * s_var)
            resid = sub_v - np.outer(mkt_c, beta_m) - np.outer(s_orth, beta_s)
            # Blitz residual momentum score = mean(resid) / std(resid)
            res_mu = resid.mean(axis=0)
            res_sd = np.maximum(resid.std(axis=0), 1e-4)
            score = res_mu / res_sd
            order = np.argsort(score)
            k = max(2, len(v_idxs) // 8)
            for j in v_idxs[order[-k:]]:
                longs.append(cols[j])
            for j in v_idxs[order[:k]]:
                shorts.append(cols[j])
        if longs and shorts:
            wl = 0.49 / len(longs)
            ws = -0.49 / len(shorts)
            w_t = {tk: wl for tk in longs}
            for tk in shorts:
                w_t[tk] = ws
            w_by_day[t] = w_t
        else:
            w_by_day[t] = {}

    return _simulate_gross1_ls_engine(
        close_stk, irx_pct, w_by_day, start_idx,
        slippage_bps=slippage_bps, borrow_ann=STOCK_BORROW_ANN, squeeze_stop=0.15,
    )


# =============================================================================
# Pod M8: Multi-Horizon Vol-Scaled Macro CTA (Non-Equity Trend + Crypto)
# =============================================================================
def sim_m8_multi_horizon_cta(
    ohlc: Dict[str, pd.DataFrame], irx_pct: pd.Series, start_idx: int, slippage_bps: float = 20.0
) -> Tuple[pd.Series, Dict[str, Any]]:
    univ = ["GLD", "SLV", "DBC", "DBA", "USO", "UUP", "FXF", "TLT", "IEF", "SRLN", "BTC-USD"]
    univ = [t for t in univ if t in ohlc["Close"].columns]
    C = ohlc["Close"][univ].to_numpy(dtype=float)
    n_tot, n_a = C.shape
    ret = pd.DataFrame(C).pct_change().to_numpy(dtype=float)
    rv20 = pd.DataFrame(ret).rolling(20).std().to_numpy(dtype=float) * math.sqrt(252.0)

    w_by_day: Dict[int, Dict[str, float]] = {}
    for t in range(max(135, start_idx - 1), n_tot - 1):
        if (t - (start_idx - 1)) % 10 != 0:
            continue
        raw_w: Dict[str, float] = {}
        for j, tk in enumerate(univ):
            if not (np.isfinite(C[t, j]) and np.isfinite(C[t - 126, j]) and np.isfinite(rv20[t, j])):
                continue
            s21 = 1.0 if C[t, j] > C[t - 21, j] else 0.0
            s63 = 1.0 if C[t, j] > C[t - 63, j] else 0.0
            s126 = 1.0 if C[t, j] > C[t - 126, j] else 0.0
            trend = (s21 + s63 + s126) / 3.0
            if trend >= 0.66:
                v = max(0.05, float(rv20[t, j]))
                # Vol-targeted weight: target 1.2% vol per sleeve, cap BTC at 12%
                wt = (0.015 / v) * trend
                if tk == "BTC-USD":
                    wt = min(wt, 0.12)
                else:
                    wt = min(wt, 0.25)
                raw_w[tk] = wt
        tot = sum(raw_w.values())
        if tot > 0.98:
            sc = 0.98 / tot
            raw_w = {k: v * sc for k, v in raw_w.items()}
        w_by_day[t] = raw_w
    return _sim_long_only_cash_rf(ohlc["Close"][univ], irx_pct, w_by_day, start_idx, slippage_bps=slippage_bps)


# =============================================================================
# Pod M9: Cross-Sectional Sector ETF 3-Day Oversold Reversal in Uptrend (1.0x LO)
# =============================================================================
def sim_m9_sector_3d_rev_lo(
    ohlc: Dict[str, pd.DataFrame], irx_pct: pd.Series, start_idx: int, slippage_bps: float = 20.0
) -> Tuple[pd.Series, Dict[str, Any]]:
    secs = ["XLK", "XLF", "XLE", "XLV", "XLI", "XLY", "XLP", "XLU", "XLB"]
    C = ohlc["Close"][secs].to_numpy(dtype=float)
    n_tot, n_a = C.shape
    sma200 = pd.DataFrame(C).rolling(200, min_periods=180).mean().to_numpy(dtype=float)
    spy = ohlc["Close"]["SPY"].to_numpy(dtype=float)
    spy_sma200 = pd.Series(spy).rolling(200, min_periods=180).mean().to_numpy(dtype=float)

    w_by_day: Dict[int, Dict[str, float]] = {}
    for t in range(max(205, start_idx - 1), n_tot - 1):
        if (t - (start_idx - 1)) % 3 != 0:
            continue
        if not (np.isfinite(spy[t]) and np.isfinite(spy_sma200[t]) and spy[t] > spy_sma200[t]):
            w_by_day[t] = {}
            continue
        cands = []
        for j in range(n_a):
            if np.isfinite(C[t, j]) and np.isfinite(C[t - 3, j]) and np.isfinite(sma200[t, j]) and C[t, j] > sma200[t, j]:
                r3 = C[t, j] / C[t - 3, j] - 1.0
                if r3 < -0.015:
                    cands.append((r3, secs[j]))
        cands.sort(key=lambda x: x[0])
        top = cands[:2]
        if top:
            w_by_day[t] = {tk: 0.49 for _, tk in top}
        else:
            w_by_day[t] = {}
    return _sim_long_only_cash_rf(ohlc["Close"][secs], irx_pct, w_by_day, start_idx, slippage_bps=slippage_bps)


# =============================================================================
# Analytics: Deflated Sharpe Ratio (Bailey & Lopez de Prado 2014) + QuantStats
# =============================================================================
def deflated_sharpe_ratio(r: pd.Series, rf_d: pd.Series, n_trials: int = 43) -> float:
    """Compute probabilistic Deflated Sharpe Ratio (DSR) correcting for multiple testing & non-normality."""
    ex = (r - rf_d.reindex(r.index).ffill().fillna(0.0)).dropna()
    n = len(ex)
    if n < 60 or float(ex.std(ddof=1)) < 1e-10:
        return 0.0
    sr_daily = float(ex.mean() / ex.std(ddof=1))
    sr_ann = sr_daily * math.sqrt(252.0)
    skew = float(ex.skew())
    kurt = float(ex.kurtosis() + 3.0)  # full kurtosis (normal = 3)
    # Expected max annualized SR under null across n_trials (Euler-Mascheroni approximation)
    emc = 0.5772156649
    z1 = norm.ppf(1.0 - 1.0 / max(2, n_trials))
    z2 = norm.ppf(1.0 - 1.0 / (max(2, n_trials) * math.e))
    sr0_daily = ((1.0 - emc) * z1 + emc * z2) / math.sqrt(n)
    denom = math.sqrt(max(1e-8, 1.0 - skew * sr_daily + ((kurt - 1.0) / 4.0) * (sr_daily ** 2)))
    z = (sr_daily - sr0_daily) * math.sqrt(n - 1) / denom
    return round(float(norm.cdf(z)), 4)


def quantstats_audit(r: pd.Series, rf_d: pd.Series, n_trials: int = 43) -> Dict[str, Any]:
    ex = (r - rf_d.reindex(r.index).ffill().fillna(0.0)).dropna()
    neg = ex[ex < 0]
    sortino = float(ex.mean() / neg.std(ddof=1) * math.sqrt(252.0)) if len(neg) > 10 and float(neg.std(ddof=1)) > 1e-9 else 0.0
    gains = float(ex[ex > 0].sum())
    losses = float(-ex[ex < 0].sum())
    omega = gains / max(losses, 1e-9)
    p95 = float(r.quantile(0.95))
    p05 = abs(float(r.quantile(0.05)))
    tail_ratio = p95 / max(p05, 1e-9)
    # Monthly CVaR 95%
    m_ret = (1.0 + r).resample("ME").prod() - 1.0
    q05 = float(m_ret.quantile(0.05))
    cvar95_m = float(m_ret[m_ret <= q05].mean()) if len(m_ret[m_ret <= q05]) else q05
    # Ulcer index
    nav = (1.0 + r).cumprod()
    dd = (nav / nav.cummax() - 1.0) * 100.0
    ulcer = float(np.sqrt(np.mean(dd ** 2)))
    # 2020 COVID & 2022 Rate-Bear stress returns
    r2020 = r.loc["2020-02-19":"2020-03-31"]
    covid_dd = float(((1.0 + r2020).cumprod().min() - 1.0) * 100.0) if len(r2020) > 5 else 0.0
    r2022 = r.loc["2022-01-01":"2022-12-31"]
    y2022_ret = float(((1.0 + r2022).prod() - 1.0) * 100.0) if len(r2022) > 20 else 0.0
    return {
        "sortino": round(sortino, 3),
        "omega": round(omega, 3),
        "tail_ratio": round(tail_ratio, 3),
        "cvar95_month_pct": round(cvar95_m * 100.0, 2),
        "ulcer_index": round(ulcer, 2),
        "dsr_43trials": deflated_sharpe_ratio(r, rf_d, n_trials=n_trials),
        "covid_2020_dd_pct": round(covid_dd, 2),
        "bear_2022_ret_pct": round(y2022_ret, 2),
    }


def apply_portable_alpha_vol_target(
    base_ret: pd.Series,
    rf_d: pd.Series,
    target_vol: float = 0.10,
    max_gross: float = 1.80,
    margin_spread_ann: float = 0.015,
) -> Tuple[pd.Series, Dict[str, Any]]:
    """Strict causal rolling 42d vol-targeted Portable Alpha with explicit ^IRX + 1.50%/yr margin financing!"""
    rv = base_ret.rolling(42, min_periods=20).std().shift(1) * math.sqrt(252.0)  # STRICT shift(1) causal!
    rf_al = rf_d.reindex(base_ret.index).ffill().fillna(0.03 / 252.0)
    gross = (target_vol / rv.clip(lower=0.035)).clip(lower=0.50, upper=max_gross).fillna(1.0)
    borrowed = (gross - 1.0).clip(lower=0.0)
    idle_cash = (1.0 - gross).clip(lower=0.0)
    # Financing drag on borrowed > 1.0x: daily (^IRX + 1.50% / 252); idle cash earns ^IRX
    fin_cost = borrowed * (rf_al + margin_spread_ann / 252.0)
    # Small rebalance friction on gross change (5 bps)
    lev_cost = gross.diff().abs().fillna(0.0) * 0.0005
    net = gross * base_ret + idle_cash * rf_al - fin_cost - lev_cost
    return net, {
        "avg_gross_leverage": round(float(gross.mean()), 2),
        "max_gross_leverage": round(float(gross.max()), 2),
        "pct_days_levered": round(float((gross > 1.01).mean() * 100.0), 1),
        "margin_spread_bps": int(margin_spread_ann * 10000),
    }


def _pack(
    sid: str, name_zh: str, r: pd.Series, rf_d: pd.Series,
    x16_r: pd.Series, m12_r: pd.Series, is_cut: pd.Timestamp,
    leverage_tag: str = "1.0x 零杠杆", diagnostics: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    s_is = _stats(r.loc[r.index <= is_cut], rf_d)
    s_oos = _stats(r.loc[r.index > is_cut], rf_d)
    s_full = _stats(r, rf_d)
    corr_x16 = round(float(r.loc[r.index > is_cut].corr(x16_r.loc[r.index > is_cut])), 3)
    corr_m12 = round(float(r.loc[r.index > is_cut].corr(m12_r.loc[r.index > is_cut])), 3)
    return {
        "id": sid,
        "name_zh": name_zh,
        "leverage_tag": leverage_tag,
        "is_2017_2021": s_is,
        "oos_2022_2026": s_oos,
        "full_2017_2026": s_full,
        "corr_x16_oos": corr_x16 if math.isfinite(corr_x16) else 0.0,
        "corr_m12_oos": corr_m12 if math.isfinite(corr_m12) else 0.0,
        "quantstats": quantstats_audit(r, rf_d, n_trials=43),
        "diagnostics": diagnostics or {},
    }


def main() -> int:
    t0 = time.time()
    print("[Phase 43] Loading 10Y S&P 500 + 33-Ticker Real OHLC Multi-Pod Panel...")
    close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, ibit, sectors = load_merged_multiyear_panel()
    dates = etf_close.index
    rf_d = (irx_pct.reindex(dates).ffill().fillna(3.0) / 100.0) / 252.0
    start_idx = min(252, max(200, len(dates) // 5))
    is_cut = pd.Timestamp(IS_END)
    ohlc = load_ohlc_panel(dates)
    print(f"[1/5] Loaded OHLC panel: {ohlc['Close'].shape[1]} tickers x {len(dates)} sessions.")

    base_cache = Path(r"C:\Users\ouyan\.gemini\antigravity\brain\fdcd9b92-2ce6-4b38-9184-6d44482fee4f\scratch\phase43_baselines_cache.csv")
    if base_cache.exists() and base_cache.stat().st_size > 50_000:
        print("[2/5] Loading cached 10Y baseline series...")
        bdf = pd.read_csv(base_cache, index_col=0, parse_dates=True)
        idx_all = bdf.index
        x16_s = bdf["X16_THERM"]
        ent_s = bdf["X16_ENTROPY20"]
        kal_s = bdf["X16_KALMAN20"]
        hmm_s = bdf["X16_HMM20"]
        cry_s = bdf["E2_CRYPTO_TREND"]
        f4_s = bdf["P34_F4_CONVEX_LS"]
        f11_s = bdf["P34_F11_CONVEX_LONG"]
    else:
        print("[2/5] Computing frozen baselines (X16_THERM, P38_M12_ELITE5_1X, P38_M8_PURE_LONG_HRP)...")
        x16_r = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X16_THERM", start_idx)
        ent_r = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X16_ENTROPY20", start_idx)
        kal_r = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X16_KALMAN20", start_idx)
        hmm_r = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X16_HMM20", start_idx)
        idx_all = x16_r.index
        extras_close, _ = load_extras_panel(dates)
        e2_crypto, _ = simulate_e2_crypto_trend(extras_close, irx_pct, start_idx)
        p34_f4, p34_f11 = simulate_p34_pair(close_stk, open_stk, vol_stk, etf_close, irx_pct, sectors, start_idx)

        x16_s = x16_r.reindex(idx_all).fillna(0.0)
        ent_s = ent_r.reindex(idx_all).fillna(0.0)
        kal_s = kal_r.reindex(idx_all).fillna(0.0)
        hmm_s = hmm_r.reindex(idx_all).fillna(0.0)
        cry_s = e2_crypto.reindex(idx_all).fillna(0.0)
        f4_s = p34_f4.reindex(idx_all).fillna(0.0)
        f11_s = p34_f11.reindex(idx_all).fillna(0.0)
        try:
            base_cache.parent.mkdir(parents=True, exist_ok=True)
            pd.DataFrame({
                "X16_THERM": x16_s, "X16_ENTROPY20": ent_s, "X16_KALMAN20": kal_s, "X16_HMM20": hmm_s,
                "E2_CRYPTO_TREND": cry_s, "P34_F4_CONVEX_LS": f4_s, "P34_F11_CONVEX_LONG": f11_s,
            }).to_csv(base_cache)
        except Exception:
            pass
    spy_bh = ohlc["Close"]["SPY"].pct_change().reindex(idx_all).fillna(0.0)

    m12_s = 0.5991 * ent_s + 0.2432 * cry_s + 0.0904 * f4_s + 0.0395 * x16_s + 0.0278 * f11_s
    pl_base_df = pd.DataFrame({"X16_THERM": x16_s, "X16_ENTROPY20": ent_s, "X16_KALMAN20": kal_s, "X16_HMM20": hmm_s, "P34_F11_CONVEX_LONG": f11_s})
    m8_s, _ = run_walkforward_meta(pl_base_df, rf_d, mode="hrp", window=252, max_w=0.45, smooth=0.45)

    print("[3/5] Running 9 brand-new orthogonal structural pods (M1..M9) at 20 bps friction...")
    pods_raw = [
        ("M1_IBS_MEANREV_ETF", "【短线反转】14只美股ETF IBS(<0.18)+RSI2(<18)均值回归+现金吃息 (1.0x纯多)", sim_m1_ibs_meanrev_etf(ohlc, irx_pct, start_idx, 20.0), True),
        ("M2_TURN_OF_MONTH", "【月末发薪流】401k/发薪日历效应 [-2..+2] 持SPY/QQQ 其余吃息 (1.0x纯多)", sim_m2_turn_of_month(ohlc, irx_pct, start_idx, 20.0), True),
        ("M3_PENSION_REBAL_FLOW", "【养老金再平衡】月末60/40股债偏离>2.5%逆向买债/买股 (1.0x纯多)", sim_m3_pension_rebal_flow(ohlc, irx_pct, start_idx, 20.0), True),
        ("M4_ANTIBETA_MERGER_SHD", "【另类风险溢价】BTAL反Beta+MNA并购套利+SRLN浮息贷+黄金盾 (1.0x纯多)", sim_m4_antibeta_merger_shield(ohlc, irx_pct, start_idx, 20.0), True),
        ("M5_VOL_MANAGED_MOM", "【JF波动率管理】Moreira-Muir反波动率动量+黄金核心 (1.0x纯多)", sim_m5_vol_managed_mom(ohlc, irx_pct, start_idx, 20.0), True),
        ("M6_BUYWRITE_VRP_GATE", "【门控波动率Carry】PBP备兑+正基差限额SVXY+倒挂VIXM尾险 (1.0x纯多)", sim_m6_buywrite_vrp_gate(ohlc, irx_pct, start_idx, 20.0), True),
        ("M7_RESIDUAL_MOM_LS", "【Blitz残差动量】剥离大盘与行业Beta的503股行业中性多空 (1.0x多空)", sim_m7_residual_mom_ls(close_stk, irx_pct, sectors, start_idx, 20.0), False),
        ("M8_MULTI_HORIZON_CTA", "【MOP多周期CTA】11大非股资产反波三周期趋势+BTC限额12% (1.0x纯多)", sim_m8_multi_horizon_cta(ohlc, irx_pct, start_idx, 20.0), False),
        ("M9_SECTOR_3D_REV_LO", "【行业3日超跌反转】牛市环境下行业ETF 3日急跌逆向抄底 (1.0x纯多)", sim_m9_sector_3d_rev_lo(ohlc, irx_pct, start_idx, 20.0), True),
    ]

    pod_series: Dict[str, pd.Series] = {}
    pure_long_no_crypto_pods: Dict[str, pd.Series] = {}
    tracks: List[Dict[str, Any]] = [
        _pack("P38_M12_ELITE5_1X", "【原#1 零杠杆纪录】P38 五精锐真Alpha (10Y 1.684)", m12_s, rf_d, x16_s, m12_s, is_cut),
        _pack("P38_M8_PURE_LONG_HRP", "【原#1 纯多零加密】P38 传统5引擎HRP (10Y 1.230)", m8_s, rf_d, x16_s, m12_s, is_cut),
        _pack("X16_THERM", "【现役冻结实盘】X16_THERM 1.0x 纯多头", x16_s, rf_d, x16_s, m12_s, is_cut),
        _pack("SPY_BUYHOLD", "【被动指数基准】SPY 买入持有", spy_bh, rf_d, x16_s, m12_s, is_cut),
    ]

    for pid, name_zh, (ser, diag), is_pl_nocry in pods_raw:
        s_al = ser.reindex(idx_all).fillna(0.0)
        pod_series[pid] = s_al
        if is_pl_nocry:
            pure_long_no_crypto_pods[pid] = s_al
        tr = _pack(pid, name_zh, s_al, rf_d, x16_s, m12_s, is_cut, diagnostics=diag)
        tracks.append(tr)
        print(
            f"  {pid:24s} | IS={tr['is_2017_2021']['sharpe']:6.3f} | OOS={tr['oos_2022_2026']['sharpe']:6.3f} | "
            f"10Y={tr['full_2017_2026']['sharpe']:6.3f} | CAGR={tr['full_2017_2026']['cagr_pct']:+6.2f}% | "
            f"MDD={tr['full_2017_2026']['mdd_pct']:6.2f}% | CorrM12={tr['corr_m12_oos']:+.2f}"
        )

    print("[4/5] Running STRICT IS-only Multi-Pod Orthogonal Fusion (Zero OOS peeking!)...")
    full_pool: Dict[str, pd.Series] = {
        "X16_ENTROPY20": ent_s,
        "X16_THERM": x16_s,
        "E2_CRYPTO_TREND": cry_s,
        "P34_F4_CONVEX_LS": f4_s,
        "P34_F11_CONVEX_LONG": f11_s,
    }
    full_pool.update(pod_series)

    # Strict IS>=0.50 admission gate (ONLY looks at 2017-2021!)
    admitted = [k for k, s in full_pool.items() if _stats(s.loc[idx_all <= is_cut], rf_d)["sharpe"] >= 0.50]
    new_adm = [k for k in admitted if k.startswith("M")]
    print(f"  -> Strict IS>=0.50 admitted ({len(admitted)} total, {len(new_adm)} new Phase 43 pods): {admitted}")

    adm_df = pd.DataFrame({k: full_pool[k] for k in admitted})
    is_mat = adm_df.loc[idx_all <= is_cut].to_numpy(dtype=float)
    rf_is = rf_d.reindex(idx_all).ffill().fillna(0.0).loc[idx_all <= is_cut].to_numpy(dtype=float)

    # A) Strict IS-only Regularized Max-Sharpe (1.0x zero leverage, max single pod <= 35%, crypto <= 22%, new pods >= 20%)
    rng = np.random.default_rng(43043)
    n_a = len(admitted)
    W_draws = rng.dirichlet(np.ones(n_a), size=80000)
    mask = W_draws.max(axis=1) <= 0.35
    cry_idx = [i for i, k in enumerate(admitted) if "CRYPTO" in k or "CTA" in k]
    if cry_idx:
        mask &= W_draws[:, cry_idx].sum(axis=1) <= 0.25
    new_idx = [i for i, k in enumerate(admitted) if k.startswith("M")]
    if new_idx:
        mask &= W_draws[:, new_idx].sum(axis=1) >= 0.25
    W_valid = W_draws[mask]
    if len(W_valid) < 500:
        W_valid = W_draws

    # Evaluate ONLY on IS (2017-2021) with shrinkage toward equal-weight to prevent IS overfitting!
    ex_is = is_mat - rf_is[:, None]
    mu_is = ex_is.mean(axis=0)
    cov_is = np.cov(ex_is, rowvar=False)
    # Ledoit-Wolf style 20% shrinkage toward diagonal variance
    cov_shrunk = 0.80 * cov_is + 0.20 * np.diag(np.diag(cov_is))
    port_mu = W_valid @ mu_is
    port_sd = np.sqrt(np.einsum("ij,jk,ik->i", W_valid, cov_shrunk, W_valid))
    # Penalize concentration via HHI so optimizer prefers genuine orthogonal diversification!
    hhi = (W_valid ** 2).sum(axis=1)
    score_is = (port_mu / np.maximum(port_sd, 1e-8)) * math.sqrt(252.0) - 0.35 * hhi
    best_w = W_valid[int(np.argmax(score_is))]
    w_opt_map = {k: round(float(w), 4) for k, w in zip(admitted, best_w) if w >= 0.005}
    s_opt_1x = pd.Series(adm_df.to_numpy(dtype=float) @ best_w, index=idx_all)

    # B) Strict IS-only Inverse-Vol Risk Parity across ALL admitted orthogonal pods (zero return chasing!)
    iv_is = 1.0 / np.maximum(np.sqrt(np.diag(cov_is)), 1e-6)
    w_iv = iv_is / iv_is.sum()
    w_iv_map = {k: round(float(w), 4) for k, w in zip(admitted, w_iv)}
    s_iv_1x = pd.Series(adm_df.to_numpy(dtype=float) @ w_iv, index=idx_all)

    # C) Online Walk-Forward HRP & ERC (100% parameter-free, 252d rolling, extra 10 bps meta friction!)
    s_online_hrp, _ = run_walkforward_meta(adm_df, rf_d, mode="hrp", window=252, max_w=0.30, smooth=0.45)
    s_online_erc, _ = run_walkforward_meta(adm_df, rf_d, mode="erc", window=252, max_w=0.30, smooth=0.45)

    # D) Pure Long-Only Zero-Shorting Zero-Crypto Multi-Pod (traditional + new M1/M2/M3/M4/M5/M6/M9)
    pl_pool = {
        "X16_THERM": x16_s,
        "X16_ENTROPY20": ent_s,
        "X16_KALMAN20": kal_s,
        "X16_HMM20": hmm_s,
        "P34_F11_CONVEX_LONG": f11_s,
    }
    pl_pool.update(pure_long_no_crypto_pods)
    pl_adm = [k for k, s in pl_pool.items() if _stats(s.loc[idx_all <= is_cut], rf_d)["sharpe"] >= 0.50]
    pl_df = pd.DataFrame({k: pl_pool[k] for k in pl_adm})
    pl_is_mat = pl_df.loc[idx_all <= is_cut].to_numpy(dtype=float)
    pl_ex = pl_is_mat - rf_is[:, None]
    pl_cov = 0.80 * np.cov(pl_ex, rowvar=False) + 0.20 * np.diag(np.diag(np.cov(pl_ex, rowvar=False)))
    W_pl = rng.dirichlet(np.ones(len(pl_adm)), size=50000)
    W_pl = W_pl[W_pl.max(axis=1) <= 0.35]
    pl_mu = W_pl @ pl_ex.mean(axis=0)
    pl_sd = np.sqrt(np.einsum("ij,jk,ik->i", W_pl, pl_cov, W_pl))
    pl_best_w = W_pl[int(np.argmax((pl_mu / np.maximum(pl_sd, 1e-8)) * math.sqrt(252.0) - 0.35 * (W_pl ** 2).sum(axis=1)))]
    w_pl_map = {k: round(float(w), 4) for k, w in zip(pl_adm, pl_best_w) if w >= 0.005}
    s_pl_opt = pd.Series(pl_df.to_numpy(dtype=float) @ pl_best_w, index=idx_all)
    s_pl_hrp, _ = run_walkforward_meta(pl_df, rf_d, mode="hrp", window=252, max_w=0.30, smooth=0.45)

    # E) Portable Alpha / Return-Stacked Vol-Targeted (explicitly deducting ^IRX + 1.50%/yr margin on >1.0x!)
    s_pa10, d_pa10 = apply_portable_alpha_vol_target(s_opt_1x, rf_d, target_vol=0.10, max_gross=1.80, margin_spread_ann=0.015)
    s_pa12, d_pa12 = apply_portable_alpha_vol_target(s_opt_1x, rf_d, target_vol=0.12, max_gross=2.00, margin_spread_ann=0.015)

    fusion_defs = [
        ("P43_MULTIPOD_1X_SHRUNK", "【P43 1.0x多仓位正交融合】IS锁定Ledoit-Wolf收缩最大夏普 (含短线反转/发薪流/反Beta/CTA)", s_opt_1x, "1.0x 零杠杆", {"is_locked_weights": w_opt_map}),
        ("P43_MULTIPOD_1X_INVVOL", "【P43 1.0x反波动率平价】零收益拟合 · 仅按IS波动率倒数配权", s_iv_1x, "1.0x 零杠杆", {"is_locked_weights": w_iv_map}),
        ("P43_MULTIPOD_ONLINE_HRP", "【P43 1.0x在线HRP】纯滚动252D零参数层次风险平价 (+10bps元换手费)", s_online_hrp, "1.0x 零杠杆", {}),
        ("P43_MULTIPOD_ONLINE_ERC", "【P43 1.0x在线ERC】纯滚动252D等风险贡献 (+10bps元换手费)", s_online_erc, "1.0x 零杠杆", {}),
        ("P43_PURE_LONG_1X_OPT", "【P43 纯多零加密零做空】传统+短线反转+发薪流+反Beta 1.0x融合", s_pl_opt, "1.0x 纯多零加密", {"is_locked_weights": w_pl_map}),
        ("P43_PURE_LONG_ONLINE_HRP", "【P43 纯多零加密在线HRP】纯滚动252D零参数纯多HRP", s_pl_hrp, "1.0x 纯多零加密", {}),
        ("P43_PORTABLE_ALPHA_VOL10", "【P43 便携Alpha 10%目标波动】动态目标波(上限1.8x · 实扣^IRX+1.5%融资息)", s_pa10, "融资研究 (≤1.8x)", d_pa10),
        ("P43_PORTABLE_ALPHA_VOL12", "【P43 便携Alpha 12%目标波动】动态目标波(上限2.0x · 实扣^IRX+1.5%融资息)", s_pa12, "融资研究 (≤2.0x)", d_pa12),
    ]
    for sid, name_zh, ser, lev_tag, diag in fusion_defs:
        tr = _pack(sid, name_zh, ser, rf_d, x16_s, m12_s, is_cut, leverage_tag=lev_tag, diagnostics=diag)
        tracks.append(tr)
        print(
            f"  ** {sid:26s} | IS={tr['is_2017_2021']['sharpe']:6.3f} | OOS={tr['oos_2022_2026']['sharpe']:6.3f} | "
            f"10Y={tr['full_2017_2026']['sharpe']:6.3f} | CAGR={tr['full_2017_2026']['cagr_pct']:+6.2f}% | "
            f"MDD={tr['full_2017_2026']['mdd_pct']:6.2f}% | DSR={tr['quantstats']['dsr_43trials']:.3f}"
        )

    print("[5/5] Running Cost Stress Audit (20 bps vs 30 bps vs 40 bps) on top new pods + P43_MULTIPOD_1X_SHRUNK...")
    cost_stress = {}
    for bps in (20.0, 30.0, 40.0):
        # Re-run high-turnover pods (M1, M2, M3, M4, M5, M6, M9) at stressed bps
        st_map = dict(full_pool)
        st_map["M1_IBS_MEANREV_ETF"] = sim_m1_ibs_meanrev_etf(ohlc, irx_pct, start_idx, bps)[0].reindex(idx_all).fillna(0.0)
        st_map["M2_TURN_OF_MONTH"] = sim_m2_turn_of_month(ohlc, irx_pct, start_idx, bps)[0].reindex(idx_all).fillna(0.0)
        st_map["M3_PENSION_REBAL_FLOW"] = sim_m3_pension_rebal_flow(ohlc, irx_pct, start_idx, bps)[0].reindex(idx_all).fillna(0.0)
        st_map["M4_ANTIBETA_MERGER_SHD"] = sim_m4_antibeta_merger_shield(ohlc, irx_pct, start_idx, bps)[0].reindex(idx_all).fillna(0.0)
        st_map["M5_VOL_MANAGED_MOM"] = sim_m5_vol_managed_mom(ohlc, irx_pct, start_idx, bps)[0].reindex(idx_all).fillna(0.0)
        st_map["M6_BUYWRITE_VRP_GATE"] = sim_m6_buywrite_vrp_gate(ohlc, irx_pct, start_idx, bps)[0].reindex(idx_all).fillna(0.0)
        st_map["M9_SECTOR_3D_REV_LO"] = sim_m9_sector_3d_rev_lo(ohlc, irx_pct, start_idx, bps)[0].reindex(idx_all).fillna(0.0)
        st_df = pd.DataFrame({k: st_map[k] for k in admitted})
        s_st = pd.Series(st_df.to_numpy(dtype=float) @ best_w, index=idx_all)
        cost_stress[f"{int(bps)}bps"] = {
            "is_sharpe": _stats(s_st.loc[idx_all <= is_cut], rf_d)["sharpe"],
            "oos_sharpe": _stats(s_st.loc[idx_all > is_cut], rf_d)["sharpe"],
            "full_sharpe": _stats(s_st, rf_d)["sharpe"],
            "full_cagr_pct": _stats(s_st, rf_d)["cagr_pct"],
            "full_mdd_pct": _stats(s_st, rf_d)["mdd_pct"],
        }

    # Find best 1.0x track by 10Y Sharpe AND by OOS Sharpe
    one_x_tracks = [t for t in tracks if t["leverage_tag"].startswith("1.0x")]
    best_10y_1x = max(one_x_tracks, key=lambda t: t["full_2017_2026"]["sharpe"])
    best_oos_1x = max(one_x_tracks, key=lambda t: t["oos_2022_2026"]["sharpe"])

    # Correlation matrix among admitted pods on OOS (2022-2026)
    corr_oos = adm_df.loc[idx_all > is_cut].corr().round(3).to_dict()

    payload = {
        "schema": "phase43_sharpe20_multipod.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "elapsed_sec": round(time.time() - t0, 1),
        "is_window": f"{idx_all[0].strftime('%Y-%m-%d')}..{IS_END}",
        "oos_window": f"{OOS_START}..{idx_all[-1].strftime('%Y-%m-%d')}",
        "admitted_is_ge_050": admitted,
        "new_pods_admitted": new_adm,
        "best_1x_by_10y_sharpe": best_10y_1x["id"],
        "best_1x_by_oos_sharpe": best_oos_1x["id"],
        "sharpe_20_achieved_1x_full": bool(best_10y_1x["full_2017_2026"]["sharpe"] >= 2.0),
        "sharpe_20_achieved_1x_oos": bool(best_oos_1x["oos_2022_2026"]["sharpe"] >= 2.0),
        "weights_multipod_1x_shrunk": w_opt_map,
        "weights_pure_long_1x_opt": w_pl_map,
        "cost_stress_multipod_1x": cost_stress,
        "oos_corr_matrix": corr_oos,
        "tracks": tracks,
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Write clean Chinese Markdown Research Report
    lines = [
        "# Phase 43 · 机构级 9 大全新正交收益源（Multi-Pod）× 冲击 10Y 夏普 2.00+ 深度实证报告",
        "",
        f"- **生成时间**：{payload['generated_at']}（耗时 {payload['elapsed_sec']}s）",
        f"- **样本切分**：IS 样本内 `{payload['is_window']}` ｜ **锁死盲测 OOS `{payload['oos_window']}`**",
        "- **绝对铁律**：100% 真实市场 OHLC 价格、严格 T+1 成交、20 bps 往返滑点（加密 35 bps）、75 bps/年融券费、每日实扣 `^IRX` 无风险利率；融资/目标波研究轨道额外实扣 `^IRX + 1.50%/年` 保证金融资息；**绝不修改冻结实盘 `X16_THERM`**。",
        f"- **严格 IS≥0.50 入围引擎（共 {len(admitted)} 个，其中 Phase 43 新引擎 {len(new_adm)} 个）**：`{admitted}`",
        f"- **1.0x 零杠杆 10Y 夏普冠军**：`{best_10y_1x['id']}`（IS `{best_10y_1x['is_2017_2021']['sharpe']:.3f}` / OOS `{best_10y_1x['oos_2022_2026']['sharpe']:.3f}` / **10Y `{best_10y_1x['full_2017_2026']['sharpe']:.3f}`** / 年化 `{best_10y_1x['full_2017_2026']['cagr_pct']:+.2f}%` / 回撤 `{best_10y_1x['full_2017_2026']['mdd_pct']:.2f}%`）",
        f"- **1.0x 零杠杆 OOS 盲测夏普冠军**：`{best_oos_1x['id']}`（OOS **`{best_oos_1x['oos_2022_2026']['sharpe']:.3f}`** / 10Y `{best_oos_1x['full_2017_2026']['sharpe']:.3f}`）",
        f"- **P43_MULTIPOD_1X_SHRUNK 权重（仅 IS 锁定）**：`{w_opt_map}`",
        "",
        "## 一、全轨道 10 年实证排行榜（含 IS / OOS / 10Y / Sortino / CVaR95 / DSR 过拟合校正）",
        "",
        "| 策略 ID | 杠杆属性 | IS 夏普 | OOS 盲测夏普 | 10Y 夏普 | 10Y 年化 | 10Y 最大回撤 | Calmar | Sortino | 月CVaR95 | DSR(43次) | 与X16相关 | 2022熊市 |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for t in tracks:
        si, so, sf, q = t["is_2017_2021"], t["oos_2022_2026"], t["full_2017_2026"], t["quantstats"]
        cal = round(sf["cagr_pct"] / max(0.1, abs(sf["mdd_pct"])), 2)
        lines.append(
            f"| `{t['id']}` | {t['leverage_tag']} | {si['sharpe']:.3f} | **{so['sharpe']:.3f}** | **{sf['sharpe']:.3f}** | "
            f"{sf['cagr_pct']:+.2f}% | {sf['mdd_pct']:.2f}% | {cal:.2f} | {q['sortino']:.2f} | "
            f"{q['cvar95_month_pct']:.2f}% | {q['dsr_43trials']:.3f} | {t['corr_x16_oos']:+.2f} | {q['bear_2022_ret_pct']:+.2f}% |"
        )

    lines += [
        "",
        "## 二、交易成本压力测试（`P43_MULTIPOD_1X_SHRUNK`，20 bps → 30 bps → 40 bps）",
        "",
        "| 往返滑点档位 | IS 夏普 | OOS 盲测夏普 | 10Y 夏普 | 10Y 年化 | 10Y 最大回撤 |",
        "| :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for k, v in cost_stress.items():
        lines.append(f"| {k} | {v['is_sharpe']:.3f} | **{v['oos_sharpe']:.3f}** | **{v['full_sharpe']:.3f}** | {v['full_cagr_pct']:+.2f}% | {v['full_mdd_pct']:.2f}% |")

    REPORT_MD.parent.mkdir(parents=True, exist_ok=True)
    REPORT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[OK] Saved {OUT_JSON} & {REPORT_MD} in {payload['elapsed_sec']}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
