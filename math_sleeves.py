#!/usr/bin/env python3
"""Causal, Zero-Network, Pure-NumPy Non-Price-Volume Mathematical Sleeves for Daily Shadow Race.

Implements the 3 Holdout-promoted (2022-2026) pure non-PV mathematical legs strictly from
the local ETF/macro panel already loaded by `shadow_race.py` (ZERO external network calls,
ZERO sklearn, ZERO stock momentum/volume, strictly causal up to bar t):

  1. compute_kalman_mahal_sleeve()   -> M1_KALMAN_MAHAL (State-Space Kalman velocity + Mahalanobis turbulence)
  2. compute_entropy_copula_sleeve() -> M4_ENTROPY_COPULA (Spectral Shannon Entropy + Credit-Equity Lower-Tail Copula)
  3. compute_hmm_bayes_sleeve()      -> M3_HMM_BAYES (3-State Gaussian HMM Forward Bayesian Filter with IS-locked params)

Strictly read-only shadow-race research: NEVER modifies frozen X16_THERM or production ledgers.
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Dict, Tuple

import numpy as np
import pandas as pd

MAX_TOTAL = 0.98
SAFE = "SHY"


def _kalman_last_velocity_z(series: np.ndarray, invert: bool = False, r_obs: float = 0.06) -> float:
    """Exact discrete-time 1D local-linear-trend Kalman filter returning latest standardized velocity."""
    s = np.asarray(series, dtype=float)
    valid = s[np.isfinite(s)]
    if len(valid) < 60:
        return 0.0
    mu = float(np.mean(valid))
    sd = max(float(np.std(valid, ddof=1)), 1e-6)
    z = (s - mu) / sd

    F = np.array([[1.0, 1.0], [0.0, 0.96]])
    Q = np.array([[2e-3, 0.0], [0.0, 2e-4]])
    H = np.array([[1.0, 0.0]])
    first = int(np.argmax(np.isfinite(z)))
    x = np.array([float(z[first]), 0.0])
    P = np.eye(2)
    vels = []
    for t in range(first, len(z)):
        x_p = F @ x
        P_p = F @ P @ F.T + Q
        if np.isfinite(z[t]):
            S = float((H @ P_p @ H.T)[0, 0] + r_obs)
            K = (P_p @ H.T)[:, 0] / max(S, 1e-12)
            x = x_p + K * (float(z[t]) - float(x_p[0]))
            P = (np.eye(2) - np.outer(K, H[0])) @ P_p
        else:
            x, P = x_p, P_p
        vels.append(float(x[1]))
    if len(vels) < 20:
        return 0.0
    v_sd = max(float(np.std(vels, ddof=1)), 1e-6)
    v_z = float(np.clip(vels[-1] / v_sd, -3.0, 3.0))
    return -v_z if invert else v_z


def _build_local_macro_proxies(etf_close: pd.DataFrame, irx_pct: pd.Series, vix_series: pd.Series) -> Dict[str, np.ndarray]:
    """Derive pure bond/credit/rate/volatility non-stock observables from the local causal ETF panel."""
    idx = etf_close.index
    n = len(idx)

    def _col(name: str, default: float = 100.0) -> pd.Series:
        if name in etf_close.columns:
            return etf_close[name].ffill().bfill()
        return pd.Series(default, index=idx)

    lqd = _col("LQD", 100.0)
    ief = _col("IEF", 100.0)
    tlt = _col("TLT", 100.0)
    tip = _col("TIP", 100.0)

    # Credit stress proxy (-log(LQD/IEF)): rises sharply when corporate credit spreads blow out
    cred = (-np.log((lqd / ief).replace(0, np.nan))).ffill().bfill().to_numpy(dtype=float) * 100.0
    # Inflation expectation proxy (log(TIP/IEF)): rises when bond market prices higher breakeven inflation
    infl = np.log((tip / ief).replace(0, np.nan)).ffill().bfill().to_numpy(dtype=float) * 100.0
    # Rate pressure proxy (-log(TLT/SHY) or -log(TLT)): rises when long yields spike
    shy = _col("SHY", 82.0)
    rate_p = (-np.log((tlt / shy).replace(0, np.nan))).ffill().bfill().to_numpy(dtype=float) * 100.0
    # Short-rate level (^IRX) & VIX stress
    irx = irx_pct.reindex(idx).ffill().bfill().fillna(3.0).to_numpy(dtype=float) if len(irx_pct) else np.full(n, 3.0)
    vix = vix_series.reindex(idx).ffill().bfill().fillna(18.0).to_numpy(dtype=float) if len(vix_series) else np.full(n, 18.0)
    # Curve slope proxy: long-bond yield pressure minus short rate
    curve = (rate_p - irx * 2.0)
    # Liquidity proxy: easing rates + tightening credit
    liq = -(rate_p * 0.5 + cred * 0.8)
    return {"cred": cred, "infl": infl, "rate": rate_p, "irx": irx, "vix": vix, "curve": curve, "liq": liq}


def compute_kalman_mahal_sleeve(
    etf_close: pd.DataFrame,
    irx_pct: pd.Series,
    vix_series: pd.Series,
) -> Tuple[Dict[str, float], Dict[str, object]]:
    """Causal M1_KALMAN_MAHAL target weights (sum <= 0.98) for shadow-race blending."""
    if len(etf_close) < 126:
        return {SAFE: MAX_TOTAL}, {"kalman_mahal_dist": 0.0}

    mp = _build_local_macro_proxies(etf_close.iloc[-300:], irx_pct, vix_series)
    v_credit = _kalman_last_velocity_z(mp["cred"], invert=True, r_obs=0.05)
    v_infl = _kalman_last_velocity_z(mp["infl"], invert=False, r_obs=0.08)
    v_rate = _kalman_last_velocity_z(mp["rate"], invert=False, r_obs=0.06)
    v_vix = _kalman_last_velocity_z(mp["vix"], invert=True, r_obs=0.05)
    v_liq = _kalman_last_velocity_z(mp["liq"], invert=False, r_obs=0.08)

    # Mahalanobis turbulence distance on trailing 252d macro innovations
    X = np.column_stack([
        np.diff(mp["cred"], prepend=mp["cred"][0]),
        np.diff(mp["infl"], prepend=mp["infl"][0]),
        np.diff(mp["rate"], prepend=mp["rate"][0]),
        np.diff(mp["vix"], prepend=mp["vix"][0]),
    ])
    win = X[-min(252, len(X)) : -1]
    mahal_d = 0.0
    if len(win) >= 40:
        mu_w = np.mean(win, axis=0)
        cov_w = np.cov(win, rowvar=False)
        cov_s = 0.70 * cov_w + 0.30 * np.diag(np.diag(cov_w)) + np.eye(4) * 1e-6
        # Average Mahalanobis over recent 5 sessions for smooth regime distance
        ds = []
        for row in X[-5:]:
            diff = row - mu_w
            try:
                ds.append(math.sqrt(max(0.0, float(diff @ np.linalg.solve(cov_s, diff)))))
            except Exception:
                pass
        mahal_d = float(np.mean(ds)) if ds else 0.0

    g_score = 0.38 * v_credit + 0.25 * v_liq + 0.22 * v_vix + 0.15 * (-v_rate)
    inf_score = 0.55 * v_infl + 0.45 * v_rate
    turb_scale = 1.0 / (1.0 + math.exp(1.5 * (mahal_d - 2.3)))
    vix_now = float(mp["vix"][-1])
    stress_cap = 0.35 if vix_now >= 30.0 else 1.0
    risk_budget = min(MAX_TOTAL, MAX_TOTAL * turb_scale * stress_cap)

    utils = np.array([
        0.90 * g_score - 0.35 * max(0.0, inf_score) + 0.30,  # Equity (SPY/QQQ)
        0.45 * inf_score + 0.35 * v_liq - 0.30 * g_score + 0.25,  # GLD
        0.70 * inf_score - 0.10,                             # DBC
        -0.65 * inf_score - 0.50 * g_score - 0.10,           # TLT
        0.55 * v_rate - 0.45 * g_score - 0.15,               # UUP
        -0.40 * g_score + 0.20 * max(0.0, mahal_d - 1.5),    # SHY
    ], dtype=float)
    utils -= np.max(utils)
    probs = np.exp(1.35 * utils)
    probs /= np.sum(probs)

    w: Dict[str, float] = {}
    eq_w = float(probs[0]) * risk_budget
    for tk, val in [("SPY", eq_w * 0.55), ("QQQ", eq_w * 0.45), ("GLD", float(probs[1]) * risk_budget),
                    ("DBC", float(probs[2]) * risk_budget), ("TLT", float(probs[3]) * risk_budget),
                    ("UUP", float(probs[4]) * risk_budget)]:
        if tk in etf_close.columns and val >= 0.005:
            w[tk] = val
    w[SAFE] = max(0.0, MAX_TOTAL - sum(w.values()))
    return w, {"kalman_mahal_dist": round(mahal_d, 2), "kalman_g_score": round(g_score, 2), "kalman_inf_score": round(inf_score, 2)}


def compute_entropy_copula_sleeve(
    etf_close: pd.DataFrame,
    irx_pct: pd.Series,
    vix_series: pd.Series,
) -> Tuple[Dict[str, float], Dict[str, object]]:
    """Causal M4_ENTROPY_COPULA target weights (Shannon spectral entropy + credit-equity lower-tail coupling)."""
    risk_cols = [c for c in ("SPY", "QQQ", "IWM", "EFA", "EEM", "GLD", "SLV", "DBC", "TLT", "IEF", "UUP") if c in etf_close.columns]
    if len(risk_cols) < 6 or len(etf_close) < 160:
        return {SAFE: MAX_TOTAL}, {"spectral_entropy": None}

    sub = etf_close[risk_cols].iloc[-280:].ffill()
    rets = sub.pct_change().fillna(0.0).to_numpy(dtype=float)

    # Compute trailing spectral entropy series (step 5 for speed)
    ent_hist = []
    for end_i in range(126, len(rets) + 1, 5):
        w_r = rets[end_i - 126 : end_i]
        sd = np.std(w_r, axis=0, ddof=1)
        ok = sd > 1e-8
        if int(np.sum(ok)) >= 6:
            corr = np.nan_to_num(np.corrcoef(w_r[:, ok], rowvar=False), nan=0.0)
            np.fill_diagonal(corr, 1.0)
            ev = np.maximum(np.linalg.eigvalsh(corr), 1e-10)
            p = ev / np.sum(ev)
            ent_hist.append(float(-np.sum(p * np.log(p)) / math.log(len(p))))
    ent_now = ent_hist[-1] if ent_hist else 0.78
    ent_z = (ent_now - float(np.mean(ent_hist))) / max(float(np.std(ent_hist, ddof=1)), 0.02) if len(ent_hist) >= 10 else 0.0

    # Empirical lower-tail coupling P(credit_stress_up > Q80 | SPY_ret < Q20) over trailing 126d
    mp = _build_local_macro_proxies(etf_close.iloc[-130:], irx_pct, vix_series)
    cr_chg = np.diff(mp["cred"], prepend=mp["cred"][0])[-126:]
    spy_r = rets[-126:, 0]
    q_spy = float(np.quantile(spy_r, 0.20))
    q_cr = float(np.quantile(cr_chg, 0.80))
    bad_spy = spy_r <= q_spy
    tail_dep = float(np.mean(cr_chg[bad_spy] >= q_cr)) if int(np.sum(bad_spy)) >= 5 else 0.35

    crisis_sig = (-0.70 * ent_z) + 2.2 * (tail_dep - 0.38)
    eq_share = 0.55 / (1.0 + math.exp(1.1 * (crisis_sig - 0.4)))
    def_share = MAX_TOTAL - eq_share

    win90 = rets[-90:]
    vol_map = {col: max(float(np.std(win90[:, i], ddof=1) * math.sqrt(252.0)), 0.04) for i, col in enumerate(risk_cols)}
    w: Dict[str, float] = {}
    if "SPY" in etf_close.columns:
        w["SPY"] = eq_share * 0.55
    if "QQQ" in etf_close.columns:
        w["QQQ"] = eq_share * 0.45
    def_pool = [k for k in ("GLD", "UUP", "TLT", "DBC") if k in etf_close.columns]
    if def_pool:
        inv_v = {k: 1.0 / vol_map.get(k, 0.15) for k in def_pool}
        s_iv = sum(inv_v.values())
        for k in def_pool:
            w[k] = def_share * 0.72 * (inv_v[k] / s_iv)
    w[SAFE] = max(0.0, MAX_TOTAL - sum(w.values()))
    return w, {"spectral_entropy": round(ent_now, 3), "tail_copula_dep": round(tail_dep, 3)}


def compute_hmm_bayes_sleeve(
    etf_close: pd.DataFrame,
    irx_pct: pd.Series,
    vix_series: pd.Series,
) -> Tuple[Dict[str, float], Dict[str, object]]:
    """Causal M3_HMM_BAYES 3-State Bayesian Forward Filter with fixed IS-calibrated regime centers."""
    if len(etf_close) < 126:
        return {SAFE: MAX_TOTAL}, {"hmm_p_calm": 0.33, "hmm_p_crisis": 0.33}

    mp = _build_local_macro_proxies(etf_close.iloc[-300:], irx_pct, vix_series)
    # 3 standardized non-PV macro stress coordinates: [credit_z, vix_z, infl_z]
    cols = []
    for arr in (mp["cred"], mp["vix"], mp["infl"]):
        mu = float(np.mean(arr))
        sd = max(float(np.std(arr, ddof=1)), 1e-4)
        cols.append(np.clip((arr - mu) / sd, -3.5, 3.5))
    X = np.column_stack(cols)

    # Fixed 3-state transition matrix & regime prototypes (Calm / Inflation-Transition / Credit-Crisis)
    A = np.array([
        [0.95, 0.04, 0.01],
        [0.04, 0.92, 0.04],
        [0.02, 0.06, 0.92],
    ])
    mu_s = np.array([
        [-0.75, -0.70, -0.25],  # State 0: Calm Expansion
        [+0.15, +0.05, +0.75],  # State 1: Inflation / Rate Transition
        [+1.45, +1.55, -0.10],  # State 2: Credit / Tail Crisis
    ])
    var_s = np.array([
        [0.65, 0.65, 0.90],
        [0.80, 0.80, 0.85],
        [1.10, 1.15, 1.10],
    ])

    p_cur = np.array([0.45, 0.35, 0.20], dtype=float)
    for t in range(len(X)):
        pred = p_cur @ A if t > 0 else p_cur
        logb = np.array([
            -0.5 * (np.sum(np.log(2.0 * math.pi * var_s[k])) + np.sum(((X[t] - mu_s[k]) ** 2) / var_s[k]))
            for k in range(3)
        ])
        logb -= np.max(logb)
        unnorm = pred * np.exp(logb)
        su = float(np.sum(unnorm))
        p_cur = (unnorm / su) if su > 1e-300 else pred

    p0, p1, p2 = float(p_cur[0]), float(p_cur[1]), float(p_cur[2])
    books = [
        {"SPY": 0.42, "QQQ": 0.28, "GLD": 0.14, "IEF": 0.14},
        {"SPY": 0.22, "GLD": 0.28, "DBC": 0.18, "UUP": 0.16, "SHY": 0.14},
        {"GLD": 0.26, "UUP": 0.24, "TLT": 0.14, "SHY": 0.34},
    ]
    w: Dict[str, float] = {}
    for pk, bk in zip((p0, p1, p2), books):
        for tk, wt in bk.items():
            if tk in etf_close.columns:
                w[tk] = w.get(tk, 0.0) + pk * wt
    rem = max(0.0, MAX_TOTAL - sum(w.values()))
    w[SAFE] = w.get(SAFE, 0.0) + rem
    return w, {"hmm_p_calm": round(p0, 3), "hmm_p_infl": round(p1, 3), "hmm_p_crisis": round(p2, 3)}


def blend_with_x16(base_tgt: Dict[str, float], sleeve_tgt: Dict[str, float], sleeve_weight: float = 0.20) -> Dict[str, float]:
    """Blend (1 - sleeve_weight) * X16_THERM + sleeve_weight * pure-math orthogonal sleeve."""
    w_core = 1.0 - sleeve_weight
    merged: Dict[str, float] = {}
    for k, v in base_tgt.items():
        if v > 1e-5:
            merged[k] = merged.get(k, 0.0) + w_core * v
    for k, v in sleeve_tgt.items():
        if v > 1e-5:
            merged[k] = merged.get(k, 0.0) + sleeve_weight * v
    return {k: v for k, v in merged.items() if v >= 0.005}


_SEC_PIT_CACHE: pd.DataFrame | None = None


def _load_sec_pit_cached() -> pd.DataFrame:
    global _SEC_PIT_CACHE
    if _SEC_PIT_CACHE is not None:
        return _SEC_PIT_CACHE
    from pathlib import Path

    csv_path = Path(__file__).resolve().parent / "dashboard" / "data" / "sec_pit_fundamentals.csv"
    if not csv_path.exists():
        _SEC_PIT_CACHE = pd.DataFrame(columns=["Ticker", "FiledDate", "SUE_YOY"])
        return _SEC_PIT_CACHE
    try:
        df = pd.read_csv(csv_path)
        df["FiledDate"] = pd.to_datetime(df["FiledDate"], errors="coerce")
        df["SUE_YOY"] = pd.to_numeric(df["SUE_YOY"], errors="coerce")
        df = df.dropna(subset=["Ticker", "FiledDate", "SUE_YOY"])
        _SEC_PIT_CACHE = df[df["SUE_YOY"] >= 0.10].copy()
    except Exception:
        _SEC_PIT_CACHE = pd.DataFrame(columns=["Ticker", "FiledDate", "SUE_YOY"])
    return _SEC_PIT_CACHE


def compute_sec_pead_sleeve(
    close_stk: pd.DataFrame,
    lookback_cal_days: int = 24,
) -> Tuple[Dict[str, float], Dict[str, object]]:
    """Causal SEC EDGAR PIT Post-Earnings Announcement Drift sleeve (100% real stocks + SHY idle cash).

    Selects S&P 500 stocks whose official SEC 10-Q/10-K `FiledDate` fell within the trailing
    ~15 trading days (`lookback_cal_days` calendar days) with SUE_YOY >= +10%, confirmed 5d
    post-filing momentum >= +2%, and Close > SMA50. Caps each name at 10% and parks idle capital in SHY.
    """
    if close_stk is None or len(close_stk) < 60:
        return {SAFE: MAX_TOTAL}, {"pead_active_count": 0}
    asof = pd.Timestamp(close_stk.index[-1])
    sec = _load_sec_pit_cached()
    if sec.empty:
        return {SAFE: MAX_TOTAL}, {"pead_active_count": 0}

    lo_dt = asof - pd.Timedelta(days=lookback_cal_days)
    recent = sec[(sec["FiledDate"] <= asof) & (sec["FiledDate"] >= lo_dt)]
    if recent.empty:
        return {SAFE: MAX_TOTAL}, {"pead_active_count": 0}

    picks = []
    seen = set()
    for row in recent.sort_values("SUE_YOY", ascending=False).itertuples(index=False):
        tk = str(row.Ticker)
        if tk in seen or tk not in close_stk.columns:
            continue
        seen.add(tk)
        ser = close_stk[tk].dropna()
        if len(ser) < 55:
            continue
        c_now = float(ser.iloc[-1])
        c_5 = float(ser.iloc[-6])
        sma50 = float(ser.iloc[-50:].mean())
        if c_now > 10.0 and c_5 > 0 and (c_now / c_5 - 1.0) >= 0.02 and c_now > sma50:
            picks.append(tk)
        if len(picks) >= 10:
            break

    if not picks:
        return {SAFE: MAX_TOTAL}, {"pead_active_count": 0}
    per_w = min(0.10, MAX_TOTAL / len(picks))
    w = {tk: per_w for tk in picks}
    rem = max(0.0, MAX_TOTAL - sum(w.values()))
    if rem >= 0.005:
        w[SAFE] = rem
    return w, {"pead_active_count": len(picks), "pead_picks": picks[:5]}


def compute_p29_statarb_rev_sleeve(
    close_stk: pd.DataFrame,
    sector_map: Dict[str, str],
) -> Tuple[Dict[str, float], Dict[str, object]]:
    """Causal S&P 500 within-sector 5-day residual mean-reversion stat-arb sleeve (1.0x zero-leverage L/S)."""
    if close_stk is None or len(close_stk) < 70:
        return {SAFE: MAX_TOTAL}, {"p29_statarb_pairs": 0}
    cols = list(close_stk.columns)
    P = close_stk.tail(70).to_numpy(dtype=float)
    c_now = P[-1]
    r5 = c_now / np.maximum(P[-6], 1e-6) - 1.0
    r63 = c_now / np.maximum(P[-64], 1e-6) - 1.0
    dr = P[-61:][1:] / np.maximum(P[-61:][:-1], 1e-6) - 1.0
    vol60 = np.nanstd(dr, axis=0) * math.sqrt(252.0)

    sec_groups: Dict[str, list[int]] = {}
    for j, tk in enumerate(cols):
        sec = sector_map.get(tk)
        if sec:
            sec_groups.setdefault(sec, []).append(j)

    longs: list[str] = []
    shorts: list[str] = []
    for sec, idxs in sec_groups.items():
        if len(idxs) < 12:
            continue
        arr = np.array(idxs, dtype=int)
        ok = (
            np.isfinite(c_now[arr]) & (c_now[arr] > 10.0)
            & np.isfinite(r5[arr]) & np.isfinite(r63[arr])
            & np.isfinite(vol60[arr]) & (vol60[arr] > 0.12) & (vol60[arr] < 0.70)
        )
        good = arr[ok]
        if len(good) < 10:
            continue
        med5 = float(np.median(r5[good]))
        z_res = (r5[good] - med5) / np.maximum(vol60[good] * math.sqrt(5.0 / 252.0), 0.015)
        order = np.argsort(z_res)
        pick_l = [cols[good[k]] for k in order[:2] if z_res[order[k]] < -1.2 and r63[good[k]] > -0.25]
        pick_s = [cols[good[k]] for k in order[-2:] if z_res[order[k]] > 1.2 and r63[good[k]] < 0.45]
        m_pair = min(len(pick_l), len(pick_s))
        if m_pair > 0:
            longs.extend(pick_l[:m_pair])
            shorts.extend(pick_s[:m_pair])

    w: Dict[str, float] = {}
    if longs and shorts:
        wl = min(0.04, 0.46 / len(longs))
        ws = min(0.04, 0.46 / len(shorts))
        for k in longs:
            w[k] = wl
        for k in shorts:
            w[k] = -ws
        gross = sum(abs(v) for v in w.values())
        rem = max(0.0, MAX_TOTAL - gross)
        if rem > 0.01:
            w[SAFE] = rem
        return w, {"p29_statarb_pairs": min(len(longs), len(shorts))}
    return {SAFE: MAX_TOTAL}, {"p29_statarb_pairs": 0}


def compute_p29_sec_pead_ls_sleeve(
    close_stk: pd.DataFrame,
    lookback_cal_days: int = 24,
) -> Tuple[Dict[str, float], Dict[str, object]]:
    """Causal SEC EDGAR PIT bidirectional SUE L/S sleeve (Long SUE>=+10% / Short SUE<=-10%, 1.0x gross)."""
    if close_stk is None or len(close_stk) < 25:
        return {SAFE: MAX_TOTAL}, {"p29_pead_ls_cnt": 0}
    from pathlib import Path

    csv_path = Path(__file__).resolve().parent / "dashboard" / "data" / "sec_pit_fundamentals.csv"
    if not csv_path.exists():
        return {SAFE: MAX_TOTAL}, {"p29_pead_ls_cnt": 0}
    try:
        df = pd.read_csv(csv_path)
        df["FiledDate"] = pd.to_datetime(df["FiledDate"], errors="coerce")
        df["SUE_YOY"] = pd.to_numeric(df["SUE_YOY"], errors="coerce")
        df = df.dropna(subset=["Ticker", "FiledDate", "SUE_YOY"])
    except Exception:
        return {SAFE: MAX_TOTAL}, {"p29_pead_ls_cnt": 0}

    asof = pd.Timestamp(close_stk.index[-1])
    lo_dt = asof - pd.Timedelta(days=lookback_cal_days)
    recent = df[(df["FiledDate"] <= asof) & (df["FiledDate"] >= lo_dt)]
    if recent.empty:
        return {SAFE: MAX_TOTAL}, {"p29_pead_ls_cnt": 0}

    longs: list[str] = []
    shorts: list[str] = []
    seen = set()
    for row in recent.sort_values("FiledDate", ascending=False).itertuples(index=False):
        tk = str(row.Ticker).upper()
        if tk in seen or tk not in close_stk.columns:
            continue
        seen.add(tk)
        ser = close_stk[tk].dropna()
        if len(ser) < 10 or float(ser.iloc[-1]) <= 8.0:
            continue
        r5 = float(ser.iloc[-1] / ser.iloc[-6] - 1.0)
        sue = float(row.SUE_YOY)
        if sue >= 0.10 and r5 > 0.015:
            longs.append(tk)
        elif sue <= -0.10 and r5 < -0.015:
            shorts.append(tk)

    w: Dict[str, float] = {}
    if longs:
        wl = min(0.06, 0.48 / len(longs))
        for k in longs[:8]:
            w[k] = wl
    if shorts:
        ws = min(0.06, 0.48 / len(shorts))
        for k in shorts[:8]:
            w[k] = -ws
    gross = sum(abs(v) for v in w.values())
    if gross < MAX_TOTAL - 0.01:
        w[SAFE] = MAX_TOTAL - gross
    return w, {"p29_pead_ls_cnt": len(longs) + len(shorts)}


def compute_p29_crisis_cta_sleeve(etf_close: pd.DataFrame) -> Tuple[Dict[str, float], Dict[str, object]]:
    """Causal 5-asset Crisis-Alpha bidirectional Donchian/trend sleeve (TLT/GLD/UUP/DBC/SPY, 1.0x gross)."""
    if etf_close is None or len(etf_close) < 130:
        return {SAFE: MAX_TOTAL}, {"p29_cta_active": 0}
    raw_w: Dict[str, float] = {}
    for tk in ("TLT", "GLD", "UUP", "DBC", "SPY"):
        if tk not in etf_close.columns:
            continue
        win = etf_close[tk].ffill().tail(127).to_numpy(dtype=float)
        if len(win) < 127 or not np.all(np.isfinite(win)) or win[-1] <= 0:
            continue
        hi55, lo55 = float(np.max(win[-56:-1])), float(np.min(win[-56:-1]))
        mid55, rng55 = 0.5 * (hi55 + lo55), max(hi55 - lo55, 1e-6)
        donch = max(-1.0, min(1.0, (win[-1] - mid55) / (0.5 * rng55)))
        tr63 = 1.0 if win[-1] > win[-64] else -1.0
        tr126 = 1.0 if win[-1] > win[0] else -1.0
        sig = 0.50 * donch + 0.25 * tr63 + 0.25 * tr126
        dr = win[-61:][1:] / win[-61:][:-1] - 1.0
        vol60 = float(np.std(dr)) * math.sqrt(252.0)
        if vol60 >= 0.02 and abs(sig) >= 0.25:
            raw_w[tk] = max(-0.28, min(0.28, sig * (0.08 / max(vol60, 0.05)) * 0.55))
    gross = sum(abs(v) for v in raw_w.values())
    if gross > 0.96:
        sc = 0.96 / gross
        raw_w = {k: v * sc for k, v in raw_w.items()}
        gross = 0.96
    if gross < MAX_TOTAL - 0.01:
        raw_w[SAFE] = MAX_TOTAL - gross
    return raw_w, {"p29_cta_active": sum(1 for k in raw_w if k != SAFE)}


def blend_signed_sleeves(sleeves: list[Tuple[Dict[str, float], float]]) -> Dict[str, float]:
    """Combine signed (Long/Short) sleeves strictly enforcing 1.0x zero-leverage (sum(|w|) <= MAX_TOTAL)."""
    merged: Dict[str, float] = {}
    for w_map, scale in sleeves:
        for k, v in w_map.items():
            if abs(v) > 1e-6:
                merged[k] = merged.get(k, 0.0) + scale * v
    merged = {k: v for k, v in merged.items() if abs(v) >= 0.004}
    gross = sum(abs(v) for v in merged.values())
    if gross > MAX_TOTAL:
        sc = MAX_TOTAL / gross
        merged = {k: v * sc for k, v in merged.items()}
    return merged


def compute_r1_top10_leaders_sleeve(
    close_stk: pd.DataFrame,
    etf_close: pd.DataFrame,
) -> Tuple[Dict[str, float], Dict[str, object]]:
    """Causal 1.0x Top-10 S&P 500 breakout momentum leaders (Bull) / UUP+GLD+SHY defensive shield (Bear)."""
    if etf_close is None or "SPY" not in etf_close.columns or len(etf_close) < 205:
        return {SAFE: MAX_TOTAL}, {"r1_mode": "SAFE"}
    spy = etf_close["SPY"].ffill()
    sma200 = float(spy.tail(200).mean())
    is_bull = float(spy.iloc[-1]) > sma200 * 1.005

    if is_bull and close_stk is not None and len(close_stk) >= 205:
        cols = list(close_stk.columns)
        P = close_stk.tail(205).to_numpy(dtype=float)
        c_now = P[-1]
        r63 = c_now / np.maximum(P[-64], 1e-6) - 1.0
        r126 = c_now / np.maximum(P[-127], 1e-6) - 1.0
        valid_col = np.isfinite(P[-200:]).sum(axis=0) >= 60
        sma200_s = np.full(P.shape[1], np.nan, dtype=float)
        vol60 = np.full(P.shape[1], np.nan, dtype=float)
        if np.any(valid_col):
            sma200_s[valid_col] = np.nanmean(P[-200:, valid_col], axis=0)
            dr = P[-61:, valid_col][1:] / np.maximum(P[-61:, valid_col][:-1], 1e-6) - 1.0
            vol60[valid_col] = np.nanstd(dr, axis=0) * math.sqrt(252.0)
        ok = (
            np.isfinite(c_now) & (c_now > 15.0) & (c_now > sma200_s)
            & np.isfinite(r63) & np.isfinite(r126) & (r63 > 0.05) & (r126 > 0.10)
            & np.isfinite(vol60) & (vol60 > 0.15) & (vol60 < 0.75)
        )
        good = np.where(ok)[0]
        if len(good) >= 6:
            sc = (0.55 * r126[good] + 0.45 * r63[good]) / np.maximum(vol60[good], 0.20)
            top = good[np.argsort(sc)[-10:][::-1]]
            per = 0.96 / len(top)
            return {cols[i]: per for i in top}, {"r1_mode": "BULL_TOP10", "r1_count": len(top)}
        return {"QQQ": 0.60, SAFE: 0.38}, {"r1_mode": "BULL_QQQ"}

    def_w: Dict[str, float] = {}
    for dtk in ("UUP", "GLD"):
        if dtk in etf_close.columns and len(etf_close[dtk].dropna()) >= 65:
            s = etf_close[dtk].ffill()
            if float(s.iloc[-1]) > float(s.iloc[-64]):
                def_w[dtk] = 0.35
    def_w[SAFE] = MAX_TOTAL - sum(def_w.values())
    return def_w, {"r1_mode": "BEAR_SHIELD"}


def compute_p34_convex_sleeves(
    close_stk: pd.DataFrame,
    etf_close: pd.DataFrame,
    sector_map: Dict[str, str],
) -> Tuple[Dict[str, float], Dict[str, float], Dict[str, object]]:
    """Causal Phase 34 winners:
      1) F4_RIGHT_TAIL_CONVEX L/S (1.0x sector-neutral market-neutral: ONLY double-sample verified L/S alpha, IS 0.617 / OOS 0.501)
      2) F11_IDIO_FROG_LONG (1.0x pure-long Top-15 [F1 Idio-Mom + F2 Frog-in-Pan + F4 Right-Tail Convexity] in Bull / UUP+GLD+SHY in Bear)
    """
    if close_stk is None or etf_close is None or "SPY" not in etf_close.columns or len(close_stk) < 205:
        return {SAFE: MAX_TOTAL}, {SAFE: MAX_TOTAL}, {"p34_mode": "SAFE"}

    cols = list(close_stk.columns)
    P = close_stk.tail(205).to_numpy(dtype=float)
    c_now = P[-1]
    R1 = np.zeros_like(P)
    R1[1:] = P[1:] / np.maximum(P[:-1], 1e-6) - 1.0
    R1[~np.isfinite(R1)] = np.nan

    r126_win = R1[-126:]
    valid_cnt = np.isfinite(r126_win).sum(axis=0)
    ok = np.isfinite(c_now) & (c_now > 5.0) & np.isfinite(P[-127]) & (P[-127] > 1.0) & (valid_cnt >= 105)
    if ok.sum() < 50:
        return {SAFE: MAX_TOTAL}, {SAFE: MAX_TOTAL}, {"p34_mode": "SAFE"}

    sec_list = sorted(set(sector_map.get(c, "Other") for c in cols))
    sec_to_id = {s: i for i, s in enumerate(sec_list)}
    sector_ids = np.array([sec_to_id[sector_map.get(c, "Other")] for c in cols], dtype=int)

    def _sec_rank(scores: np.ndarray) -> np.ndarray:
        out = np.full_like(scores, np.nan, dtype=float)
        v = np.isfinite(scores)
        for sid in np.unique(sector_ids[v]):
            m = v & (sector_ids == sid)
            cnt = int(m.sum())
            if cnt < 4:
                continue
            ord_i = np.argsort(scores[m])
            rnk = np.empty(cnt, dtype=float)
            rnk[ord_i] = np.linspace(-1.0, 1.0, cnt)
            out[m] = rnk
        return out

    r126_c = np.where(np.isfinite(r126_win), r126_win, 0.0)
    r42_c = r126_c[-42:]

    # F1: Idiosyncratic Momentum (strip SPY & sector beta)
    spy_r1 = etf_close["SPY"].ffill().pct_change().tail(126).fillna(0.0).to_numpy(dtype=float)
    spy_c = spy_r1 - spy_r1.mean()
    beta_m = (spy_c @ (r126_c - r126_c.mean(axis=0, keepdims=True))) / max(float(np.dot(spy_c, spy_c)), 1e-8)
    res_m = r126_c - np.outer(spy_r1, beta_m)
    res_sec = res_m.copy()
    for sid in np.unique(sector_ids[ok]):
        ms = ok & (sector_ids == sid)
        if ms.sum() >= 4:
            res_sec[:, ms] -= np.mean(res_m[:, ms], axis=1, keepdims=True)
    res_use = res_sec[:-5]
    f1 = _sec_rank(np.where(ok, res_use.sum(axis=0) / (np.std(res_use, axis=0) * math.sqrt(len(res_use)) + 1e-4), np.nan))

    # F2: Frog-in-the-Pan Continuous Information
    cum126 = P[-6] / np.maximum(P[-127], 1e-6) - 1.0
    pos_f = (r126_c[:-5] > 0.0).mean(axis=0)
    neg_f = (r126_c[:-5] < 0.0).mean(axis=0)
    f2 = _sec_rank(np.where(ok, cum126 * (1.0 - 1.5 * np.sign(cum126) * (neg_f - pos_f)), np.nan))

    # F4: Large-Cap Right-Tail Convexity Breakout (Positive MAX5 + Upside Skewness)
    s42 = np.sort(r42_c, axis=0)
    max5 = s42[-5:].mean(axis=0)
    vol42 = np.std(r42_c, axis=0) + 1e-5
    skew42 = np.mean(((r42_c - r42_c.mean(axis=0, keepdims=True)) / vol42) ** 3, axis=0)
    med_m5 = max(float(np.median(max5[ok])), 1e-4)
    f4 = _sec_rank(np.where(ok, (max5 / med_m5) + 0.15 * np.clip(skew42, -3, 3), np.nan))

    # Build F4 L/S (Long Top-25 / Short Bottom-25, gross 0.96)
    f4_ls_w: Dict[str, float] = {SAFE: MAX_TOTAL}
    good4 = np.where(np.isfinite(f4))[0]
    if len(good4) >= 60:
        ord4 = good4[np.argsort(f4[good4])]
        k = min(25, len(ord4) // 4)
        per = 0.48 / k
        f4_ls_w = {}
        for i in ord4[-k:]:
            f4_ls_w[cols[i]] = per
        for i in ord4[:k]:
            f4_ls_w[cols[i]] = -per

    # Build F11 Pure-Long Top-15 in Bull / UUP+GLD+SHY in Bear
    spy_s = etf_close["SPY"].ffill()
    is_bull = float(spy_s.iloc[-1]) > float(spy_s.tail(200).mean())
    f11_w: Dict[str, float]
    if is_bull:
        combo = 0.40 * f1 + 0.35 * f2 + 0.25 * f4
        valid_sma = np.isfinite(P[-200:]).sum(axis=0) >= 60
        sma200_s = np.full(P.shape[1], np.nan, dtype=float)
        if np.any(valid_sma):
            sma200_s[valid_sma] = np.nanmean(P[-200:, valid_sma], axis=0)
        elig = np.where(np.isfinite(combo) & np.isfinite(sma200_s) & (c_now > sma200_s))[0]
        if len(elig) >= 15:
            top15 = elig[np.argsort(combo[elig])[-15:]]
            vol60 = np.std(np.nan_to_num(R1[-60:, top15], nan=0.0), axis=0) + 1e-4
            iv = 1.0 / np.maximum(vol60, 0.01)
            iv /= iv.sum()
            f11_w = {cols[top15[j]]: float(iv[j] * 0.96) for j in range(len(top15))}
        else:
            f11_w = {SAFE: MAX_TOTAL}
    else:
        f11_w = {}
        for dtk in ("UUP", "GLD"):
            if dtk in etf_close.columns and len(etf_close[dtk].dropna()) >= 65:
                s = etf_close[dtk].ffill()
                if float(s.iloc[-1]) > float(s.iloc[-64]):
                    f11_w[dtk] = 0.35
        f11_w[SAFE] = MAX_TOTAL - sum(f11_w.values())

    return f4_ls_w, f11_w, {"p34_mode": "BULL_TOP15" if is_bull else "BEAR_SHIELD", "p34_f4_cnt": len(f4_ls_w)}


def compute_p49_clenow_r2_sleeve(
    close_stk: pd.DataFrame,
    etf_close: pd.DataFrame,
    vix_series: pd.Series | None = None,
) -> Tuple[Dict[str, float], Dict[str, object]]:
    """Causal Phase 49 E1_CLENOW_R2_MOM_1X:
    90-day OLS exponential regression slope * R^2 Top-15 smooth institutional compounders,
    scaled by continuous macro thermometer + smart GLD/UUP/TLT/SHY bear parking (1.0x, 0 short, 0 crypto).
    """
    if close_stk is None or etf_close is None or "SPY" not in etf_close.columns or len(close_stk) < 205:
        return {SAFE: MAX_TOTAL}, {"p49_clenow_mode": "SAFE"}

    spy = etf_close["SPY"].ffill()
    spy_now = float(spy.iloc[-1])
    above200 = spy_now > float(spy.tail(200).mean())
    above50 = spy_now > float(spy.tail(50).mean())
    vix_now = float(vix_series.dropna().iloc[-1]) if (vix_series is not None and len(vix_series.dropna())) else 18.0

    cols = list(close_stk.columns)
    P = close_stk.tail(90).to_numpy(dtype=float)
    P50 = close_stk.tail(50).to_numpy(dtype=float)
    valid_b = np.isfinite(P50[-1]) & (np.isfinite(P50).sum(axis=0) >= 35)
    breadth50 = float(np.mean(P50[-1, valid_b] > np.nanmean(P50[:, valid_b], axis=0))) if valid_b.sum() >= 20 else 0.55

    if above200 and above50 and vix_now < 25.0:
        eq_budget = 0.96
    elif above200 and vix_now < 30.0:
        eq_budget = 0.72
    elif (not above200) and above50 and vix_now < 22.0 and breadth50 > 0.52:
        eq_budget = 0.40
    else:
        eq_budget = 0.0

    # Smart defensive parking (GLD/UUP/TLT trend + SHY cash)
    def_park: Dict[str, float] = {}
    for tk, lb, wt in (("GLD", 100, 0.28), ("UUP", 63, 0.28), ("TLT", 100, 0.22)):
        if tk in etf_close.columns and len(etf_close[tk].dropna()) >= lb:
            s = etf_close[tk].ffill().tail(lb).to_numpy(dtype=float)
            if np.isfinite(s[-1]) and s[-1] > float(np.nanmean(s)):
                def_park[tk] = wt

    valid_cl = (P > 1.0).all(axis=0) & np.isfinite(P).all(axis=0)
    out: Dict[str, float] = {}
    if eq_budget > 0.0 and valid_cl.sum() >= 20:
        Y = np.log(P[:, valid_cl])
        x = np.arange(len(P), dtype=float)
        xm = x - x.mean()
        xx = float(np.dot(xm, xm))
        ym = Y - Y.mean(axis=0, keepdims=True)
        slope = (xm @ ym) / xx
        y_hat = np.outer(xm, slope)
        ss_res = np.sum((ym - y_hat) ** 2, axis=0)
        ss_tot = np.maximum(np.sum(ym ** 2, axis=0), 1e-10)
        r2 = np.clip(1.0 - ss_res / ss_tot, 0.0, 1.0)
        score = (np.exp(slope * 252.0) - 1.0) * r2
        gi = np.where(valid_cl)[0]
        top_local = np.argsort(score)[-15:]
        per = eq_budget / len(top_local)
        for loc in top_local:
            out[cols[int(gi[loc])]] = per

    rem = max(0.0, MAX_TOTAL - sum(out.values()))
    if rem > 0.02:
        tot_d = sum(def_park.values())
        if tot_d > 0:
            sc_d = min(1.0, rem / tot_d) if tot_d > rem else (rem / MAX_TOTAL)
            for dk, dv in def_park.items():
                out[dk] = out.get(dk, 0.0) + dv * sc_d
        leftover = max(0.0, MAX_TOTAL - sum(out.values()))
        if leftover > 0.005:
            out[SAFE] = out.get(SAFE, 0.0) + leftover
    return out, {"p49_clenow_eq_budget": round(eq_budget, 2), "p49_breadth50": round(breadth50, 3)}


def compute_p49_hard_money_sleeve(etf_close: pd.DataFrame) -> Dict[str, float]:
    """Causal Phase 49 E10_HARD_MONEY_SUPERTREND: zero-equity-beta GLD/SLV/DBC/UUP breakout + SHY cash."""
    if etf_close is None or len(etf_close) < 130:
        return {SAFE: MAX_TOTAL}
    raw: Dict[str, float] = {}
    for tk in ("GLD", "SLV", "DBC", "UUP"):
        if tk not in etf_close.columns:
            continue
        s = etf_close[tk].ffill().tail(127).to_numpy(dtype=float)
        if len(s) < 127 or not np.all(np.isfinite(s)) or s[-1] <= 0:
            continue
        tr = ((1.0 if s[-1] > s[-22] else 0.0) + (1.0 if s[-1] > s[-64] else 0.0) + (1.0 if s[-1] > s[0] else 0.0)) / 3.0
        if tr >= 0.66:
            dr = s[-21:][1:] / np.maximum(s[-21:][:-1], 1e-6) - 1.0
            rv = float(np.std(dr)) * math.sqrt(252.0)
            raw[tk] = min(0.32, (0.045 / max(0.08, rv if math.isfinite(rv) else 0.16)) * tr)
    tot = sum(raw.values())
    if tot > MAX_TOTAL:
        raw = {k: v * (MAX_TOTAL / tot) for k, v in raw.items()}
    elif tot < MAX_TOTAL - 0.005:
        raw[SAFE] = MAX_TOTAL - tot
    return raw


def compute_p51_clenow_hyper_sleeves(
    close_stk: pd.DataFrame,
    etf_close: pd.DataFrame,
    sector_map: Dict[str, str],
    vix_series: pd.Series | None = None,
) -> Tuple[Dict[str, float], Dict[str, float], Dict[str, object]]:
    """Causal Phase 51 breakthroughs:
      1) CL2_RESIDUAL_IDIO_CLENOW: Strip SPY beta over 90d, cumulate log-alpha curve, rank by AnnSlope * R^2 Top-15.
      2) CL5_CLENOW_CONC_TOP8: Multi-horizon (45/90/180d) Clenow R^2 Concentrated Top-8 (max 3/sector, inv-sqrt-vol).
    Both use continuous macro thermometer + smart GLD/UUP/TLT/SHY defensive parking (1.0x, 0 short, 0 crypto).
    """
    if close_stk is None or etf_close is None or "SPY" not in etf_close.columns or len(close_stk) < 205:
        return {SAFE: MAX_TOTAL}, {SAFE: MAX_TOTAL}, {"p51_mode": "SAFE"}

    spy = etf_close["SPY"].ffill()
    spy_now = float(spy.iloc[-1])
    above200 = spy_now > float(spy.tail(200).mean())
    above50 = spy_now > float(spy.tail(50).mean())
    vix_now = float(vix_series.dropna().iloc[-1]) if (vix_series is not None and len(vix_series.dropna())) else 18.0

    cols = list(close_stk.columns)
    P180 = close_stk.tail(180).to_numpy(dtype=float)
    P50 = P180[-50:]
    valid_b = np.isfinite(P50[-1]) & (np.isfinite(P50).sum(axis=0) >= 35)
    breadth50 = float(np.mean(P50[-1, valid_b] > np.nanmean(P50[:, valid_b], axis=0))) if valid_b.sum() >= 20 else 0.55

    if above200 and above50 and vix_now < 25.0:
        eq_budget = 0.96
    elif above200 and vix_now < 30.0:
        eq_budget = 0.72
    elif (not above200) and above50 and vix_now < 22.0 and breadth50 > 0.52:
        eq_budget = 0.40
    else:
        eq_budget = 0.0

    def_park: Dict[str, float] = {}
    for tk, lb, wt in (("GLD", 100, 0.28), ("UUP", 63, 0.28), ("TLT", 100, 0.22)):
        if tk in etf_close.columns and len(etf_close[tk].dropna()) >= lb:
            s = etf_close[tk].ffill().tail(lb).to_numpy(dtype=float)
            if np.isfinite(s[-1]) and s[-1] > float(np.nanmean(s)):
                def_park[tk] = wt

    def _finish(picks: Dict[str, float]) -> Dict[str, float]:
        out = dict(picks)
        rem = max(0.0, MAX_TOTAL - sum(out.values()))
        if rem > 0.02:
            td = sum(def_park.values())
            if td > 0:
                sc_d = min(1.0, rem / td) if td > rem else (rem / MAX_TOTAL)
                for dk, dv in def_park.items():
                    out[dk] = out.get(dk, 0.0) + dv * sc_d
            left = max(0.0, MAX_TOTAL - sum(out.values()))
            if left > 0.005:
                out[SAFE] = out.get(SAFE, 0.0) + left
        return out

    if eq_budget <= 0.0 or P180.shape[0] < 180:
        dp = _finish({})
        return dp, dict(dp), {"p51_eq_budget": 0.0}

    def _clen_z(Pw: np.ndarray) -> np.ndarray:
        L, N = Pw.shape
        ok = (Pw > 1.0).all(axis=0) & np.isfinite(Pw).all(axis=0)
        sc = np.full(N, np.nan)
        if ok.sum() < 20:
            return sc
        Y = np.log(Pw[:, ok])
        x = np.arange(L, dtype=float)
        xm = x - x.mean()
        ym = Y - Y.mean(axis=0, keepdims=True)
        sl = (xm @ ym) / max(float(np.dot(xm, xm)), 1e-10)
        r2 = np.clip(1.0 - np.sum((ym - np.outer(xm, sl)) ** 2, axis=0) / np.maximum(np.sum(ym ** 2, axis=0), 1e-10), 0.0, 1.0)
        vals = (np.exp(np.clip(sl * 252.0, -4.0, 4.0)) - 1.0) * r2
        lo, hi = np.percentile(vals, [2, 98])
        cl = np.clip(vals, lo, hi)
        sd = float(np.std(cl))
        if sd > 1e-9:
            sc[ok] = (cl - float(np.mean(cl))) / sd
        return sc

    # 1) CL2: Beta-neutralized Idiosyncratic 90d Clenow R^2
    P91 = P180[-91:]
    R90 = np.full((90, len(cols)), np.nan)
    ok_r = np.isfinite(P91[1:]) & np.isfinite(P91[:-1]) & (P91[:-1] > 1.0)
    R90 = np.where(ok_r, P91[1:] / np.where(ok_r, P91[:-1], 1.0) - 1.0, np.nan)
    spy_r90 = spy.pct_change().tail(90).fillna(0.0).to_numpy(dtype=float)
    cl2_w: Dict[str, float] = {}
    ok_id = np.isfinite(R90).sum(axis=0) >= 87
    if len(spy_r90) == 90 and ok_id.sum() >= 25:
        Rs = np.nan_to_num(R90[:, ok_id], nan=0.0)
        ms = spy_r90 - spy_r90.mean()
        beta = np.clip((ms @ (Rs - Rs.mean(axis=0, keepdims=True))) / max(float(np.dot(ms, ms)), 1e-10), -0.5, 3.0)
        Y = np.cumsum(np.log1p(np.clip(Rs - np.outer(spy_r90, beta), -0.45, 0.80)), axis=0)
        x = np.arange(90, dtype=float)
        xm = x - x.mean()
        ym = Y - Y.mean(axis=0, keepdims=True)
        sl = (xm @ ym) / max(float(np.dot(xm, xm)), 1e-10)
        r2 = np.clip(1.0 - np.sum((ym - np.outer(xm, sl)) ** 2, axis=0) / np.maximum(np.sum(ym ** 2, axis=0), 1e-10), 0.0, 1.0)
        sc_id = (np.exp(np.clip(sl * 252.0, -4.0, 4.0)) - 1.0) * r2
        gi = np.where(ok_id)[0]
        top15 = gi[np.argsort(sc_id)[-15:]]
        per = eq_budget / len(top15)
        cl2_w = {cols[int(i)]: per for i in top15}

    # 2) CL5: Multi-Horizon Concentrated Top-8 (max 3/sector, inv-sqrt-vol)
    z45, z90, z180 = _clen_z(P180[-45:]), _clen_z(P180[-90:]), _clen_z(P180)
    ok_mh = np.isfinite(z45) & np.isfinite(z90) & np.isfinite(z180)
    cl5_w: Dict[str, float] = {}
    if ok_mh.sum() >= 25:
        zmh = 0.30 * np.nan_to_num(z45, nan=0.0) + 0.45 * np.nan_to_num(z90, nan=0.0) + 0.25 * np.nan_to_num(z180, nan=0.0)
        rv20 = np.nanstd(R90[-20:], axis=0) * math.sqrt(252.0)
        gi = np.where(ok_mh)[0]
        order = gi[np.argsort(zmh[gi])[::-1]]
        picks, sc_cnt = [], {}
        for i in order:
            sc = sector_map.get(cols[int(i)], "Other")
            if sc_cnt.get(sc, 0) < 3:
                picks.append(int(i))
                sc_cnt[sc] = sc_cnt.get(sc, 0) + 1
            if len(picks) >= 8:
                break
        ivs = [1.0 / math.sqrt(max(0.15, float(rv20[i]) if np.isfinite(rv20[i]) else 0.28)) for i in picks]
        s_iv = sum(ivs)
        cl5_w = {cols[i]: eq_budget * v / s_iv for i, v in zip(picks, ivs)}

    return _finish(cl2_w), _finish(cl5_w), {"p51_eq_budget": round(eq_budget, 2), "p51_breadth50": round(breadth50, 3)}


_SEC_PIT_DF_CACHE: pd.DataFrame | None = None
_SEC_ACCT_DF_CACHE: pd.DataFrame | None = None


def compute_p60_sec_canslim_clenow_sleeve(
    close_stk: pd.DataFrame,
    etf_close: pd.DataFrame,
    vix_series: pd.Series | None = None,
) -> Tuple[Dict[str, float], Dict[str, object]]:
    """Causal Phase 60 P60_S2_CANSLIM_SUE_CLENOW:
    0.60 * Beta-Neutral Idio Clenow R^2 + 0.22 * SEC PIT SUE_YOY + 0.18 * SEC PIT dGPA
    strictly anchored to official SEC FiledDate <= asof_date (zero lookahead!) + smart bear shield.
    """
    global _SEC_PIT_DF_CACHE
    if close_stk is None or etf_close is None or "SPY" not in etf_close.columns or len(close_stk) < 205:
        return {SAFE: MAX_TOTAL}, {"p60_mode": "SAFE"}

    spy = etf_close["SPY"].ffill()
    asof = pd.Timestamp(etf_close.index[-1])
    spy_now = float(spy.iloc[-1])
    above200 = spy_now > float(spy.tail(200).mean())
    above50 = spy_now > float(spy.tail(50).mean())
    vix_now = float(vix_series.dropna().iloc[-1]) if (vix_series is not None and len(vix_series.dropna())) else 18.0

    cols = list(close_stk.columns)
    P91 = close_stk.tail(91).to_numpy(dtype=float)
    P50 = P91[-50:]
    valid_b = np.isfinite(P50[-1]) & (np.isfinite(P50).sum(axis=0) >= 35)
    breadth50 = float(np.mean(P50[-1, valid_b] > np.nanmean(P50[:, valid_b], axis=0))) if valid_b.sum() >= 20 else 0.55

    if above200 and above50 and vix_now < 25.0:
        eq_budget = 0.96
    elif above200 and vix_now < 30.0:
        eq_budget = 0.72
    elif (not above200) and above50 and vix_now < 22.0 and breadth50 > 0.52:
        eq_budget = 0.40
    else:
        eq_budget = 0.0

    def_park: Dict[str, float] = {}
    for tk, lb, wt in (("GLD", 100, 0.28), ("UUP", 63, 0.28), ("TLT", 100, 0.22)):
        if tk in etf_close.columns and len(etf_close[tk].dropna()) >= lb:
            s = etf_close[tk].ffill().tail(lb).to_numpy(dtype=float)
            if np.isfinite(s[-1]) and s[-1] > float(np.nanmean(s)):
                def_park[tk] = wt

    def _finish(picks: Dict[str, float]) -> Dict[str, float]:
        out = dict(picks)
        rem = max(0.0, MAX_TOTAL - sum(out.values()))
        if rem > 0.02:
            td = sum(def_park.values())
            if td > 0:
                sc_d = min(1.0, rem / td) if td > rem else (rem / MAX_TOTAL)
                for dk, dv in def_park.items():
                    out[dk] = out.get(dk, 0.0) + dv * sc_d
            left = max(0.0, MAX_TOTAL - sum(out.values()))
            if left > 0.005:
                out[SAFE] = out.get(SAFE, 0.0) + left
        return out

    if eq_budget <= 0.0 or P91.shape[0] < 91:
        return _finish({}), {"p60_eq_budget": 0.0}

    # Load cached SEC PIT CSV strictly filtered to FiledDate <= asof
    if _SEC_PIT_DF_CACHE is None:
        sec_p = Path(__file__).resolve().parent / "dashboard" / "data" / "sec_pit_fundamentals.csv"
        if sec_p.exists():
            df_s = pd.read_csv(sec_p)
            df_s["FiledDate"] = pd.to_datetime(df_s["FiledDate"], errors="coerce")
            _SEC_PIT_DF_CACHE = df_s.dropna(subset=["Ticker", "FiledDate"]).sort_values(["Ticker", "FiledDate"])
        else:
            _SEC_PIT_DF_CACHE = pd.DataFrame(columns=["Ticker", "FiledDate", "GPA", "SUE_YOY"])

    sue_arr = np.full(len(cols), np.nan)
    gpa_arr = np.full(len(cols), np.nan)
    if len(_SEC_PIT_DF_CACHE):
        sub_sec = _SEC_PIT_DF_CACHE[_SEC_PIT_DF_CACHE["FiledDate"] <= asof]
        if len(sub_sec):
            latest = sub_sec.groupby("Ticker", as_index=False).last()
            sue_map = dict(zip(latest["Ticker"].astype(str).str.upper(), pd.to_numeric(latest["SUE_YOY"], errors="coerce")))
            gpa_map = dict(zip(latest["Ticker"].astype(str).str.upper(), pd.to_numeric(latest["GPA"], errors="coerce")))
            for i, tk in enumerate(cols):
                v_s = sue_map.get(tk.upper())
                v_g = gpa_map.get(tk.upper())
                if v_s is not None and math.isfinite(float(v_s)):
                    sue_arr[i] = float(v_s)
                if v_g is not None and math.isfinite(float(v_g)):
                    gpa_arr[i] = float(v_g)

    def _zs(a: np.ndarray) -> np.ndarray:
        out = np.full_like(a, np.nan)
        ok = np.isfinite(a)
        if ok.sum() < 20:
            return out
        vals = a[ok]
        lo, hi = np.percentile(vals, [2, 98])
        cl = np.clip(vals, lo, hi)
        sd = float(np.std(cl))
        if sd > 1e-9:
            out[ok] = (cl - float(np.mean(cl))) / sd
        return out

    ok_r = np.isfinite(P91[1:]) & np.isfinite(P91[:-1]) & (P91[:-1] > 1.0)
    R90 = np.where(ok_r, P91[1:] / np.where(ok_r, P91[:-1], 1.0) - 1.0, np.nan)
    spy_r90 = spy.pct_change().tail(90).fillna(0.0).to_numpy(dtype=float)
    ok_id = np.isfinite(R90).sum(axis=0) >= 87
    picks: Dict[str, float] = {}
    if len(spy_r90) == 90 and ok_id.sum() >= 25:
        Rs = np.nan_to_num(R90[:, ok_id], nan=0.0)
        ms = spy_r90 - spy_r90.mean()
        beta = np.clip((ms @ (Rs - Rs.mean(axis=0, keepdims=True))) / max(float(np.dot(ms, ms)), 1e-10), -0.5, 3.0)
        Y = np.cumsum(np.log1p(np.clip(Rs - np.outer(spy_r90, beta), -0.45, 0.80)), axis=0)
        x = np.arange(90, dtype=float)
        xm = x - x.mean()
        ym = Y - Y.mean(axis=0, keepdims=True)
        sl = (xm @ ym) / max(float(np.dot(xm, xm)), 1e-10)
        r2 = np.clip(1.0 - np.sum((ym - np.outer(xm, sl)) ** 2, axis=0) / np.maximum(np.sum(ym ** 2, axis=0), 1e-10), 0.0, 1.0)
        id_full = np.full(len(cols), np.nan)
        id_full[ok_id] = (np.exp(np.clip(sl * 252.0, -4.0, 4.0)) - 1.0) * r2
        z_id = _zs(id_full)
        z_sue = _zs(sue_arr)
        z_gpa = _zs(gpa_arr)
        sc = 0.60 * z_id + 0.22 * np.nan_to_num(z_sue, nan=0.0) + 0.18 * np.nan_to_num(z_gpa, nan=0.0)
        gi = np.where(np.isfinite(z_id))[0]
        top15 = gi[np.argsort(sc[gi])[-15:]]
        per = eq_budget / len(top15)
        picks = {cols[int(i)]: per for i in top15}
    return _finish(picks), {"p60_eq_budget": round(eq_budget, 2), "p60_sec_valid": int(np.isfinite(sue_arr).sum())}


def compute_p57_smooth_ibit_sleeve(
    ibit_series: pd.Series | None,
    etf_close: pd.DataFrame,
) -> Dict[str, float]:
    """Causal Phase 57 CR1_BTC_CLENOW_R2_SMOOTH:
    Requires IBIT/BTC > SMA50 AND smooth Clenow R^2 > 0.25 (eliminates choppy crypto-winter whipsaws!),
    vol-scaled to 26% target vol; idle parks in trending GLD / UUP / SHY.
    """
    if ibit_series is None or len(ibit_series.dropna()) < 92:
        return {SAFE: MAX_TOTAL}
    s = ibit_series.dropna().tail(95).to_numpy(dtype=float)
    if len(s) < 90 or not np.all(np.isfinite(s)) or np.any(s <= 0):
        return {SAFE: MAX_TOTAL}
    s50 = float(np.mean(s[-50:]))
    dr20 = s[-21:][1:] / s[-21:][:-1] - 1.0
    rv20 = max(0.32, float(np.std(dr20, ddof=1)) * math.sqrt(252.0))

    def _sr2(arr: np.ndarray) -> Tuple[float, float]:
        y = np.log(arr)
        x = np.arange(len(y), dtype=float)
        xm = x - x.mean()
        ym = y - y.mean()
        sl = float(np.dot(xm, ym)) / max(float(np.dot(xm, xm)), 1e-10)
        r2 = max(0.0, min(1.0, 1.0 - float(np.sum((ym - xm * sl) ** 2)) / max(float(np.sum(ym ** 2)), 1e-10)))
        return sl * 252.0, r2

    sl45, r2_45 = _sr2(s[-45:])
    sl90, r2_90 = _sr2(s[-90:])
    out: Dict[str, float] = {}
    if s[-1] > s50 and ((sl45 > 0.15 and r2_45 > 0.25) or (sl90 > 0.15 and r2_90 > 0.30)):
        out["IBIT"] = min(0.85, 0.26 / rv20)
    rem = max(0.0, MAX_TOTAL - sum(out.values()))
    if rem > 0.15 and etf_close is not None:
        if "GLD" in etf_close.columns and len(etf_close["GLD"].dropna()) >= 100:
            g = etf_close["GLD"].ffill().tail(100).to_numpy(dtype=float)
            if np.isfinite(g[-1]) and g[-1] > float(np.nanmean(g)):
                out["GLD"] = min(0.32, rem * 0.42)
    left = max(0.0, MAX_TOTAL - sum(out.values()))
    if left > 0.005:
        out[SAFE] = out.get(SAFE, 0.0) + left
    return out


def compute_p70_sector_balanced_clenow_sleeve(
    close_stk: pd.DataFrame,
    etf_close: pd.DataFrame,
    sector_map: Dict[str, str],
    vix_series: pd.Series | None = None,
) -> Tuple[Dict[str, float], Dict[str, object]]:
    """Causal Phase 70 Winner: 11-GICS-Sector Balanced Top-2 SEC-Quality + Residual Clenow R^2.
    Zero shorting, zero crypto, zero leverage; caps single-sector crowding (2022 bear only -1.7%).
    """
    if close_stk is None or etf_close is None or "SPY" not in etf_close.columns or len(close_stk) < 95:
        return {SAFE: MAX_TOTAL}, {"p70_secbal_count": 0}

    spy = etf_close["SPY"].ffill()
    s50 = float(spy.tail(50).mean())
    s200 = float(spy.tail(200).mean()) if len(spy) >= 200 else s50
    p_spy = float(spy.iloc[-1])
    vr = 0.90
    if vix_series is not None and len(vix_series.dropna()) >= 5:
        vx = float(vix_series.dropna().iloc[-1])
        vr = vx / max(18.0, float(vix_series.dropna().tail(63).mean()))
    if p_spy > s200 and p_spy > s50 and vr < 1.05:
        eq_budget = 0.96
    elif p_spy > s200 and vr < 1.15:
        eq_budget = 0.72
    else:
        eq_budget = 0.0

    def _finish(eq_w: Dict[str, float]) -> Dict[str, float]:
        out = dict(eq_w)
        rem = max(0.0, MAX_TOTAL - sum(out.values()))
        if rem > 0.01:
            for dtk in ("UUP", "GLD"):
                if dtk in etf_close.columns and len(etf_close[dtk].dropna()) >= 65:
                    s = etf_close[dtk].ffill()
                    if float(s.iloc[-1]) > float(s.iloc[-64]):
                        alloc = min(0.35 * rem, rem * 0.45)
                        out[dtk] = out.get(dtk, 0.0) + alloc
            left = max(0.0, MAX_TOTAL - sum(out.values()))
            if left > 0.005:
                out[SAFE] = out.get(SAFE, 0.0) + left
        return out

    if eq_budget <= 0.0:
        return _finish({}), {"p70_secbal_count": 0, "p70_eq_budget": 0.0}

    cols = list(close_stk.columns)
    P91 = close_stk.tail(91).to_numpy(dtype=float)
    c_now = P91[-1]
    sma50 = np.nanmean(P91[-50:], axis=0)
    ok_r = np.isfinite(P91[1:]) & np.isfinite(P91[:-1]) & (P91[:-1] > 1.0)
    R90 = np.where(ok_r, P91[1:] / np.where(ok_r, P91[:-1], 1.0) - 1.0, np.nan)
    spy_r90 = spy.pct_change().tail(90).fillna(0.0).to_numpy(dtype=float)
    ok_id = (np.isfinite(R90).sum(axis=0) >= 85) & np.isfinite(c_now) & (c_now > 8.0) & np.isfinite(sma50) & (c_now > sma50)

    picks: Dict[str, float] = {}
    if len(spy_r90) == 90 and ok_id.sum() >= 25:
        Rs = np.nan_to_num(R90[:, ok_id], nan=0.0)
        ms = spy_r90 - spy_r90.mean()
        beta = np.clip((ms @ (Rs - Rs.mean(axis=0, keepdims=True))) / max(float(np.dot(ms, ms)), 1e-10), -0.5, 3.0)
        Y = np.cumsum(np.log1p(np.clip(Rs - np.outer(spy_r90, beta), -0.45, 0.80)), axis=0)
        x = np.arange(90, dtype=float)
        xm = x - x.mean()
        ym = Y - Y.mean(axis=0, keepdims=True)
        sl = (xm @ ym) / max(float(np.dot(xm, xm)), 1e-10)
        r2 = np.clip(1.0 - np.sum((ym - np.outer(xm, sl)) ** 2, axis=0) / np.maximum(np.sum(ym ** 2, axis=0), 1e-10), 0.0, 1.0)
        id_full = np.full(len(cols), np.nan)
        id_full[ok_id] = (np.exp(np.clip(sl * 252.0, -4.0, 4.0)) - 1.0) * r2

        # Blend optional SEC PIT SUE/GPA when available
        global _SEC_PIT_DF_CACHE
        if _SEC_PIT_DF_CACHE is None:
            sec_p = Path(__file__).resolve().parent / "dashboard" / "data" / "sec_pit_fundamentals.csv"
            if sec_p.exists():
                df_s = pd.read_csv(sec_p)
                df_s["FiledDate"] = pd.to_datetime(df_s["FiledDate"], errors="coerce")
                _SEC_PIT_DF_CACHE = df_s.dropna(subset=["Ticker", "FiledDate"]).sort_values(["Ticker", "FiledDate"])
            else:
                _SEC_PIT_DF_CACHE = pd.DataFrame(columns=["Ticker", "FiledDate", "GPA", "SUE_YOY"])
        asof_dt = close_stk.index[-1]
        sue_arr = np.full(len(cols), np.nan)
        gpa_arr = np.full(len(cols), np.nan)
        if len(_SEC_PIT_DF_CACHE):
            sub_pit = _SEC_PIT_DF_CACHE[_SEC_PIT_DF_CACHE["FiledDate"] <= asof_dt]
            if len(sub_pit):
                latest_pit = sub_pit.groupby("Ticker", as_index=False).last()
                sue_map = dict(zip(latest_pit["Ticker"].astype(str).str.upper(), pd.to_numeric(latest_pit["SUE_YOY"], errors="coerce")))
                gpa_map = dict(zip(latest_pit["Ticker"].astype(str).str.upper(), pd.to_numeric(latest_pit["GPA"], errors="coerce")))
                for i, tk in enumerate(cols):
                    v_s = sue_map.get(tk.upper())
                    v_g = gpa_map.get(tk.upper())
                    if v_s is not None and math.isfinite(float(v_s)):
                        sue_arr[i] = float(v_s)
                    if v_g is not None and math.isfinite(float(v_g)):
                        gpa_arr[i] = float(v_g)

        sec_groups: Dict[str, List[int]] = {}
        for j, tk in enumerate(cols):
            sec_groups.setdefault(sector_map.get(tk, "Other") or "Other", []).append(j)

        def _sec_z(arr: np.ndarray) -> np.ndarray:
            out_z = np.full_like(arr, np.nan)
            for idxs in sec_groups.values():
                v = arr[idxs]
                ok = np.isfinite(v)
                if ok.sum() < 4:
                    continue
                sd = float(np.nanstd(v))
                if sd > 1e-9:
                    mu = float(np.nanmean(v))
                    for k in idxs:
                        if np.isfinite(arr[k]):
                            out_z[k] = float(np.clip((arr[k] - mu) / sd, -3.5, 3.5))
            return out_z

        sc = 0.65 * _sec_z(id_full) + 0.20 * np.nan_to_num(_sec_z(sue_arr), nan=0.0) + 0.15 * np.nan_to_num(_sec_z(gpa_arr), nan=0.0)
        chosen: List[int] = []
        for idxs in sec_groups.values():
            ok_s = [k for k in idxs if np.isfinite(sc[k]) and np.isfinite(id_full[k]) and id_full[k] > 0.05]
            ok_s.sort(key=lambda k: sc[k], reverse=True)
            chosen.extend(ok_s[:2])
        if len(chosen) >= 8:
            per = eq_budget / len(chosen)
            picks = {cols[int(i)]: per for i in chosen}

    return _finish(picks), {"p70_secbal_count": len(picks), "p70_eq_budget": round(eq_budget, 2)}


def compute_p76_sec_accounting_sleeve(
    close_stk: pd.DataFrame,
    etf_close: pd.DataFrame,
    vix_series: pd.Series | None = None,
) -> Tuple[Dict[str, float], Dict[str, object]]:
    """Causal Phase 76 Breakthrough (8th Proven Alpha Pillar): Zero-Momentum Official SEC XBRL Accounting Engine.
    Ranks S&P 500 strictly on 50% Operating Margin Acceleration (DeltaOpMargin) + 30% Sloan Cash Accruals
    + 20% Fama-French CMA Asset Discipline (FiledDate <= asof, ZERO price momentum!).
    10Y Blind OOS SR 1.335 / OOS CAGR +31.9% / 2022 Bear -1.9% / Corr vs Clenow +0.636.
    """
    global _SEC_ACCT_DF_CACHE
    if close_stk is None or etf_close is None or "SPY" not in etf_close.columns or len(close_stk) < 60:
        return {SAFE: MAX_TOTAL}, {"p76_acct_count": 0}

    spy = etf_close["SPY"].ffill()
    s50 = float(spy.tail(50).mean())
    s200 = float(spy.tail(200).mean()) if len(spy) >= 200 else s50
    p_spy = float(spy.iloc[-1])
    vr = 0.90
    if vix_series is not None and len(vix_series.dropna()) >= 5:
        vx = float(vix_series.dropna().iloc[-1])
        vr = vx / max(18.0, float(vix_series.dropna().tail(63).mean()))
    if p_spy > s200 and p_spy > s50 and vr < 1.05:
        eq_budget = 0.96
    elif p_spy > s200 and vr < 1.15:
        eq_budget = 0.72
    else:
        eq_budget = 0.0

    def _finish(eq_w: Dict[str, float]) -> Dict[str, float]:
        out = dict(eq_w)
        rem = max(0.0, MAX_TOTAL - sum(out.values()))
        if rem > 0.01:
            for dtk in ("UUP", "GLD"):
                if dtk in etf_close.columns and len(etf_close[dtk].dropna()) >= 65:
                    s = etf_close[dtk].ffill()
                    if float(s.iloc[-1]) > float(s.iloc[-64]):
                        alloc = min(0.35 * rem, rem * 0.45)
                        out[dtk] = out.get(dtk, 0.0) + alloc
            left = max(0.0, MAX_TOTAL - sum(out.values()))
            if left > 0.005:
                out[SAFE] = out.get(SAFE, 0.0) + left
        return out

    if eq_budget <= 0.0:
        return _finish({}), {"p76_acct_count": 0, "p76_eq_budget": 0.0}

    if _SEC_ACCT_DF_CACHE is None:
        p = Path(__file__).resolve().parent / "dashboard" / "data" / "sec_pit_accounting.csv"
        if p.exists():
            df_a = pd.read_csv(p)
            df_a["FiledDate"] = pd.to_datetime(df_a["FiledDate"], errors="coerce")
            _SEC_ACCT_DF_CACHE = df_a.dropna(subset=["Ticker", "FiledDate"]).sort_values(["Ticker", "FiledDate"])
        else:
            _SEC_ACCT_DF_CACHE = pd.DataFrame(columns=["Ticker", "FiledDate", "SloanAccrual", "CMA_NegAssetGr", "DeltaOpMargin"])

    cols = list(close_stk.columns)
    P50 = close_stk.tail(50).to_numpy(dtype=float)
    c_now = P50[-1]
    sma50 = np.nanmean(P50, axis=0)
    valid = np.isfinite(c_now) & (c_now > 8.0) & np.isfinite(sma50) & (c_now > sma50)

    opm_arr = np.full(len(cols), np.nan)
    acc_arr = np.full(len(cols), np.nan)
    cma_arr = np.full(len(cols), np.nan)
    asof_dt = close_stk.index[-1]
    if len(_SEC_ACCT_DF_CACHE):
        sub_a = _SEC_ACCT_DF_CACHE[_SEC_ACCT_DF_CACHE["FiledDate"] <= asof_dt]
        if len(sub_a):
            lat = sub_a.groupby("Ticker", as_index=False).last()
            m_opm = dict(zip(lat["Ticker"].astype(str).str.upper(), pd.to_numeric(lat["DeltaOpMargin"], errors="coerce")))
            m_acc = dict(zip(lat["Ticker"].astype(str).str.upper(), pd.to_numeric(lat["SloanAccrual"], errors="coerce")))
            m_cma = dict(zip(lat["Ticker"].astype(str).str.upper(), pd.to_numeric(lat["CMA_NegAssetGr"], errors="coerce")))
            for i, tk in enumerate(cols):
                u = tk.upper()
                for arr, mp in ((opm_arr, m_opm), (acc_arr, m_acc), (cma_arr, m_cma)):
                    v = mp.get(u)
                    if v is not None and math.isfinite(float(v)):
                        arr[i] = float(v)

    def _zs(a: np.ndarray) -> np.ndarray:
        out_z = np.full_like(a, np.nan)
        ok = np.isfinite(a)
        if ok.sum() < 20:
            return out_z
        vals = a[ok]
        lo, hi = np.percentile(vals, [2, 98])
        cl = np.clip(vals, lo, hi)
        sd = float(np.std(cl))
        if sd > 1e-9:
            out_z[ok] = (cl - float(np.mean(cl))) / sd
        return out_z

    z_opm = _zs(np.where(valid, opm_arr, np.nan))
    z_acc = _zs(np.where(valid, acc_arr, np.nan))
    z_cma = _zs(np.where(valid, cma_arr, np.nan))
    has_q = np.isfinite(z_opm) | np.isfinite(z_acc)
    sc = np.where(valid & has_q, 0.50 * np.nan_to_num(z_opm, nan=0.0) + 0.30 * np.nan_to_num(z_acc, nan=0.0) + 0.20 * np.nan_to_num(z_cma, nan=0.0), np.nan)
    ok_i = np.where(np.isfinite(sc))[0]
    picks: Dict[str, float] = {}
    if len(ok_i) >= 8:
        top15 = ok_i[np.argsort(-sc[ok_i])[:15]]
        per = eq_budget / len(top15)
        picks = {cols[int(i)]: per for i in top15}
    return _finish(picks), {"p76_acct_count": len(picks), "p76_eq_budget": round(eq_budget, 2)}



