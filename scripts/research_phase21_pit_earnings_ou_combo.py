#!/usr/bin/env python3
"""Phase 21 Research: Official SEC EDGAR PIT Fundamentals + Ornstein-Uhlenbeck SDE Mean-Reversion + Quad-Engine Fusion.

Strictly Zero-Lookahead, Zero-sklearn, $0 Free Data, 1.0x Zero-Leverage, 20 bps slippage, real ^IRX:
  1. PIT_QUAL_PURE       : Pure SEC EDGAR XBRL fundamental stock selection (Novy-Marx GPA + Sloan
                           Cash-Flow Accrual Quality + PIT YoY EPS Acceleration, strictly filed_date + T+1).
  2. MATH_OU_MEANREV     : Ornstein-Uhlenbeck Stochastic Process (dX = theta*(mu - X)dt + sigma*dW)
                           3-5d oversold mean-reversion leg across S&P 500 (filtered by OU half-life
                           2..18d, structural SMA200, VIX < 30 & non-junk SEC cash-flow quality).
  3. Multi-Engine Combos : Exact daily T+1 return fusion with frozen X16_THERM & Phase 20 M4_ENTROPY_COPULA
                           (COMBO_X16_OU15, COMBO_X16_PIT20, COMBO_TRI_ENTROPY_OU, COMBO_QUAD_FORTRESS).

Strict Holdout Protocol (Single-Shot Evaluation):
  - IS      : 2017-01-03 .. 2021-12-31 (5 full years incl. 2018 Q4 & 2020 COVID)
  - Holdout : 2022-01-03 .. 2026-12-17 (5 full years incl. 2022 bear, 2023-25 bull & 2026)
  - Promotion Bar: Must STRICTLY beat BOTH frozen X16_THERM AND Phase 20 champion X16_ENTROPY20
    on Locked Holdout Sharpe AND maintain low drawdown!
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

import math_sleeves as ms
import mom_stop12_5 as m
import shadow_race as sr
import x11_apex_engine as x11
import x15_engine as x15
from scripts.build_strategy_history_tearsheets import load_merged_multiyear_panel

DATA_DIR = ROOT / "dashboard" / "data"
PIT_CSV = DATA_DIR / "sec_pit_fundamentals.csv"
REPORT_MD = ROOT / "docs" / "PHASE21_PIT_EARNINGS_OU_COMBO_REPORT.md"
OUT_JSON = DATA_DIR / "phase21_research.json"

IS_END = pd.Timestamp("2021-12-31")
OOS_START = pd.Timestamp("2022-01-03")
SLIPPAGE_BPS = 20.0


def build_pit_daily_panels(
    dates: pd.DatetimeIndex,
    tickers: List[str],
    pit_csv: Path = PIT_CSV,
) -> Tuple[pd.DataFrame, pd.DataFrame, Dict[str, Any]]:
    """Align official SEC EDGAR PIT fundamentals onto daily dates with strict +1 trading day lag."""
    if not pit_csv.exists():
        raise FileNotFoundError(f"Missing SEC PIT cache: {pit_csv}. Run data_providers/sec_pit_fundamentals.py first.")
    df = pd.read_csv(pit_csv)
    df["FiledDate"] = pd.to_datetime(df["FiledDate"])
    df["Ticker"] = df["Ticker"].astype(str).str.upper().str.strip()
    df = df[df["Ticker"].isin(set(tickers))].copy()

    def _align_factor(col: str) -> pd.DataFrame:
        piv = df.pivot_table(index="FiledDate", columns="Ticker", values=col, aggfunc="last").sort_index()
        # Reindex to union of filing dates + trading dates, forward-fill strictly forward, select trading dates, then shift(1) T+1!
        all_idx = piv.index.union(dates).sort_values()
        aligned = piv.reindex(all_idx).ffill().reindex(dates).shift(1)
        return aligned.reindex(columns=tickers)

    gpa = _align_factor("GPA")
    cfq = _align_factor("CFQ")
    sue = _align_factor("SUE_YOY")

    def _cs_z(mat: pd.DataFrame) -> pd.DataFrame:
        mu = mat.mean(axis=1)
        sd = mat.std(axis=1).replace(0, np.nan)
        return mat.sub(mu, axis=0).div(sd, axis=0).clip(-3.0, 3.0)

    z_gpa = _cs_z(gpa)
    z_cfq = _cs_z(cfq)
    z_sue = _cs_z(sue)

    # Composite PIT Quality Score (handle missing sub-factor gracefully by weighted average of available)
    w_gpa = z_gpa.notna().astype(float) * 0.40
    w_cfq = z_cfq.notna().astype(float) * 0.35
    w_sue = z_sue.notna().astype(float) * 0.25
    w_sum = (w_gpa + w_cfq + w_sue).replace(0.0, np.nan)
    pit_z = (z_gpa.fillna(0.0) * 0.40 + z_cfq.fillna(0.0) * 0.35 + z_sue.fillna(0.0) * 0.25) / w_sum

    # Coverage diagnostics (strictly transparent!)
    cov_2017 = float(pit_z.loc["2017-01-03":].notna().mean(axis=1).mean() * 100.0)
    cov_2022 = float(pit_z.loc["2022-01-03":].notna().mean(axis=1).mean() * 100.0)
    stats = {
        "tickers_with_sec_pit": int(df["Ticker"].nunique()),
        "total_universe_tickers": len(tickers),
        "total_pit_filing_rows": int(len(df)),
        "mean_daily_coverage_2017_2026_pct": round(cov_2017, 1),
        "mean_daily_coverage_2022_2026_pct": round(cov_2022, 1),
    }
    return pit_z, z_cfq, stats


def simulate_pit_qual_pure(
    close_stk: pd.DataFrame,
    etf_close: pd.DataFrame,
    vix_series: pd.Series,
    pit_z: pd.DataFrame,
    sector_map: Dict[str, str],
    start_idx: int,
) -> pd.Series:
    """Pure SEC EDGAR PIT Fundamental Quality Strategy (0% stock momentum/volume, monthly rebalance)."""
    dates = etf_close.index
    n_tot = len(dates)
    all_c = pd.concat([close_stk, etf_close], axis=1)
    all_c = all_c.loc[:, ~all_c.columns.duplicated()]
    rets_all = all_c.pct_change().fillna(0.0)
    vol60_stk = close_stk.pct_change().rolling(60).std() * math.sqrt(252.0)
    spy_bull = x11.compute_hysteresis_bull(etf_close["SPY"], band=0.015).to_numpy(dtype=bool)
    vix_arr = vix_series.reindex(dates).ffill().fillna(18.0).to_numpy(dtype=float)

    weights: Dict[str, float] = {}
    pending: Optional[Dict[str, float]] = None
    port_r = []
    sim_d = []

    for t in range(start_idx - 1, n_tot):
        slip = 0.0
        if pending is not None:
            to = 0.5 * sum(abs(pending.get(k, 0.0) - weights.get(k, 0.0)) for k in set(pending) | set(weights))
            slip = -to * (SLIPPAGE_BPS / 10000.0)
            weights = dict(pending)
            pending = None

        if t >= start_idx:
            g = sum(w * float(rets_all[tk].iloc[t]) for tk, w in weights.items() if tk in rets_all.columns and math.isfinite(float(rets_all[tk].iloc[t])))
            port_r.append((1.0 + slip) * (1.0 + g) - 1.0)
            sim_d.append(dates[t])

        if (t == start_idx - 1 or (t < n_tot - 1 and dates[t].month != dates[t + 1].month)) and t < n_tot - 1:
            is_bull = bool(spy_bull[t])
            vix_t = float(vix_arr[t])
            if (not is_bull) or vix_t >= 30.0:
                # Defensive macro sanctuary when market regime breaks down
                pending = {"SHY": 0.48, "GLD": 0.25, "UUP": 0.25}
            else:
                z_row = pit_z.iloc[t].dropna().sort_values(ascending=False)
                v_row = vol60_stk.iloc[t]
                chosen: List[Tuple[str, float]] = []
                sec_cnt: Dict[str, int] = {}
                for tk, zval in z_row.items():
                    if len(chosen) >= 14:
                        break
                    if zval < 0.35:
                        break
                    px = float(close_stk[tk].iloc[t])
                    vv = float(v_row.get(tk, np.nan))
                    if not (math.isfinite(px) and px > 5.0 and math.isfinite(vv) and vv > 0.08):
                        continue
                    sec = sector_map.get(tk, "Other")
                    if sec_cnt.get(sec, 0) >= 3:
                        continue
                    sec_cnt[sec] = sec_cnt.get(sec, 0) + 1
                    chosen.append((tk, 1.0 / max(vv, 0.12)))
                if chosen:
                    s_iv = sum(v for _, v in chosen)
                    new_w = {tk: min(0.09, 0.78 * (iv / s_iv)) for tk, iv in chosen}
                    new_w["GLD"] = 0.10
                    new_w["SHY"] = max(0.0, 0.98 - sum(new_w.values()))
                    pending = new_w
                else:
                    pending = {"SHY": 0.98}

    return pd.Series(port_r, index=pd.DatetimeIndex(sim_d), name="PIT_QUAL_PURE")


def simulate_ou_mean_reversion(
    close_stk: pd.DataFrame,
    etf_close: pd.DataFrame,
    vix_series: pd.Series,
    z_cfq: pd.DataFrame,
    start_idx: int,
) -> Tuple[pd.Series, Dict[str, Any]]:
    """Ornstein-Uhlenbeck (OU) Stochastic Short-Horizon Mean-Reversion Leg (3-5d hold, 1.0x, 20 bps)."""
    dates = etf_close.index
    n_tot = len(dates)
    spy = etf_close["SPY"].ffill()
    shy_r = etf_close["SHY"].pct_change().fillna(0.0).to_numpy(dtype=float)

    # Precompute log relative prices X_{i,t} = ln(P_{i,t} / SPY_t) & SMA200 filter
    stk_cols = list(close_stk.columns)
    P_mat = close_stk.to_numpy(dtype=float)
    R_mat = close_stk.pct_change().fillna(0.0).to_numpy(dtype=float)
    sma200_mat = close_stk.rolling(200).mean().to_numpy(dtype=float)
    log_rel = np.log(np.maximum(P_mat, 1e-6) / np.maximum(spy.to_numpy(dtype=float)[:, None], 1e-6))
    cfq_mat = z_cfq.reindex(columns=stk_cols).to_numpy(dtype=float)
    vix_arr = vix_series.reindex(dates).ffill().fillna(18.0).to_numpy(dtype=float)
    lqd_r63 = (etf_close["LQD"] / etf_close["IEF"]).pct_change(63).fillna(0.0).to_numpy(dtype=float) if {"LQD", "IEF"}.issubset(etf_close.columns) else np.zeros(n_tot)

    # Active slots: dict[col_idx -> {entry_t, entry_px, weight}]
    slots: Dict[int, Dict[str, Any]] = {}
    pending_add: List[int] = []
    pending_drop: List[int] = []
    port_r = []
    sim_d = []
    total_trades = 0
    active_days = 0

    for t in range(start_idx - 1, n_tot):
        slip = 0.0
        if pending_drop or pending_add:
            to = 0.0
            for ci in pending_drop:
                if ci in slots:
                    to += slots[ci]["weight"]
                    del slots[ci]
            for ci in pending_add:
                if ci not in slots and len(slots) < 8:
                    w = 0.10  # 10% per OU mean-reversion slot (max 80% equity, rest SHY)
                    slots[ci] = {"entry_t": t, "entry_px": float(P_mat[t, ci]), "weight": w}
                    to += w
                    total_trades += 1
            slip = -0.5 * to * (SLIPPAGE_BPS / 10000.0)
            pending_add, pending_drop = [], []

        if t >= start_idx:
            eq_w = sum(v["weight"] for v in slots.values())
            if eq_w > 0:
                active_days += 1
            g = max(0.0, 0.98 - eq_w) * float(shy_r[t])
            for ci, info in slots.items():
                r_i = float(R_mat[t, ci])
                if math.isfinite(r_i):
                    g += info["weight"] * r_i
            port_r.append((1.0 + slip) * (1.0 + g) - 1.0)
            sim_d.append(dates[t])

        if t >= n_tot - 1:
            break

        # Evaluate OU SDE parameters over trailing 60d window on candidates & open slots
        X_win = log_rel[t - 59 : t + 1]  # shape (60, N)
        X_prev = X_win[:-1]
        X_curr = X_win[1:]
        mx = np.nanmean(X_prev, axis=0)
        my = np.nanmean(X_curr, axis=0)
        dx = X_prev - mx
        dy = X_curr - my
        var_x = np.nanmean(dx * dx, axis=0)
        cov_xy = np.nanmean(dx * dy, axis=0)
        phi = np.where(var_x > 1e-10, cov_xy / var_x, 1.0)
        # Stationary OU equilibrium mean & std
        mu_eq = np.where((phi > 0.50) & (phi < 0.98), (my - phi * mx) / np.maximum(1.0 - phi, 1e-4), my)
        resid = X_curr - (mu_eq * (1.0 - phi) + phi * X_prev)
        sig_eps = np.nanstd(resid, axis=0)
        sig_eq = np.where((phi > 0.50) & (phi < 0.98), sig_eps / np.sqrt(np.maximum(1.0 - phi * phi, 1e-4)), np.nan)
        z_ou = np.where(np.isfinite(sig_eq) & (sig_eq > 1e-5), (log_rel[t] - mu_eq) / sig_eq, 0.0)
        half_life = np.where((phi > 0.50) & (phi < 0.98), -math.log(2.0) / np.log(np.clip(phi, 0.50, 0.999)), 999.0)

        # 1. Check exits for open slots: mean-reverted (z_OU >= -0.15) OR held >= 5 sessions OR -8% hard stop OR VIX spike
        for ci, info in list(slots.items()):
            held_d = t - info["entry_t"]
            px_now = float(P_mat[t, ci])
            dd_pos = (px_now / max(info["entry_px"], 1e-6)) - 1.0
            if held_d >= 5 or z_ou[ci] >= -0.15 or dd_pos <= -0.08 or vix_arr[t] >= 34.0:
                pending_drop.append(ci)

        # 2. Check new entries ONLY in non-crisis regimes (VIX < 30 & credit not collapsing)
        open_cap = 8 - (len(slots) - len(pending_drop))
        if open_cap > 0 and vix_arr[t] < 30.0 and lqd_r63[t] > -0.04:
            # Vectorized OU stationary oversold screener + structural SMA200 + SEC cash-flow guard
            r5 = (P_mat[t] / np.maximum(P_mat[t - 5], 1e-6)) - 1.0
            mask = (
                np.isfinite(P_mat[t])
                & (P_mat[t] > 10.0)
                & np.isfinite(sma200_mat[t])
                & (P_mat[t] > sma200_mat[t] * 1.01)      # Structural uptrend intact
                & (half_life >= 2.0)
                & (half_life <= 18.0)                    # Genuine fast OU mean-reversion speed
                & (z_ou <= -1.75)                        # Deep OU equilibrium oversold
                & (r5 <= -0.04)                          # Confirmed 5d pullback
                & (np.isnan(cfq_mat[t]) | (cfq_mat[t] > -1.0))  # Veto worst SEC accounting-accrual junk
            )
            cands = np.where(mask)[0]
            if len(cands):
                # Rank by most negative OU z-score
                cands = sorted([int(c) for c in cands if int(c) not in slots], key=lambda c: float(z_ou[c]))
                pending_add.extend(cands[:open_cap])

    s = pd.Series(port_r, index=pd.DatetimeIndex(sim_d), name="MATH_OU_MEANREV")
    return s, {"total_round_trips": total_trades, "active_equity_days": active_days, "total_days": len(sim_d)}


def simulate_daily_shadow_returns(
    close_stk: pd.DataFrame,
    open_stk: pd.DataFrame,
    vol_stk: pd.DataFrame,
    etf_close: pd.DataFrame,
    irx_pct: pd.Series,
    vix_series: pd.Series,
    sector_map: Dict[str, str],
    mode: str,
    start_idx: int,
) -> pd.Series:
    """Fast causal daily return series for X16_THERM or X16_ENTROPY20 over the exact same dates."""
    dates = etf_close.index
    n_tot = len(dates)
    all_c = pd.concat([close_stk, etf_close], axis=1)
    all_c = all_c.loc[:, ~all_c.columns.duplicated()]
    all_cols = list(all_c.columns)
    col_i = {c: i for i, c in enumerate(all_cols)}
    c_mat = all_c.to_numpy(dtype=float)
    stk_map = {c: close_stk[c].to_numpy(dtype=float) for c in close_stk.columns}

    rebal_set = {start_idx - 1}
    for i in range(start_idx, n_tot - 1):
        if dates[i].month != dates[i + 1].month:
            rebal_set.add(i)

    spy_bull = x11.compute_hysteresis_bull(etf_close["SPY"], band=0.015).to_numpy(dtype=bool)
    etf_set = set(etf_close.columns)
    deadband = x15.deadband_for_mode("X16_THERM")

    weights: Dict[str, float] = {}
    pending: Optional[Dict[str, float]] = None
    port_r = []
    sim_d = []
    bear_streak = 0

    for t in range(start_idx - 1, n_tot):
        slip = 0.0
        if pending is not None:
            eff = dict(pending)
            if deadband > 0 and weights:
                for k in list(set(weights) | set(eff)):
                    cw, tw = weights.get(k, 0.0), eff.get(k, 0.0)
                    if tw > 0 and cw > 0 and abs(tw - cw) < deadband:
                        eff[k] = cw
            to = 0.5 * sum(abs(eff.get(k, 0.0) - weights.get(k, 0.0)) for k in set(eff) | set(weights))
            slip = -to * (SLIPPAGE_BPS / 10000.0)
            weights = dict(eff)
            pending = None

        if t >= start_idx:
            g = 0.0
            for tk, w in weights.items():
                ci = col_i.get(tk)
                if ci is not None:
                    c1, c0 = c_mat[t, ci], c_mat[t - 1, ci]
                    if math.isfinite(c1) and math.isfinite(c0) and c0 > 0:
                        g += w * (c1 / c0 - 1.0)
            port_r.append((1.0 + slip) * (1.0 + g) - 1.0)
            sim_d.append(dates[t])

        is_bull = bool(spy_bull[t])
        bear_streak = 0 if is_bull else (bear_streak + 1)

        if t in rebal_set and t < n_tot - 1:
            pv20 = float(np.std(port_r[-20:], ddof=1) * math.sqrt(252.0)) if len(port_r) >= 20 else None
            held = [k for k in weights if k not in etf_set]
            lo = max(0, t - 430)
            tgt, _ = sr._compute_targets(
                close_stk.iloc[lo : t + 1], open_stk.iloc[lo : t + 1], vol_stk.iloc[lo : t + 1],
                etf_close.iloc[lo : t + 1], irx_pct.iloc[lo : t + 1], vix_series.iloc[lo : t + 1],
                sector_map, held=held, mode=mode, pv20=pv20,
            )
            pending = tgt
        elif t < n_tot - 1 and weights:
            new_w = dict(weights)
            changed = False
            purge = (not is_bull) and (bear_streak >= 3)
            for tk in list(weights.keys()):
                if tk in etf_set:
                    continue
                arr = stk_map.get(tk)
                if arr is None:
                    continue
                sub = arr[max(0, t - 65) : t + 1]
                sub = sub[np.isfinite(sub)]
                if len(sub) < 20:
                    continue
                v60_s = sub[-61:]
                v60 = float(np.std(v60_s[1:] / v60_s[:-1] - 1.0, ddof=1) * math.sqrt(252.0)) if len(v60_s) >= 10 else 0.25
                line = float(np.max(sub[-20:])) * x15.vol_adaptive_stop_ratio(v60, is_bull)
                if float(sub[-1]) < line or purge:
                    freed = new_w.pop(tk)
                    rem = sum(new_w.values())
                    if rem < x15.MAX_TOTAL:
                        new_w[x11.SAFE] = new_w.get(x11.SAFE, 0.0) + min(freed, x15.MAX_TOTAL - rem)
                    changed = True
            if changed:
                pending = new_w

    return pd.Series(port_r, index=pd.DatetimeIndex(sim_d), name=mode)


def _stats(r: pd.Series, rf_d: pd.Series) -> Dict[str, Any]:
    a = r.to_numpy(dtype=float)
    rf = rf_d.reindex(r.index).ffill().fillna(0.03 / 252.0).to_numpy(dtype=float)
    nv = np.cumprod(1.0 + a)
    tot = float(nv[-1] - 1.0)
    cagr = float((1.0 + tot) ** (252.0 / max(len(a), 1)) - 1.0)
    pk = np.maximum.accumulate(np.concatenate([[1.0], nv]))[1:]
    mdd = float(np.min(nv / pk - 1.0))
    vol = float(np.std(a, ddof=1) * math.sqrt(252.0))
    sr_v = float(np.mean(a - rf) * 252.0) / max(vol, 1e-8)
    cal = cagr / max(abs(mdd), 1e-6)
    return {
        "return_pct": round(tot * 100.0, 2),
        "cagr_pct": round(cagr * 100.0, 2),
        "sharpe": round(sr_v, 3),
        "mdd_pct": round(mdd * 100.0, 2),
        "vol_pct": round(vol * 100.0, 2),
        "calmar": round(cal, 3),
    }


def run_phase21_tournament() -> Dict[str, Any]:
    t0 = time.time()
    print("[1/4] Loading 10Y S&P 500 + ETF merged panel & strict PIT SEC EDGAR fundamentals...")
    close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, _, sectors = load_merged_multiyear_panel()
    dates = etf_close.index
    start_idx = min(252, max(200, len(dates) // 5))
    rf_d = (irx_pct / 100.0) / 252.0

    pit_z, z_cfq, pit_stats = build_pit_daily_panels(dates, list(close_stk.columns))
    print(f"      SEC PIT Ready: {pit_stats}")

    print("[2/4] Simulating Core Anchors (X16_THERM & X16_ENTROPY20) + Pure PIT Quality + OU SDE Mean-Reversion...")
    r_x16 = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X16_THERM", start_idx)
    r_ent20 = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X16_ENTROPY20", start_idx)
    r_pit = simulate_pit_qual_pure(close_stk, etf_close, vix_series, pit_z, sectors, start_idx)
    r_ou, ou_diag = simulate_ou_mean_reversion(close_stk, etf_close, vix_series, z_cfq, start_idx)
    print(f"      OU Mean-Reversion diag: {ou_diag}")

    # Pure Entropy sleeve daily return backed out from X16_ENTROPY20 = 0.80*X16 + 0.20*M4_ENTROPY
    r_m4 = ((r_ent20 - 0.80 * r_x16) / 0.20).clip(-0.15, 0.15)

    # Align exact common index across all daily series
    idx = r_x16.index.intersection(r_pit.index).intersection(r_ou.index).intersection(r_ent20.index)
    r_x16, r_ent20, r_pit, r_ou, r_m4 = r_x16.loc[idx], r_ent20.loc[idx], r_pit.loc[idx], r_ou.loc[idx], r_m4.loc[idx]

    # Build Multi-Engine Orthogonal Super-Ensembles (all 1.0x zero-leverage!)
    tracks = [
        ("X16_THERM", "冻结实盘主策略基准 (100% X16_THERM)", r_x16, True),
        ("X16_ENTROPY20", "阶段20 冠军基准 (80% X16 + 20% 谱熵下尾Copula)", r_ent20, True),
        ("PIT_QUAL_PURE", "纯 SEC EDGAR PIT 财报质量选股（0% 价量动量）", r_pit, False),
        ("MATH_OU_MEANREV", "纯 Ornstein-Uhlenbeck SDE 3-5日超跌均值回归腿", r_ou, False),
        ("COMBO_X16_OU15", "85% X16_THERM + 15% OU 随机过程均值回归", 0.85 * r_x16 + 0.15 * r_ou, False),
        ("COMBO_X16_PIT20", "80% X16_THERM + 20% SEC PIT 财报质量", 0.80 * r_x16 + 0.20 * r_pit, False),
        ("COMBO_TRI_ENT_OU", "70% X16_THERM + 15% 谱熵Copula + 15% OU均值回归", 0.70 * r_x16 + 0.15 * r_m4 + 0.15 * r_ou, False),
        ("COMBO_QUAD_FORTRESS", "四擎超级组合 (60% X16 + 15% 谱熵 + 15% OU + 10% SEC财报)", 0.60 * r_x16 + 0.15 * r_m4 + 0.15 * r_ou + 0.10 * r_pit, False),
    ]

    print("[3/4] Evaluating IS (2017-2021) vs SINGLE-SHOT LOCKED HOLDOUT (2022-2026)...")
    is_mask = idx <= IS_END
    oos_mask = idx >= OOS_START

    rows = []
    for tid, desc, ser, is_bench in tracks:
        st_is = _stats(ser.loc[is_mask], rf_d)
        st_oos = _stats(ser.loc[oos_mask], rf_d)
        st_10y = _stats(ser, rf_d)
        corr_oos = round(float(ser.loc[oos_mask].corr(r_x16.loc[oos_mask])), 3)
        corr_full = round(float(ser.corr(r_x16)), 3)
        rows.append({
            "id": tid, "name_zh": desc, "is_benchmark": is_bench,
            "daily_corr_x16_full": corr_full, "daily_corr_x16_oos": corr_oos,
            "is_2017_2021": st_is, "oos_2022_2026": st_oos, "full_2017_2026": st_10y,
        })
        print(
            f"  {tid:<20} | corr={corr_oos:5.3f} | IS SR={st_is['sharpe']:5.3f} MDD={st_is['mdd_pct']:6.1f}% | "
            f"OOS(22-26) CAGR={st_oos['cagr_pct']:+5.1f}% SR={st_oos['sharpe']:5.3f} MDD={st_oos['mdd_pct']:6.1f}% Cal={st_oos['calmar']:5.2f} | "
            f"10Y SR={st_10y['sharpe']:5.3f}"
        )

    # Check strict promotion bar: must strictly beat BOTH X16_THERM and X16_ENTROPY20 on Holdout Sharpe & Calmar!
    x16_oos = next(r["oos_2022_2026"] for r in rows if r["id"] == "X16_THERM")
    ent_oos = next(r["oos_2022_2026"] for r in rows if r["id"] == "X16_ENTROPY20")
    promoted = []
    for r in rows:
        if r["is_benchmark"]:
            r["verdict"] = "BENCHMARK"
            continue
        o = r["oos_2022_2026"]
        beats_both_sr = o["sharpe"] > max(x16_oos["sharpe"], ent_oos["sharpe"])
        beats_both_cal = o["calmar"] > max(x16_oos["calmar"], ent_oos["calmar"])
        if beats_both_sr and (beats_both_cal or o["mdd_pct"] >= ent_oos["mdd_pct"]):
            r["verdict"] = "NEW_RECORD_PROMOTE"
            promoted.append(r["id"])
        elif o["sharpe"] > x16_oos["sharpe"]:
            r["verdict"] = "BEATS_X16_OBSERVE"
        else:
            r["verdict"] = "REJECTED_HOLDOUT"

    payload = {
        "schema": "phase21_pit_ou_combo_research.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "sec_pit_coverage": pit_stats,
        "ou_diagnostics": ou_diag,
        "is_window": "2017-01-03..2021-12-31",
        "holdout_window": f"2022-01-03..{idx[-1].date().isoformat()}",
        "promoted_winners": promoted,
        "tracks": rows,
    }
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Write full Markdown report
    lines = [
        "# Phase 21：真 SEC EDGAR PIT 财报质量 + Ornstein-Uhlenbeck 均值回归 + 四擎超级组合终考报告",
        "",
        f"- **生成时间**：`{payload['generated_at']}`（总耗时 `{time.time()-t0:.1f}s`）",
        f"- **SEC EDGAR PIT 覆盖率**：`{pit_stats['tickers_with_sec_pit']}/{pit_stats['total_universe_tickers']}` 只标普成分股，`{pit_stats['total_pit_filing_rows']}` 条官方 `10-Q/10-K` XBRL 公告记录（严格按 `filed` 公告日 T+1 生效，10 年日均覆盖 `{pit_stats['mean_daily_coverage_2017_2026_pct']}%`）。",
        f"- **OU 随机过程统计**：共触发 `{ou_diag['total_round_trips']}` 笔 3–5 日超跌均值回归交易（活跃持股天数 `{ou_diag['active_equity_days']}/{ou_diag['total_days']}` 天）。",
        f"- **打破现役纪录晋级名单**：`{', '.join(promoted) if promoted else 'None'}`",
        "",
        "## 一、IS (2017–2021) vs 锁死留出集 (2022–2026) 单次终考总表（T+1 · 20 bps 滑点 · 1.0x 零杠杆）",
        "",
        "| 策略 / 组合 | 与 X16 日相关性 | IS 夏普 / 回撤 | **Holdout 年化 / 夏普 / 回撤 / Calmar** | 10 年全期夏普 | 终考结论 |",
        "| :--- | :---: | :---: | :---: | :---: | :--- |",
    ]
    for r in rows:
        i, o, f10 = r["is_2017_2021"], r["oos_2022_2026"], r["full_2017_2026"]
        lines.append(
            f"| **{r['id']}** | {r['daily_corr_x16_oos']:.3f} | {i['sharpe']:.3f} / {i['mdd_pct']:.1f}% | "
            f"**{o['cagr_pct']:+.1f}% / {o['sharpe']:.3f} / {o['mdd_pct']:.1f}% / {o['calmar']:.2f}** | "
            f"**{f10['sharpe']:.3f}** | `{r['verdict']}` |"
        )
    REPORT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[DONE] Saved {REPORT_MD} & {OUT_JSON} (promoted={promoted})")
    return payload


if __name__ == "__main__":
    run_phase21_tournament()
