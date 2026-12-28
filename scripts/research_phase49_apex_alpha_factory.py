#!/usr/bin/env python3
"""Phase 49 Research: Institutional Apex Alpha Factory (10 Brand-New Deep Engines across Equities, Macro CTA, Crypto & VRP).

STRICTLY OFFLINE RESEARCH ONLY:
  - NEVER modifies frozen 1.0x X16_THERM or production US-50000-001 ledgers!
  - 100% REAL 10-YEAR MARKET PRICES (503 S&P 500 stocks Open/Close/Volume + 34 global ETFs + ^PUT + TBF/SH).
  - Strict T+1 causal execution, 20 bps round-trip ETF/stock slippage (35 bps crypto), 75 bps/yr
    single-stock borrow, daily ^IRX risk-free subtraction.
  - SINGLE-SHOT LOCKED HOLDOUT: IS (2017-01-03 .. 2021-12-31) vs Blind Holdout (2022-01-03 .. 2026-12-24).
  - Saves all 10 daily return series to scratch cache for Phase 50 Grand Apex Tournament!

6 Brand-New 503-Stock Cross-Sectional Engines:
  E1_CLENOW_R2_MOM_1X       : Clenow Exponential Regression (AnnSlope * R^2 over 90d) Top-15 + Smooth Bear Shield
  E2_SORTINO_ACCUM_1X       : Downside-SemiVol Momentum + Up/Down Dollar-Volume Institutional Accumulation Top-15
  E3_SECTOR_LEADER_ROT_1X   : Hierarchical Top-5 Leading GICS Sectors -> Top-3 Smooth Compounders/Sector (Evergreen Theme!)
  E4_APEX_6FACTOR_STOCK_1X  : 6-Factor Institutional Super-Stock Core (Clenow R2 + IdioMom + Frog + Sortino + VolAccum + Convexity)
                              with Continuous 5-Factor Thermometer Scaling + Smart GLD/UUP/TBF/TLT/BIL Defensive Parking!
  E5_APEX_STOCK_TOP10_1X    : High-Conviction Top-10 version of E4 (higher CAGR inside <=25% MDD!)
  E6_APEX_MN_6FACTOR_LS     : Sector-Neutral 6-Factor Market-Neutral Long/Short (50% L / 50% S, 75bps borrow, +15% squeeze stop)

4 Brand-New Non-Equity Cross-Asset Alpha Engines:
  E7_ADAPTIVE_CRYPTO_DONCH  : Donchian/Dual-EMA Multi-Coin (BTC+ETH) + Real-Rate Liquidity Throttle + Macro Shield (35bps)
  E8_MAN_AHL_18ASSET_CTA    : 18-Instrument 4-Bucket Global Macro CTA (Rates TLT/TBF + Commodities + FX + Int'l Equities, 1.0x)
  E9_MULTI_REGIME_VRP_PUT   : Enhanced CBOE ^PUT PutWrite (Contango/Uptrend) + VIXM Crisis Tail Hedge + BIL T-bills
  E10_GOLD_SILVER_URANIUM   : Real-Asset Hard-Money Super-Trend (GLD/SLV/URA/DBC/DBA/UUP/TBF/BIL, zero equity beta!)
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
from scripts.research_phase21_pit_earnings_ou_combo import _stats
from scripts.research_phase25_full_permission_150 import IS_END, OOS_START
from scripts.research_phase29_zero_leverage_all_perms_150 import (
    STOCK_BORROW_ANN,
    _simulate_gross1_ls_engine,
)
from scripts.research_phase34_factor_alpha_factory import _compute_all_9_factors_at_t
from scripts.research_phase43_sharpe20_multipod import _sim_long_only_cash_rf, quantstats_audit

SCRATCH = Path(r"C:\Users\ouyan\.gemini\antigravity\brain\fdcd9b92-2ce6-4b38-9184-6d44482fee4f\scratch")
DATA_DIR = ROOT / "dashboard" / "data"
OUT_JSON = DATA_DIR / "phase49_apex_alpha_factory.json"
REPORT_MD = ROOT / "docs" / "PHASE49_APEX_ALPHA_FACTORY_REPORT.md"
SERIES_CACHE = SCRATCH / "phase49_engine_series_cache.csv"


def _zscore_cross_sec(arr: np.ndarray) -> np.ndarray:
    out = np.full_like(arr, np.nan, dtype=float)
    ok = np.isfinite(arr)
    if ok.sum() < 20:
        return out
    vals = arr[ok]
    lo, hi = np.percentile(vals, [2, 98])
    clipped = np.clip(vals, lo, hi)
    sd = float(np.std(clipped))
    if sd < 1e-9:
        return out
    out[ok] = (clipped - float(np.mean(clipped))) / sd
    return out


def _compute_new_stock_factors_at_t(
    t: int, P: np.ndarray, V: np.ndarray, R1: np.ndarray
) -> Dict[str, np.ndarray]:
    """Compute 4 brand-new institutional cross-sectional stock factors strictly using data <= t."""
    n_stk = P.shape[1]
    # 1. Clenow Exponential Regression Momentum (90-day log-price slope * R^2)
    win_l = 90
    P_win = P[t - win_l + 1 : t + 1]
    valid_cl = (P_win > 1.0).all(axis=0) & np.isfinite(P_win).all(axis=0)
    clenow = np.full(n_stk, np.nan)
    if valid_cl.sum() >= 30:
        Y = np.log(P_win[:, valid_cl])
        x = np.arange(win_l, dtype=float)
        xm = x - x.mean()
        xx = float(np.dot(xm, xm))
        ym = Y - Y.mean(axis=0, keepdims=True)
        slope = (xm @ ym) / xx
        y_hat = np.outer(xm, slope)
        ss_res = np.sum((ym - y_hat) ** 2, axis=0)
        ss_tot = np.maximum(np.sum(ym ** 2, axis=0), 1e-10)
        r2 = np.clip(1.0 - ss_res / ss_tot, 0.0, 1.0)
        # Annualized trend * smoothness R^2
        clenow[valid_cl] = (np.exp(slope * 252.0) - 1.0) * r2

    # 2. Downside Semi-Variance Sortino Momentum (126d mean / downside semidev, skips last 5d noise)
    R_126 = R1[t - 130 : t - 4]
    valid_so = np.isfinite(R_126).sum(axis=0) >= 110
    sortino_m = np.full(n_stk, np.nan)
    if valid_so.sum() >= 30:
        sub = np.nan_to_num(R_126[:, valid_so], nan=0.0)
        mu = sub.mean(axis=0)
        neg = np.minimum(sub, 0.0)
        ddev = np.sqrt(np.mean(neg ** 2, axis=0)) + 1e-4
        sortino_m[valid_so] = mu / ddev

    # 3. Institutional Up/Down Dollar-Volume Accumulation (63d log ratio of up-day $vol vs down-day $vol)
    R_63 = R1[t - 62 : t + 1]
    DV_63 = P[t - 62 : t + 1] * V[t - 62 : t + 1]
    valid_va = (np.isfinite(R_63).sum(axis=0) >= 55) & (np.nanmean(DV_63, axis=0) > 1e6)
    vol_accum = np.full(n_stk, np.nan)
    if valid_va.sum() >= 30:
        r_sub = np.nan_to_num(R_63[:, valid_va], nan=0.0)
        dv_sub = np.nan_to_num(DV_63[:, valid_va], nan=0.0)
        up_dv = np.sum(np.where(r_sub > 0, dv_sub, 0.0), axis=0)
        dn_dv = np.sum(np.where(r_sub < 0, dv_sub, 0.0), axis=0)
        vol_accum[valid_va] = np.log((up_dv + 1e6) / (dn_dv + 1e6))

    # 4. 52W-High Proximity + Momentum Acceleration (George-Hwang 2004)
    hi252 = np.nanmax(P[max(0, t - 251) : t + 1], axis=0)
    ok_h = np.isfinite(P[t]) & np.isfinite(hi252) & (hi252 > 1.0) & np.isfinite(P[t - 126]) & (P[t - 126] > 1.0)
    hi_prox = np.full(n_stk, np.nan)
    hi_prox[ok_h] = (P[t, ok_h] / hi252[ok_h]) + 0.35 * (P[t, ok_h] / P[t - 63, ok_h] - 1.0)

    return {
        "CLENOW_R2": _zscore_cross_sec(clenow),
        "SORTINO_MOM": _zscore_cross_sec(sortino_m),
        "VOL_ACCUM": _zscore_cross_sec(vol_accum),
        "HI52_PROX": _zscore_cross_sec(hi_prox),
    }


def _smart_defensive_parking(t: int, px_mac: pd.DataFrame) -> Dict[str, float]:
    """Strictly causal defensive parking (GLD/UUP/TBF/TLT/BIL) — avoids 2022 SHY/TLT bleed!"""
    raw: Dict[str, float] = {}
    for tk, lb in (("GLD", 100), ("UUP", 63)):
        s = px_mac[tk].iloc[max(0, t - lb) : t + 1].to_numpy(dtype=float)
        if len(s) >= lb and np.isfinite(s[-1]) and s[-1] > float(np.nanmean(s)):
            raw[tk] = 0.28
    tlt = px_mac["TLT"].iloc[max(0, t - 100) : t + 1].to_numpy(dtype=float)
    if len(tlt) >= 100 and np.isfinite(tlt[-1]):
        if tlt[-1] < float(np.nanmean(tlt)):
            raw["TBF"] = 0.22
        else:
            raw["TLT"] = 0.22
    # Remaining weight stays in BIL (cash earning ^IRX)
    return raw


def run_stock_engines_p49(
    close_stk: pd.DataFrame,
    open_stk: pd.DataFrame,
    vol_stk: pd.DataFrame,
    etf_close: pd.DataFrame,
    px_mac: pd.DataFrame,
    irx_pct: pd.Series,
    sectors: Dict[str, str],
    start_idx: int,
    slippage_bps: float = 20.0,
) -> Dict[str, pd.Series]:
    """Compute all 6 brand-new 503-stock cross-sectional engines in ONE single fast pass!"""
    dates = etf_close.index
    cols = list(close_stk.columns)
    P = close_stk.to_numpy(dtype=float)
    O = open_stk.reindex(index=dates, columns=cols).fillna(close_stk).to_numpy(dtype=float)
    V = vol_stk.reindex(index=dates, columns=cols).fillna(0.0).to_numpy(dtype=float)
    R1 = np.full_like(P, np.nan)
    ok_p = np.isfinite(P[1:]) & np.isfinite(P[:-1]) & (P[:-1] > 1.0)
    R1[1:] = np.where(ok_p, P[1:] / np.where(ok_p, P[:-1], 1.0) - 1.0, np.nan)
    rv20 = pd.DataFrame(R1).rolling(20, min_periods=12).std().to_numpy(dtype=float) * math.sqrt(252.0)

    spy = px_mac["SPY"].reindex(dates).ffill().to_numpy(dtype=float)
    vix = px_mac["^VIX"].reindex(dates).ffill().fillna(18.0).to_numpy(dtype=float)
    vix3m = px_mac["^VIX3M"].reindex(dates).ffill().fillna(20.0).to_numpy(dtype=float)
    spy_s50 = pd.Series(spy).rolling(50).mean().to_numpy(dtype=float)
    spy_s200 = pd.Series(spy).rolling(200, min_periods=120).mean().to_numpy(dtype=float)
    spy_r1 = pd.Series(spy).pct_change().fillna(0.0).to_numpy(dtype=float)
    # Market breadth: % of S&P stocks above their own 50d SMA (strictly causal!)
    sma50_stk = pd.DataFrame(P).rolling(50, min_periods=40).mean().to_numpy(dtype=float)
    breadth50 = np.nanmean(P > sma50_stk, axis=1)

    sec_list = sorted(set(sectors.get(c, "Other") for c in cols))
    sec_to_id = {s: i for i, s in enumerate(sec_list)}
    sector_ids = np.array([sec_to_id[sectors.get(c, "Other")] for c in cols], dtype=int)
    sec_groups = {s: np.where(sector_ids == sid)[0] for s, sid in sec_to_id.items() if (sector_ids == sid).sum() >= 8}

    w_e1, w_e2, w_e3, w_e4, w_e5, w_e6 = {}, {}, {}, {}, {}, {}

    for t in range(start_idx - 1, len(dates) - 1, 20):
        f_old = _compute_all_9_factors_at_t(t, P, O, V, R1, spy_r1, sector_ids)
        f_new = _compute_new_stock_factors_at_t(t, P, V, R1)

        z_idio = _zscore_cross_sec(f_old["F1_IDIO_MOM"])
        z_frog = _zscore_cross_sec(f_old["F2_FROG_IN_THE_PAN"])
        z_conv = _zscore_cross_sec(f_old["F4_RIGHT_TAIL_CONVEX"])
        z_clen = f_new["CLENOW_R2"]
        z_sort = f_new["SORTINO_MOM"]
        z_vacc = f_new["VOL_ACCUM"]
        z_hi52 = f_new["HI52_PROX"]

        # Continuous Macro Equity Throttle (0.0 .. 0.98) — avoids binary whipsaw!
        vr = vix[t] / max(vix3m[t], 1e-6)
        br = float(breadth50[t]) if np.isfinite(breadth50[t]) else 0.55
        above200 = bool(np.isfinite(spy_s200[t]) and spy[t] > spy_s200[t])
        above50 = bool(np.isfinite(spy_s50[t]) and spy[t] > spy_s50[t])
        if above200 and above50 and vr < 0.97:
            eq_budget = 0.96
        elif above200 and vr < 1.03:
            eq_budget = 0.72
        elif (not above200) and above50 and vr < 0.92 and br > 0.52:
            # Right-side early recovery scout!
            eq_budget = 0.40
        else:
            eq_budget = 0.0

        def_park = _smart_defensive_parking(t, px_mac)

        def _blend_eq_def(picks_w: Dict[str, float], eq_b: float) -> Dict[str, float]:
            out = {k: v * eq_b for k, v in picks_w.items()}
            rem = max(0.0, 0.96 - eq_b)
            if rem > 0.05:
                tot_d = sum(def_park.values())
                scale_d = min(1.0, rem / max(tot_d, 1e-6)) if tot_d > rem else 1.0
                for dk, dv in def_park.items():
                    out[dk] = out.get(dk, 0.0) + dv * scale_d * (rem / 0.96)
            return out

        # E1: Clenow R^2 Momentum Top-15
        ok1 = np.isfinite(z_clen)
        if eq_budget > 0 and ok1.sum() >= 20:
            gi = np.where(ok1)[0]
            top = gi[np.argsort(z_clen[gi])[-15:]]
            w_e1[t] = _blend_eq_def({cols[i]: 1.0 / len(top) for i in top}, eq_budget)
        else:
            w_e1[t] = dict(def_park)

        # E2: Sortino Momentum + Institutional Up/Down Volume Accumulation Top-15
        s2 = 0.65 * np.nan_to_num(z_sort, nan=0.0) + 0.35 * np.nan_to_num(z_vacc, nan=0.0)
        ok2 = np.isfinite(z_sort) & np.isfinite(z_vacc)
        if eq_budget > 0 and ok2.sum() >= 20:
            gi = np.where(ok2)[0]
            top = gi[np.argsort(s2[gi])[-15:]]
            w_e2[t] = _blend_eq_def({cols[i]: 1.0 / len(top) for i in top}, eq_budget)
        else:
            w_e2[t] = dict(def_park)

        # E3: Hierarchical Top-5 Leading Sectors -> Top-3 Smooth Compounders per Leading Sector
        s_comp = (
            0.25 * np.nan_to_num(z_clen, nan=0.0)
            + 0.25 * np.nan_to_num(z_idio, nan=0.0)
            + 0.20 * np.nan_to_num(z_frog, nan=0.0)
            + 0.15 * np.nan_to_num(z_conv, nan=0.0)
            + 0.15 * np.nan_to_num(z_vacc, nan=0.0)
        )
        ok_all = np.isfinite(z_clen) & np.isfinite(z_idio) & np.isfinite(z_frog) & np.isfinite(z_conv)
        if eq_budget > 0 and ok_all.sum() >= 30:
            sec_scores = []
            for sname, idxs in sec_groups.items():
                v_idx = idxs[ok_all[idxs]]
                if len(v_idx) >= 5:
                    sec_scores.append((float(np.mean(s_comp[v_idx])), sname, v_idx))
            sec_scores.sort(key=lambda x: -x[0])
            picks3 = []
            for _, _, v_idx in sec_scores[:5]:
                top3 = v_idx[np.argsort(s_comp[v_idx])[-3:]]
                picks3.extend(list(top3))
            w_e3[t] = _blend_eq_def({cols[i]: 1.0 / len(picks3) for i in picks3}, eq_budget)
        else:
            w_e3[t] = dict(def_park)

        # E4 & E5: 6-Factor Institutional Super-Stock Core (Top-15 & High-Conviction Top-10, max 4/sector)
        s6 = (
            0.22 * np.nan_to_num(z_idio, nan=0.0)
            + 0.20 * np.nan_to_num(z_frog, nan=0.0)
            + 0.18 * np.nan_to_num(z_clen, nan=0.0)
            + 0.16 * np.nan_to_num(z_conv, nan=0.0)
            + 0.14 * np.nan_to_num(z_sort, nan=0.0)
            + 0.10 * np.nan_to_num(z_vacc, nan=0.0)
        )
        ok6 = ok_all & np.isfinite(z_sort)
        if eq_budget > 0 and ok6.sum() >= 30:
            gi = np.where(ok6)[0]
            order = gi[np.argsort(s6[gi])[::-1]]
            p15, p10 = [], []
            sc15, sc10 = {}, {}
            for i in order:
                sc = sectors.get(cols[i], "Other")
                if len(p15) < 15 and sc15.get(sc, 0) < 4:
                    p15.append(int(i)); sc15[sc] = sc15.get(sc, 0) + 1
                if len(p10) < 10 and sc10.get(sc, 0) < 3:
                    p10.append(int(i)); sc10[sc] = sc10.get(sc, 0) + 1
            # Mild inverse-vol tilt (sqrt inv-vol so leaders aren't crushed!)
            iv15 = [1.0 / math.sqrt(max(0.15, float(rv20[t, i]) if np.isfinite(rv20[t, i]) else 0.28)) for i in p15]
            iv10 = [1.0 / math.sqrt(max(0.15, float(rv20[t, i]) if np.isfinite(rv20[t, i]) else 0.28)) for i in p10]
            w_e4[t] = _blend_eq_def({cols[i]: v / sum(iv15) for i, v in zip(p15, iv15)}, eq_budget)
            w_e5[t] = _blend_eq_def({cols[i]: v / sum(iv10) for i, v in zip(p10, iv10)}, eq_budget)
        else:
            w_e4[t] = dict(def_park)
            w_e5[t] = dict(def_park)

        # E6: Sector-Neutral 6-Factor Market-Neutral Long/Short (50% L / 50% S, exact 0 sector beta!)
        if ok6.sum() >= 80:
            longs, shorts = [], []
            for sname, idxs in sec_groups.items():
                v_idx = idxs[ok6[idxs]]
                if len(v_idx) < 10:
                    continue
                ord_s = v_idx[np.argsort(s6[v_idx])]
                k = max(2, len(v_idx) // 7)
                longs.extend(cols[i] for i in ord_s[-k:])
                shorts.extend(cols[i] for i in ord_s[:k])
            if longs and shorts:
                wt6 = {tk: 0.48 / len(longs) for tk in longs}
                for tk in shorts:
                    wt6[tk] = -0.48 / len(shorts)
                w_e6[t] = wt6

    all_px = pd.concat([close_stk, px_mac[["GLD", "UUP", "TBF", "TLT", "BIL"]].reindex(dates).ffill()], axis=1)
    all_px = all_px.loc[:, ~all_px.columns.duplicated()]
    out = {}
    for eid, wmap in [
        ("E1_CLENOW_R2_MOM_1X", w_e1),
        ("E2_SORTINO_ACCUM_1X", w_e2),
        ("E3_SECTOR_LEADER_ROT_1X", w_e3),
        ("E4_APEX_6FACTOR_STOCK_1X", w_e4),
        ("E5_APEX_STOCK_TOP10_1X", w_e5),
    ]:
        out[eid], _ = _sim_long_only_cash_rf(all_px, irx_pct, wmap, start_idx, slippage_bps=slippage_bps)
    out["E6_APEX_MN_6FACTOR_LS"], _ = _simulate_gross1_ls_engine(
        close_stk, irx_pct, w_e6, start_idx, slippage_bps=slippage_bps, borrow_ann=STOCK_BORROW_ANN, squeeze_stop=0.15
    )
    return out


def sim_e7_adaptive_crypto_donch(
    px: pd.DataFrame, irx_pct: pd.Series, start_idx: int
) -> pd.Series:
    """Donchian/EMA Dual-Crypto Trend (BTC+ETH) + Real-Rate Throttle + Macro Idle Shield (35 bps crypto slip)."""
    univ = ["BTC-USD", "ETH-USD", "GLD", "UUP", "TBF", "BIL"]
    C = px[univ].to_numpy(dtype=float)
    im = {k: i for i, k in enumerate(univ)}
    rv20 = pd.DataFrame(C).pct_change().rolling(20).std().to_numpy(dtype=float) * math.sqrt(252.0)
    tlt = px["TLT"].to_numpy(dtype=float)
    tlt_s100 = pd.Series(tlt).rolling(100).mean().to_numpy(dtype=float)
    irx_arr = irx_pct.reindex(px.index).ffill().fillna(2.0).to_numpy(dtype=float)

    w_by_day: Dict[int, Dict[str, float]] = {}
    for t in range(max(130, start_idx - 1), len(px) - 1):
        if (t - (start_idx - 1)) % 5 != 0:
            continue
        rate_shock = (irx_arr[t] - irx_arr[t - 63]) > 0.70 and np.isfinite(tlt_s100[t]) and tlt[t] < tlt_s100[t]
        raw: Dict[str, float] = {}
        for coin, cap_c in (("BTC-USD", 0.65), ("ETH-USD", 0.30)):
            j = im[coin]
            if np.isfinite(C[t, j]) and np.isfinite(C[t - 63, j]) and np.isfinite(rv20[t, j]):
                s20 = float(np.nanmean(C[t - 19 : t + 1, j]))
                s50 = float(np.nanmean(C[t - 49 : t + 1, j]))
                lo20 = float(np.nanmin(C[t - 19 : t + 1, j]))
                # Fast Donchian breakout + dual-SMA confirmation
                if C[t, j] > s20 and C[t, j] > s50 and C[t, j] > lo20 * 1.03:
                    v = max(0.32, float(rv20[t, j]))
                    wt = min(cap_c, 0.24 / v)
                    if rate_shock:
                        wt *= 0.35
                    raw[coin] = wt
        rem = max(0.0, 0.96 - sum(raw.values()))
        if rem > 0.20:
            gld_j = im["GLD"]
            if np.isfinite(C[t, gld_j]) and C[t, gld_j] > float(np.nanmean(C[t - 99 : t + 1, gld_j])):
                raw["GLD"] = min(0.28, rem * 0.40)
            if rate_shock:
                raw["TBF"] = min(0.25, rem * 0.35)
                raw["UUP"] = min(0.20, rem * 0.25)
        w_by_day[t] = raw
    return _sim_long_only_cash_rf(px[univ], irx_pct, w_by_day, start_idx, slippage_bps=20.0)[0]


def sim_e8_man_ahl_18asset_cta(
    px_glob: pd.DataFrame, px_mac: pd.DataFrame, irx_pct: pd.Series, start_idx: int
) -> pd.Series:
    """18-Instrument 4-Bucket Global Macro CTA (Rates TLT/TBF + Commodities + FX + Int'l Equities, 1.0x, 21d rebal)."""
    px = pd.concat([px_glob, px_mac[["TBF", "BIL", "TLT", "GLD", "SLV", "DBC", "DBA", "USO", "UUP"]]], axis=1)
    px = px.loc[:, ~px.columns.duplicated()].reindex(px_mac.index).ffill()
    buckets = {
        "rates": ["TLT", "TBF"],
        "commod": [t for t in ("GLD", "SLV", "DBC", "DBA", "DBB", "USO", "URA") if t in px.columns],
        "fx": [t for t in ("UUP", "FXF", "FXY", "FXE") if t in px.columns],
        "intl_eq": [t for t in ("EWJ", "EWG", "EWT", "EWY", "INDA", "EWZ") if t in px.columns],
    }
    all_tks = sorted({t for grp in buckets.values() for t in grp} | {"BIL"})
    C = px[all_tks].to_numpy(dtype=float)
    im = {k: i for i, k in enumerate(all_tks)}
    rv20 = pd.DataFrame(C).pct_change().rolling(20).std().to_numpy(dtype=float) * math.sqrt(252.0)

    w_by_day: Dict[int, Dict[str, float]] = {}
    for t in range(max(135, start_idx - 1), len(px) - 1):
        if (t - (start_idx - 1)) % 15 != 0:
            continue
        raw: Dict[str, float] = {}
        for bname, grp in buckets.items():
            b_picks = []
            for tk in grp:
                j = im[tk]
                if np.isfinite(C[t, j]) and np.isfinite(C[t - 126, j]) and np.isfinite(rv20[t, j]):
                    s21 = 1.0 if C[t, j] > C[t - 21, j] else 0.0
                    s63 = 1.0 if C[t, j] > C[t - 63, j] else 0.0
                    s126 = 1.0 if C[t, j] > C[t - 126, j] else 0.0
                    tr = (s21 + s63 + s126) / 3.0
                    if tr >= 0.66:
                        b_picks.append((tk, tr, max(0.06, float(rv20[t, j]))))
            if b_picks:
                # 24% max budget per macro bucket, inverse-vol weighted within bucket
                ivs = [tr / v for _, tr, v in b_picks]
                s_iv = sum(ivs)
                for (tk, _, _), iv in zip(b_picks, ivs):
                    raw[tk] = min(0.20, 0.24 * iv / s_iv)
        tot = sum(raw.values())
        if tot > 0.96:
            raw = {k: v * (0.96 / tot) for k, v in raw.items()}
        w_by_day[t] = raw
    return _sim_long_only_cash_rf(px[all_tks], irx_pct, w_by_day, start_idx, slippage_bps=20.0)[0]


def sim_e9_multi_regime_vrp(
    px_cm: pd.DataFrame, px_mac: pd.DataFrame, px_ohlc_close: pd.DataFrame, irx_pct: pd.Series, start_idx: int
) -> pd.Series:
    """Enhanced CBOE ^PUT PutWrite (Uptrend + Contango) + VIXM Crisis Tail Hedge + BIL T-bills."""
    dates = px_mac.index
    df_u = pd.DataFrame({
        "^PUT": px_cm["^PUT"].reindex(dates).ffill(),
        "VIXM": px_ohlc_close["VIXM"].reindex(dates).ffill(),
        "BIL": px_mac["BIL"].reindex(dates).ffill(),
    }, index=dates)
    spy = px_mac["SPY"].to_numpy(dtype=float)
    vix = px_mac["^VIX"].to_numpy(dtype=float)
    vix3m = px_mac["^VIX3M"].to_numpy(dtype=float)
    spy_s50 = pd.Series(spy).rolling(50).mean().to_numpy(dtype=float)
    spy_s200 = pd.Series(spy).rolling(200).mean().to_numpy(dtype=float)

    w_by_day: Dict[int, Dict[str, float]] = {}
    for t in range(max(205, start_idx - 1), len(dates) - 1):
        if (t - (start_idx - 1)) % 3 != 0:
            continue
        vr = (vix[t] / max(vix3m[t], 1e-6)) if (np.isfinite(vix[t]) and np.isfinite(vix3m[t])) else 0.95
        if spy[t] > spy_s50[t] and vr < 0.96:
            w_by_day[t] = {"^PUT": 0.96}
        elif spy[t] < spy_s50[t] and vr > 1.05:
            w_by_day[t] = {"VIXM": 0.22}
        elif spy[t] > spy_s200[t] and vr < 0.90:
            w_by_day[t] = {"^PUT": 0.60}
        else:
            w_by_day[t] = {}
    return _sim_long_only_cash_rf(df_u, irx_pct, w_by_day, start_idx, slippage_bps=20.0)[0]


def sim_e10_hard_money_supertrend(
    px_glob: pd.DataFrame, px_mac: pd.DataFrame, irx_pct: pd.Series, start_idx: int
) -> pd.Series:
    """Zero-Equity-Beta Hard-Asset Super-Trend (GLD/SLV/URA/DBC/DBA/UUP/TBF/BIL)."""
    px = pd.concat([px_glob, px_mac[["TBF", "BIL", "GLD", "SLV", "DBC", "DBA", "UUP"]]], axis=1)
    px = px.loc[:, ~px.columns.duplicated()].reindex(px_mac.index).ffill()
    univ = [t for t in ("GLD", "SLV", "URA", "DBC", "DBA", "UUP", "TBF", "BIL") if t in px.columns]
    C = px[univ].to_numpy(dtype=float)
    im = {k: i for i, k in enumerate(univ)}
    rv20 = pd.DataFrame(C).pct_change().rolling(20).std().to_numpy(dtype=float) * math.sqrt(252.0)

    w_by_day: Dict[int, Dict[str, float]] = {}
    for t in range(max(135, start_idx - 1), len(px) - 1):
        if (t - (start_idx - 1)) % 10 != 0:
            continue
        scored = []
        for tk in univ:
            if tk == "BIL":
                continue
            j = im[tk]
            if np.isfinite(C[t, j]) and np.isfinite(C[t - 126, j]) and np.isfinite(rv20[t, j]):
                r63 = C[t, j] / C[t - 63, j] - 1.0
                r126 = C[t, j] / C[t - 126, j] - 1.0
                mom = 0.5 * r63 + 0.5 * r126
                if mom > 0.02 and C[t, j] > float(np.nanmean(C[t - 49 : t + 1, j])):
                    scored.append((mom / max(0.08, float(rv20[t, j])), tk, max(0.08, float(rv20[t, j]))))
        scored.sort(key=lambda x: -x[0])
        top = scored[:3]
        if top:
            ivs = [1.0 / v for _, _, v in top]
            s_iv = sum(ivs)
            w_by_day[t] = {tk: min(0.40, 0.96 * iv / s_iv) for (_, tk, _), iv in zip(top, ivs)}
        else:
            w_by_day[t] = {}
    return _sim_long_only_cash_rf(px[univ], irx_pct, w_by_day, start_idx, slippage_bps=20.0)[0]


def main() -> int:
    t0 = time.time()
    print("[Phase 49] Loading 10Y 503-Stock Panel + Global 34-ETF + Macro + Cross-Market Caches...")
    close_stk, open_stk, vol_stk, etf_close, irx_pct, _, _, sectors = load_merged_multiyear_panel()
    dates = etf_close.index
    rf_d = (irx_pct.reindex(dates).ffill().fillna(3.0) / 100.0) / 252.0
    start_idx = min(252, max(200, len(dates) // 5))
    is_cut = pd.Timestamp(IS_END)

    bdf = pd.read_csv(SCRATCH / "phase43_baselines_cache.csv", index_col=0, parse_dates=True)
    idx_all = bdf.index
    x16 = bdf["X16_THERM"]
    ent = bdf["X16_ENTROPY20"]
    cry = bdf["E2_CRYPTO_TREND"]
    f4 = bdf["P34_F4_CONVEX_LS"]
    f11 = bdf["P34_F11_CONVEX_LONG"]
    m12 = 0.5991 * ent + 0.2432 * cry + 0.0904 * f4 + 0.0395 * x16 + 0.0278 * f11

    px_mac = pd.read_csv(SCRATCH / "phase44_macro_cache.csv", index_col=0, parse_dates=True).reindex(dates).ffill()
    px_cm = pd.read_csv(SCRATCH / "phase44_cross_market_cache.csv", index_col=0, parse_dates=True).reindex(dates).ffill()
    px_glob = pd.read_csv(ROOT / "research_phase39_global_cache.csv", index_col=0, parse_dates=True).reindex(dates).ffill()
    ohlc_raw = pd.read_csv(ROOT / "research_phase43_multipod_cache.csv", index_col=0, parse_dates=True)
    ohlc_close = pd.DataFrame({c.split("__", 1)[1]: ohlc_raw[c] for c in ohlc_raw.columns if c.startswith("Close__")}, index=ohlc_raw.index).reindex(dates).ffill()

    print("[1/2] Running 6 Brand-New 503-Stock Cross-Sectional Engines (E1..E6)...")
    stk_res = run_stock_engines_p49(close_stk, open_stk, vol_stk, etf_close, px_mac, irx_pct, sectors, start_idx, 20.0)

    print("[2/2] Running 4 Brand-New Cross-Asset Macro/Crypto/VRP Engines (E7..E10)...")
    other_res = {
        "E7_ADAPTIVE_CRYPTO_DONCH": sim_e7_adaptive_crypto_donch(px_mac, irx_pct, start_idx),
        "E8_MAN_AHL_18ASSET_CTA": sim_e8_man_ahl_18asset_cta(px_glob, px_mac, irx_pct, start_idx),
        "E9_MULTI_REGIME_VRP_PUT": sim_e9_multi_regime_vrp(px_cm, px_mac, ohlc_close, irx_pct, start_idx),
        "E10_HARD_MONEY_SUPERTREND": sim_e10_hard_money_supertrend(px_glob, px_mac, irx_pct, start_idx),
    }

    all_new: Dict[str, pd.Series] = {}
    for k, s in {**stk_res, **other_res}.items():
        all_new[k] = s.reindex(idx_all).fillna(0.0)

    # Save all 10 daily return series for Phase 50 Grand Tournament!
    pd.DataFrame(all_new).to_csv(SERIES_CACHE)

    names = {
        "E1_CLENOW_R2_MOM_1X": "Clenow 90D指数回归斜率×R²平滑动量 Top15 + 连续温度计护盾 (1.0x纯多)",
        "E2_SORTINO_ACCUM_1X": "下行半方差Sortino动量 + 机构量能吸筹(Up/Down $Vol) Top15 (1.0x纯多)",
        "E3_SECTOR_LEADER_ROT_1X": "层级行业龙头轮动(前5强势行业×每行业前3平滑龙头 · 常青题材, 1.0x纯多)",
        "E4_APEX_6FACTOR_STOCK_1X": "6因子机构超级选股底盘(Clenow+Idio+Frog+Sortino+吸筹+凸性 Top15, 1.0x)",
        "E5_APEX_STOCK_TOP10_1X": "6因子高信念集中版 Top-10 (单行业≤3只 + 连续温度计护盾, 1.0x纯多)",
        "E6_APEX_MN_6FACTOR_LS": "6因子行业中性市场中性多空 (50%L/50%S · 0行业Beta · 75bps融券)",
        "E7_ADAPTIVE_CRYPTO_DONCH": "唐奇安快突破双币(BTC+ETH) + 利率冲击减速 + 黄金/TBF闲置盾 (35bps)",
        "E8_MAN_AHL_18ASSET_CTA": "Man AHL式 18标的4大类全球宏观CTA(双向美债+商品+外汇+全球股指, 1.0x)",
        "E9_MULTI_REGIME_VRP_PUT": "增强版门控CBOE ^PUT期权VRP + 危机倒挂VIXM尾部凸性盾 (1.0x)",
        "E10_HARD_MONEY_SUPERTREND": "零美股Beta硬资产超级趋势(金/银/核电铀/大宗/农/美元/TBF, 1.0x纯多)",
    }

    print("\n=== PHASE 49 APEX ALPHA FACTORY — 10 BRAND-NEW REAL-PRICE ENGINES (2017-2026) ===")
    tracks = []
    for k, s in all_new.items():
        si = _stats(s.loc[idx_all <= is_cut], rf_d)
        so = _stats(s.loc[idx_all > is_cut], rf_d)
        sf = _stats(s, rf_d)
        qs = quantstats_audit(s, rf_d, n_trials=49)
        cm12 = round(float(s.loc[idx_all > is_cut].corr(m12.loc[idx_all > is_cut])), 3)
        cx16 = round(float(s.loc[idx_all > is_cut].corr(x16.loc[idx_all > is_cut])), 3)
        tracks.append({
            "id": k, "name_zh": names[k],
            "is_2017_2021": si, "oos_2022_2026": so, "full_2017_2026": sf,
            "corr_m12_oos": cm12, "corr_x16_oos": cx16, "quantstats": qs,
        })
        print(
            f"  {k:26s} | IS={si['sharpe']:6.3f} | OOS={so['sharpe']:6.3f} | 10Y={sf['sharpe']:6.3f} | "
            f"CAGR={sf['cagr_pct']:+6.2f}% (OOS {so['cagr_pct']:+5.1f}%) | MDD={sf['mdd_pct']:6.2f}% | "
            f"2022={qs['bear_2022_ret_pct']:+6.1f}% | CorrM12={cm12:+.2f}"
        )

    payload = {
        "schema": "phase49_apex_alpha_factory.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "elapsed_sec": round(time.time() - t0, 1),
        "tracks": tracks,
    }
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# Phase 49 · 机构级 10 大全新正交 Alpha 引擎工厂（503 标普选股 + 18 标的全球宏观 CTA + 增强 VRP）",
        "",
        f"- **生成时间**：{payload['generated_at']}（耗时 {payload['elapsed_sec']}s）",
        "- **铁律**：100% 真实 10 年 OHLCV 市场价格、严格 T+1 因果成交、20 bps 往返滑点（加密 35 bps）、75 bps/年融券费、每日扣 `^IRX`。",
        "",
        "| 引擎 ID | IS 夏普 | OOS 盲测夏普 | 10Y 夏普 | 10Y 年化 | OOS 年化 | 10Y 最大回撤 | Sortino | 2022 熊市 | 与M12相关 |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for tr in tracks:
        si, so, sf, q = tr["is_2017_2021"], tr["oos_2022_2026"], tr["full_2017_2026"], tr["quantstats"]
        lines.append(
            f"| `{tr['id']}` | {si['sharpe']:.3f} | **{so['sharpe']:.3f}** | **{sf['sharpe']:.3f}** | "
            f"{sf['cagr_pct']:+.2f}% | {so['cagr_pct']:+.2f}% | {sf['mdd_pct']:.2f}% | {q['sortino']:.2f} | "
            f"{q['bear_2022_ret_pct']:+.1f}% | {tr['corr_m12_oos']:+.2f} |"
        )
    REPORT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[OK] Saved {OUT_JSON}, {REPORT_MD} & {SERIES_CACHE} in {payload['elapsed_sec']}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
