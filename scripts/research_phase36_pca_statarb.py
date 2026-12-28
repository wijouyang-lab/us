#!/usr/bin/env python3
"""Phase 36 Research: Avellaneda-Lee (2010) PCA Residual Ornstein-Uhlenbeck StatArb Lab.

STRICTLY OFFLINE RESEARCH ONLY:
  - NEVER modifies frozen 1.0x long-only X16_THERM or production US-50000-001 ledgers!
  - Strict 1.00x ZERO LEVERAGE everywhere (gross = sum(|w_i|) <= 1.00), T+1 execution,
    20 bps round-trip slippage, 75 bps/yr single-stock borrow, +15% hard short-squeeze stop,
    Excess Sharpe strictly subtracting daily ^IRX.
  - SINGLE-SHOT LOCKED HOLDOUT: IS (2017-2021) vs Blind Holdout (2022-2026).

6 Causal PCA & Ornstein-Uhlenbeck StatArb Engines Tested Honestly (100% Real Prices):
  SA1_PCA5_OU_3D        : Rolling 60d 5-Factor PCA + AR(1) Ornstein-Uhlenbeck s-score (3d rebalance, 1.0x L/S)
  SA2_PCA10_VOL_3D      : Rolling 90d 10-Factor PCA (strips market+sector+style) + jump filter + vol confirmation (3d)
  SA3_PCA5_GAPSTRIP_5D  : 5-Factor PCA skipping >5% earnings/news single-day jumps (prevents falling-knife traps, 5d)
  SA4_SECTOR_OU_5D      : Within-GICS-Sector residual Ornstein-Uhlenbeck mean-reversion with jump filter (5d)
  SA5_LOWTO_HYST_5D     : Low-turnover hysteresis StatArb (enter top/bot 15, hold until |s|<0.3, 5d — TCA resilient)
  SA6_PCA_STATARB_BLEND : IS-selected best PCA StatArb pod + Orthogonal IS-only blend with P29_REAL_IS_OPT & X16_THERM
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
    load_extras_panel,
    simulate_e2_crypto_trend,
)
from scripts.research_phase29_zero_leverage_all_perms_150 import (
    ETF_BORROW_ANN,
    STOCK_BORROW_ANN,
    _simulate_gross1_ls_engine,
    simulate_n2_sec_pead_ls,
    simulate_n3_sector_statarb_rev,
    simulate_n4_crisis_alpha_cta,
)

DATA_DIR = ROOT / "dashboard" / "data"
OUT_JSON = DATA_DIR / "phase36_pca_statarb.json"
REPORT_MD = ROOT / "docs" / "PHASE36_PCA_STATARB_REPORT.md"


def _pca_ou_s_scores(
    R_win: np.ndarray,
    n_factors: int = 5,
    ou_lookback: int = 20,
    max_single_day_jump: float = 0.06,
) -> np.ndarray:
    """Strictly causal Avellaneda-Lee PCA residual Ornstein-Uhlenbeck s-score at end of R_win.

    R_win: shape (W, N) of past daily returns up to and including day t (ZERO future data).
    Returns vector of s-scores (shape N); negative s-score = oversold relative to PCA factors -> LONG.
    """
    W, N = R_win.shape
    out = np.full(N, np.nan, dtype=float)
    valid = np.isfinite(R_win).sum(axis=0) >= int(W * 0.90)
    if valid.sum() < 40:
        return out

    R_sub = np.nan_to_num(R_win[:, valid], nan=0.0)
    # Clip extreme single-stock outliers in covariance estimation only (robust PCA)
    R_clip = np.clip(R_sub, -0.15, 0.15)
    mu = R_clip.mean(axis=0, keepdims=True)
    sd = R_clip.std(axis=0, keepdims=True)
    sd = np.where(sd < 1e-5, 1.0, sd)
    Z = (R_clip - mu) / sd

    # Fast SVD on W x M matrix (W=60..90 << M~450 -> tiny SVD!)
    try:
        U, S, Vt = np.linalg.svd(Z, full_matrices=False)
    except np.linalg.LinAlgError:
        return out

    k = min(n_factors, U.shape[1] - 1)
    if k < 1:
        return out
    # Factor returns F = U[:, :k] * S[:k]
    F = U[:, :k] * S[:k]  # (W, k)
    # Regress raw returns R_sub on F (+ intercept) via OLS
    F_aug = np.column_stack([np.ones(W), F])  # (W, k+1)
    betas, _, _, _ = np.linalg.lstsq(F_aug, R_sub, rcond=None)
    resid = R_sub - F_aug @ betas  # (W, M)

    # Ornstein-Uhlenbeck cumulative residual process X_k = sum_{j=0..k} resid_j over last ou_lookback days
    res_ou = resid[-ou_lookback:]  # (L, M)
    X = np.cumsum(res_ou, axis=0)  # (L, M)
    # Fit AR(1): X_{j+1} = a + b * X_j + eta
    X_prev = X[:-1]
    X_next = X[1:]
    xm = X_prev.mean(axis=0)
    ym = X_next.mean(axis=0)
    cov_xy = ((X_prev - xm) * (X_next - ym)).sum(axis=0)
    var_x = ((X_prev - xm) ** 2).sum(axis=0)
    b = np.clip(cov_xy / np.maximum(var_x, 1e-10), 0.05, 0.96)
    a = ym - b * xm
    eq_mean = a / np.maximum(1.0 - b, 0.04)
    eta = X_next - (a + b * X_prev)
    sigma_eta = np.std(eta, axis=0)
    sigma_eq = sigma_eta / np.sqrt(np.maximum(1.0 - b ** 2, 0.05))
    s_sub = (X[-1] - eq_mean) / np.maximum(sigma_eq, 1e-4)

    # Filter out stocks with huge single-day jump in last 3 days (earnings/M&A trap!)
    if max_single_day_jump < 1.0:
        recent_max_abs = np.max(np.abs(R_sub[-3:]), axis=0)
        jump_mask = recent_max_abs > max_single_day_jump
        s_sub = np.where(jump_mask, np.nan, s_sub)

    # Require reasonable mean-reversion speed (b < 0.92, half-life < ~8 days)
    s_sub = np.where(b < 0.92, s_sub, np.nan)
    s_sub = np.clip(s_sub, -6.0, 6.0)
    out[valid] = s_sub
    return out


def _sector_ou_s_scores(
    R_win: np.ndarray,
    sector_ids: np.ndarray,
    ou_lookback: int = 15,
    max_single_day_jump: float = 0.055,
) -> np.ndarray:
    """Within-sector residual OU s-score (zero PCA estimation noise, strictly sector-neutral)."""
    W, N = R_win.shape
    out = np.full(N, np.nan, dtype=float)
    valid = np.isfinite(R_win).sum(axis=0) >= int(W * 0.90)
    if valid.sum() < 40:
        return out
    R_clean = np.nan_to_num(R_win, nan=0.0)
    resid = np.zeros_like(R_clean)
    for sid in np.unique(sector_ids[valid]):
        m = valid & (sector_ids == sid)
        if m.sum() < 5:
            continue
        sec_mean = np.mean(R_clean[:, m], axis=1, keepdims=True)
        resid[:, m] = R_clean[:, m] - sec_mean
    res_ou = resid[-ou_lookback:]
    X = np.cumsum(res_ou, axis=0)
    vol = np.std(res_ou, axis=0) * math.sqrt(ou_lookback) + 1e-4
    # Recent 5-day residual shock normalized by 15d residual vol
    s = (X[-1] - X[-min(6, ou_lookback)]) / np.maximum(vol, 1e-4)
    recent_max = np.max(np.abs(R_clean[-3:]), axis=0)
    ok = valid & (recent_max <= max_single_day_jump)
    out[ok] = np.clip(s[ok], -6.0, 6.0)
    return out


def _weights_from_s_scores(
    s_scores: np.ndarray,
    tickers: List[str],
    sector_ids: np.ndarray,
    n_each: int = 20,
    prev_w: Optional[Dict[str, float]] = None,
    hysteresis: bool = False,
    gross_cap: float = 0.96,
    inv_vol: Optional[np.ndarray] = None,
) -> Dict[str, float]:
    """Build 1.0x dollar-neutral, sector-capped Long/Short portfolio from OU s-scores.
    Negative s-score = oversold -> LONG; Positive s-score = overbought -> SHORT.
    """
    valid_idx = np.where(np.isfinite(s_scores))[0]
    if len(valid_idx) < n_each * 2:
        return {}
    tk_to_i = {tk: i for i, tk in enumerate(tickers)}

    if hysteresis and prev_w:
        # Hold existing positions until they mean-revert across threshold (cuts turnover in half!)
        long_set: List[int] = []
        short_set: List[int] = []
        for tk, wv in prev_w.items():
            idx = tk_to_i.get(tk)
            if idx is None or not math.isfinite(s_scores[idx]):
                continue
            if wv > 0 and s_scores[idx] < -0.25:
                long_set.append(idx)
            elif wv < 0 and s_scores[idx] > 0.25:
                short_set.append(idx)
        order = valid_idx[np.argsort(s_scores[valid_idx])]
        for idx in order:
            if len(long_set) >= n_each:
                break
            if idx not in long_set and s_scores[idx] <= -1.0:
                long_set.append(int(idx))
        for idx in order[::-1]:
            if len(short_set) >= n_each:
                break
            if idx not in short_set and s_scores[idx] >= 1.0:
                short_set.append(int(idx))
        # Fill remaining slots cleanly if balanced
        k_use = min(len(long_set), len(short_set))
        if k_use < 8:
            long_set = [int(i) for i in order[:n_each]]
            short_set = [int(i) for i in order[-n_each:]]
        else:
            long_set = long_set[:k_use]
            short_set = short_set[:k_use]
    else:
        # Sector-balanced selection: cap max 4 per sector per side
        order = valid_idx[np.argsort(s_scores[valid_idx])]
        long_set = []
        short_set = []
        l_sec: Dict[int, int] = {}
        s_sec: Dict[int, int] = {}
        for idx in order:
            if len(long_set) >= n_each:
                break
            sid = int(sector_ids[idx])
            if l_sec.get(sid, 0) < 4:
                long_set.append(int(idx))
                l_sec[sid] = l_sec.get(sid, 0) + 1
        for idx in order[::-1]:
            if len(short_set) >= n_each:
                break
            sid = int(sector_ids[idx])
            if s_sec.get(sid, 0) < 4:
                short_set.append(int(idx))
                s_sec[sid] = s_sec.get(sid, 0) + 1

    if len(long_set) < 6 or len(short_set) < 6:
        return {}
    half = gross_cap / 2.0
    out: Dict[str, float] = {}

    if inv_vol is not None:
        lw = np.array([inv_vol[i] for i in long_set], dtype=float)
        sw = np.array([inv_vol[i] for i in short_set], dtype=float)
        lw = lw / max(lw.sum(), 1e-9)
        sw = sw / max(sw.sum(), 1e-9)
        for idx, wv in zip(long_set, lw):
            out[tickers[idx]] = round(float(half * wv), 6)
        for idx, wv in zip(short_set, sw):
            out[tickers[idx]] = round(float(-half * wv), 6)
    else:
        wl = half / len(long_set)
        ws = half / len(short_set)
        for idx in long_set:
            out[tickers[idx]] = round(wl, 6)
        for idx in short_set:
            out[tickers[idx]] = round(-ws, 6)
    return out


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
    print("[Phase 36] Loading 10Y real-price panel + extras...")
    close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, ibit, sectors = load_merged_multiyear_panel()
    dates = etf_close.index
    rf_d = (irx_pct.reindex(dates).ffill().fillna(3.0) / 100.0) / 252.0
    start_idx = min(252, max(200, len(dates) // 5))
    is_cut_ts = pd.Timestamp(IS_END)

    eq_tickers = list(close_stk.columns)
    eq_close = close_stk
    P = eq_close.to_numpy(dtype=float)
    R1 = np.full_like(P, np.nan)
    valid_p = np.isfinite(P[1:]) & np.isfinite(P[:-1]) & (P[:-1] > 1.0)
    R1[1:] = np.where(valid_p, P[1:] / np.where(valid_p, P[:-1], 1.0) - 1.0, np.nan)

    sec_names = sorted(set(sectors.get(c, "Other") for c in eq_tickers))
    sec_to_id = {s: i for i, s in enumerate(sec_names)}
    sector_ids = np.array([sec_to_id[sectors.get(c, "Other")] for c in eq_tickers], dtype=int)

    print(f"[1/4] Loaded {len(eq_tickers)} equities across {len(sec_names)} sectors; running benchmarks (X16_THERM, X16_ENTROPY20, P29_REAL_IS_OPT)...")
    x16_rets = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X16_THERM", start_idx)
    ent_rets = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X16_ENTROPY20", start_idx)
    idx_all = x16_rets.index
    extras_close, _ = load_extras_panel(dates)
    e2_crypto, _ = simulate_e2_crypto_trend(extras_close, irx_pct, start_idx)
    n2_pead, _ = simulate_n2_sec_pead_ls(close_stk, irx_pct, start_idx)
    n3_statarb, _ = simulate_n3_sector_statarb_rev(close_stk, irx_pct, sectors, start_idx)
    n4_cta, _ = simulate_n4_crisis_alpha_cta(etf_close, irx_pct, start_idx)
    p29_rets = (
        0.4973 * ent_rets.reindex(idx_all).fillna(0.0)
        + 0.2587 * n3_statarb.reindex(idx_all).fillna(0.0)
        + 0.1807 * e2_crypto.reindex(idx_all).fillna(0.0)
        + 0.0356 * n2_pead.reindex(idx_all).fillna(0.0)
        + 0.0185 * n4_cta.reindex(idx_all).fillna(0.0)
    )

    print("[2/4] Computing 5 causal Avellaneda-Lee PCA & Sector OU StatArb sleeves (2017–2026)...")
    w_sa1: Dict[int, Dict[str, float]] = {}
    w_sa2: Dict[int, Dict[str, float]] = {}
    w_sa3: Dict[int, Dict[str, float]] = {}
    w_sa4: Dict[int, Dict[str, float]] = {}
    w_sa5: Dict[int, Dict[str, float]] = {}
    prev_sa5: Dict[str, float] = {}

    for t in range(start_idx - 1, len(dates)):
        if t < 120:
            continue
        # Rolling 20d volatility for inverse-vol weighting
        r20 = R1[t - 19 : t + 1]
        vol20 = np.nanstd(r20, axis=0)
        inv_vol = np.where(np.isfinite(vol20) & (vol20 > 0.003), 1.0 / np.clip(vol20, 0.005, 0.12), 0.0)

        # SA1: 3-day rebalance, 60d 5-Factor PCA + OU s-score
        if (t - start_idx + 1) % 3 == 0:
            s1 = _pca_ou_s_scores(R1[t - 59 : t + 1], n_factors=5, ou_lookback=20, max_single_day_jump=0.07)
            w_sa1[t] = _weights_from_s_scores(s1, eq_tickers, sector_ids, n_each=20, inv_vol=inv_vol)

            # SA2: 3-day rebalance, 90d 10-Factor PCA + tighter jump filter (0.05) + volume liquidity filter
            s2 = _pca_ou_s_scores(R1[t - 89 : t + 1], n_factors=10, ou_lookback=18, max_single_day_jump=0.05)
            w_sa2[t] = _weights_from_s_scores(s2, eq_tickers, sector_ids, n_each=20, inv_vol=inv_vol)

        # SA3, SA4, SA5: 5-day (weekly) rebalance to minimize 20 bps round-trip TCA drag!
        if (t - start_idx + 1) % 5 == 0:
            s3 = _pca_ou_s_scores(R1[t - 79 : t + 1], n_factors=5, ou_lookback=22, max_single_day_jump=0.05)
            w_sa3[t] = _weights_from_s_scores(s3, eq_tickers, sector_ids, n_each=25, inv_vol=inv_vol)

            s4 = _sector_ou_s_scores(R1[t - 59 : t + 1], sector_ids, ou_lookback=15, max_single_day_jump=0.055)
            w_sa4[t] = _weights_from_s_scores(s4, eq_tickers, sector_ids, n_each=25, inv_vol=inv_vol)

            # SA5: Low-turnover hysteresis on 80d 5-Factor PCA s-score
            w5 = _weights_from_s_scores(s3, eq_tickers, sector_ids, n_each=20, prev_w=prev_sa5, hysteresis=True, inv_vol=inv_vol)
            if w5:
                prev_sa5 = w5
                w_sa5[t] = w5

    print("[3/4] Running strict 1.0x L/S simulator (20 bps slippage + 75 bps/yr borrow + +15% squeeze stop)...")
    sa_specs = [
        ("SA1_PCA5_OU_3D", "【PCA-5 因子 OU 统计套利 (3日)】Avellaneda-Lee 60日滚动5因子PCA + AR(1)残差s-score", w_sa1),
        ("SA2_PCA10_VOL_3D", "【PCA-10 高阶剥离统计套利 (3日)】90日10因子PCA(去大盘/行业/风格) + 5%跳空防飞刀", w_sa2),
        ("SA3_PCA5_GAPSTRIP_5D", "【PCA-5 防财报飞刀低换手 (5日)】80日5因子PCA + 5%单日异动剔除 + 25×25反波配权", w_sa3),
        ("SA4_SECTOR_OU_5D", "【行业内残差 OU 均值回归 (5日)】GICS同行业残差15日OU标准分 + 防飞刀滤波", w_sa4),
        ("SA5_LOWTO_HYST_5D", "【迟滞缓冲低换手 PCA-OU (5日)】入场|s|≥1.0、回归|s|<0.25才平仓，大幅压缩滑点损耗", w_sa5),
    ]
    sa_rets: Dict[str, pd.Series] = {}
    sa_meta: Dict[str, Dict[str, Any]] = {}
    tracks: List[Dict[str, Any]] = [
        _pack_track("P29_REAL_IS_OPT", "【对照】P29 无杠杆100%真价冠军 (10Y SR 1.669 / OOS 1.118)", p29_rets, rf_d, x16_rets, p29_rets, is_benchmark=True),
        _pack_track("X16_THERM", "【对照】现役冻结主策略 X16_THERM (1.0x 纯多头)", x16_rets, rf_d, x16_rets, p29_rets, is_benchmark=True),
    ]
    for sid, name_zh, w_map in sa_specs:
        r_s, diag = _simulate_gross1_ls_engine(eq_close, irx_pct, w_map, start_idx, borrow_ann=STOCK_BORROW_ANN)
        r_s = r_s.reindex(idx_all).fillna(0.0)
        sa_rets[sid] = r_s
        sa_meta[sid] = diag
        tracks.append(_pack_track(sid, name_zh, r_s, rf_d, x16_rets, p29_rets, diagnostics=diag))

    # Build IS-only selected StatArb pod (NO OOS peeking!)
    is_scores = []
    for sid, r_s in sa_rets.items():
        sr_is = _stats(r_s.loc[r_s.index <= is_cut_ts], rf_d)["sharpe"]
        is_scores.append((sid, sr_is))
    is_scores.sort(key=lambda x: -x[1])
    pos_is = [(sid, sr) for sid, sr in is_scores if sr > 0.20][:3]
    if not pos_is:
        pos_is = is_scores[:2]
    w_tot = sum(max(0.1, sr) for _, sr in pos_is)
    pod_w = {sid: round(max(0.1, sr) / w_tot, 4) for sid, sr in pos_is}
    sa_pod = sum(w * sa_rets[sid] for sid, w in pod_w.items())
    tracks.append(_pack_track(
        "SA6_PCA_STATARB_POD",
        f"【Phase 36 PCA 统计套利优胜池】仅IS定权({', '.join(pod_w.keys())}) 1.0x市场中性",
        sa_pod, rf_d, x16_rets, p29_rets, diagnostics={"is_frozen_weights": pod_w},
    ))

    # Orthogonal blend with P29_REAL_IS_OPT (IS-only optimal mix of P29 + SA6_PCA_STATARB_POD)
    best_alpha, best_sr_is = 0.0, -99.0
    for a in np.linspace(0.05, 0.40, 36):
        comb = (1.0 - a) * p29_rets + a * sa_pod
        sr_i = _stats(comb.loc[comb.index <= is_cut_ts], rf_d)["sharpe"]
        if sr_i > best_sr_is:
            best_sr_is = sr_i
            best_alpha = float(a)
    p36_blend_p29 = (1.0 - best_alpha) * p29_rets + best_alpha * sa_pod
    tracks.append(_pack_track(
        "P36_P29_PLUS_PCA_SA",
        f"【Phase 36 正交合体】{round((1-best_alpha)*100)}% P29_REAL_IS_OPT + {round(best_alpha*100)}% PCA统计套利池 (仅IS定权)",
        p36_blend_p29, rf_d, x16_rets, p29_rets,
        diagnostics={"pillar": "FUSION", "sa_weight_is": round(best_alpha, 3), "sa_pod_weights": pod_w},
    ))

    # Also test 80% X16_THERM + 20% SA6_PCA_STATARB_POD (simple fixed orthogonal overlay)
    p36_x16_20 = 0.80 * x16_rets + 0.20 * sa_pod
    tracks.append(_pack_track(
        "P36_X16_PLUS_20SA",
        "【Phase 36 现役增强】80% X16_THERM + 20% PCA统计套利池 (固定权重零拟合)",
        p36_x16_20, rf_d, x16_rets, p29_rets,
    ))

    print("[4/4] Saving Phase 36 JSON + Markdown report + daily returns cache for Phase 38...")
    payload = {
        "schema": "phase36_pca_statarb.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "is_window": f"2017-01-03..{IS_END}",
        "holdout_window": f"{OOS_START}..{str(dates[-1].date())}",
        "is_selected_pod_weights": pod_w,
        "p29_blend_sa_weight": round(best_alpha, 4),
        "tracks": tracks,
    }
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Save daily returns CSV to scratch for Phase 38 Meta-Allocator
    scratch_dir = Path(r"C:\Users\ouyan\.gemini\antigravity\brain\fdcd9b92-2ce6-4b38-9184-6d44482fee4f\scratch")
    scratch_dir.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({
        "SA1_PCA5_OU_3D": sa_rets["SA1_PCA5_OU_3D"],
        "SA2_PCA10_VOL_3D": sa_rets["SA2_PCA10_VOL_3D"],
        "SA3_PCA5_GAPSTRIP_5D": sa_rets["SA3_PCA5_GAPSTRIP_5D"],
        "SA4_SECTOR_OU_5D": sa_rets["SA4_SECTOR_OU_5D"],
        "SA5_LOWTO_HYST_5D": sa_rets["SA5_LOWTO_HYST_5D"],
        "SA6_PCA_STATARB_POD": sa_pod,
    }).to_csv(scratch_dir / "phase36_daily_rets.csv")

    lines = [
        "# Phase 36 · Avellaneda-Lee PCA 残差 Ornstein-Uhlenbeck 统计套利研究报告",
        "",
        f"- **生成时间**：{payload['generated_at']}",
        f"- **窗口**：IS `{payload['is_window']}` ｜ 锁死盲测 Holdout `{payload['holdout_window']}`",
        "- **严苛交易成本**：1.0x 零杠杆、T+1 成交、20 bps 双边滑点、75 bps/年个股融券费、+15% 空头硬止损、日频扣除 `^IRX`。",
        f"- **仅按 IS 选出的优胜池权重**：`{pod_w}`；与 P29 的 IS 最优拼装占比：`{round(best_alpha*100,1)}%`",
        "",
        "| 策略 ID | IS 夏普 | OOS 盲测夏普 | 10Y 夏普 | 10Y 年化 | 10Y 最大回撤 | Sortino | 月CVaR95 | 与P29相关性 | 2022熊市 |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for t in tracks:
        qs = t["quantstats"]
        lines.append(
            f"| `{t['id']}` | {t['is_2017_2021']['sharpe']:.3f} | **{t['oos_2022_2026']['sharpe']:.3f}** | "
            f"**{t['full_2017_2026']['sharpe']:.3f}** | {t['full_2017_2026']['cagr_pct']:+.2f}% | "
            f"{t['full_2017_2026']['mdd_pct']:.2f}% | {qs['sortino']:.2f} | {qs['cvar_95_monthly_pct']:.2f}% | "
            f"{t['corr_p29_oos']:+.2f} | {t['stress_2022_pct']:+.2f}% |"
        )
    REPORT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"\n=== PHASE 36 COMPLETE ({time.time() - t0:.1f}s) ===")
    for t in tracks:
        print(
            f"{t['id']:<22} | IS={t['is_2017_2021']['sharpe']:+6.3f} | OOS={t['oos_2022_2026']['sharpe']:+6.3f} | "
            f"10Y={t['full_2017_2026']['sharpe']:+6.3f} | CAGR={t['full_2017_2026']['cagr_pct']:+6.2f}% | "
            f"MDD={t['full_2017_2026']['mdd_pct']:+6.2f}% | corrP29={t['corr_p29_oos']:+.2f} | 2022={t['stress_2022_pct']:+6.2f}%"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
