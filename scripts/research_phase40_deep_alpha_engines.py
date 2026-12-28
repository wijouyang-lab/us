#!/usr/bin/env python3
"""Phase 40 Research: Deep Institutional Cross-Sectional & Cross-Asset Alpha Factory.

STRICTLY OFFLINE RESEARCH ONLY:
  - NEVER modifies frozen 1.0x long-only X16_THERM or production US-50000-001 ledgers!
  - 100% REAL MARKET PRICES (503 S&P 500 daily Open+Close+Volume + 11 SPDR Sectors + Global Real Assets + SEC PIT).
  - Strict T+1 causal execution, 20 bps round-trip slippage (35 bps crypto), 40 bps/yr ETF borrow,
    75 bps/yr single-stock borrow, +15% short-squeeze stop, daily ^IRX risk-free subtraction.
  - SINGLE-SHOT LOCKED HOLDOUT: IS (2017-2021) vs Blind Holdout (2022-2026).
    All admission gates (IS >= 0.50) and static portfolio weights are frozen STRICTLY on 2017-2021!

9 Brand-New Peer-Reviewed Low-Turnover Institutional Alpha Engines:
  S1_VM_MOM_LS            : Barroso-Santa-Clara (JFE 2015) + Daniel-Moskowitz (JFE 2016) Vol-Managed Momentum L/S (1.0x)
  S2A_OVERNIGHT_TUG_LS    : Lou-Polk-Skouras (JFE 2019) Overnight vs Intraday Tug-of-War L/S (1.0x, real Open/Close!)
  S2B_OVERNIGHT_WINNERS_LO: 1.0x Pure Long-Only Overnight Institutional Accumulation Leaders + SHY Regime Shield
  S3_SECTOR_DISPERSION_LS : 11-SPDR Sector ETF Market-Neutral Dispersion L/S (1.0x, 40 bps ETF borrow, 21d monthly)
  S4A_QMJ_TREND_LS        : AQR Quality-Minus-Junk x Downtrend Short Guard (1.0x, official SEC PIT FiledDate!)
  S4B_QMJ_TREND_LO        : 1.0x Pure Long-Only Quality-Profitability-Trend Compounders + SHY Shield
  S5_CONFIRMED_PEAD_42D   : Confirmed Post-Earnings Drift (SEC FiledDate+2, SUE>10% & r3d>+1.5%, 42d low-turnover hold)
  S6_NON_US_REAL_TREND_LO : Pure Non-US-Equity Real-Asset & Pacific-AI Trend (GLD/EWT/EWY/URA/IEF/TLT/SHY, 21d monthly)
  S7_BAB_TREND_LS         : Frazzini-Pedersen (JFE 2014) Beta-Neutral BAB x Downtrend Short Guard (1.0x, 21d monthly)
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
from scripts.research_phase39_global_20_sharpe_sprint import (
    CACHE_CSV as P39_GLOBAL_CACHE,
    _quantstats_mini,
    _sim_long_only_etf,
)

DATA_DIR = ROOT / "dashboard" / "data"
OUT_JSON = DATA_DIR / "phase40_deep_alpha_engines.json"
REPORT_MD = ROOT / "docs" / "PHASE40_DEEP_ALPHA_ENGINES_REPORT.md"


def _zscore_vec(vals: np.ndarray) -> np.ndarray:
    out = np.full_like(vals, np.nan, dtype=float)
    ok = np.isfinite(vals)
    if ok.sum() < 10:
        return out
    v = vals[ok]
    lo, hi = np.percentile(v, [2, 98])
    vc = np.clip(v, lo, hi)
    sd = float(np.std(vc))
    if sd < 1e-8:
        return out
    out[ok] = (vc - float(np.mean(vc))) / sd
    return out


def _sim_stock_long_only_with_shy(
    close_stk: pd.DataFrame,
    shy_series: pd.Series,
    irx_pct: pd.Series,
    weights_by_day: Dict[int, Dict[str, float]],
    start_idx: int,
    slippage_bps: float = 20.0,
) -> Tuple[pd.Series, Dict[str, Any]]:
    """Strict T+1 long-only simulator supporting S&P 500 stocks + SHY + ^IRX cash."""
    df = close_stk.copy()
    df["__SHY__"] = shy_series.reindex(close_stk.index).ffill()
    return _sim_long_only_etf(df, irx_pct, weights_by_day, start_idx, slippage_bps=slippage_bps)


def _load_pit_snapshots(dates: pd.DatetimeIndex, tickers: List[str]) -> Tuple[np.ndarray, np.ndarray, np.ndarray, pd.DataFrame]:
    """Build strictly causal (T x N) arrays for SEC PIT GPA, CFQ, SUE_YOY as of every date t."""
    n_t, n_s = len(dates), len(tickers)
    gpa = np.full((n_t, n_s), np.nan, dtype=float)
    cfq = np.full((n_t, n_s), np.nan, dtype=float)
    sue = np.full((n_t, n_s), np.nan, dtype=float)
    if not SEC_PIT_CSV.exists():
        return gpa, cfq, sue, pd.DataFrame()
    pit = pd.read_csv(SEC_PIT_CSV)
    col_lc = {c.lower(): c for c in pit.columns}
    pit = pit.rename(
        columns={
            col_lc.get("ticker", "Ticker"): "ticker",
            col_lc.get("fileddate", "FiledDate"): "filed",
            col_lc.get("gpa", "GPA"): "gpa",
            col_lc.get("cfq", "CFQ"): "cfq",
            col_lc.get("sue_yoy", "SUE_YOY"): "sue",
        }
    )
    pit["filed"] = pd.to_datetime(pit["filed"], errors="coerce")
    pit = pit.dropna(subset=["ticker", "filed"]).sort_values(["ticker", "filed"])
    col_i = {tk: i for i, tk in enumerate(tickers)}
    for tk, grp in pit.groupby("ticker"):
        j = col_i.get(tk)
        if j is None:
            continue
        f_idx = dates.searchsorted(grp["filed"].to_numpy())
        g_vals = pd.to_numeric(grp["gpa"], errors="coerce").to_numpy(dtype=float)
        c_vals = pd.to_numeric(grp["cfq"], errors="coerce").to_numpy(dtype=float)
        s_vals = pd.to_numeric(grp["sue"], errors="coerce").to_numpy(dtype=float)
        for k, pos in enumerate(f_idx):
            # Available STRICTLY after filing date (at pos if pos < n_t)
            if 0 <= pos < n_t:
                if math.isfinite(g_vals[k]):
                    gpa[pos:, j] = g_vals[k]
                if math.isfinite(c_vals[k]):
                    cfq[pos:, j] = c_vals[k]
                if math.isfinite(s_vals[k]):
                    sue[pos:, j] = s_vals[k]
    return gpa, cfq, sue, pit


# =============================================================================
# 9 Brand-New Peer-Reviewed Institutional Alpha Engines
# =============================================================================
def sim_s1_vol_managed_mom_ls(
    close_stk: pd.DataFrame,
    spy_s: pd.Series,
    vix_s: pd.Series,
    irx_pct: pd.Series,
    start_idx: int,
) -> Tuple[pd.Series, Dict[str, Any]]:
    """Barroso & Santa-Clara (JFE 2015) + Daniel & Moskowitz (JFE 2016) Vol-Managed 12-1m Momentum L/S."""
    P = close_stk.to_numpy(dtype=float)
    cols = list(close_stk.columns)
    n_t, n_s = P.shape
    ret1 = np.zeros_like(P)
    ret1[1:] = P[1:] / np.maximum(P[:-1], 1e-6) - 1.0
    ret1 = np.where(np.isfinite(ret1), np.clip(ret1, -0.35, 0.35), 0.0)

    # First pass: unscaled monthly 12-1m WML weights (strictly causal)
    raw_w: Dict[int, Dict[str, float]] = {}
    for t in range(max(255, start_idx - 1), n_t - 1):
        if (t - (start_idx - 1)) % 21 != 0:
            continue
        p0, p21, p252 = P[t], P[t - 21], P[t - 252]
        ok = np.isfinite(p0) & np.isfinite(p21) & np.isfinite(p252) & (p0 > 10.0) & (p252 > 1.0)
        if ok.sum() < 80:
            continue
        mom_12_1 = np.where(ok, p21 / np.maximum(p252, 1e-6) - 1.0, np.nan)
        vol60 = np.nanstd(ret1[t - 60 : t + 1], axis=0) * math.sqrt(252.0)
        score = np.where(ok & (vol60 > 0.08), mom_12_1 / np.maximum(vol60, 0.10), np.nan)
        order = np.argsort(np.where(np.isfinite(score), score, -1e9))
        valid_cnt = int(np.isfinite(score).sum())
        longs = [int(i) for i in order[-25:] if np.isfinite(score[i])]
        order_lo = np.argsort(np.where(np.isfinite(score), score, 1e9))
        shorts = [int(i) for i in order_lo[:25] if np.isfinite(score[i])]
        if len(longs) >= 15 and len(shorts) >= 15 and valid_cnt >= 80:
            il = [1.0 / max(float(vol60[i]), 0.12) for i in longs]
            is_ = [1.0 / max(float(vol60[i]), 0.12) for i in shorts]
            sl, ss = sum(il), sum(is_)
            tgt: Dict[str, float] = {}
            for i, iv in zip(longs, il):
                tgt[cols[i]] = round(0.48 * iv / sl, 5)
            for i, iv in zip(shorts, is_):
                tgt[cols[i]] = round(-0.48 * iv / ss, 5)
            raw_w[t] = tgt

    raw_s, _ = _simulate_gross1_ls_engine(close_stk, irx_pct, raw_w, start_idx, borrow_ann=STOCK_BORROW_ANN)

    # Second pass: strictly causal Barroso-Santa-Clara 21d realized strategy-vol scaling + DM crash guard!
    # Uses ONLY raw_s up to day t (never t+1!) to scale gross exposure on day t for t+1 execution.
    raw_full = raw_s.reindex(close_stk.index).fillna(0.0)
    rv21 = raw_full.rolling(21, min_periods=10).std() * math.sqrt(252.0)
    spy_a = spy_s.reindex(close_stk.index).ffill()
    spy_r504 = spy_a / spy_a.shift(252) - 1.0
    vix_a = vix_s.reindex(close_stk.index).ffill().fillna(18.0)

    scaled_w: Dict[int, Dict[str, float]] = {}
    cur_base: Dict[str, float] = {}
    for t in range(max(255, start_idx - 1), n_t - 1):
        if t in raw_w:
            cur_base = raw_w[t]
        if not cur_base:
            continue
        if t in raw_w or (t - (start_idx - 1)) % 5 == 0:
            rv = float(rv21.iloc[t]) if math.isfinite(rv21.iloc[t]) and rv21.iloc[t] > 0.02 else 0.12
            scale = min(1.0, 0.10 / max(rv, 0.06))
            # Daniel-Moskowitz crash guard: bear market + high VIX -> cut short exposure to prevent squeeze!
            bear_panic = bool(
                math.isfinite(spy_r504.iloc[t]) and spy_r504.iloc[t] < 0.0 and float(vix_a.iloc[t]) > 26.0
            )
            tgt = {}
            for k, wk in cur_base.items():
                if bear_panic and wk < 0:
                    tgt[k] = round(wk * scale * 0.35, 5)
                else:
                    tgt[k] = round(wk * scale, 5)
            scaled_w[t] = tgt
    return _simulate_gross1_ls_engine(close_stk, irx_pct, scaled_w, start_idx, borrow_ann=STOCK_BORROW_ANN)


def sim_s2_overnight_tug_engines(
    close_stk: pd.DataFrame,
    open_stk: pd.DataFrame,
    spy_s: pd.Series,
    shy_s: pd.Series,
    vix_s: pd.Series,
    irx_pct: pd.Series,
    start_idx: int,
) -> Tuple[pd.Series, Dict[str, Any], pd.Series, Dict[str, Any]]:
    """Lou, Polk & Skouras (JFE 2019): Overnight Institutional Accumulation vs Intraday Retail Chasing."""
    C = close_stk.to_numpy(dtype=float)
    O = open_stk.reindex_like(close_stk).to_numpy(dtype=float)
    cols = list(close_stk.columns)
    n_t, n_s = C.shape

    # Strictly causal daily Overnight return (Open_t / Close_{t-1} - 1) and Intraday return (Close_t / Open_t - 1)
    r_on = np.full((n_t, n_s), np.nan, dtype=float)
    r_id = np.full((n_t, n_s), np.nan, dtype=float)
    valid_on = np.isfinite(O[1:]) & np.isfinite(C[:-1]) & (C[:-1] > 1.0) & (O[1:] > 1.0)
    r_on[1:] = np.where(valid_on, np.clip(O[1:] / np.maximum(C[:-1], 1e-6) - 1.0, -0.15, 0.15), np.nan)
    valid_id = np.isfinite(C) & np.isfinite(O) & (O > 1.0) & (C > 1.0)
    r_id[:] = np.where(valid_id, np.clip(C / np.maximum(O, 1e-6) - 1.0, -0.15, 0.15), np.nan)

    ret1 = np.zeros_like(C)
    ret1[1:] = np.where(
        np.isfinite(C[1:]) & np.isfinite(C[:-1]) & (C[:-1] > 0),
        np.clip(C[1:] / np.maximum(C[:-1], 1e-6) - 1.0, -0.35, 0.35),
        0.0,
    )

    spy_a = spy_s.reindex(close_stk.index).ffill()
    spy_sma200 = spy_a.rolling(200, min_periods=100).mean()
    vix_a = vix_s.reindex(close_stk.index).ffill().fillna(18.0)

    w_ls: Dict[int, Dict[str, float]] = {}
    w_lo: Dict[int, Dict[str, float]] = {}

    for t in range(max(135, start_idx - 1), n_t - 1):
        if (t - (start_idx - 1)) % 21 != 0:
            continue
        c0 = C[t]
        c126 = C[t - 126]
        ok = np.isfinite(c0) & np.isfinite(c126) & (c0 > 10.0) & (c126 > 1.0)
        if ok.sum() < 80:
            continue
        on63 = r_on[t - 62 : t + 1]
        id63 = r_id[t - 62 : t + 1]
        on126 = r_on[t - 125 : t + 1]
        cnt_on = np.sum(np.isfinite(on63), axis=0)
        ok = ok & (cnt_on >= 45)
        if ok.sum() < 60:
            continue

        on_sum63 = np.where(ok, np.nansum(on63, axis=0), np.nan)
        on_sd63 = np.where(ok, np.nanstd(on63, axis=0), np.nan)
        id_sum63 = np.where(ok, np.nansum(id63, axis=0), np.nan)
        id_sd63 = np.where(ok, np.nanstd(id63, axis=0), np.nan)
        on_sum126 = np.where(ok, np.nansum(on126, axis=0), np.nan)
        on_sd126 = np.where(ok, np.nanstd(on126, axis=0), np.nan)

        on_sr63 = on_sum63 / np.maximum(on_sd63, 0.004)
        id_sr63 = id_sum63 / np.maximum(id_sd63, 0.004)
        on_sr126 = on_sum126 / np.maximum(on_sd126, 0.004)

        tug_ls = _zscore_vec(on_sr63) - 0.70 * _zscore_vec(id_sr63) + 0.35 * _zscore_vec(on_sr126)
        vol60 = np.nanstd(ret1[t - 60 : t + 1], axis=0) * math.sqrt(252.0)

        # S2A: 1.0x Market-Neutral Overnight-Minus-Intraday Tug-of-War L/S
        ord_hi = np.argsort(np.where(np.isfinite(tug_ls), tug_ls, -1e9))
        ord_lo = np.argsort(np.where(np.isfinite(tug_ls), tug_ls, 1e9))
        longs = [int(i) for i in ord_hi[-25:] if np.isfinite(tug_ls[i])]
        shorts = [int(i) for i in ord_lo[:25] if np.isfinite(tug_ls[i])]
        if len(longs) >= 15 and len(shorts) >= 15:
            il = [1.0 / max(float(vol60[i]), 0.12) for i in longs]
            is_ = [1.0 / max(float(vol60[i]), 0.12) for i in shorts]
            sl, ss = sum(il), sum(is_)
            tgt_ls = {cols[i]: round(0.48 * iv / sl, 5) for i, iv in zip(longs, il)}
            for i, iv in zip(shorts, is_):
                tgt_ls[cols[i]] = round(-0.48 * iv / ss, 5)
            w_ls[t] = tgt_ls

        # S2B: 1.0x Pure Long-Only Overnight Winners (requires positive 126d trend + SHY regime shield!)
        r126 = c0 / np.maximum(c126, 1e-6) - 1.0
        lo_score = np.where(np.isfinite(tug_ls) & (r126 > 0.0), tug_ls, np.nan)
        ord_w = np.argsort(np.where(np.isfinite(lo_score), lo_score, -1e9))
        winners = [int(i) for i in ord_w[-20:] if np.isfinite(lo_score[i])]

        spy_ok = bool(math.isfinite(spy_a.iloc[t]) and math.isfinite(spy_sma200.iloc[t]) and spy_a.iloc[t] > spy_sma200.iloc[t])
        vx = float(vix_a.iloc[t]) if math.isfinite(vix_a.iloc[t]) else 18.0
        eq_budget = 0.96 if (spy_ok and vx < 26.0) else (0.50 if spy_ok else 0.25)
        tgt_lo: Dict[str, float] = {}
        if len(winners) >= 8:
            iw = [1.0 / max(float(vol60[i]), 0.12) for i in winners]
            sw = sum(iw)
            for i, iv in zip(winners, iw):
                tgt_lo[cols[i]] = round(eq_budget * iv / sw, 5)
            if 0.98 - eq_budget > 0.02:
                tgt_lo["__SHY__"] = round(0.98 - eq_budget, 5)
        else:
            tgt_lo["__SHY__"] = 0.98
        w_lo[t] = tgt_lo

    s_ls, d_ls = _simulate_gross1_ls_engine(close_stk, irx_pct, w_ls, start_idx, borrow_ann=STOCK_BORROW_ANN)
    s_lo, d_lo = _sim_stock_long_only_with_shy(close_stk, shy_s, irx_pct, w_lo, start_idx, slippage_bps=20.0)
    return s_ls, d_ls, s_lo, d_lo


def sim_s3_sector_dispersion_ls(etf_close: pd.DataFrame, irx_pct: pd.Series, start_idx: int) -> Tuple[pd.Series, Dict[str, Any]]:
    """11-SPDR Sector ETF Market-Neutral Dispersion L/S (21d monthly, 40 bps ETF borrow)."""
    secs = [c for c in ("XLK", "XLF", "XLV", "XLE", "XLI", "XLY", "XLP", "XLU", "XLB", "XLC", "XLRE") if c in etf_close.columns]
    df = etf_close[secs].ffill()
    P = df.to_numpy(dtype=float)
    w_map: Dict[int, Dict[str, float]] = {}
    for t in range(max(135, start_idx - 1), len(df) - 1):
        if (t - (start_idx - 1)) % 21 != 0:
            continue
        sc: List[Tuple[str, float, float]] = []
        for j, tk in enumerate(secs):
            c0, c21, c63, c126 = P[t, j], P[t - 21, j], P[t - 63, j], P[t - 126, j]
            if not (math.isfinite(c0) and math.isfinite(c126) and c126 > 0):
                continue
            dr = P[t - 60 : t + 1, j][1:] / np.maximum(P[t - 60 : t + 1, j][:-1], 1e-6) - 1.0
            vol = max(float(np.nanstd(dr)) * math.sqrt(252.0), 0.08)
            mom = 0.30 * (c0 / c21 - 1.0) + 0.40 * (c0 / c63 - 1.0) + 0.30 * (c0 / c126 - 1.0)
            sc.append((tk, mom / vol, 1.0 / vol))
        sc.sort(key=lambda x: x[1])
        if len(sc) >= 8:
            longs = sc[-3:]
            shorts = sc[:3]
            sl = sum(x[2] for x in longs)
            ss = sum(x[2] for x in shorts)
            tgt = {tk: round(0.48 * iv / sl, 5) for tk, _, iv in longs}
            for tk, _, iv in shorts:
                tgt[tk] = round(-0.48 * iv / ss, 5)
            w_map[t] = tgt
    return _simulate_gross1_ls_engine(df, irx_pct, w_map, start_idx, borrow_ann=ETF_BORROW_ANN)


def sim_s4_qmj_trend_engines(
    close_stk: pd.DataFrame,
    gpa: np.ndarray,
    cfq: np.ndarray,
    sue: np.ndarray,
    spy_s: pd.Series,
    shy_s: pd.Series,
    vix_s: pd.Series,
    irx_pct: pd.Series,
    start_idx: int,
) -> Tuple[pd.Series, Dict[str, Any], pd.Series, Dict[str, Any]]:
    """AQR Quality-Minus-Junk x Trend-Gated Short Guard (100% official SEC PIT FiledDate)."""
    P = close_stk.to_numpy(dtype=float)
    cols = list(close_stk.columns)
    n_t, n_s = P.shape
    ret1 = np.zeros_like(P)
    ret1[1:] = np.where(
        np.isfinite(P[1:]) & np.isfinite(P[:-1]) & (P[:-1] > 0),
        np.clip(P[1:] / np.maximum(P[:-1], 1e-6) - 1.0, -0.35, 0.35),
        0.0,
    )
    spy_a = spy_s.reindex(close_stk.index).ffill()
    spy_sma200 = spy_a.rolling(200, min_periods=100).mean()
    vix_a = vix_s.reindex(close_stk.index).ffill().fillna(18.0)

    w_ls: Dict[int, Dict[str, float]] = {}
    w_lo: Dict[int, Dict[str, float]] = {}

    for t in range(max(135, start_idx - 1), n_t - 1):
        if (t - (start_idx - 1)) % 21 != 0:
            continue
        c0, c63, c126 = P[t], P[t - 63], P[t - 126]
        ok = np.isfinite(c0) & np.isfinite(c126) & (c0 > 10.0) & (c126 > 1.0)
        z_g = _zscore_vec(np.where(ok, gpa[t], np.nan))
        z_c = _zscore_vec(np.where(ok, cfq[t], np.nan))
        z_s = _zscore_vec(np.where(ok, sue[t], np.nan))

        # Combine available PIT quality components (allow partial availability)
        qmj = np.zeros(n_s, dtype=float)
        cnt = np.zeros(n_s, dtype=float)
        for z, wt in ((z_g, 1.0), (z_c, 1.0), (z_s, 0.5)):
            m = np.isfinite(z)
            qmj[m] += wt * z[m]
            cnt[m] += wt
        qmj = np.where(ok & (cnt >= 1.0), qmj / np.maximum(cnt, 1e-6), np.nan)
        if np.isfinite(qmj).sum() < 60:
            continue

        r63 = c0 / np.maximum(c63, 1e-6) - 1.0
        r126 = c0 / np.maximum(c126, 1e-6) - 1.0
        vol60 = np.nanstd(ret1[t - 60 : t + 1], axis=0) * math.sqrt(252.0)

        # S4A: Trend-Gated QMJ L/S (Long High-Quality in Uptrend / Short Junk ONLY in Downtrend!)
        l_sc = np.where(np.isfinite(qmj) & (r63 > 0.0), qmj, np.nan)
        s_sc = np.where(np.isfinite(qmj) & (r63 < 0.0), qmj, np.nan)
        longs = [int(i) for i in np.argsort(np.where(np.isfinite(l_sc), l_sc, -1e9))[-25:] if np.isfinite(l_sc[i])]
        shorts = [int(i) for i in np.argsort(np.where(np.isfinite(s_sc), s_sc, 1e9))[:25] if np.isfinite(s_sc[i])]
        if len(longs) >= 10 and len(shorts) >= 10:
            il = [1.0 / max(float(vol60[i]), 0.12) for i in longs]
            is_ = [1.0 / max(float(vol60[i]), 0.12) for i in shorts]
            sl, ss = sum(il), sum(is_)
            tgt_ls = {cols[i]: round(0.48 * iv / sl, 5) for i, iv in zip(longs, il)}
            for i, iv in zip(shorts, is_):
                tgt_ls[cols[i]] = round(-0.48 * iv / ss, 5)
            w_ls[t] = tgt_ls

        # S4B: 1.0x Pure Long-Only QMJ x Momentum x Low-Vol Compounders + SHY Regime Shield
        z_mom = _zscore_vec(np.where(ok, r126 / np.maximum(vol60, 0.10), np.nan))
        z_lv = _zscore_vec(np.where(ok, -vol60, np.nan))
        comp = np.where(np.isfinite(qmj) & np.isfinite(z_mom) & (r126 > 0.0) & (r63 > 0.0), 0.50 * qmj + 0.35 * z_mom + 0.15 * z_lv, np.nan)
        winners = [int(i) for i in np.argsort(np.where(np.isfinite(comp), comp, -1e9))[-20:] if np.isfinite(comp[i])]
        spy_ok = bool(math.isfinite(spy_a.iloc[t]) and math.isfinite(spy_sma200.iloc[t]) and spy_a.iloc[t] > spy_sma200.iloc[t])
        vx = float(vix_a.iloc[t]) if math.isfinite(vix_a.iloc[t]) else 18.0
        eq_budget = 0.96 if (spy_ok and vx < 26.0) else (0.55 if spy_ok else 0.30)
        tgt_lo: Dict[str, float] = {}
        if len(winners) >= 8:
            iw = [1.0 / max(float(vol60[i]), 0.12) for i in winners]
            sw = sum(iw)
            for i, iv in zip(winners, iw):
                tgt_lo[cols[i]] = round(eq_budget * iv / sw, 5)
            if 0.98 - eq_budget > 0.02:
                tgt_lo["__SHY__"] = round(0.98 - eq_budget, 5)
        else:
            tgt_lo["__SHY__"] = 0.98
        w_lo[t] = tgt_lo

    s_ls, d_ls = _simulate_gross1_ls_engine(close_stk, irx_pct, w_ls, start_idx, borrow_ann=STOCK_BORROW_ANN)
    s_lo, d_lo = _sim_stock_long_only_with_shy(close_stk, shy_s, irx_pct, w_lo, start_idx, slippage_bps=20.0)
    return s_ls, d_ls, s_lo, d_lo


def sim_s5_confirmed_pead_42d(
    close_stk: pd.DataFrame,
    pit: pd.DataFrame,
    irx_pct: pd.Series,
    start_idx: int,
) -> Tuple[pd.Series, Dict[str, Any]]:
    """Bernard-Thomas Confirmed PEAD: SEC FiledDate+2, SUE_YOY > 10% & 3d market jump > +1.5%, 42d hold."""
    dates = close_stk.index
    if pit.empty:
        return pd.Series(0.0, index=dates[start_idx:]), {"entries": 0}
    P = close_stk.to_numpy(dtype=float)
    cols = set(close_stk.columns)
    col_i = {c: i for i, c in enumerate(close_stk.columns)}

    events_by_t: Dict[int, List[Tuple[str, float]]] = {}
    for _, row in pit.iterrows():
        tk = str(row["ticker"])
        if tk not in cols:
            continue
        sue_v = pd.to_numeric(row.get("sue"), errors="coerce")
        if not (math.isfinite(sue_v) and sue_v >= 0.10):
            continue
        pos = int(dates.searchsorted(row["filed"])) + 2  # Strictly 2 trading days AFTER SEC filing!
        if start_idx - 1 <= pos < len(dates) - 2:
            events_by_t.setdefault(pos, []).append((tk, float(sue_v)))

    active: Dict[str, int] = {}
    w_map: Dict[int, Dict[str, float]] = {}
    n_entries = 0
    for t in range(start_idx - 1, len(dates) - 1):
        changed = False
        for tk in [k for k, ex in active.items() if t >= ex]:
            active.pop(tk, None)
            changed = True
        for tk, _ in sorted(events_by_t.get(t, []), key=lambda x: -x[1]):
            if len(active) >= 20:
                break
            j = col_i[tk]
            c0, c3, c63 = P[t, j], P[t - 3, j], P[t - 63, j]
            if math.isfinite(c0) and math.isfinite(c3) and math.isfinite(c63) and c0 > 15.0 and c3 > 0 and c63 > 0:
                if (c0 / c3 - 1.0) > 0.015 and (c0 / c63 - 1.0) > 0.0:
                    active[tk] = t + 42
                    n_entries += 1
                    changed = True
        if changed:
            if active:
                wt = min(0.08, 0.96 / len(active))
                w_map[t] = {tk: round(wt, 5) for tk in active}
            else:
                w_map[t] = {}
    s, diag = _sim_long_only_etf(close_stk, irx_pct, w_map, start_idx, slippage_bps=20.0)
    diag["confirmed_pead_entries"] = n_entries
    return s, diag


def sim_s6_non_us_real_trend_lo(
    etf_close: pd.DataFrame,
    irx_pct: pd.Series,
    start_idx: int,
) -> Tuple[pd.Series, Dict[str, Any]]:
    """Pure Non-US-Stock Real-Asset & Pacific-AI Trend (GLD/EWT/EWY/URA/IEF/TLT/SHY, 21d monthly, zero US stocks!)."""
    df = etf_close[[c for c in ("GLD", "SLV", "IEF", "TLT", "SHY") if c in etf_close.columns]].copy()
    if P39_GLOBAL_CACHE.exists():
        g = pd.read_csv(P39_GLOBAL_CACHE, index_col=0, parse_dates=True).reindex(etf_close.index).ffill()
        for tk in ("EWT", "EWY", "EWJ", "URA", "INDA"):
            if tk in g.columns:
                df[tk] = g[tk]
    df = df.ffill()
    univ = list(df.columns)
    P = df.to_numpy(dtype=float)
    shy_j = univ.index("SHY")
    w_map: Dict[int, Dict[str, float]] = {}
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


def sim_s7_bab_trend_ls(
    close_stk: pd.DataFrame,
    spy_s: pd.Series,
    irx_pct: pd.Series,
    start_idx: int,
) -> Tuple[pd.Series, Dict[str, Any]]:
    """Frazzini & Pedersen (JFE 2014) Beta-Neutral Betting Against Beta x Downtrend Short Guard (1.0x)."""
    P = close_stk.to_numpy(dtype=float)
    cols = list(close_stk.columns)
    n_t, n_s = P.shape
    ret1 = np.zeros_like(P)
    ret1[1:] = np.where(
        np.isfinite(P[1:]) & np.isfinite(P[:-1]) & (P[:-1] > 0),
        np.clip(P[1:] / np.maximum(P[:-1], 1e-6) - 1.0, -0.35, 0.35),
        0.0,
    )
    spy_r = spy_s.reindex(close_stk.index).ffill().pct_change().fillna(0.0).to_numpy(dtype=float)

    w_map: Dict[int, Dict[str, float]] = {}
    for t in range(max(135, start_idx - 1), n_t - 1):
        if (t - (start_idx - 1)) % 21 != 0:
            continue
        c0, c63 = P[t], P[t - 63]
        ok = np.isfinite(c0) & np.isfinite(c63) & (c0 > 10.0) & (c63 > 1.0)
        if ok.sum() < 80:
            continue
        rm = spy_r[t - 125 : t + 1]
        vm = float(np.var(rm))
        if vm < 1e-8:
            continue
        rs = ret1[t - 125 : t + 1]
        rm_c = rm - float(np.mean(rm))
        rs_c = rs - np.mean(rs, axis=0, keepdims=True)
        cov = np.mean(rs_c * rm_c[:, None], axis=0)
        beta_raw = cov / vm
        beta = np.where(ok & np.isfinite(beta_raw), 0.60 * np.clip(beta_raw, 0.2, 2.5) + 0.40 * 1.0, np.nan)
        r63 = c0 / np.maximum(c63, 1e-6) - 1.0

        # Long lowest-beta stocks in uptrend; Short highest-beta stocks in downtrend!
        l_b = np.where(np.isfinite(beta) & (r63 > 0.0), beta, np.nan)
        s_b = np.where(np.isfinite(beta) & (r63 < 0.0), beta, np.nan)
        longs = [int(i) for i in np.argsort(np.where(np.isfinite(l_b), l_b, 1e9))[:25] if np.isfinite(l_b[i])]
        shorts = [int(i) for i in np.argsort(np.where(np.isfinite(s_b), s_b, -1e9))[-25:] if np.isfinite(s_b[i])]
        if len(longs) >= 12 and len(shorts) >= 12:
            bL = float(np.mean([beta[i] for i in longs]))
            bS = float(np.mean([beta[i] for i in shorts]))
            # Beta-neutral gross=0.96: wL * bL = wS * bS, wL + wS = 0.96
            wL = 0.96 * bS / max(bL + bS, 0.2)
            wS = 0.96 - wL
            tgt = {cols[i]: round(wL / len(longs), 5) for i in longs}
            for i in shorts:
                tgt[cols[i]] = round(-wS / len(shorts), 5)
            w_map[t] = tgt
    return _simulate_gross1_ls_engine(close_stk, irx_pct, w_map, start_idx, borrow_ann=STOCK_BORROW_ANN)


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


def _is_dirichlet_opt(
    df: pd.DataFrame,
    rf_d: pd.Series,
    is_cut: pd.Timestamp,
    max_single: float = 0.45,
    max_crypto: float = 0.25,
    min_new: float = 0.0,
    seed: int = 40040,
    n_draws: int = 45000,
) -> Tuple[pd.Series, Dict[str, float]]:
    cols = list(df.columns)
    n = len(cols)
    if n == 1:
        return df.iloc[:, 0], {cols[0]: 1.0}
    rng = np.random.default_rng(seed)
    is_mat = df.loc[df.index <= is_cut].to_numpy(dtype=float)
    rf_is = rf_d.reindex(df.index).ffill().fillna(0.0).loc[df.index <= is_cut].to_numpy(dtype=float)
    W = rng.dirichlet(np.ones(n), size=n_draws)
    mask = W.max(axis=1) <= max_single
    cry_idx = [i for i, k in enumerate(cols) if "CRYPTO" in k]
    if cry_idx:
        mask &= W[:, cry_idx].sum(axis=1) <= max_crypto
    new_idx = [i for i, k in enumerate(cols) if k.startswith("S")]
    if new_idx and min_new > 0:
        mask &= W[:, new_idx].sum(axis=1) >= min_new
    cands = W[mask]
    if len(cands) == 0:
        cands = W
    best_w, best_sr = np.ones(n) / n, -99.0
    for wc in cands:
        ex = is_mat @ wc - rf_is
        sd = float(np.std(ex, ddof=1))
        sr = (float(np.mean(ex)) / sd) * math.sqrt(252.0) if sd > 1e-8 else -99.0
        if sr > best_sr:
            best_sr = sr
            best_w = wc
    ser = pd.Series(df.to_numpy(dtype=float) @ best_w, index=df.index)
    w_dict = {cols[i]: round(float(best_w[i]), 4) for i in range(n) if best_w[i] >= 0.01}
    return ser, w_dict


def main() -> int:
    t0 = time.time()
    print("[Phase 40] Loading 10Y S&P 500 Open+Close + ETF + SEC PIT Panel...")
    close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, ibit, sectors = load_merged_multiyear_panel()
    dates = etf_close.index
    rf_d = (irx_pct.reindex(dates).ffill().fillna(3.0) / 100.0) / 252.0
    start_idx = min(252, max(200, len(dates) // 5))
    is_cut = pd.Timestamp(IS_END)
    spy_s = etf_close["SPY"]
    shy_s = etf_close["SHY"]

    print("[1/4] Building strictly causal SEC PIT fundamental snapshots (GPA/CFQ/SUE)...")
    gpa, cfq, sue, pit_df = _load_pit_snapshots(close_stk.index, list(close_stk.columns))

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

    print("[3/4] Running 9 Brand-New Deep Institutional Alpha Engines (S1..S7)...")
    s1, d_s1 = sim_s1_vol_managed_mom_ls(close_stk, spy_s, vix_series, irx_pct, start_idx)
    s2a, d_s2a, s2b, d_s2b = sim_s2_overnight_tug_engines(close_stk, open_stk, spy_s, shy_s, vix_series, irx_pct, start_idx)
    s3, d_s3 = sim_s3_sector_dispersion_ls(etf_close, irx_pct, start_idx)
    s4a, d_s4a, s4b, d_s4b = sim_s4_qmj_trend_engines(close_stk, gpa, cfq, sue, spy_s, shy_s, vix_series, irx_pct, start_idx)
    s5, d_s5 = sim_s5_confirmed_pead_42d(close_stk, pit_df, irx_pct, start_idx)
    s6, d_s6 = sim_s6_non_us_real_trend_lo(etf_close, irx_pct, start_idx)
    s7, d_s7 = sim_s7_bab_trend_ls(close_stk, spy_s, irx_pct, start_idx)

    s_map = {
        "S1_VM_MOM_LS": (s1.reindex(idx_all).fillna(0.0), "【动态波动率管理动量 L/S】Barroso-Santa-Clara 21日策略波动缩放 + DM崩盘保护 (1.0x)", d_s1, False),
        "S2A_OVERNIGHT_TUG_LS": (s2a.reindex(idx_all).fillna(0.0), "【隔夜机构吸筹 vs 日内追涨 L/S】Lou-Polk-Skouras 真实开盘/收盘差值市场中性 (1.0x)", d_s2a, False),
        "S2B_OVERNIGHT_WINNERS_LO": (s2b.reindex(idx_all).fillna(0.0), "【隔夜机构吸筹龙头 纯多】Top20高隔夜Alpha×趋势 + SHY熊市护盾 (1.0x零做空)", d_s2b, True),
        "S3_SECTOR_DISPERSION_LS": (s3.reindex(idx_all).fillna(0.0), "【11大行业ETF横截面离散 L/S】多Top3行业ETF / 空Bottom3 (40bps融券·零个股爆雷)", d_s3, False),
        "S4A_QMJ_TREND_LS": (s4a.reindex(idx_all).fillna(0.0), "【AQR高质量×空头趋势锁 L/S】官方SEC PIT (GPA+CFQ+SUE) 仅做空下行垃圾股 (1.0x)", d_s4a, False),
        "S4B_QMJ_TREND_LO": (s4b.reindex(idx_all).fillna(0.0), "【AQR高质量趋势复利 纯多】SEC PIT高质量×动量×低波 + SHY护盾 (1.0x零做空)", d_s4b, True),
        "S5_CONFIRMED_PEAD_42D": (s5.reindex(idx_all).fillna(0.0), "【量价确认财报后漂移 PEAD】SEC公告+2日·SUE>10%且3日跳空>1.5%·持仓42天低换手", d_s5, True),
        "S6_NON_US_REAL_TREND_LO": (s6.reindex(idx_all).fillna(0.0), "【纯非美实物×亚太AI趋势】黄金/白银/台韩日印/铀/美债双动量 (0美股·0加密·纯多)", d_s6, True),
        "S7_BAB_TREND_LS": (s7.reindex(idx_all).fillna(0.0), "【Beta中性低波抗贝塔 L/S】Frazzini-Pedersen BAB×空头下行趋势锁 (1.0x)", d_s7, False),
    }

    tracks: List[Dict[str, Any]] = [
        _pack_track("P38_M12_ELITE5_1X", "【原#1 零杠杆纪录】P38 五精锐真Alpha (10Y 1.684 / OOS 1.140 / +19.4%)", m12_s, rf_d, x16_s, m12_s, is_benchmark=True),
        _pack_track("P38_M8_PURE_LONG_HRP", "【原#1 纯多零加密】P38 传统5引擎HRP (10Y 1.230 / OOS 1.003 / +14.1%)", m8_s, rf_d, x16_s, m12_s, is_benchmark=True),
        _pack_track("X16_THERM", "【现役冻结实盘】X16_THERM 1.0x 纯多头", x16_s, rf_d, x16_s, m12_s, is_benchmark=True),
    ]
    for sid, (ser, name_zh, diag, is_lo) in s_map.items():
        tracks.append(_pack_track(sid, name_zh, ser, rf_d, x16_s, m12_s, diagnostics={**diag, "pure_long_only": is_lo}))

    print("[4/4] Running STRICT IS>=0.50 Omega Multi-Engine Fusion (zero OOS peeking!)...")
    full_pool = {
        "X16_ENTROPY20": ent_s,
        "X16_THERM": x16_s,
        "E2_CRYPTO_TREND": cry_s,
        "P34_F4_CONVEX_LS": f4_s,
        "P34_F11_CONVEX_LONG": f11_s,
    }
    for sid, (ser, _, _, _) in s_map.items():
        full_pool[sid] = ser

    admitted_all = [k for k, s in full_pool.items() if _stats(s.loc[idx_all <= is_cut], rf_d)["sharpe"] >= 0.50]
    admitted_new = [k for k in admitted_all if k.startswith("S")]
    print(f"  -> Strict IS>=0.50 Gate admitted {len(admitted_all)} pillars (new Phase 40: {admitted_new})")

    omega_df = pd.DataFrame({k: full_pool[k] for k in admitted_all})
    p40_omega_opt, w_omega = _is_dirichlet_opt(omega_df, rf_d, is_cut, max_single=0.45, max_crypto=0.25, seed=40041)
    p40_omega_hrp, d_ohrp = run_walkforward_meta(omega_df, rf_d, mode="hrp", window=252, max_w=0.35, smooth=0.45)
    p40_omega_erc, d_oerc = run_walkforward_meta(omega_df, rf_d, mode="erc", window=252, max_w=0.35, smooth=0.45)

    # Zero-Crypto Full-Permission (Stocks + ETFs + L/S Only)
    nc_keys = [k for k in admitted_all if "CRYPTO" not in k]
    nc_df = pd.DataFrame({k: full_pool[k] for k in nc_keys})
    p40_nc_opt, w_nc = _is_dirichlet_opt(nc_df, rf_d, is_cut, max_single=0.45, max_crypto=0.0, seed=40042)

    # 100% Pure Long-Only, ZERO Crypto, ZERO Shorting
    pl_pool = {"X16_THERM": x16_s, "X16_ENTROPY20": ent_s, "X16_KALMAN20": kal_s, "X16_HMM20": hmm_s, "P34_F11_CONVEX_LONG": f11_s}
    for sid, (ser, _, _, is_lo) in s_map.items():
        if is_lo and _stats(ser.loc[idx_all <= is_cut], rf_d)["sharpe"] >= 0.50:
            pl_pool[sid] = ser
    pl_df = pd.DataFrame(pl_pool)
    p40_pl_opt, w_pl = _is_dirichlet_opt(pl_df, rf_d, is_cut, max_single=0.45, max_crypto=0.0, seed=40043)
    p40_pl_hrp, d_pl_hrp = run_walkforward_meta(pl_df, rf_d, mode="hrp", window=252, max_w=0.35, smooth=0.45)

    tracks += [
        _pack_track("P40_OMEGA_1X_IS_OPT", "【Phase 40 全引擎 1.0x 零杠杆终极合体】IS>=0.50全池正交拼装 (严格IS锁权)", p40_omega_opt, rf_d, x16_s, m12_s, diagnostics={"pillar": "FUSION", "is_frozen_weights": w_omega}),
        _pack_track("P40_OMEGA_ONLINE_HRP", "【Phase 40 全引擎 252日在线HRP】零静态权重·严格无前视层级风险平价", p40_omega_hrp, rf_d, x16_s, m12_s, diagnostics={**d_ohrp, "pillar": "FUSION"}),
        _pack_track("P40_OMEGA_ONLINE_ERC", "【Phase 40 全引擎 252日在线ERC】零静态权重·严格无前视等风险贡献", p40_omega_erc, rf_d, x16_s, m12_s, diagnostics={**d_oerc, "pillar": "FUSION"}),
        _pack_track("P40_NO_CRYPTO_FULL_1X", "【Phase 40 零加密全权限 1.0x】纯美股/ETF多空+隔夜+质量+行业离散 (IS锁权)", p40_nc_opt, rf_d, x16_s, m12_s, diagnostics={"pillar": "FUSION", "is_frozen_weights": w_nc}),
        _pack_track("P40_PURE_LONG_OMEGA_1X", "【Phase 40 100%纯多零加密零做空】美股核心+隔夜吸筹+AQR质量+确认PEAD (IS锁权)", p40_pl_opt, rf_d, x16_s, m12_s, diagnostics={"pillar": "FUSION", "is_frozen_weights": w_pl}),
        _pack_track("P40_PURE_LONG_ONLINE_HRP", "【Phase 40 纯多零加密 252日在线HRP】零做空零加密·零静态权重在线HRP", p40_pl_hrp, rf_d, x16_s, m12_s, diagnostics={**d_pl_hrp, "pillar": "FUSION"}),
    ]

    payload = {
        "schema": "phase40_deep_alpha_engines.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "is_window": f"2017-01-03..{IS_END}",
        "holdout_window": f"{OOS_START}..{str(dates[-1].date())}",
        "is_admitted_all": admitted_all,
        "is_admitted_new_phase40": admitted_new,
        "omega_1x_weights": w_omega,
        "no_crypto_full_weights": w_nc,
        "pure_long_omega_weights": w_pl,
        "tracks": tracks,
    }
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# Phase 40 · 9 大顶级学术微观结构与基本面正交引擎深度挖掘报告",
        "",
        f"- **生成时间**：{payload['generated_at']}",
        f"- **窗口**：IS `{payload['is_window']}` ｜ 锁死盲测 Holdout `{payload['holdout_window']}`",
        "- **铁律**：100% 真实市场价格（503 只标普成分股日线真实开盘+收盘价 + 11 大行业 ETF + SEC PIT 财报日）、T+1 成交、20 bps 滑点（加密 35 bps）、40/75 bps 融券费、每日扣除 `^IRX`。",
        f"- **IS>=0.50 入围新引擎**：`{admitted_new}`",
        f"- **P40_OMEGA_1X 权重（仅 IS 锁定）**：`{w_omega}`",
        f"- **P40_NO_CRYPTO_FULL 权重（仅 IS 锁定）**：`{w_nc}`",
        f"- **P40_PURE_LONG_OMEGA 权重（仅 IS 锁定）**：`{w_pl}`",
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

    print(f"\n=== PHASE 40 COMPLETE ({time.time() - t0:.1f}s) ===")
    print("Omega 1.0x IS Weights:", w_omega)
    print("No-Crypto 1.0x IS Weights:", w_nc)
    print("Pure-Long Omega IS Weights:", w_pl)
    for t in tracks:
        print(
            f"  {t['id']:<25} | IS={t['is_2017_2021']['sharpe']:+6.3f} | OOS={t['oos_2022_2026']['sharpe']:+6.3f} | "
            f"10Y={t['full_2017_2026']['sharpe']:+6.3f} | CAGR={t['full_2017_2026']['cagr_pct']:+6.2f}% | "
            f"MDD={t['full_2017_2026']['mdd_pct']:+6.2f}% | corrM12={t['corr_m12_oos']:+.2f} | 2022={t['stress_2022_pct']:+6.2f}%"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
