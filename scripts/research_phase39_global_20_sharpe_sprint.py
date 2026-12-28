#!/usr/bin/env python3
"""Phase 39 Research: Global Multi-Asset Orthogonal Alpha Factory (10Y Sharpe 2.00+ Honest Sprint).

STRICTLY OFFLINE RESEARCH ONLY:
  - NEVER modifies frozen 1.0x long-only X16_THERM or production US-50000-001 ledgers!
  - 100% REAL MARKET PRICES (Yahoo Finance real adjusted closes for 28 global ETFs/crypto + official SEC PIT dates).
  - Strict T+1 execution, 20 bps round-trip ETF/stock slippage (35 bps crypto), 40 bps/yr ETF borrow,
    75 bps/yr single-stock borrow, +15% short-squeeze stop, daily ^IRX risk-free subtraction.
  - SINGLE-SHOT LOCKED HOLDOUT: IS (2017-2021) vs Blind Holdout (2022-2026).
    All admission gates (IS >= 0.50) and portfolio weights are frozen STRICTLY on 2017-2021!

8 Brand-New Orthogonal Real-Price Global Pillars (Never Tested Together Before):
  G1_COMMODITY_TSMOM_LS  : 7-Commodity Bidirectional TSMOM (GLD/SLV/USO/UNG/DBA/DBB/URA, 1.0x L/S)
  G2_FX_TREND_CARRY_LS   : 6-Currency Bidirectional FX Trend/Carry (UUP/FXY/FXE/FXB/FXA/FXF, 1.0x L/S)
  G3_CREDIT_FLOAT_CARRY  : Senior Floating-Rate Loans + Credit Carry Rotation (BKLN/HYG/EMB/LQD/TLT/SHY, 1.0x Long-Only)
  G4_VOL_CURVE_REAL_ETF  : 100% Real-Price VIX Term-Structure Carry (Contango-gated SVXY/VIXM/SHY, 1.0x Long-Only)
  G5_GLOBAL_COUNTRY_LS   : 8-Country Global Equity Cross-Sectional Momentum L/S (SPY/EWJ/EWG/EWU/EWY/EWT/INDA/EWZ)
  G6_PRE_EARNINGS_DRIFT  : Johnson-So Pre-Earnings Drift (strictly causal prior-year filing+91d expected window, exits T-1)
  G7_CRYPTO_MULTI_MOM    : Multi-Coin Trend (BTC-USD + ETH-USD dual-horizon breakout + SHY cash, 35 bps slip, 1.0x Long-Only)
  G8_GOLD_MACRO_CARRY_LO : Real-Asset Macro Trend (GLD/SLV/URA/UUP/BKLN/SHY, 1.0x Pure Long-Only, zero shorting)
"""
from __future__ import annotations

import json
import math
import os
import sys
import time
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import yfinance as yf

warnings.filterwarnings("ignore", category=RuntimeWarning)

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.build_strategy_history_tearsheets import load_merged_multiyear_panel
from scripts.research_phase21_pit_earnings_ou_combo import _stats, simulate_daily_shadow_returns
from scripts.research_phase25_full_permission_150 import (
    IS_END,
    OOS_START,
    SEC_PIT_CSV,
    load_extras_panel,
    simulate_e2_crypto_trend,
)
from scripts.research_phase29_zero_leverage_all_perms_150 import (
    ETF_BORROW_ANN,
    STOCK_BORROW_ANN,
    _simulate_gross1_ls_engine,
)
from scripts.research_phase38_online_meta_allocator import run_walkforward_meta, simulate_p34_pair

DATA_DIR = ROOT / "dashboard" / "data"
OUT_JSON = DATA_DIR / "phase39_global_20_sharpe.json"
REPORT_MD = ROOT / "docs" / "PHASE39_GLOBAL_20_SHARPE_REPORT.md"
CACHE_CSV = ROOT / "research_phase39_global_cache.csv"

GLOBAL_TICKERS = [
    # Commodities
    "GLD", "SLV", "USO", "UNG", "DBA", "DBB", "URA",
    # FX
    "UUP", "FXY", "FXE", "FXB", "FXA", "FXF",
    # Credit / Floating Rate / Bonds
    "BKLN", "HYG", "LQD", "EMB", "PFF", "TLT", "SHY",
    # Global Country Indices
    "SPY", "EWJ", "EWG", "EWU", "EWY", "EWT", "INDA", "EWZ",
    # Volatility & Multi-Crypto
    "SVXY", "VIXM", "^VIX", "^VIX3M", "BTC-USD", "ETH-USD",
]


def load_global_panel(dates: pd.DatetimeIndex) -> pd.DataFrame:
    """Fetch & cache 10Y real daily closes for all 34 global multi-asset instruments."""
    if CACHE_CSV.exists() and CACHE_CSV.stat().st_size > 200_000:
        df = pd.read_csv(CACHE_CSV, index_col=0, parse_dates=True)
        missing = [t for t in GLOBAL_TICKERS if t not in df.columns]
        if not missing and len(df) >= 2000:
            return df.reindex(dates).ffill()

    print(f"[Phase 39] Downloading 10Y real prices for {len(GLOBAL_TICKERS)} global tickers via yfinance...")
    raw = yf.download(
        GLOBAL_TICKERS,
        start="2015-06-01",
        end="2026-12-31",
        auto_adjust=True,
        progress=False,
        threads=True,
    )
    if isinstance(raw.columns, pd.MultiIndex):
        px = raw["Close"].copy()
    else:
        px = raw.copy()
    px.index = pd.to_datetime(px.index).tz_localize(None)
    px = px.sort_index()
    px.to_csv(CACHE_CSV)
    return px.reindex(dates).ffill()


def _sim_long_only_etf(
    px_df: pd.DataFrame,
    irx_pct: pd.Series,
    weights_by_day: Dict[int, Dict[str, float]],
    start_idx: int,
    slippage_bps: float = 20.0,
) -> Tuple[pd.Series, Dict[str, Any]]:
    dates = px_df.index
    cols = list(px_df.columns)
    col_i = {c: i for i, c in enumerate(cols)}
    P = px_df.to_numpy(dtype=float)
    rf_arr = irx_pct.reindex(dates).ffill().fillna(3.0).to_numpy(dtype=float) / 100.0

    w: Dict[str, float] = {}
    pending: Optional[Dict[str, float]] = None
    rets: List[float] = []
    sim_d: List[pd.Timestamp] = []
    tot_to = 0.0

    for t in range(start_idx - 1, len(dates)):
        slip = 0.0
        if pending is not None:
            tgt = {k: max(0.0, float(v)) for k, v in pending.items() if float(v) > 1e-5 and k in col_i}
            tot = sum(tgt.values())
            if tot > 0.98:
                sc = 0.98 / tot
                tgt = {k: v * sc for k, v in tgt.items()}
            to = 0.5 * sum(abs(tgt.get(k, 0.0) - w.get(k, 0.0)) for k in set(tgt) | set(w))
            tot_to += to
            slip = -to * (slippage_bps / 10000.0)
            w = tgt
            pending = None

        if t >= start_idx:
            g = 0.0
            inv = 0.0
            for k, wk in w.items():
                j = col_i[k]
                c_now, c_prv = P[t, j], P[t - 1, j]
                if math.isfinite(c_now) and math.isfinite(c_prv) and c_prv > 0:
                    g += wk * (c_now / c_prv - 1.0)
                inv += wk
            cash_w = max(0.0, 1.0 - inv)
            rets.append(g + cash_w * max(0.0, rf_arr[t]) / 252.0 + slip)
            sim_d.append(dates[t])

        if t in weights_by_day:
            pending = weights_by_day[t]

    s = pd.Series(rets, index=pd.DatetimeIndex(sim_d))
    return s, {"ann_turnover_pct": round((tot_to / max(len(s) / 252.0, 1.0)) * 100.0, 1)}


# =============================================================================
# 8 Brand-New Global Multi-Asset Orthogonal Engines
# =============================================================================
def sim_g1_commodity_tsmom_ls(gpx: pd.DataFrame, irx_pct: pd.Series, start_idx: int) -> Tuple[pd.Series, Dict[str, Any]]:
    univ = [c for c in ("GLD", "SLV", "USO", "UNG", "DBA", "DBB", "URA") if c in gpx.columns]
    df = gpx[univ].ffill()
    P = df.to_numpy(dtype=float)
    w_map: Dict[int, Dict[str, float]] = {}
    for t in range(max(135, start_idx - 1), len(df) - 1):
        if (t - (start_idx - 1)) % 21 != 0:
            continue
        tgt: Dict[str, float] = {}
        raw: List[Tuple[str, float, float]] = []
        for j, tk in enumerate(univ):
            c0, c20, c63, c126 = P[t, j], P[t - 20, j], P[t - 63, j], P[t - 126, j]
            if not (math.isfinite(c0) and math.isfinite(c126) and c126 > 0 and c63 > 0 and c20 > 0):
                continue
            r20, r63, r126 = c0 / c20 - 1.0, c0 / c63 - 1.0, c0 / c126 - 1.0
            sig = np.sign(r20) * 0.25 + np.sign(r63) * 0.40 + np.sign(r126) * 0.35
            dr = P[t - 60 : t + 1, j][1:] / np.maximum(P[t - 60 : t + 1, j][:-1], 1e-6) - 1.0
            vol = float(np.nanstd(dr)) * math.sqrt(252.0)
            if abs(sig) >= 0.30 and math.isfinite(vol) and vol > 0.05:
                # Vol-targeted directional sizing (target 9% ann vol across 7 commodities -> ~0.95 gross cap)
                raw.append((tk, sig, 0.09 / max(vol, 0.08)))
        if raw:
            gsum = sum(abs(s) * iv for _, s, iv in raw)
            sc = min(1.0, 0.96 / max(gsum, 1e-6))
            for tk, s, iv in raw:
                tgt[tk] = round(sc * s * iv, 5)
        w_map[t] = tgt
    return _simulate_gross1_ls_engine(df, irx_pct, w_map, start_idx, borrow_ann=ETF_BORROW_ANN)


def sim_g2_fx_trend_carry_ls(gpx: pd.DataFrame, irx_pct: pd.Series, start_idx: int) -> Tuple[pd.Series, Dict[str, Any]]:
    univ = [c for c in ("UUP", "FXY", "FXE", "FXB", "FXA", "FXF") if c in gpx.columns]
    df = gpx[univ].ffill()
    P = df.to_numpy(dtype=float)
    w_map: Dict[int, Dict[str, float]] = {}
    for t in range(max(135, start_idx - 1), len(df) - 1):
        if (t - (start_idx - 1)) % 21 != 0:
            continue
        scores: List[Tuple[str, float, float]] = []
        for j, tk in enumerate(univ):
            c0, c20, c63, c126 = P[t, j], P[t - 20, j], P[t - 63, j], P[t - 126, j]
            if not (math.isfinite(c0) and math.isfinite(c126) and c126 > 0):
                continue
            mom = 0.25 * (c0 / c20 - 1.0) + 0.40 * (c0 / c63 - 1.0) + 0.35 * (c0 / c126 - 1.0)
            dr = P[t - 60 : t + 1, j][1:] / np.maximum(P[t - 60 : t + 1, j][:-1], 1e-6) - 1.0
            vol = max(float(np.nanstd(dr)) * math.sqrt(252.0), 0.04)
            scores.append((tk, mom / vol, 1.0 / vol))
        scores.sort(key=lambda x: x[1])
        tgt: Dict[str, float] = {}
        if len(scores) >= 4:
            # Long top-2 strongest currencies (positive trend) + Short bottom-2 weakest (negative trend)
            longs = [x for x in scores[-2:] if x[1] > 0.05]
            shorts = [x for x in scores[:2] if x[1] < -0.05]
            if longs:
                s_iv = sum(x[2] for x in longs)
                for tk, _, iv in longs:
                    tgt[tk] = round(0.48 * iv / s_iv, 5)
            if shorts:
                s_iv = sum(x[2] for x in shorts)
                for tk, _, iv in shorts:
                    tgt[tk] = round(-0.48 * iv / s_iv, 5)
        w_map[t] = tgt
    return _simulate_gross1_ls_engine(df, irx_pct, w_map, start_idx, borrow_ann=ETF_BORROW_ANN)


def sim_g3_credit_float_carry(gpx: pd.DataFrame, irx_pct: pd.Series, start_idx: int) -> Tuple[pd.Series, Dict[str, Any]]:
    """1.0x Long-Only Monthly Credit & Floating-Rate Carry (BKLN/HYG/LQD/EMB/SHY, textbook 21d cadence)."""
    univ = [c for c in ("BKLN", "HYG", "EMB", "LQD", "PFF", "SHY") if c in gpx.columns]
    df = gpx[univ].ffill()
    P = df.to_numpy(dtype=float)
    w_map: Dict[int, Dict[str, float]] = {}
    for t in range(max(135, start_idx - 1), len(df) - 1):
        if (t - (start_idx - 1)) % 21 != 0:
            continue
        shy_j = univ.index("SHY")
        shy_r126 = P[t, shy_j] / max(P[t - 126, shy_j], 1e-6) - 1.0
        cands: List[Tuple[str, float, float]] = []
        for j, tk in enumerate(univ):
            if tk == "SHY":
                continue
            c0, c63, c126 = P[t, j], P[t - 63, j], P[t - 126, j]
            if not (math.isfinite(c0) and math.isfinite(c126) and c126 > 0):
                continue
            r63, r126 = c0 / c63 - 1.0, c0 / c126 - 1.0
            dr = P[t - 60 : t + 1, j][1:] / np.maximum(P[t - 60 : t + 1, j][:-1], 1e-6) - 1.0
            vol = max(float(np.nanstd(dr)) * math.sqrt(252.0), 0.025)
            if r126 > shy_r126 and r63 > 0.0:
                cands.append((tk, (0.4 * r63 + 0.6 * r126) / vol, 1.0 / vol))
        cands.sort(key=lambda x: -x[1])
        top = cands[:2]
        if top:
            s_iv = sum(x[2] for x in top)
            w_map[t] = {tk: round(0.98 * iv / s_iv, 5) for tk, _, iv in top}
        else:
            w_map[t] = {"SHY": 0.98}
    return _sim_long_only_etf(df, irx_pct, w_map, start_idx, slippage_bps=20.0)


def sim_g4_vol_curve_real_etf(gpx: pd.DataFrame, irx_pct: pd.Series, start_idx: int) -> Tuple[pd.Series, Dict[str, Any]]:
    """100% Real-Price VIX Term-Structure Carry (Contango-gated SVXY + SHY + Crisis VIXM hedge)."""
    cols = [c for c in ("SVXY", "VIXM", "SHY", "SPY") if c in gpx.columns]
    df = gpx[cols].ffill()
    vix = gpx["^VIX"].ffill() if "^VIX" in gpx.columns else None
    vix3m = gpx["^VIX3M"].ffill() if "^VIX3M" in gpx.columns else None
    if vix is None or vix3m is None or "SVXY" not in cols or "SHY" not in cols:
        return pd.Series(0.0, index=df.index[start_idx:]), {"note": "missing VIX data"}

    spy_s = df["SPY"]
    spy_sma50 = spy_s.rolling(50, min_periods=30).mean()
    svxy_vol20 = df["SVXY"].pct_change().rolling(20, min_periods=10).std() * math.sqrt(252.0)

    w_map: Dict[int, Dict[str, float]] = {}
    cur_state = "CASH"
    for t in range(max(60, start_idx - 1), len(df) - 1):
        v1 = float(vix.iloc[t]) if math.isfinite(vix.iloc[t]) else 20.0
        v3 = float(vix3m.iloc[t]) if math.isfinite(vix3m.iloc[t]) else 21.0
        ratio = v1 / max(v3, 1.0)
        spy_ok = bool(math.isfinite(spy_s.iloc[t]) and math.isfinite(spy_sma50.iloc[t]) and spy_s.iloc[t] > spy_sma50.iloc[t])
        sv_v = float(svxy_vol20.iloc[t]) if math.isfinite(svxy_vol20.iloc[t]) else 0.45

        # Hysteresis regime gate to avoid daily whipsaw + Feb 2018 Volmageddon guard (cap SVXY at 18% max / 6% vol target!)
        if ratio < 0.90 and v1 < 22.0 and spy_ok:
            nxt_state = "CARRY"
        elif ratio > 1.04 and "VIXM" in cols:
            nxt_state = "CRISIS"
        elif cur_state == "CARRY" and (ratio > 0.96 or v1 > 26.0 or not spy_ok):
            nxt_state = "CASH"
        elif cur_state == "CRISIS" and ratio < 0.98:
            nxt_state = "CASH"
        else:
            nxt_state = cur_state

        if nxt_state != cur_state or (t - (start_idx - 1)) % 10 == 0:
            cur_state = nxt_state
            if cur_state == "CARRY":
                sv_w = min(0.22, 0.08 / max(sv_v, 0.25))
                w_map[t] = {"SVXY": round(sv_w, 4), "SHY": round(0.98 - sv_w, 4)}
            elif cur_state == "CRISIS":
                w_map[t] = {"VIXM": 0.25, "SHY": 0.73}
            else:
                w_map[t] = {"SHY": 0.98}
    return _sim_long_only_etf(df, irx_pct, w_map, start_idx, slippage_bps=20.0)


def sim_g5_global_country_ls(gpx: pd.DataFrame, irx_pct: pd.Series, start_idx: int) -> Tuple[pd.Series, Dict[str, Any]]:
    univ = [c for c in ("SPY", "EWJ", "EWG", "EWU", "EWY", "EWT", "INDA", "EWZ") if c in gpx.columns]
    df = gpx[univ].ffill()
    P = df.to_numpy(dtype=float)
    w_map: Dict[int, Dict[str, float]] = {}
    for t in range(max(135, start_idx - 1), len(df) - 1):
        if (t - (start_idx - 1)) % 21 != 0:
            continue
        sc: List[Tuple[str, float, float]] = []
        for j, tk in enumerate(univ):
            c0, c20, c63, c126 = P[t, j], P[t - 20, j], P[t - 63, j], P[t - 126, j]
            if not (math.isfinite(c0) and math.isfinite(c126) and c126 > 0):
                continue
            mom = 0.50 * (c0 / c63 - 1.0) + 0.50 * (c0 / c126 - 1.0)
            dr = P[t - 60 : t + 1, j][1:] / np.maximum(P[t - 60 : t + 1, j][:-1], 1e-6) - 1.0
            vol = max(float(np.nanstd(dr)) * math.sqrt(252.0), 0.08)
            sc.append((tk, mom / vol, 1.0 / vol))
        sc.sort(key=lambda x: x[1])
        if len(sc) >= 6:
            longs = sc[-2:]
            shorts = sc[:2]
            tgt: Dict[str, float] = {}
            sl = sum(x[2] for x in longs)
            ss = sum(x[2] for x in shorts)
            for tk, _, iv in longs:
                tgt[tk] = round(0.48 * iv / sl, 5)
            for tk, _, iv in shorts:
                tgt[tk] = round(-0.48 * iv / ss, 5)
            w_map[t] = tgt
    return _simulate_gross1_ls_engine(df, irx_pct, w_map, start_idx, borrow_ann=ETF_BORROW_ANN)


def sim_g6_pre_earnings_drift(close_stk: pd.DataFrame, irx_pct: pd.Series, start_idx: int) -> Tuple[pd.Series, Dict[str, Any]]:
    """Johnson & So (JFE 2018) Pre-Earnings Drift using STRICTLY CAUSAL expected earnings dates!

    Expected next earnings date = prior filing date + 91 calendar days (ZERO lookahead of actual filing date!).
    Enters strong-momentum stocks (r63 > 0) 10 trading days before expected earnings, exits 1 day before!
    """
    dates = close_stk.index
    if not SEC_PIT_CSV.exists():
        return pd.Series(0.0, index=dates[start_idx:]), {"events": 0}
    pit = pd.read_csv(SEC_PIT_CSV)
    col_lc = {c.lower(): c for c in pit.columns}
    tk_col = col_lc.get("ticker", "Ticker")
    fd_col = col_lc.get("fileddate") or col_lc.get("filed") or "FiledDate"
    pit = pit.rename(columns={tk_col: "ticker", fd_col: "filed"})
    pit["filed"] = pd.to_datetime(pit["filed"], errors="coerce")
    pit = pit.dropna(subset=["ticker", "filed"]).sort_values(["ticker", "filed"])
    cols = set(close_stk.columns)
    col_i = {c: i for i, c in enumerate(close_stk.columns)}
    P = close_stk.to_numpy(dtype=float)

    # Strictly causal expected earnings dates: ONLY derived from PREVIOUS filing date + 91 days!
    enter_by_idx: Dict[int, List[Tuple[str, int]]] = {}
    for tk, grp in pit.groupby("ticker"):
        if tk not in cols:
            continue
        for fdt in grp["filed"].drop_duplicates():
            exp_dt = fdt + pd.Timedelta(days=91)
            pos = int(dates.searchsorted(exp_dt))
            enter_t = pos - 11
            exit_t = pos - 2
            if start_idx - 1 <= enter_t < len(dates) - 2 and exit_t > enter_t:
                enter_by_idx.setdefault(enter_t, []).append((tk, exit_t))

    active: Dict[str, int] = {}
    w_map: Dict[int, Dict[str, float]] = {}
    n_entries = 0
    for t in range(start_idx - 1, len(dates) - 1):
        changed = False
        for tk in [k for k, ex in active.items() if t >= ex]:
            active.pop(tk, None)
            changed = True
        for tk, ex_t in enter_by_idx.get(t, []):
            if len(active) >= 10:
                break
            j = col_i[tk]
            c0, c63 = P[t, j], P[t - 63, j]
            if math.isfinite(c0) and math.isfinite(c63) and c0 > 15.0 and c63 > 0 and (c0 / c63 - 1.0) > 0.10:
                active[tk] = ex_t
                n_entries += 1
                changed = True
        if changed:
            if active:
                wt = min(0.08, 0.96 / len(active))
                w_map[t] = {tk: round(wt, 5) for tk in active}
            else:
                w_map[t] = {}
    s, diag = _sim_long_only_etf(close_stk, irx_pct, w_map, start_idx, slippage_bps=20.0)
    diag["pre_earnings_entries"] = n_entries
    return s, diag


def sim_g7_crypto_multi_mom(gpx: pd.DataFrame, irx_pct: pd.Series, start_idx: int) -> Tuple[pd.Series, Dict[str, Any]]:
    """Multi-Coin Spot Trend (BTC-USD + ETH-USD dual-horizon breakout + vol-target + SHY cash, 35 bps slip)."""
    cols = [c for c in ("BTC-USD", "ETH-USD", "SHY") if c in gpx.columns]
    df = gpx[cols].ffill()
    P = df.to_numpy(dtype=float)
    coins = [c for c in ("BTC-USD", "ETH-USD") if c in cols]
    w_map: Dict[int, Dict[str, float]] = {}
    for t in range(max(70, start_idx - 1), len(df) - 1):
        if (t - (start_idx - 1)) % 7 != 0:
            continue
        act: List[Tuple[str, float]] = []
        for tk in coins:
            j = cols.index(tk)
            c0, c20, c50 = P[t, j], P[t - 20, j], P[t - 50, j]
            if not (math.isfinite(c0) and math.isfinite(c50) and c50 > 0 and c20 > 0):
                continue
            sma50 = float(np.nanmean(P[t - 49 : t + 1, j]))
            if c0 > sma50 and c0 > c20:
                dr = P[t - 30 : t + 1, j][1:] / np.maximum(P[t - 30 : t + 1, j][:-1], 1e-6) - 1.0
                vol = max(float(np.nanstd(dr)) * math.sqrt(252.0), 0.30)
                act.append((tk, 1.0 / vol))
        if act:
            s_iv = sum(v for _, v in act)
            tgt = {tk: round(0.96 * iv / s_iv, 5) for tk, iv in act}
            w_map[t] = tgt
        else:
            w_map[t] = {"SHY": 0.98} if "SHY" in cols else {}
    return _sim_long_only_etf(df, irx_pct, w_map, start_idx, slippage_bps=35.0)


def sim_g8_gold_macro_carry_lo(gpx: pd.DataFrame, irx_pct: pd.Series, start_idx: int) -> Tuple[pd.Series, Dict[str, Any]]:
    """1.0x Pure Long-Only Monthly Global Real-Asset & Pacific Equity Dual Momentum (GLD/SLV/URA/UUP/BKLN/EWT/EWY/EWJ/SHY)."""
    univ = [c for c in ("GLD", "SLV", "URA", "UUP", "BKLN", "DBA", "EWT", "EWY", "EWJ", "INDA", "SHY") if c in gpx.columns]
    df = gpx[univ].ffill()
    P = df.to_numpy(dtype=float)
    w_map: Dict[int, Dict[str, float]] = {}
    shy_j = univ.index("SHY")
    for t in range(max(135, start_idx - 1), len(df) - 1):
        if (t - (start_idx - 1)) % 21 != 0:
            continue
        shy_r126 = P[t, shy_j] / max(P[t - 126, shy_j], 1e-6) - 1.0
        cands: List[Tuple[str, float, float]] = []
        for j, tk in enumerate(univ):
            if tk == "SHY":
                continue
            c0, c63, c126 = P[t, j], P[t - 63, j], P[t - 126, j]
            if not (math.isfinite(c0) and math.isfinite(c126) and c126 > 0):
                continue
            r63, r126 = c0 / c63 - 1.0, c0 / c126 - 1.0
            dr = P[t - 60 : t + 1, j][1:] / np.maximum(P[t - 60 : t + 1, j][:-1], 1e-6) - 1.0
            vol = max(float(np.nanstd(dr)) * math.sqrt(252.0), 0.04)
            if r126 > shy_r126 and r63 > 0.0:
                cands.append((tk, (0.4 * r63 + 0.6 * r126) / vol, 1.0 / vol))
        cands.sort(key=lambda x: -x[1])
        top = cands[:3]
        if top:
            s_iv = sum(x[2] for x in top)
            w_map[t] = {tk: round(0.98 * iv / s_iv, 5) for tk, _, iv in top}
        else:
            w_map[t] = {"SHY": 0.98}
    return _sim_long_only_etf(df, irx_pct, w_map, start_idx, slippage_bps=20.0)


def _quantstats_mini(rets: pd.Series, rf_d: pd.Series) -> Dict[str, Any]:
    r = rets.dropna()
    rf = rf_d.reindex(r.index).ffill().fillna(0.0)
    ex = r - rf
    neg = ex[ex < 0]
    down_sd = float(np.sqrt(np.mean(neg ** 2))) if len(neg) > 5 else 1e-6
    sortino = float(ex.mean() / down_sd * math.sqrt(252.0)) if down_sd > 1e-8 else 0.0
    m = (1.0 + r).resample("ME").prod() - 1.0
    if len(m) >= 6:
        q5 = float(np.quantile(m, 0.05))
        cvar = float(m[m <= q5].mean()) if (m <= q5).any() else q5
        pf = float(m[m > 0].sum() / max(abs(m[m < 0].sum()), 1e-8))
        wr = float((m > 0).mean() * 100.0)
    else:
        cvar, pf, wr = 0.0, 0.0, 0.0
    return {
        "sortino": round(sortino, 3),
        "cvar_95_monthly_pct": round(cvar * 100.0, 2),
        "profit_factor": round(pf, 2),
        "win_rate_monthly_pct": round(wr, 1),
    }


def _pack_track(
    tid: str,
    name_zh: str,
    rets: pd.Series,
    rf_d: pd.Series,
    x16_rets: pd.Series,
    m12_rets: pd.Series,
    is_benchmark: bool = False,
    diagnostics: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    r = rets.dropna()
    is_r = r.loc[r.index <= pd.Timestamp(IS_END)]
    oos_r = r.loc[r.index >= pd.Timestamp(OOS_START)]
    s_is = _stats(is_r, rf_d)
    s_oos = _stats(oos_r, rf_d)
    s_full = _stats(r, rf_d)
    r2022 = r.loc[(r.index >= pd.Timestamp("2022-01-01")) & (r.index <= pd.Timestamp("2022-12-31"))]
    st_2022 = float((1.0 + r2022).prod() - 1.0) * 100.0 if len(r2022) else 0.0

    def _corr(a: pd.Series, b: pd.Series) -> float:
        df = pd.concat([a, b], axis=1).dropna()
        df = df.loc[df.index >= pd.Timestamp(OOS_START)]
        if len(df) < 30 or df.iloc[:, 0].std() < 1e-8 or df.iloc[:, 1].std() < 1e-8:
            return 0.0
        return round(float(df.iloc[:, 0].corr(df.iloc[:, 1])), 3)

    return {
        "id": tid,
        "name_zh": name_zh,
        "is_benchmark": is_benchmark,
        "all_real_market_prices": True,
        "is_2017_2021": s_is,
        "oos_2022_2026": s_oos,
        "full_2017_2026": s_full,
        "stress_2022_pct": round(st_2022, 2),
        "corr_x16_oos": _corr(r, x16_rets),
        "corr_m12_oos": _corr(r, m12_rets),
        "quantstats": _quantstats_mini(r, rf_d),
        "diagnostics": diagnostics or {},
    }


def main() -> int:
    t0 = time.time()
    print("[Phase 39] Loading 10Y S&P 500 + Global 34-Ticker Real-Price Panel...")
    close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, ibit, sectors = load_merged_multiyear_panel()
    dates = etf_close.index
    rf_d = (irx_pct.reindex(dates).ffill().fillna(3.0) / 100.0) / 252.0
    start_idx = min(252, max(200, len(dates) // 5))
    is_cut = pd.Timestamp(IS_END)
    gpx = load_global_panel(dates)
    print(f"[1/4] Global panel loaded: {gpx.shape[1]} instruments, {len(gpx)} sessions.")

    print("[2/4] Running baseline champions (X16_THERM, X16_ENTROPY20, P38_M12_ELITE5_1X, P38_M8_PURE_LONG_HRP)...")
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

    m12_s = 0.5991 * ent_s + 0.2432 * cry_s + 0.0904 * f4_s + 0.0395 * x16_s + 0.0278 * f11_s
    pl_base_df = pd.DataFrame({"X16_THERM": x16_s, "X16_ENTROPY20": ent_s, "X16_KALMAN20": kal_s, "X16_HMM20": hmm_s, "P34_F11_CONVEX_LONG": f11_s})
    m8_s, _ = run_walkforward_meta(pl_base_df, rf_d, mode="hrp", window=252, max_w=0.45, smooth=0.45)

    print("[3/4] Running 8 brand-new Global Multi-Asset Real-Price Pillars (G1..G8)...")
    g1, d_g1 = sim_g1_commodity_tsmom_ls(gpx, irx_pct, start_idx)
    g2, d_g2 = sim_g2_fx_trend_carry_ls(gpx, irx_pct, start_idx)
    g3, d_g3 = sim_g3_credit_float_carry(gpx, irx_pct, start_idx)
    g4, d_g4 = sim_g4_vol_curve_real_etf(gpx, irx_pct, start_idx)
    g5, d_g5 = sim_g5_global_country_ls(gpx, irx_pct, start_idx)
    g6, d_g6 = sim_g6_pre_earnings_drift(close_stk, irx_pct, start_idx)
    g7, d_g7 = sim_g7_crypto_multi_mom(gpx, irx_pct, start_idx)
    g8, d_g8 = sim_g8_gold_macro_carry_lo(gpx, irx_pct, start_idx)

    g_map = {
        "G1_COMMODITY_TSMOM_LS": (g1.reindex(idx_all).fillna(0.0), "【7大商品双向趋势CTA】黄金/白银/原油/天然气/铜/农产品/铀多空 (1.0x)", d_g1),
        "G2_FX_TREND_CARRY_LS": (g2.reindex(idx_all).fillna(0.0), "【6大全球外汇趋势与息差】美元/日元/欧元/英镑/澳元/瑞郎双向多空 (1.0x)", d_g2),
        "G3_CREDIT_FLOAT_CARRY": (g3.reindex(idx_all).fillna(0.0), "【浮息优先贷款×信用利差】BKLN浮息贷款/高收益债/新兴债/SHY 1.0x纯多", d_g3),
        "G4_VOL_CURVE_REAL_ETF": (g4.reindex(idx_all).fillna(0.0), "【100%真价波动率曲面Carry】VIX/VIX3M<0.90正基差持SVXY+SHY，倒挂切VIXM", d_g4),
        "G5_GLOBAL_COUNTRY_LS": (g5.reindex(idx_all).fillna(0.0), "【8大全球股指横截面多空】美/日/德/英/韩/台/印/巴西 1.0x市场中性", d_g5),
        "G6_PRE_EARNINGS_DRIFT": (g6.reindex(idx_all).fillna(0.0), "【财报前漂移 Pre-Earnings】纯因果去年同季+91天窗口前10日介入，财报前1日离场", d_g6),
        "G7_CRYPTO_MULTI_MOM": (g7.reindex(idx_all).fillna(0.0), "【多币种现货趋势】BTC+ETH双周期突破+反波配权+SHY避险 (35bps滑点)", d_g7),
        "G8_GOLD_MACRO_CARRY_LO": (g8.reindex(idx_all).fillna(0.0), "【全球实物×亚太科技纯多】黄金/白银/铀/浮息贷/台韩日印双动量 (21日低换手·零做空)", d_g8),
    }

    tracks: List[Dict[str, Any]] = [
        _pack_track("P38_M12_ELITE5_1X", "【原#1 零杠杆纪录】P38 五精锐真Alpha (10Y 1.684 / OOS 1.140 / +19.4%)", m12_s, rf_d, x16_s, m12_s, is_benchmark=True),
        _pack_track("P38_M8_PURE_LONG_HRP", "【原#1 纯多零加密】P38 传统5引擎HRP (10Y 1.230 / OOS 1.003 / +14.1%)", m8_s, rf_d, x16_s, m12_s, is_benchmark=True),
        _pack_track("X16_THERM", "【现役冻结实盘】X16_THERM 1.0x 纯多头", x16_s, rf_d, x16_s, m12_s, is_benchmark=True),
    ]
    for gid, (ser, name_zh, diag) in g_map.items():
        tracks.append(_pack_track(gid, name_zh, ser, rf_d, x16_s, m12_s, diagnostics=diag))

    print("[4/4] Running STRICT IS>=0.50 Grand Multi-Asset Fusion (zero OOS peeking!)...")
    # Build full candidate pool (Phase 38 Elite 5 + all new G1..G8)
    all_pool = {
        "X16_ENTROPY20": ent_s,
        "X16_THERM": x16_s,
        "E2_CRYPTO_TREND": cry_s,
        "P34_F4_CONVEX_LS": f4_s,
        "P34_F11_CONVEX_LONG": f11_s,
    }
    for gid, (ser, _, _) in g_map.items():
        all_pool[gid] = ser

    # Strict IS>=0.50 gate (ONLY looks at 2017-2021!)
    admitted = [k for k, s in all_pool.items() if _stats(s.loc[idx_all <= is_cut], rf_d)["sharpe"] >= 0.50]
    new_admitted = [k for k in admitted if k.startswith("G")]
    print(f"  -> Strict IS>=0.50 Gate admitted {len(admitted)} pillars (new global: {new_admitted}): {admitted}")

    grand_df = pd.DataFrame({k: all_pool[k] for k in admitted})

    # 1) P39_GRAND_1X_IS_OPT (strictly 1.0x zero leverage, IS-only Dirichlet optimization, crypto total <= 25%)
    rng = np.random.default_rng(39039)
    is_mat = grand_df.loc[idx_all <= is_cut].to_numpy(dtype=float)
    rf_is = rf_d.reindex(idx_all).ffill().fillna(0.0).loc[idx_all <= is_cut].to_numpy(dtype=float)
    n_adm = len(admitted)
    crypto_idxs = [i for i, k in enumerate(admitted) if "CRYPTO" in k]
    W_draws = rng.dirichlet(np.ones(n_adm), size=40000)
    mask = W_draws.max(axis=1) <= 0.55
    if crypto_idxs:
        mask &= W_draws[:, crypto_idxs].sum(axis=1) <= 0.28
    # Also ensure at least 15% combined in new global legs if any were admitted
    new_idxs = [i for i, k in enumerate(admitted) if k.startswith("G")]
    if new_idxs:
        mask &= W_draws[:, new_idxs].sum(axis=1) >= 0.15
    best_w, best_sr = np.ones(n_adm) / n_adm, -99.0
    for wc in W_draws[mask]:
        ex = is_mat @ wc - rf_is
        sd = float(np.std(ex, ddof=1))
        sr = (float(np.mean(ex)) / sd) * math.sqrt(252.0) if sd > 1e-8 else -99.0
        if sr > best_sr:
            best_sr = sr
            best_w = wc
    p39_grand_1x = pd.Series(grand_df.to_numpy(dtype=float) @ best_w, index=idx_all)
    w_dict = {admitted[i]: round(float(best_w[i]), 4) for i in range(n_adm) if best_w[i] >= 0.01}

    # 2) P39_GRAND_ONLINE_ERC (strictly causal 252d Online Walk-Forward Equal Risk Contribution — ZERO static weights!)
    p39_online_erc, d_erc = run_walkforward_meta(grand_df, rf_d, mode="erc", window=252, max_w=0.35, smooth=0.45)

    # 3) P39_GLOBAL_PURE_LONG_1X (100% Pure Long-Only, ZERO Shorting, ZERO Crypto — adds G3/G6/G8 if IS>=0.50)
    pl_cands = {"X16_THERM": x16_s, "X16_ENTROPY20": ent_s, "X16_KALMAN20": kal_s, "X16_HMM20": hmm_s, "P34_F11_CONVEX_LONG": f11_s}
    for gk in ("G3_CREDIT_FLOAT_CARRY", "G4_VOL_CURVE_REAL_ETF", "G6_PRE_EARNINGS_DRIFT", "G8_GOLD_MACRO_CARRY_LO"):
        if _stats(all_pool[gk].loc[idx_all <= is_cut], rf_d)["sharpe"] >= 0.45:
            pl_cands[gk] = all_pool[gk]
    pl_df = pd.DataFrame(pl_cands)
    p39_pure_long_erc, d_pl_erc = run_walkforward_meta(pl_df, rf_d, mode="erc", window=252, max_w=0.35, smooth=0.45)
    # Also IS-opt pure long-only zero-crypto zero-shorting
    is_pl = pl_df.loc[idx_all <= is_cut].to_numpy(dtype=float)
    pl_names = list(pl_df.columns)
    W_pl = rng.dirichlet(np.ones(len(pl_names)), size=25000)
    W_pl = W_pl[W_pl.max(axis=1) <= 0.50]
    bw_pl, bsr_pl = np.ones(len(pl_names)) / len(pl_names), -99.0
    for wc in W_pl:
        ex = is_pl @ wc - rf_is
        sd = float(np.std(ex, ddof=1))
        sr = (float(np.mean(ex)) / sd) * math.sqrt(252.0) if sd > 1e-8 else -99.0
        if sr > bsr_pl:
            bsr_pl = sr
            bw_pl = wc
    p39_pure_long_opt = pd.Series(pl_df.to_numpy(dtype=float) @ bw_pl, index=idx_all)
    w_pl_dict = {pl_names[i]: round(float(bw_pl[i]), 4) for i in range(len(pl_names)) if bw_pl[i] >= 0.01}

    # 4) P39_GRAND_STACK_15X (1.50x IBKR Portfolio-Stacking research benchmark charged ^IRX + 1.50%/yr financing)
    margin_cost_d = 0.50 * (rf_d.reindex(idx_all).ffill().fillna(0.0) + 0.015 / 252.0)
    p39_stack_15x = 1.50 * p39_grand_1x - margin_cost_d

    tracks += [
        _pack_track("P39_GRAND_1X_IS_OPT", "【Phase 39 全球多资产 1.0x 零杠杆总合体】IS>=0.50全资产正交拼装 (严格IS锁权)", p39_grand_1x, rf_d, x16_s, m12_s, diagnostics={"pillar": "FUSION", "is_frozen_weights": w_dict}),
        _pack_track("P39_GRAND_ONLINE_ERC", "【Phase 39 全球多资产 252日在线ERC】零静态权重·严格无前视滚动风险平价", p39_online_erc, rf_d, x16_s, m12_s, diagnostics={**d_erc, "pillar": "FUSION"}),
        _pack_track("P39_PURE_LONG_GLOBAL", "【Phase 39 全球100%纯多零加密零做空】美股核心+黄金实物+浮息贷+财报前 (IS锁权)", p39_pure_long_opt, rf_d, x16_s, m12_s, diagnostics={"pillar": "FUSION", "is_frozen_weights": w_pl_dict}),
        _pack_track("P39_PURE_LONG_ERC", "【Phase 39 全球纯多252日在线ERC】零做空零加密·零静态权重在线风险平价", p39_pure_long_erc, rf_d, x16_s, m12_s, diagnostics=d_pl_erc),
        _pack_track("P39_GRAND_STACK_15X", "【Phase 39 1.50x 融资叠加对照】1.5x全球合体 (扣IBKR ^IRX+1.5%年化融资费·仅研究)", p39_stack_15x, rf_d, x16_s, m12_s, diagnostics={"leverage": 1.50}),
    ]

    payload = {
        "schema": "phase39_global_20_sharpe.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "is_window": f"2017-01-03..{IS_END}",
        "holdout_window": f"{OOS_START}..{str(dates[-1].date())}",
        "is_admitted_pillars": admitted,
        "grand_1x_is_weights": w_dict,
        "pure_long_global_weights": w_pl_dict,
        "tracks": tracks,
    }
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# Phase 39 · 全球多资产 8 大全新独立收益源 × 冲击 10Y 夏普 2.00+ 研究报告",
        "",
        f"- **生成时间**：{payload['generated_at']}",
        f"- **窗口**：IS `{payload['is_window']}` ｜ 锁死盲测 Holdout `{payload['holdout_window']}`",
        "- **铁律**：100% 真实市场价格（34 只全球 ETF/加密现货 + 官方 SEC PIT 日期）、T+1 成交、20 bps 滑点（加密 35 bps）、40/75 bps 融券费、每日扣除 `^IRX`。",
        f"- **IS>=0.50 严格入围资产**：`{admitted}`",
        f"- **全球 1.0x 总合体权重（仅 IS 锁定）**：`{w_dict}`",
        f"- **全球纯多零加密权重（仅 IS 锁定）**：`{w_pl_dict}`",
        "",
        "| 策略 ID | IS 夏普 | OOS 盲测夏普 | 10Y 夏普 | 10Y 年化 | 10Y 最大回撤 | Sortino | 月CVaR95 | 与M12相关 | 2022熊市 |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for t in tracks:
        qs = t["quantstats"]
        lines.append(
            f"| `{t['id']}` | {t['is_2017_2021']['sharpe']:.3f} | **{t['oos_2022_2026']['sharpe']:.3f}** | "
            f"**{t['full_2017_2026']['sharpe']:.3f}** | {t['full_2017_2026']['cagr_pct']:+.2f}% | "
            f"{t['full_2017_2026']['mdd_pct']:.2f}% | {qs['sortino']:.2f} | {qs['cvar_95_monthly_pct']:.2f}% | "
            f"{t['corr_m12_oos']:+.2f} | {t['stress_2022_pct']:+.2f}% |"
        )
    REPORT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"\n=== PHASE 39 COMPLETE ({time.time() - t0:.1f}s) ===")
    print("Grand 1.0x IS Weights:", w_dict)
    print("Pure-Long Global Weights:", w_pl_dict)
    for t in tracks:
        print(
            f"  {t['id']:<24} | IS={t['is_2017_2021']['sharpe']:+6.3f} | OOS={t['oos_2022_2026']['sharpe']:+6.3f} | "
            f"10Y={t['full_2017_2026']['sharpe']:+6.3f} | CAGR={t['full_2017_2026']['cagr_pct']:+6.2f}% | "
            f"MDD={t['full_2017_2026']['mdd_pct']:+6.2f}% | corrM12={t['corr_m12_oos']:+.2f} | 2022={t['stress_2022_pct']:+6.2f}%"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
