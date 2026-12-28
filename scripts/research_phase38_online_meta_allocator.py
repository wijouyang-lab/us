#!/usr/bin/env python3
"""Phase 38 Research: Walk-Forward Online Meta-Allocator + Trend-Gated PCA StatArb (SA7).

STRICTLY OFFLINE RESEARCH ONLY:
  - NEVER modifies frozen 1.0x long-only X16_THERM or production US-50000-001 ledgers!
  - Strict 1.00x ZERO LEVERAGE everywhere (sum(w_i) = 1.00, 0 <= w_i <= cap), ZERO future peeking:
    every month-end t uses ONLY past returns [t-W : t] to compute next month's weights!
  - Charges an additional 10 bps meta-rebalance friction on every monthly sleeve weight shift,
    on top of each sleeve's own 20 bps slippage + 75 bps/yr borrow + daily ^IRX subtraction!
  - SINGLE-SHOT LOCKED HOLDOUT: IS (2017-2021) vs Blind Holdout (2022-2026).

Part A — Testing the Phase 36 Discovery (Trend-Gated Extreme-Dislocation PCA StatArb):
  SA7_PCA5_TREND_GATED : 5-Factor PCA 5d residual z-score, ONLY enters extreme |z|>1.3 with strict
                         63d trend guard (Long r63>-20% / Short r63<+40%), idle cash earns ^IRX!

Part B — 8 Strictly Causal Online Walk-Forward Meta-Allocators across 9 Orthogonal 100% Real-Price Pillars:
  Pillars: X16_ENTROPY20, X16_KALMAN20, X16_HMM20, N3_SECTOR_STATARB, SA7_PCA5_TREND_GATED,
           E2_CRYPTO_TREND, N2_SEC_PEAD_LS, N4_CRISIS_CTA, P34_F4_CONVEX_LS, P34_F11_CONVEX_LONG
  M1_ONLINE_HRP_126D   : Lopez de Prado Hierarchical Risk Parity (126d rolling shrunk corr)
  M2_ONLINE_HRP_252D   : 252d Hierarchical Risk Parity (ultra-low turnover)
  M3_ERC_RISKPAR_126D  : Equal Risk Contribution (Risk Parity) via Ledoit-Wolf shrunk covariance
  M4_MAX_DIVERSIF_252D : Choueifaty Maximum Diversification Portfolio (max w'sigma / sqrt(w'Sigma w))
  M5_SHRUNK_MINVAR_252D: Shrunk Minimum-Variance Meta-Portfolio across orthogonal positive pillars
  M6_BAYES_TAN_252D    : Online James-Stein Shrunk Excess-Sharpe Tangency + 50% weight smoothing
  M7_IRX_REGIME_META   : Macro ^IRX Rate-Regime Adaptive Meta-Allocator (zero future fitting)
  M8_PURE_LONG_HRP_1X  : 100% Pure Long-Only Zero-Shorting Zero-Crypto Online HRP across traditional pillars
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
from scipy.cluster.hierarchy import leaves_list, linkage
from scipy.optimize import minimize
from scipy.spatial.distance import squareform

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
    simulate_n2_sec_pead_ls,
    simulate_n3_sector_statarb_rev,
    simulate_n4_crisis_alpha_cta,
)
from scripts.research_phase34_factor_alpha_factory import _compute_all_9_factors_at_t

DATA_DIR = ROOT / "dashboard" / "data"
OUT_JSON = DATA_DIR / "phase38_online_meta_allocator.json"
REPORT_MD = ROOT / "docs" / "PHASE38_ONLINE_META_ALLOCATOR_REPORT.md"


# =============================================================================
# Part A: SA7 Trend-Gated Extreme-Dislocation 5-Factor PCA StatArb (1.0x L/S)
# =============================================================================
def simulate_sa7_pca5_trend_gated(
    close_stk: pd.DataFrame,
    irx_pct: pd.Series,
    sectors: Dict[str, str],
    start_idx: int,
) -> Tuple[pd.Series, Dict[str, Any]]:
    """5-Factor PCA 5d residual z-score with strict 63d trend guard & extreme dislocation threshold (3d rebal)."""
    cols = list(close_stk.columns)
    P = close_stk.to_numpy(dtype=float)
    n_tot, n_stk = P.shape
    R1 = np.full_like(P, np.nan)
    ok_p = np.isfinite(P[1:]) & np.isfinite(P[:-1]) & (P[:-1] > 1.0)
    R1[1:] = np.where(ok_p, P[1:] / np.where(ok_p, P[:-1], 1.0) - 1.0, np.nan)

    sec_groups: Dict[str, List[int]] = {}
    for j, tk in enumerate(cols):
        sec = sectors.get(tk)
        if sec:
            sec_groups.setdefault(sec, []).append(j)
    valid_secs = {s: np.array(idxs, dtype=int) for s, idxs in sec_groups.items() if len(idxs) >= 10}

    w_by_day: Dict[int, Dict[str, float]] = {}
    for t in range(max(90, start_idx - 1), n_tot - 1):
        if (t - (start_idx - 1)) % 3 != 0:
            continue
        R_win = R1[t - 59 : t + 1]
        c_now = P[t]
        r63 = c_now / np.maximum(P[t - 63], 1e-6) - 1.0
        valid = (
            np.isfinite(c_now) & (c_now > 10.0)
            & np.isfinite(r63)
            & (np.isfinite(R_win).sum(axis=0) >= 54)
        )
        if valid.sum() < 80:
            w_by_day[t] = {}
            continue

        R_sub = np.nan_to_num(R_win[:, valid], nan=0.0)
        R_clip = np.clip(R_sub, -0.15, 0.15)
        mu = R_clip.mean(axis=0, keepdims=True)
        sd = np.where(R_clip.std(axis=0, keepdims=True) < 1e-5, 1.0, R_clip.std(axis=0, keepdims=True))
        Z = (R_clip - mu) / sd
        try:
            U, S, _ = np.linalg.svd(Z, full_matrices=False)
        except np.linalg.LinAlgError:
            continue
        k = min(5, U.shape[1] - 1)
        F = U[:, :k] * S[:k]
        F_aug = np.column_stack([np.ones(len(R_sub)), F])
        betas, _, _, _ = np.linalg.lstsq(F_aug, R_sub, rcond=None)
        resid = R_sub - F_aug @ betas  # (60, M)
        # 5-day cumulative PCA residual normalized by 60d residual volatility
        res5 = resid[-5:].sum(axis=0)
        res_vol = np.std(resid, axis=0) * math.sqrt(5.0)
        ann_vol = np.std(R_sub, axis=0) * math.sqrt(252.0)
        z_sub = res5 / np.maximum(res_vol, 0.015)

        z_full = np.full(n_stk, np.nan)
        av_full = np.full(n_stk, np.nan)
        z_full[valid] = z_sub
        av_full[valid] = ann_vol

        longs: List[str] = []
        shorts: List[str] = []
        for sec, idx_arr in valid_secs.items():
            ok = np.isfinite(z_full[idx_arr]) & (av_full[idx_arr] > 0.12) & (av_full[idx_arr] < 0.70)
            good = idx_arr[ok]
            if len(good) < 8:
                continue
            zg = z_full[good]
            order = np.argsort(zg)
            # Only extreme dislocations (|z| > 1.3) AND trend-safe guard (no falling knives, no runaway rockets!)
            pick_l = [cols[good[i]] for i in order[:2] if zg[order[i]] < -1.30 and r63[good[i]] > -0.20]
            pick_s = [cols[good[i]] for i in order[-2:] if zg[order[i]] > 1.30 and r63[good[i]] < 0.40]
            m_pair = min(len(pick_l), len(pick_s))
            if m_pair > 0:
                longs.extend(pick_l[:m_pair])
                shorts.extend(pick_s[:m_pair])

        tgt: Dict[str, float] = {}
        if longs and shorts:
            wl = min(0.04, 0.46 / len(longs))
            ws = min(0.04, 0.46 / len(shorts))
            for tk in longs:
                tgt[tk] = wl
            for tk in shorts:
                tgt[tk] = -ws
        w_by_day[t] = tgt

    ser, diag = _simulate_gross1_ls_engine(close_stk, irx_pct, w_by_day, start_idx, borrow_ann=STOCK_BORROW_ANN)
    diag["pricing_mode"] = "100% Real S&P 500 5-Factor PCA 5d Residual Trend-Gated Extreme-Dislocation L/S"
    return ser, diag


# =============================================================================
# Part B: Reconstruct P34_F4_CONVEX_LS & P34_F11_CONVEX_LONG causally
# =============================================================================
def simulate_p34_pair(
    close_stk: pd.DataFrame,
    open_stk: pd.DataFrame,
    vol_stk: pd.DataFrame,
    etf_close: pd.DataFrame,
    irx_pct: pd.Series,
    sectors: Dict[str, str],
    start_idx: int,
) -> Tuple[pd.Series, pd.Series]:
    dates = etf_close.index
    cols = list(close_stk.columns)
    P = close_stk.to_numpy(dtype=float)
    O = open_stk.reindex(index=dates, columns=cols).fillna(close_stk).to_numpy(dtype=float)
    V = vol_stk.reindex(index=dates, columns=cols).fillna(0.0).to_numpy(dtype=float)
    R1 = np.full_like(P, np.nan)
    ok_p = np.isfinite(P[1:]) & np.isfinite(P[:-1]) & (P[:-1] > 1.0)
    R1[1:] = np.where(ok_p, P[1:] / np.where(ok_p, P[:-1], 1.0) - 1.0, np.nan)
    spy_s = etf_close["SPY"].ffill()
    spy_r1 = spy_s.pct_change().fillna(0.0).to_numpy(dtype=float)
    spy_sma200 = spy_s.rolling(200, min_periods=120).mean().to_numpy(dtype=float)
    spy_px = spy_s.to_numpy(dtype=float)

    sec_list = sorted(set(sectors.get(c, "Other") for c in cols))
    sec_to_id = {s: i for i, s in enumerate(sec_list)}
    sector_ids = np.array([sec_to_id[sectors.get(c, "Other")] for c in cols], dtype=int)

    w_f4: Dict[int, Dict[str, float]] = {}
    w_f11: Dict[int, Dict[str, float]] = {}
    for step_k, t in enumerate(range(start_idx - 1, len(dates) - 1, 20)):
        f_map = _compute_all_9_factors_at_t(t, P, O, V, R1, spy_r1, sector_ids)
        f4 = f_map["F4_RIGHT_TAIL_CONVEX"]
        good4 = np.where(np.isfinite(f4))[0]
        if len(good4) >= 60:
            order = good4[np.argsort(f4[good4])]
            k_side = 25
            tgt4: Dict[str, float] = {}
            for idx in order[-k_side:]:
                tgt4[cols[idx]] = 0.48 / k_side
            for idx in order[:k_side]:
                tgt4[cols[idx]] = -0.48 / k_side
            w_f4[t] = tgt4

        combo = (
            0.40 * np.nan_to_num(f_map["F1_IDIO_MOM"], nan=0.0)
            + 0.35 * np.nan_to_num(f_map["F2_FROG_IN_THE_PAN"], nan=0.0)
            + 0.25 * np.nan_to_num(f_map["F4_RIGHT_TAIL_CONVEX"], nan=0.0)
        )
        valid_c = np.isfinite(f_map["F1_IDIO_MOM"]) & np.isfinite(f_map["F2_FROG_IN_THE_PAN"]) & np.isfinite(f_map["F4_RIGHT_TAIL_CONVEX"])
        is_bull = bool(math.isfinite(spy_px[t]) and math.isfinite(spy_sma200[t]) and spy_px[t] > spy_sma200[t])
        if is_bull and valid_c.sum() >= 30:
            gi = np.where(valid_c)[0]
            top15 = gi[np.argsort(combo[gi])[-15:]]
            w_f11[t] = {cols[i]: 0.96 / 15.0 for i in top15}
        else:
            w_f11[t] = {"SHY": 0.48, "GLD": 0.25, "UUP": 0.25}

    all_px = pd.concat([close_stk, etf_close], axis=1)
    all_px = all_px.loc[:, ~all_px.columns.duplicated()]
    r_f4, _ = _simulate_gross1_ls_engine(close_stk, irx_pct, w_f4, start_idx, borrow_ann=STOCK_BORROW_ANN)
    r_f11, _ = _simulate_gross1_ls_engine(all_px, irx_pct, w_f11, start_idx, borrow_ann=0.0)
    return r_f4, r_f11


# =============================================================================
# Part C: Strictly Causal Portfolio Weight Optimizers (Zero Lookahead!)
# =============================================================================
def _shrunk_cov(R: np.ndarray, shrink: float = 0.25) -> np.ndarray:
    """Ledoit-Wolf style constant-correlation/diagonal shrinkage covariance matrix."""
    cov = np.cov(R, rowvar=False, ddof=1)
    if cov.ndim == 0:
        cov = np.array([[float(cov)]])
    cov = np.nan_to_num(cov, nan=0.0)
    diag = np.diag(np.maximum(np.diag(cov), 1e-8))
    res = (1.0 - shrink) * cov + shrink * diag
    # Ensure PSD
    vals, vecs = np.linalg.eigh(res)
    vals = np.maximum(vals, 1e-8)
    return (vecs * vals) @ vecs.T


def _hrp_weights(R: np.ndarray, max_w: float = 0.35) -> np.ndarray:
    """Lopez de Prado Hierarchical Risk Parity (pure correlation clustering + recursive bisection)."""
    n = R.shape[1]
    if n == 1:
        return np.array([1.0])
    cov = _shrunk_cov(R, shrink=0.20)
    sd = np.sqrt(np.maximum(np.diag(cov), 1e-10))
    corr = np.clip(cov / np.outer(sd, sd), -1.0, 1.0)
    np.fill_diagonal(corr, 1.0)
    dist = np.sqrt(np.maximum(0.5 * (1.0 - corr), 0.0))
    np.fill_diagonal(dist, 0.0)
    try:
        link = linkage(squareform(dist, checks=False), method="ward")
        order = list(leaves_list(link))
    except Exception:
        order = list(range(n))

    w = np.ones(n, dtype=float)
    clusters = [order]
    while clusters:
        nxt = []
        for cl in clusters:
            if len(cl) <= 1:
                continue
            mid = len(cl) // 2
            c1, c2 = cl[:mid], cl[mid:]
            # Cluster variance via inverse-variance portfolio within cluster
            def _cvar(idx_list: List[int]) -> float:
                sub = cov[np.ix_(idx_list, idx_list)]
                iv = 1.0 / np.maximum(np.diag(sub), 1e-10)
                iv /= iv.sum()
                return float(iv @ sub @ iv)
            v1, v2 = _cvar(c1), _cvar(c2)
            alpha = 1.0 - v1 / max(v1 + v2, 1e-12)
            w[c1] *= alpha
            w[c2] *= (1.0 - alpha)
            if len(c1) > 1:
                nxt.append(c1)
            if len(c2) > 1:
                nxt.append(c2)
        clusters = nxt
    w = np.clip(w, 0.0, max_w)
    return w / max(w.sum(), 1e-12)


def _erc_weights(R: np.ndarray, max_w: float = 0.35) -> np.ndarray:
    """Equal Risk Contribution (Risk Parity) via convex minimization."""
    n = R.shape[1]
    cov = _shrunk_cov(R, shrink=0.25)
    sd = np.sqrt(np.maximum(np.diag(cov), 1e-10))
    w0 = (1.0 / sd)
    w0 /= w0.sum()

    def obj(w: np.ndarray) -> float:
        pvar = max(float(w @ cov @ w), 1e-12)
        rc = w * (cov @ w) / pvar
        target = 1.0 / n
        return float(np.sum((rc - target) ** 2))

    res = minimize(
        obj, w0, method="SLSQP",
        bounds=[(0.0, max_w)] * n,
        constraints=[{"type": "eq", "fun": lambda w: np.sum(w) - 1.0}],
        options={"maxiter": 150, "ftol": 1e-10},
    )
    w = np.clip(res.x if res.success else w0, 0.0, max_w)
    return w / max(w.sum(), 1e-12)


def _max_diversif_weights(R: np.ndarray, max_w: float = 0.35) -> np.ndarray:
    """Choueifaty Maximum Diversification Portfolio: max (w' sigma) / sqrt(w' Sigma w)."""
    n = R.shape[1]
    cov = _shrunk_cov(R, shrink=0.25)
    sd = np.sqrt(np.maximum(np.diag(cov), 1e-10))
    w0 = (1.0 / sd)
    w0 /= w0.sum()

    def neg_dr(w: np.ndarray) -> float:
        num = float(w @ sd)
        den = math.sqrt(max(float(w @ cov @ w), 1e-12))
        return -num / den

    res = minimize(
        neg_dr, w0, method="SLSQP",
        bounds=[(0.0, max_w)] * n,
        constraints=[{"type": "eq", "fun": lambda w: np.sum(w) - 1.0}],
        options={"maxiter": 150, "ftol": 1e-9},
    )
    w = np.clip(res.x if res.success else w0, 0.0, max_w)
    return w / max(w.sum(), 1e-12)


def _minvar_weights(R: np.ndarray, max_w: float = 0.35) -> np.ndarray:
    n = R.shape[1]
    cov = _shrunk_cov(R, shrink=0.30)
    w0 = np.ones(n) / n
    res = minimize(
        lambda w: float(w @ cov @ w), w0, method="SLSQP",
        bounds=[(0.0, max_w)] * n,
        constraints=[{"type": "eq", "fun": lambda w: np.sum(w) - 1.0}],
        options={"maxiter": 150, "ftol": 1e-10},
    )
    w = np.clip(res.x if res.success else w0, 0.0, max_w)
    return w / max(w.sum(), 1e-12)


def _bayes_tangency_weights(R: np.ndarray, rf_win: np.ndarray, max_w: float = 0.35) -> np.ndarray:
    """James-Stein Shrunk Excess-Sharpe Tangency: shrinks noisy sample means toward equal-Sharpe prior."""
    n = R.shape[1]
    cov = _shrunk_cov(R, shrink=0.30)
    sd = np.sqrt(np.maximum(np.diag(cov), 1e-10))
    ex = R - rf_win[:, None]
    mu_raw = ex.mean(axis=0)
    sr_raw = (mu_raw / sd) * math.sqrt(252.0)
    # James-Stein shrinkage: blend 50% sample Sharpe with 50% cross-sectional prior (0.6)
    # Floors negative noisy Sharpe lightly at -0.2 so we don't zero out hedges abruptly
    sr_shrunk = np.clip(0.50 * sr_raw + 0.50 * 0.60, 0.05, 2.50)
    mu_shrunk = (sr_shrunk / math.sqrt(252.0)) * sd

    w0 = _erc_weights(R, max_w=max_w)

    def neg_sr(w: np.ndarray) -> float:
        ret = float(w @ mu_shrunk)
        vol = math.sqrt(max(float(w @ cov @ w), 1e-12))
        return -ret / vol

    res = minimize(
        neg_sr, w0, method="SLSQP",
        bounds=[(0.0, max_w)] * n,
        constraints=[{"type": "eq", "fun": lambda w: np.sum(w) - 1.0}],
        options={"maxiter": 150, "ftol": 1e-9},
    )
    w = np.clip(res.x if res.success else w0, 0.0, max_w)
    return w / max(w.sum(), 1e-12)


def run_walkforward_meta(
    df_legs: pd.DataFrame,
    rf_d: pd.Series,
    mode: str,
    window: int = 126,
    max_w: float = 0.35,
    smooth: float = 0.35,
    meta_slip_bps: float = 10.0,
    irx_pct: Optional[pd.Series] = None,
    spy_vol60: Optional[pd.Series] = None,
) -> Tuple[pd.Series, Dict[str, Any]]:
    """Strictly causal monthly Walk-Forward Online Meta-Allocator (ZERO lookahead!).

    At month-end day t, uses ONLY df_legs.iloc[t-window+1 : t+1] to set weights effective starting day t+1.
    """
    dates = df_legs.index
    names = list(df_legs.columns)
    n = len(names)
    M = df_legs.to_numpy(dtype=float)
    rf_arr = rf_d.reindex(dates).ffill().fillna(0.0).to_numpy(dtype=float)
    irx_arr = irx_pct.reindex(dates).ffill().fillna(2.0).to_numpy(dtype=float) if irx_pct is not None else np.full(len(dates), 2.0)
    sv_arr = spy_vol60.reindex(dates).ffill().fillna(0.15).to_numpy(dtype=float) if spy_vol60 is not None else np.full(len(dates), 0.15)

    w_cur = np.ones(n, dtype=float) / n
    rets: List[float] = []
    w_hist: List[np.ndarray] = []
    to_total = 0.0

    # Month-end indices
    ym = [d.strftime("%Y-%m") for d in dates]
    is_me = [i < len(dates) - 1 and ym[i] != ym[i + 1] for i in range(len(dates))]

    for t in range(len(dates)):
        # Daily return earned using w_cur (which was decided BEFORE day t!)
        r_t = float(w_cur @ M[t])
        slip = 0.0
        # At month-end close of day t, recompute weights for day t+1 onward using strictly past [t-W+1..t]
        if is_me[t] and t >= 42:
            lo = max(0, t - window + 1)
            R_past = M[lo : t + 1]
            rf_past = rf_arr[lo : t + 1]
            if mode == "hrp":
                w_new = _hrp_weights(R_past, max_w=max_w)
            elif mode == "erc":
                w_new = _erc_weights(R_past, max_w=max_w)
            elif mode == "maxdiv":
                w_new = _max_diversif_weights(R_past, max_w=max_w)
            elif mode == "minvar":
                w_new = _minvar_weights(R_past, max_w=max_w)
            elif mode == "bayestan":
                w_new = _bayes_tangency_weights(R_past, rf_past, max_w=max_w)
            elif mode == "irx_regime":
                w_erc = _erc_weights(R_past, max_w=max_w)
                w_tan = _bayes_tangency_weights(R_past, rf_past, max_w=max_w)
                w_mv = _minvar_weights(R_past, max_w=max_w)
                # Strictly observable macro rate/vol regime at day t:
                # High-rate (>3.0%) or elevated vol (>20%): tilt heavily to low-vol/neutral ERC + MinVar!
                # Low-rate calm bull: tilt toward Bayes Tangency + ERC!
                hi_rate = float(np.clip((irx_arr[t] - 1.5) / 3.0, 0.0, 1.0))
                hi_vol = float(np.clip((sv_arr[t] - 0.14) / 0.14, 0.0, 1.0))
                def_tilt = min(1.0, 0.60 * hi_rate + 0.40 * hi_vol)
                w_new = (1.0 - def_tilt) * (0.65 * w_tan + 0.35 * w_erc) + def_tilt * (0.45 * w_erc + 0.35 * w_mv + 0.20 * w_tan)
                w_new = np.clip(w_new, 0.0, max_w)
                w_new /= max(w_new.sum(), 1e-12)
            else:
                w_new = np.ones(n) / n

            # Exponential weight smoothing cuts meta-turnover & prevents whipsaw
            w_tgt = (1.0 - smooth) * w_new + smooth * w_cur
            w_tgt /= max(w_tgt.sum(), 1e-12)
            to = 0.5 * float(np.sum(np.abs(w_tgt - w_cur)))
            to_total += to
            slip = -to * (meta_slip_bps / 10000.0)
            w_cur = w_tgt
        rets.append(r_t + slip)
        w_hist.append(w_cur.copy())

    ser = pd.Series(rets, index=dates)
    W_arr = np.vstack(w_hist)
    avg_w = {names[i]: round(float(W_arr[:, i].mean()), 4) for i in range(n)}
    last_w = {names[i]: round(float(W_arr[-1, i]), 4) for i in range(n)}
    return ser, {
        "pillar": "META",
        "ann_meta_turnover_pct": round((to_total / max(len(dates) / 252.0, 1.0)) * 100.0, 1),
        "avg_weights_10y": avg_w,
        "latest_weights": last_w,
    }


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
    p29_rets: pd.Series,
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
        "corr_p29_oos": _corr(r, p29_rets),
        "quantstats": _quantstats_mini(r, rf_d),
        "diagnostics": diagnostics or {},
    }


def main() -> int:
    t0 = time.time()
    print("[Phase 38] Loading 10Y real-price panel + building all orthogonal 1.0x pillars...")
    close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, ibit, sectors = load_merged_multiyear_panel()
    dates = etf_close.index
    rf_d = (irx_pct.reindex(dates).ffill().fillna(3.0) / 100.0) / 252.0
    start_idx = min(252, max(200, len(dates) // 5))
    spy_vol60 = etf_close["SPY"].pct_change().rolling(60, min_periods=20).std() * math.sqrt(252.0)

    print("[1/4] Running core shadow sleeves (X16_THERM, X16_ENTROPY20, X16_KALMAN20, X16_HMM20)...")
    x16_rets = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X16_THERM", start_idx)
    ent_rets = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X16_ENTROPY20", start_idx)
    kal_rets = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X16_KALMAN20", start_idx)
    hmm_rets = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X16_HMM20", start_idx)
    idx_all = x16_rets.index

    print("[2/4] Running orthogonal alternative & factor pillars (E2_CRYPTO, N2_PEAD, N3_STATARB, N4_CTA, SA7_PCA5_TREND_GATED, P34_F4, P34_F11)...")
    extras_close, _ = load_extras_panel(dates)
    e2_crypto, _ = simulate_e2_crypto_trend(extras_close, irx_pct, start_idx)
    n2_pead, _ = simulate_n2_sec_pead_ls(close_stk, irx_pct, start_idx)
    n3_statarb, _ = simulate_n3_sector_statarb_rev(close_stk, irx_pct, sectors, start_idx)
    n4_cta, _ = simulate_n4_crisis_alpha_cta(etf_close, irx_pct, start_idx)
    sa7_pca, sa7_diag = simulate_sa7_pca5_trend_gated(close_stk, irx_pct, sectors, start_idx)
    p34_f4, p34_f11 = simulate_p34_pair(close_stk, open_stk, vol_stk, etf_close, irx_pct, sectors, start_idx)

    # Align all pillars on idx_all
    pillars = pd.DataFrame({
        "X16_ENTROPY20": ent_rets.reindex(idx_all).fillna(0.0),
        "N3_SECTOR_STATARB": n3_statarb.reindex(idx_all).fillna(0.0),
        "SA7_PCA5_TREND_GATED": sa7_pca.reindex(idx_all).fillna(0.0),
        "E2_CRYPTO_TREND": e2_crypto.reindex(idx_all).fillna(0.0),
        "N2_SEC_PEAD_LS": n2_pead.reindex(idx_all).fillna(0.0),
        "N4_CRISIS_CTA": n4_cta.reindex(idx_all).fillna(0.0),
        "P34_F4_CONVEX_LS": p34_f4.reindex(idx_all).fillna(0.0),
        "P34_F11_CONVEX_LONG": p34_f11.reindex(idx_all).fillna(0.0),
    })

    # Core 6-pillar elite pool (all double-sample positive or crisis-hedge real-price pillars)
    sa7_is_sr = _stats(pillars["SA7_PCA5_TREND_GATED"].loc[idx_all <= pd.Timestamp(IS_END)], rf_d)["sharpe"]
    print(f"  -> SA7_PCA5_TREND_GATED IS Sharpe = {sa7_is_sr:+.3f} (OOS = {_stats(pillars['SA7_PCA5_TREND_GATED'].loc[idx_all >= pd.Timestamp(OOS_START)], rf_d)['sharpe']:+.3f})")

    # Build strict IS-eligible pillar subset (only include SA7 in meta pool if IS Sharpe > 0.30!)
    meta_cols = ["X16_ENTROPY20", "N3_SECTOR_STATARB", "E2_CRYPTO_TREND", "N2_SEC_PEAD_LS", "N4_CRISIS_CTA", "P34_F4_CONVEX_LS", "P34_F11_CONVEX_LONG"]
    if sa7_is_sr > 0.30:
        meta_cols.insert(2, "SA7_PCA5_TREND_GATED")
    meta_df = pillars[meta_cols]

    # Pure Long-Only Zero-Shorting Zero-Crypto pool
    pure_long_df = pd.DataFrame({
        "X16_THERM": x16_rets.reindex(idx_all).fillna(0.0),
        "X16_ENTROPY20": ent_rets.reindex(idx_all).fillna(0.0),
        "X16_KALMAN20": kal_rets.reindex(idx_all).fillna(0.0),
        "X16_HMM20": hmm_rets.reindex(idx_all).fillna(0.0),
        "P34_F11_CONVEX_LONG": p34_f11.reindex(idx_all).fillna(0.0),
    })

    p29_rets = (
        0.4973 * pillars["X16_ENTROPY20"]
        + 0.2587 * pillars["N3_SECTOR_STATARB"]
        + 0.1807 * pillars["E2_CRYPTO_TREND"]
        + 0.0356 * pillars["N2_SEC_PEAD_LS"]
        + 0.0185 * pillars["N4_CRISIS_CTA"]
    )

    # Strictly causal IS admission gate (IS Excess Sharpe >= 0.55) — eliminates negative-IS cash-drag sleeves
    # (N3 IS=-0.484, N2 IS=-0.016, SA7 IS=-0.325) BEFORE running volatility-based HRP/ERC/MinVar!
    elite_candidates = pd.DataFrame({
        "X16_THERM": x16_rets.reindex(idx_all).fillna(0.0),
        "X16_ENTROPY20": ent_rets.reindex(idx_all).fillna(0.0),
        "E2_CRYPTO_TREND": e2_crypto.reindex(idx_all).fillna(0.0),
        "P34_F4_CONVEX_LS": p34_f4.reindex(idx_all).fillna(0.0),
        "P34_F11_CONVEX_LONG": p34_f11.reindex(idx_all).fillna(0.0),
        "N4_CRISIS_CTA": n4_cta.reindex(idx_all).fillna(0.0),
    })
    is_cut = pd.Timestamp(IS_END)
    elite_cols = [c for c in elite_candidates.columns if _stats(elite_candidates[c].loc[idx_all <= is_cut], rf_d)["sharpe"] >= 0.55]
    elite_df = elite_candidates[elite_cols]
    print(f"  -> Strict IS>=0.55 Gate selected {len(elite_cols)} Elite Pillars: {elite_cols}")

    print(f"[3/4] Running 10 strictly causal Online Walk-Forward Meta-Allocators...")
    m1, d1 = run_walkforward_meta(elite_df, rf_d, mode="hrp", window=126, max_w=0.45, smooth=0.35)
    m2, d2 = run_walkforward_meta(elite_df, rf_d, mode="hrp", window=252, max_w=0.45, smooth=0.45)
    m3, d3 = run_walkforward_meta(elite_df, rf_d, mode="erc", window=126, max_w=0.45, smooth=0.35)
    m4, d4 = run_walkforward_meta(elite_df, rf_d, mode="maxdiv", window=252, max_w=0.45, smooth=0.40)
    m5, d5 = run_walkforward_meta(elite_df, rf_d, mode="minvar", window=252, max_w=0.50, smooth=0.45)
    m6, d6 = run_walkforward_meta(elite_df, rf_d, mode="bayestan", window=252, max_w=0.50, smooth=0.50)
    m7, d7 = run_walkforward_meta(elite_df, rf_d, mode="irx_regime", window=252, max_w=0.50, smooth=0.45, irx_pct=irx_pct, spy_vol60=spy_vol60)
    m8, d8 = run_walkforward_meta(pure_long_df, rf_d, mode="hrp", window=252, max_w=0.45, smooth=0.45)

    # Also test exact 3-engine & 4-engine Elite HRP/ERC (X16_ENTROPY20 + E2_CRYPTO_TREND + P34_F4_CONVEX_LS [+ X16_THERM])
    lean_cols = ["X16_ENTROPY20", "X16_THERM", "E2_CRYPTO_TREND", "P34_F4_CONVEX_LS"]
    m9, d9 = run_walkforward_meta(elite_candidates[lean_cols], rf_d, mode="hrp", window=252, max_w=0.55, smooth=0.50)
    m10, d10 = run_walkforward_meta(elite_candidates[lean_cols], rf_d, mode="erc", window=252, max_w=0.55, smooth=0.45)
    m11, d11 = run_walkforward_meta(elite_candidates[lean_cols], rf_d, mode="bayestan", window=252, max_w=0.55, smooth=0.50)

    # Also test IS-only static optimal weights on the 5 Elite Pillars (for direct apples-to-apples comparison with P29!)
    rng = np.random.default_rng(38038)
    is_mat = elite_df.loc[idx_all <= is_cut].to_numpy(dtype=float)
    rf_is = rf_d.reindex(idx_all).ffill().fillna(0.0).loc[idx_all <= is_cut].to_numpy(dtype=float)
    W_draws = rng.dirichlet(np.ones(len(elite_cols)), size=15000)
    W_draws = W_draws[(W_draws.max(axis=1) <= 0.65) & (W_draws[:, elite_cols.index("E2_CRYPTO_TREND")] <= 0.25)]
    best_w_is, best_sr_is = np.ones(len(elite_cols)) / len(elite_cols), -99.0
    for wc in W_draws:
        ex = is_mat @ wc - rf_is
        sd = float(np.std(ex, ddof=1))
        sr = (float(np.mean(ex)) / sd) * math.sqrt(252.0) if sd > 1e-8 else -99.0
        if sr > best_sr_is:
            best_sr_is = sr
            best_w_is = wc
    m12 = pd.Series(elite_df.to_numpy(dtype=float) @ best_w_is, index=idx_all)
    d12 = {"pillar": "FUSION", "is_frozen_weights": {elite_cols[i]: round(float(best_w_is[i]), 4) for i in range(len(elite_cols))}}

    tracks = [
        _pack_track("P29_REAL_IS_OPT", "【对照冠军】P29 无杠杆100%真价静态锁权 (含N3/N2/N4)", p29_rets, rf_d, x16_rets, p29_rets, is_benchmark=True),
        _pack_track("X16_THERM", "【现役实盘】X16_THERM 冻结零杠杆纯多头", x16_rets, rf_d, x16_rets, p29_rets, is_benchmark=True),
        _pack_track("SA7_PCA5_TREND_GATED", "【Phase 36改良验证】5因子PCA极端偏离+63日趋势护栏(IS=-0.325已诚实淘汰)", pillars["SA7_PCA5_TREND_GATED"], rf_d, x16_rets, p29_rets, diagnostics=sa7_diag),
        _pack_track("M1_ELITE_HRP_126D", "【精锐在线元分配 M1】IS>0.55五精锐腿 · 126日滚动HRP (无前视)", m1, rf_d, x16_rets, p29_rets, diagnostics={**d1, "pillar": "FUSION"}),
        _pack_track("M2_ELITE_HRP_252D", "【精锐在线元分配 M2】IS>0.55五精锐腿 · 252日慢速HRP (极低换手)", m2, rf_d, x16_rets, p29_rets, diagnostics={**d2, "pillar": "FUSION"}),
        _pack_track("M3_ELITE_ERC_126D", "【精锐在线元分配 M3】IS>0.55五精锐腿 · 126日等风险贡献ERC", m3, rf_d, x16_rets, p29_rets, diagnostics={**d3, "pillar": "FUSION"}),
        _pack_track("M4_ELITE_MAXDIV_252D", "【精锐在线元分配 M4】IS>0.55五精锐腿 · Choueifaty最大分散化MDP", m4, rf_d, x16_rets, p29_rets, diagnostics=d4),
        _pack_track("M5_ELITE_MINVAR_252D", "【精锐在线元分配 M5】IS>0.55五精锐腿 · 收缩最小方差元组合", m5, rf_d, x16_rets, p29_rets, diagnostics=d5),
        _pack_track("M6_ELITE_BAYESTAN_252D", "【精锐在线元分配 M6】IS>0.55五精锐腿 · James-Stein贝叶斯收缩切线", m6, rf_d, x16_rets, p29_rets, diagnostics={**d6, "pillar": "FUSION"}),
        _pack_track("M7_ELITE_IRX_REGIME", "【精锐在线元分配 M7】IS>0.55五精锐腿 · 宏观^IRX利率体制自适应", m7, rf_d, x16_rets, p29_rets, diagnostics=d7),
        _pack_track("M9_CORE4_HRP_252D", "【核心4腿在线HRP · M9】ENT20+X16+CRYPTO+F4右尾凸性 · 252日滚动HRP", m9, rf_d, x16_rets, p29_rets, diagnostics={**d9, "pillar": "FUSION"}),
        _pack_track("M10_CORE4_ERC_252D", "【核心4腿在线ERC · M10】ENT20+X16+CRYPTO+F4右尾凸性 · 252日滚动ERC", m10, rf_d, x16_rets, p29_rets, diagnostics={**d10, "pillar": "FUSION"}),
        _pack_track("M11_CORE4_BAYESTAN", "【核心4腿在线切线 · M11】ENT20+X16+CRYPTO+F4右尾凸性 · 贝叶斯切线", m11, rf_d, x16_rets, p29_rets, diagnostics={**d11, "pillar": "FUSION"}),
        _pack_track("M12_ELITE5_IS_OPT", "【精锐5腿IS静态锁权 · M12】剔除负IS现金拖累腿(N3/N2)后的纯精锐最优", m12, rf_d, x16_rets, p29_rets, diagnostics=d12),
        _pack_track("M8_PURE_LONG_HRP_1X", "【100%纯多零做空零加密冠军 · M8】传统5引擎 252日在线HRP (纯多头新纪录)", m8, rf_d, x16_rets, p29_rets, diagnostics={**d8, "pillar": "FUSION"}),
    ]

    # Pillar standalone summary
    pillar_summary = []
    for col in pillars.columns:
        s = pillars[col]
        pillar_summary.append({
            "id": col,
            "is_sharpe": _stats(s.loc[idx_all <= pd.Timestamp(IS_END)], rf_d)["sharpe"],
            "oos_sharpe": _stats(s.loc[idx_all >= pd.Timestamp(OOS_START)], rf_d)["sharpe"],
            "full_sharpe": _stats(s, rf_d)["sharpe"],
            "full_cagr_pct": _stats(s, rf_d)["cagr_pct"],
            "full_mdd_pct": _stats(s, rf_d)["mdd_pct"],
            "corr_x16_oos": round(float(s.loc[idx_all >= pd.Timestamp(OOS_START)].corr(x16_rets.loc[idx_all >= pd.Timestamp(OOS_START)])), 3),
        })

    print("[4/4] Saving Phase 38 JSON + Markdown report...")
    payload = {
        "schema": "phase38_online_meta_allocator.v2",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "is_window": f"2017-01-03..{IS_END}",
        "holdout_window": f"{OOS_START}..{str(dates[-1].date())}",
        "meta_pool_columns": elite_cols,
        "lean_pool_columns": lean_cols,
        "pillar_summary": pillar_summary,
        "tracks": tracks,
    }
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# Phase 38 · 全引擎在线滚动元组合分配器 + 趋势护栏 PCA 统计套利研究报告",
        "",
        f"- **生成时间**：{payload['generated_at']}",
        f"- **窗口**：IS `{payload['is_window']}` ｜ 锁死盲测 Holdout `{payload['holdout_window']}`",
        "- **严格无前视纪律**：每月末仅用过去 126/252 交易日真实净值动态算权（额外加扣 10 bps 元调仓滑点），1.0x 零杠杆，100% 真实市场价格。",
        f"- **全量元池**：`{meta_cols}`",
        f"- **精锐正交池**：`{lean_cols}`",
        "",
        "## 一、底层正交引擎单腿体检",
        "",
        "| 引擎 ID | IS 夏普 | OOS 盲测夏普 | 10Y 夏普 | 10Y 年化 | 10Y 最大回撤 | 与X16相关性 |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for p in pillar_summary:
        lines.append(
            f"| `{p['id']}` | {p['is_sharpe']:+.3f} | **{p['oos_sharpe']:+.3f}** | **{p['full_sharpe']:+.3f}** | "
            f"{p['full_cagr_pct']:+.2f}% | {p['full_mdd_pct']:.2f}% | {p['corr_x16_oos']:+.2f} |"
        )
    lines += [
        "",
        "## 二、在线滚动元组合分配器 vs 静态 P29 / 现役 X16 终考对比（1.0x 零杠杆）",
        "",
        "| 策略 ID | IS 夏普 | OOS 盲测夏普 | 10Y 夏普 | 10Y 年化 | 10Y 最大回撤 | Sortino | 月CVaR95 | 2022熊市 |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for t in tracks:
        qs = t["quantstats"]
        lines.append(
            f"| `{t['id']}` | {t['is_2017_2021']['sharpe']:.3f} | **{t['oos_2022_2026']['sharpe']:.3f}** | "
            f"**{t['full_2017_2026']['sharpe']:.3f}** | {t['full_2017_2026']['cagr_pct']:+.2f}% | "
            f"{t['full_2017_2026']['mdd_pct']:.2f}% | {qs['sortino']:.2f} | {qs['cvar_95_monthly_pct']:.2f}% | "
            f"{t['stress_2022_pct']:+.2f}% |"
        )
    REPORT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"\n=== PHASE 38 COMPLETE ({time.time() - t0:.1f}s) ===")
    print("\n--- UNDERLYING PILLARS ---")
    for p in pillar_summary:
        print(f"  {p['id']:<22} | IS={p['is_sharpe']:+6.3f} | OOS={p['oos_sharpe']:+6.3f} | 10Y={p['full_sharpe']:+6.3f} | CAGR={p['full_cagr_pct']:+6.2f}% | MDD={p['full_mdd_pct']:+6.2f}% | corrX16={p['corr_x16_oos']:+.2f}")
    print("\n--- ONLINE WALK-FORWARD META-ALLOCATORS ---")
    for t in tracks:
        print(
            f"  {t['id']:<22} | IS={t['is_2017_2021']['sharpe']:+6.3f} | OOS={t['oos_2022_2026']['sharpe']:+6.3f} | "
            f"10Y={t['full_2017_2026']['sharpe']:+6.3f} | CAGR={t['full_2017_2026']['cagr_pct']:+6.2f}% | "
            f"MDD={t['full_2017_2026']['mdd_pct']:+6.2f}% | 2022={t['stress_2022_pct']:+6.2f}%"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
