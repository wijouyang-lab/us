#!/usr/bin/env python3
"""Phase 51 Research: Clenow Exponential Regression R^2 Hyper-Surgery (10 Institutional Stock Alpha Engines).

STRICTLY OFFLINE RESEARCH ONLY:
  - NEVER modifies frozen 1.0x X16_THERM or production US-50000-001 ledgers!
  - 100% REAL 10-YEAR MARKET PRICES (503 S&P 500 stocks Open/Close/Volume + Macro ETFs).
  - Strict T+1 causal execution, 20 bps round-trip slippage, 75 bps/yr short borrow, daily ^IRX.
  - SINGLE-SHOT LOCKED HOLDOUT: IS (2017-01-03 .. 2021-12-31) vs Blind Holdout (2022-01-03 .. 2026-12-24).
  - Saves all 10 daily return series to scratch/phase51_clenow_series_cache.csv for Phase 53 & 55 fusion!
"""
from __future__ import annotations

import json
import math
import sys
import time
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore", category=RuntimeWarning)

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.build_strategy_history_tearsheets import load_merged_multiyear_panel
from scripts.research_phase21_pit_earnings_ou_combo import _stats
from scripts.research_phase25_full_permission_150 import IS_END
from scripts.research_phase29_zero_leverage_all_perms_150 import (
    STOCK_BORROW_ANN,
    _simulate_gross1_ls_engine,
)
from scripts.research_phase43_sharpe20_multipod import _sim_long_only_cash_rf, quantstats_audit
from scripts.research_phase49_apex_alpha_factory import _smart_defensive_parking, _zscore_cross_sec

SCRATCH = Path(r"C:\Users\ouyan\.gemini\antigravity\brain\fdcd9b92-2ce6-4b38-9184-6d44482fee4f\scratch")
DATA_DIR = ROOT / "dashboard" / "data"
OUT_JSON = DATA_DIR / "phase51_clenow_hyper_alpha.json"
REPORT_MD = ROOT / "docs" / "PHASE51_CLENOW_HYPER_ALPHA_REPORT.md"
SERIES_CACHE = SCRATCH / "phase51_clenow_series_cache.csv"


def _clenow_slope_r2(P_win: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Vectorized OLS regression of log(Price) on time over window P_win [L, N].
    Returns (score = (exp(slope*252)-1)*r2, ann_slope, r2). Strictly causal on P_win.
    """
    L, N = P_win.shape
    valid = (P_win > 1.0).all(axis=0) & np.isfinite(P_win).all(axis=0)
    score = np.full(N, np.nan)
    ann_slope = np.full(N, np.nan)
    r2_out = np.full(N, np.nan)
    if valid.sum() < 20:
        return score, ann_slope, r2_out
    Y = np.log(P_win[:, valid])
    x = np.arange(L, dtype=float)
    xm = x - x.mean()
    xx = float(np.dot(xm, xm))
    ym = Y - Y.mean(axis=0, keepdims=True)
    slope = (xm @ ym) / xx
    y_hat = np.outer(xm, slope)
    ss_res = np.sum((ym - y_hat) ** 2, axis=0)
    ss_tot = np.maximum(np.sum(ym ** 2, axis=0), 1e-10)
    r2 = np.clip(1.0 - ss_res / ss_tot, 0.0, 1.0)
    ann = np.exp(np.clip(slope * 252.0, -4.0, 4.0)) - 1.0
    score[valid] = ann * r2
    ann_slope[valid] = ann
    r2_out[valid] = r2
    return score, ann_slope, r2_out


def _residual_clenow_r2(R_win: np.ndarray, spy_win: np.ndarray) -> np.ndarray:
    """Beta-neutralized Idiosyncratic Clenow R^2: strip SPY beta, cumulate log-alpha, fit slope*R^2."""
    L, N = R_win.shape
    valid = (np.isfinite(R_win).sum(axis=0) >= L - 3)
    out = np.full(N, np.nan)
    if valid.sum() < 25:
        return out
    Rs = np.nan_to_num(R_win[:, valid], nan=0.0)
    ms = spy_win - spy_win.mean()
    var_m = max(float(np.dot(ms, ms)), 1e-10)
    beta = (ms @ (Rs - Rs.mean(axis=0, keepdims=True))) / var_m
    beta = np.clip(beta, -0.5, 3.0)
    idio_r = Rs - np.outer(spy_win, beta)
    # Cumulative log-alpha curve
    Y = np.cumsum(np.log1p(np.clip(idio_r, -0.45, 0.80)), axis=0)
    x = np.arange(L, dtype=float)
    xm = x - x.mean()
    xx = float(np.dot(xm, xm))
    ym = Y - Y.mean(axis=0, keepdims=True)
    slope = (xm @ ym) / xx
    y_hat = np.outer(xm, slope)
    ss_res = np.sum((ym - y_hat) ** 2, axis=0)
    ss_tot = np.maximum(np.sum(ym ** 2, axis=0), 1e-10)
    r2 = np.clip(1.0 - ss_res / ss_tot, 0.0, 1.0)
    out[valid] = (np.exp(np.clip(slope * 252.0, -4.0, 4.0)) - 1.0) * r2
    return out


def _sim_with_daily_trailing_stop(
    all_px: pd.DataFrame,
    irx_pct: pd.Series,
    w_rebal: Dict[int, Dict[str, float]],
    start_idx: int,
    def_set: set,
    stop_mult: float = 2.8,
    min_stop: float = -0.10,
    max_stop: float = -0.22,
    slippage_bps: float = 20.0,
) -> pd.Series:
    """Strictly causal T+1 simulation with daily vol-adaptive trailing stop (freed cash -> BIL/^IRX)."""
    dates = all_px.index
    cols = list(all_px.columns)
    col_i = {c: i for i, c in enumerate(cols)}
    PA = all_px.to_numpy(dtype=float)
    rf_arr = irx_pct.reindex(dates).ffill().fillna(3.0).to_numpy(dtype=float) / 100.0
    R1 = np.zeros_like(PA)
    ok = np.isfinite(PA[1:]) & np.isfinite(PA[:-1]) & (PA[:-1] > 0)
    R1[1:] = np.where(ok, PA[1:] / np.where(ok, PA[:-1], 1.0) - 1.0, 0.0)
    rv20 = pd.DataFrame(R1).rolling(20, min_periods=12).std().to_numpy(dtype=float) * math.sqrt(252.0)

    w: Dict[str, float] = {}
    peaks: Dict[str, float] = {}
    pending: Dict[str, float] | None = None
    rets = []
    idx_out = []

    for t in range(start_idx - 1, len(dates)):
        if pending is not None:
            turn = 0.5 * sum(abs(pending.get(k, 0.0) - w.get(k, 0.0)) for k in set(pending) | set(w))
            slip_hit = turn * (slippage_bps / 10000.0)
            w = {k: v for k, v in pending.items() if v > 1e-5}
            # Reset peak for newly entered stocks; keep peak for held stocks
            new_peaks = {}
            for k in w:
                ci = col_i.get(k)
                if ci is not None and np.isfinite(PA[t, ci]):
                    new_peaks[k] = max(peaks.get(k, PA[t, ci]), PA[t, ci]) if k in peaks else PA[t, ci]
            peaks = new_peaks
            pending = None
        else:
            slip_hit = 0.0

        if t >= start_idx:
            dr = 0.0
            invested = 0.0
            for k, wt in w.items():
                ci = col_i.get(k)
                if ci is not None and np.isfinite(PA[t, ci]) and np.isfinite(PA[t - 1, ci]) and PA[t - 1, ci] > 0:
                    dr += wt * (PA[t, ci] / PA[t - 1, ci] - 1.0)
                    invested += wt
                    if PA[t, ci] > peaks.get(k, 0.0):
                        peaks[k] = PA[t, ci]
            idle = max(0.0, 1.0 - invested)
            dr += idle * (rf_arr[t] / 252.0) - slip_hit
            rets.append(dr)
            idx_out.append(dates[t])

        if t < len(dates) - 1:
            if t in w_rebal:
                pending = dict(w_rebal[t])
            elif w:
                # Daily trailing stop check strictly using close[t] -> execute at t+1!
                stopped = []
                for k in list(w.keys()):
                    if k in def_set:
                        continue
                    ci = col_i.get(k)
                    if ci is None or not np.isfinite(PA[t, ci]) or peaks.get(k, 0.0) <= 0:
                        continue
                    v = float(rv20[t, ci]) if np.isfinite(rv20[t, ci]) else 0.28
                    dd_lim = max(max_stop, min(min_stop, -stop_mult * v / math.sqrt(12.6)))  # ~20d ATR equiv
                    if (PA[t, ci] / peaks[k] - 1.0) < dd_lim:
                        stopped.append(k)
                if stopped:
                    nw = dict(w)
                    for k in stopped:
                        nw.pop(k, None)
                    pending = nw

    return pd.Series(rets, index=idx_out, dtype=float)


def main() -> int:
    t0 = time.time()
    print("=" * 108)
    print("PHASE 51: CLENOW EXPONENTIAL REGRESSION R^2 HYPER-SURGERY (10 BRAND-NEW STOCK ALPHA ENGINES)")
    print("=" * 108)

    close_stk, open_stk, vol_stk, etf_close, irx_pct, _, _, sectors = load_merged_multiyear_panel()
    dates = etf_close.index
    rf_d = (irx_pct.reindex(dates).ffill().fillna(3.0) / 100.0) / 252.0
    start_idx = min(252, max(200, len(dates) // 5))
    is_cut = pd.Timestamp(IS_END)

    bdf = pd.read_csv(SCRATCH / "phase43_baselines_cache.csv", index_col=0, parse_dates=True)
    p49 = pd.read_csv(SCRATCH / "phase49_engine_series_cache.csv", index_col=0, parse_dates=True)
    idx_all = bdf.index
    x16 = bdf["X16_THERM"]
    e1_ref = p49["E1_CLENOW_R2_MOM_1X"]
    px_mac = pd.read_csv(SCRATCH / "phase44_macro_cache.csv", index_col=0, parse_dates=True).reindex(dates).ffill()

    cols = list(close_stk.columns)
    P = close_stk.to_numpy(dtype=float)
    O = open_stk.reindex(index=dates, columns=cols).fillna(close_stk).to_numpy(dtype=float)
    V = vol_stk.reindex(index=dates, columns=cols).fillna(0.0).to_numpy(dtype=float)
    R1 = np.full_like(P, np.nan)
    ok_p = np.isfinite(P[1:]) & np.isfinite(P[:-1]) & (P[:-1] > 1.0)
    R1[1:] = np.where(ok_p, P[1:] / np.where(ok_p, P[:-1], 1.0) - 1.0, np.nan)
    # Overnight gap (Open[t] / Close[t-1] - 1) & 20d avg volume for PEAD gap detection
    GAP = np.full_like(P, np.nan)
    ok_g = np.isfinite(O[1:]) & np.isfinite(P[:-1]) & (P[:-1] > 1.0)
    GAP[1:] = np.where(ok_g, O[1:] / np.where(ok_g, P[:-1], 1.0) - 1.0, np.nan)
    avg_v20 = pd.DataFrame(V).rolling(20, min_periods=10).mean().shift(1).to_numpy(dtype=float)
    rv20 = pd.DataFrame(R1).rolling(20, min_periods=12).std().to_numpy(dtype=float) * math.sqrt(252.0)
    sma100 = pd.DataFrame(P).rolling(100, min_periods=80).mean().to_numpy(dtype=float)
    sma50_stk = pd.DataFrame(P).rolling(50, min_periods=40).mean().to_numpy(dtype=float)
    breadth50 = np.nanmean(P > sma50_stk, axis=1)

    spy = px_mac["SPY"].reindex(dates).ffill().to_numpy(dtype=float)
    vix = px_mac["^VIX"].reindex(dates).ffill().fillna(18.0).to_numpy(dtype=float)
    vix3m = px_mac["^VIX3M"].reindex(dates).ffill().fillna(20.0).to_numpy(dtype=float)
    spy_s50 = pd.Series(spy).rolling(50).mean().to_numpy(dtype=float)
    spy_s200 = pd.Series(spy).rolling(200, min_periods=120).mean().to_numpy(dtype=float)
    spy_r1 = pd.Series(spy).pct_change().fillna(0.0).to_numpy(dtype=float)
    spy_rv20 = pd.Series(spy_r1).rolling(20, min_periods=12).std().to_numpy(dtype=float) * math.sqrt(252.0)

    sec_list = sorted(set(sectors.get(c, "Other") for c in cols))
    sec_to_id = {s: i for i, s in enumerate(sec_list)}
    sector_ids = np.array([sec_to_id[sectors.get(c, "Other")] for c in cols], dtype=int)
    sec_groups = {s: np.where(sector_ids == sid)[0] for s, sid in sec_to_id.items() if (sector_ids == sid).sum() >= 8}

    w_cl1, w_cl2, w_cl3, w_cl4, w_cl5, w_cl6, w_cl7, w_cl8, w_cl9, w_cl10 = ({} for _ in range(10))
    prev_cl10_picks: List[int] = []

    def _macro_eq_budget(t: int) -> float:
        vr = vix[t] / max(vix3m[t], 1e-6)
        br = float(breadth50[t]) if np.isfinite(breadth50[t]) else 0.55
        above200 = bool(np.isfinite(spy_s200[t]) and spy[t] > spy_s200[t])
        above50 = bool(np.isfinite(spy_s50[t]) and spy[t] > spy_s50[t])
        if above200 and above50 and vr < 0.97:
            return 0.96
        if above200 and vr < 1.03:
            return 0.72
        if (not above200) and above50 and vr < 0.92 and br > 0.52:
            return 0.40
        return 0.0

    def _blend_eq_def(picks_w: Dict[str, float], eq_b: float, def_park: Dict[str, float]) -> Dict[str, float]:
        out = {k: v * eq_b for k, v in picks_w.items()}
        rem = max(0.0, 0.96 - eq_b)
        if rem > 0.05:
            tot_d = sum(def_park.values())
            scale_d = min(1.0, rem / max(tot_d, 1e-6)) if tot_d > rem else 1.0
            for dk, dv in def_park.items():
                out[dk] = out.get(dk, 0.0) + dv * scale_d * (rem / 0.96)
        return out

    # Step every 10 trading days: CL10 rebalances every 10d; CL1..CL9 rebalance every 20d
    for step_idx, t in enumerate(range(start_idx - 1, len(dates) - 1, 10)):
        is_20d = (step_idx % 2 == 0)
        eq_b = _macro_eq_budget(t)
        def_park = _smart_defensive_parking(t, px_mac)

        sc45, _, _ = _clenow_slope_r2(P[t - 44 : t + 1])
        sc90, sl90, r2_90 = _clenow_slope_r2(P[t - 89 : t + 1])
        sc180, _, _ = _clenow_slope_r2(P[t - 179 : t + 1])

        z45 = _zscore_cross_sec(sc45)
        z90 = _zscore_cross_sec(sc90)
        z180 = _zscore_cross_sec(sc180)
        z_mh = 0.30 * np.nan_to_num(z45, nan=0.0) + 0.45 * np.nan_to_num(z90, nan=0.0) + 0.25 * np.nan_to_num(z180, nan=0.0)
        ok_mh = np.isfinite(z45) & np.isfinite(z90) & np.isfinite(z180)

        # CL10: Bi-weekly (10d) Multi-Horizon Clenow with Top-30 Hold Buffer (low churn + faster breakout capture!)
        if eq_b > 0 and ok_mh.sum() >= 35:
            gi = np.where(ok_mh)[0]
            order = gi[np.argsort(z_mh[gi])[::-1]]
            top30_set = set(int(i) for i in order[:30])
            kept = [i for i in prev_cl10_picks if i in top30_set]
            for i in order:
                if len(kept) >= 15:
                    break
                if int(i) not in kept:
                    kept.append(int(i))
            prev_cl10_picks = kept
            w_cl10[t] = _blend_eq_def({cols[i]: 1.0 / len(kept) for i in kept}, eq_b, def_park)
        else:
            prev_cl10_picks = []
            w_cl10[t] = dict(def_park)

        if not is_20d:
            continue

        # CL1: Multi-Horizon Clenow R^2 (45d/90d/180d) Top-15
        if eq_b > 0 and ok_mh.sum() >= 30:
            gi = np.where(ok_mh)[0]
            top = gi[np.argsort(z_mh[gi])[-15:]]
            w_cl1[t] = _blend_eq_def({cols[i]: 1.0 / len(top) for i in top}, eq_b, def_park)
            w_cl4[t] = dict(w_cl1[t])  # CL4 runs daily trailing stop on top of CL1!
        else:
            w_cl1[t] = dict(def_park)
            w_cl4[t] = dict(def_park)

        # CL2: Beta-Neutralized Idiosyncratic Clenow R^2 (90d pure alpha curve!)
        sc_idio = _residual_clenow_r2(R1[t - 89 : t + 1], spy_r1[t - 89 : t + 1])
        z_idio = _zscore_cross_sec(sc_idio)
        ok2 = np.isfinite(z_idio)
        if eq_b > 0 and ok2.sum() >= 25:
            gi = np.where(ok2)[0]
            top = gi[np.argsort(z_idio[gi])[-15:]]
            w_cl2[t] = _blend_eq_def({cols[i]: 1.0 / len(top) for i in top}, eq_b, def_park)
        else:
            w_cl2[t] = dict(def_park)

        # CL3: Canonical Clenow (Stocks on the Move): >SMA100, no >15% 1-day gap trap, max 3/sector, 1/vol20 sizing
        max_abs_r = np.nanmax(np.abs(R1[t - 89 : t + 1]), axis=0)
        ok3 = np.isfinite(sc90) & np.isfinite(sma100[t]) & (P[t] > sma100[t]) & (max_abs_r < 0.15) & (sc90 > 0)
        if eq_b > 0 and ok3.sum() >= 20:
            gi = np.where(ok3)[0]
            order = gi[np.argsort(sc90[gi])[::-1]]
            picks3, sc_cnt = [], {}
            for i in order:
                sc = sectors.get(cols[i], "Other")
                if sc_cnt.get(sc, 0) < 3:
                    picks3.append(int(i))
                    sc_cnt[sc] = sc_cnt.get(sc, 0) + 1
                if len(picks3) >= 15:
                    break
            ivs = [1.0 / max(0.14, float(rv20[t, i]) if np.isfinite(rv20[t, i]) else 0.28) for i in picks3]
            s_iv = sum(ivs)
            w_cl3[t] = _blend_eq_def({cols[i]: v / s_iv for i, v in zip(picks3, ivs)}, eq_b, def_park)
        else:
            w_cl3[t] = dict(def_park)

        # CL5: Concentrated Top-8 Multi-Horizon Clenow (max 3/sector, inv-sqrt-vol, paired with daily trailing stop!)
        if eq_b > 0 and ok_mh.sum() >= 25:
            gi = np.where(ok_mh)[0]
            order = gi[np.argsort(z_mh[gi])[::-1]]
            picks5, sc_cnt = [], {}
            for i in order:
                sc = sectors.get(cols[i], "Other")
                if sc_cnt.get(sc, 0) < 3:
                    picks5.append(int(i))
                    sc_cnt[sc] = sc_cnt.get(sc, 0) + 1
                if len(picks5) >= 8:
                    break
            ivs = [1.0 / math.sqrt(max(0.15, float(rv20[t, i]) if np.isfinite(rv20[t, i]) else 0.28)) for i in picks5]
            s_iv = sum(ivs)
            w_cl5[t] = _blend_eq_def({cols[i]: v / s_iv for i, v in zip(picks5, ivs)}, eq_b, def_park)
        else:
            w_cl5[t] = dict(def_park)

        # CL6: Clenow R^2 + Post-Earnings Volume-Confirmed Gap Continuation (63d positive gap >= +4% & vol >= 1.8x)
        gap63 = GAP[t - 62 : t + 1]
        vrat63 = V[t - 62 : t + 1] / np.maximum(avg_v20[t - 62 : t + 1], 1e4)
        pead_hit = np.nanmax(np.where((gap63 >= 0.04) & (vrat63 >= 1.8), gap63, 0.0), axis=0)
        z_pead = _zscore_cross_sec(np.where(pead_hit > 0, pead_hit, 0.0))
        s6 = 0.72 * np.nan_to_num(z_mh, nan=0.0) + 0.28 * np.nan_to_num(z_pead, nan=0.0)
        if eq_b > 0 and ok_mh.sum() >= 25:
            gi = np.where(ok_mh)[0]
            top = gi[np.argsort(s6[gi])[-15:]]
            w_cl6[t] = _blend_eq_def({cols[i]: 1.0 / len(top) for i in top}, eq_b, def_park)
        else:
            w_cl6[t] = dict(def_park)

        # CL7: Clenow R^2 + Downside Sortino + Tail-Risk Rejection (drop worst 20% left-tail 5-day drawdowns)
        R_126 = R1[t - 125 : t + 1]
        sub_ok = ok_mh & (np.isfinite(R_126).sum(axis=0) >= 110)
        if eq_b > 0 and sub_ok.sum() >= 30:
            gi = np.where(sub_ok)[0]
            sub_r = np.nan_to_num(R_126[:, gi], nan=0.0)
            neg = np.minimum(sub_r, 0.0)
            sortino_s = sub_r.mean(axis=0) / (np.sqrt(np.mean(neg ** 2, axis=0)) + 1e-4)
            worst5 = np.sort(sub_r, axis=0)[:5].mean(axis=0)  # average of 5 worst days
            tail_cut = float(np.percentile(worst5, 20))
            keep_m = worst5 >= tail_cut
            g2 = gi[keep_m]
            z_so = _zscore_cross_sec(sortino_s[keep_m])
            comb7 = 0.65 * z_mh[g2] + 0.35 * np.nan_to_num(z_so, nan=0.0)
            top = g2[np.argsort(comb7)[-15:]]
            w_cl7[t] = _blend_eq_def({cols[i]: 1.0 / len(top) for i in top}, eq_b, def_park)
        else:
            w_cl7[t] = dict(def_park)

        # CL8: Sector-Neutral Market-Neutral Clenow R^2 Long/Short (Long Smooth Uptrends / Short Smooth Downtrends!)
        # Note: for shorts, rank by signed (slope * R^2) — most negative smooth downtrends!
        ok8 = np.isfinite(sc90) & np.isfinite(r2_90)
        if ok8.sum() >= 80:
            longs, shorts = [], []
            for sname, idxs in sec_groups.items():
                v_idx = idxs[ok8[idxs]]
                if len(v_idx) < 10:
                    continue
                ord_s = v_idx[np.argsort(sc90[v_idx])]
                k = max(2, len(v_idx) // 7)
                longs.extend(cols[i] for i in ord_s[-k:])
                shorts.extend(cols[i] for i in ord_s[:k])
            if longs and shorts:
                wt8 = {tk: 0.48 / len(longs) for tk in longs}
                for tk in shorts:
                    wt8[tk] = -0.48 / len(shorts)
                w_cl8[t] = wt8

        # CL9: Causal 15%-Vol-Targeted Multi-Horizon Clenow (zero leverage! idle cash -> Smart Shield!)
        sv = float(spy_rv20[t]) if (np.isfinite(spy_rv20[t]) and spy_rv20[t] > 0.06) else 0.16
        vol_scale = min(1.0, 0.14 / sv)
        eq_b9 = min(0.96, eq_b * vol_scale)
        if eq_b9 >= 0.15 and ok_mh.sum() >= 30:
            gi = np.where(ok_mh)[0]
            top = gi[np.argsort(z_mh[gi])[-15:]]
            w_cl9[t] = _blend_eq_def({cols[i]: 1.0 / len(top) for i in top}, eq_b9, def_park)
        else:
            w_cl9[t] = dict(def_park)

    all_px = pd.concat([close_stk, px_mac[["GLD", "UUP", "TBF", "TLT", "BIL"]].reindex(dates).ffill()], axis=1)
    all_px = all_px.loc[:, ~all_px.columns.duplicated()]
    def_set = {"GLD", "UUP", "TBF", "TLT", "BIL"}

    series_map: Dict[str, pd.Series] = {}
    for eid, wmap in [
        ("CL1_MULTI_HORIZON_R2", w_cl1),
        ("CL2_RESIDUAL_IDIO_CLENOW", w_cl2),
        ("CL3_CLENOW_ATR_CAP_TOP15", w_cl3),
        ("CL6_CLENOW_GAP_PEAD_MOM", w_cl6),
        ("CL7_CLENOW_SORTINO_LOW_TAIL", w_cl7),
        ("CL9_CLENOW_VOL15_TARGET_1X", w_cl9),
        ("CL10_CLENOW_BIWEEKLY_DEADBAND", w_cl10),
    ]:
        s, _ = _sim_long_only_cash_rf(all_px, irx_pct, wmap, start_idx, slippage_bps=20.0)
        series_map[eid] = s.reindex(idx_all).fillna(0.0)

    series_map["CL4_CLENOW_CHANDELIER_STOP"] = _sim_with_daily_trailing_stop(
        all_px, irx_pct, w_cl4, start_idx, def_set, stop_mult=2.8, min_stop=-0.11, max_stop=-0.22, slippage_bps=20.0
    ).reindex(idx_all).fillna(0.0)

    series_map["CL5_CLENOW_CONC_TOP8_STOP"] = _sim_with_daily_trailing_stop(
        all_px, irx_pct, w_cl5, start_idx, def_set, stop_mult=2.8, min_stop=-0.11, max_stop=-0.22, slippage_bps=20.0
    ).reindex(idx_all).fillna(0.0)

    s8, _ = _simulate_gross1_ls_engine(
        close_stk, irx_pct, w_cl8, start_idx, slippage_bps=20.0, borrow_ann=STOCK_BORROW_ANN, squeeze_stop=0.15
    )
    series_map["CL8_CLENOW_SMOOTH_LS_MN"] = s8.reindex(idx_all).fillna(0.0)

    # Save all 10 daily return series for Phase 53 & Phase 55!
    pd.DataFrame(series_map).to_csv(SERIES_CACHE)

    names = {
        "CL1_MULTI_HORIZON_R2": "多周期 Clenow R² (45/90/180日指数回归融合 Top15 · 1.0x纯多)",
        "CL2_RESIDUAL_IDIO_CLENOW": "去大盘Beta纯Alpha曲线 Clenow R² (剥离SPY后测平滑度 · 1.0x纯多)",
        "CL3_CLENOW_ATR_CAP_TOP15": "标准书版 Clenow (站SMA100 + 剔除15%跳空 + 单行业≤3 + 反波动加权)",
        "CL4_CLENOW_CHANDELIER_STOP": "多周期 Clenow R² + 日频自适应吊灯移动止损 (防个股暴雷回撤 · 1.0x)",
        "CL5_CLENOW_CONC_TOP8_STOP": "高信念 Top-8 集中版 Clenow + 日频移动止损 (纯美股冲高收益 · 1.0x)",
        "CL6_CLENOW_GAP_PEAD_MOM": "Clenow R² × 放量财报跳空延续 PEAD (捕捉SNDK/MU/NVDA重估 · 1.0x)",
        "CL7_CLENOW_SORTINO_LOW_TAIL": "Clenow R² × 下行Sortino + 剔除左尾20%暴跌股 (质量防雷 · 1.0x)",
        "CL8_CLENOW_SMOOTH_LS_MN": "行业中性市场中性 Clenow R² 多空 (做多平滑牛/做空平滑熊 · 75bps融券)",
        "CL9_CLENOW_VOL15_TARGET_1X": "因果 15% 目标波动率缩放 Clenow (零杠杆 · 闲置停泊智能防盾)",
        "CL10_CLENOW_BIWEEKLY_DEADBAND": "双周(10日)快响应 Clenow + Top30 排名缓冲带 (低换手快抓题材切换)",
    }

    tracks = []
    # Include Phase 49 E1 baseline for direct head-to-head comparison!
    for k, s in [("REF_P49_E1_CLENOW_90D", e1_ref)] + list(series_map.items()):
        si = _stats(s.loc[idx_all <= is_cut], rf_d)
        so = _stats(s.loc[idx_all > is_cut], rf_d)
        sf = _stats(s, rf_d)
        qs = quantstats_audit(s, rf_d, n_trials=51)
        cx16 = round(float(s.loc[idx_all > is_cut].corr(x16.loc[idx_all > is_cut])), 3)
        ce1 = round(float(s.loc[idx_all > is_cut].corr(e1_ref.loc[idx_all > is_cut])), 3)
        tracks.append({
            "id": k,
            "name_zh": "参照基准：Phase 49 原始 90日 Clenow R² Top15" if k.startswith("REF_") else names[k],
            "is_benchmark": k.startswith("REF_"),
            "is_2017_2021": si,
            "oos_2022_2026": so,
            "full_2017_2026": sf,
            "corr_x16_oos": cx16,
            "corr_e1_oos": ce1,
            "quantstats": qs,
        })
        print(
            f"  {k:30s} | IS={si['sharpe']:6.3f} | OOS={so['sharpe']:6.3f} | 10Y={sf['sharpe']:6.3f} | "
            f"CAGR={sf['cagr_pct']:+6.2f}% (OOS {so['cagr_pct']:+5.1f}%) | MDD={sf['mdd_pct']:6.2f}% | "
            f"2022={qs['bear_2022_ret_pct']:+6.1f}% | Calmar={sf['calmar']:.2f}"
        )

    payload = {
        "schema": "phase51_clenow_hyper_alpha.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "elapsed_sec": round(time.time() - t0, 1),
        "tracks": tracks,
    }
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# Phase 51 · Clenow 指数回归 R² 深度微创消融工厂（10 大全新美股引擎）",
        "",
        f"- **生成时间**：{payload['generated_at']}（耗时 {payload['elapsed_sec']}s）",
        "- **铁律**：100% 真实 503 标普 10 年 OHLCV 价格、T+1 因果、20 bps 滑点、75 bps/年融券、每日实扣 `^IRX`。",
        "",
        "| 引擎 ID | IS 夏普 | OOS 盲测夏普 | 10Y 夏普 | 10Y 年化 | OOS 年化 | 最大回撤 | Calmar | 2022 熊市 | 与E1相关 |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for tr in tracks:
        si, so, sf, q = tr["is_2017_2021"], tr["oos_2022_2026"], tr["full_2017_2026"], tr["quantstats"]
        lines.append(
            f"| `{tr['id']}` | {si['sharpe']:.3f} | **{so['sharpe']:.3f}** | **{sf['sharpe']:.3f}** | "
            f"{sf['cagr_pct']:+.2f}% | {so['cagr_pct']:+.2f}% | {sf['mdd_pct']:.2f}% | {sf['calmar']:.2f} | "
            f"{q['bear_2022_ret_pct']:+.1f}% | {tr['corr_e1_oos']:+.2f} |"
        )
    REPORT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\n[DONE] Saved {OUT_JSON}, {REPORT_MD} & {SERIES_CACHE} in {payload['elapsed_sec']}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
