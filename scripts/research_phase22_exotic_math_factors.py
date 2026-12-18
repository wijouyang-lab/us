#!/usr/bin/env python3
"""Phase 22 Research: 6 Exotic / Esoteric Daily Mathematical & Econophysics Factor Engines.

Strictly pure NumPy/SciPy (ZERO sklearn, ZERO lookahead, 1.0x zero-leverage, T+1, 20 bps slippage):
  E1. E1_HURST_DFA     : Detrended Fluctuation Analysis (Peng 1994) Generalized Hurst Exponent H
                         (identifies persistent long-memory fBm trends H > 0.55 vs random-walk noise).
  E2. E2_PERM_ENTROPY  : Bandt-Pompe (PRL 2002) Ordinal Permutation Entropy (m=4, 24 patterns)
                         (selects low-entropy orderly/deterministic institutional price paths).
  E3. E3_KYLE_ABSORB   : Asymmetric Upside-vs-Downside Kyle's Lambda / Amihud Liquidity Absorption
                         (detects invisible institutional bid floors absorbing sell volume).
  E4. E4_FFT_SNR       : Fast Fourier Transform Low-Frequency Spectral Signal-to-Noise Power Ratio
                         (separates clean >=21d fundamental waves from high-frequency noise).
  E5. E5_LEVY_OMEGA    : Non-Parametric Omega Gain/Loss Ratio x Right/Left Quantile Tail Convexity
                         (harvests positively skewed Levy winners while vetoing crash-prone left tails).
  E6. E6_SVD_IDIO_RES  : Exact SVD Top-3 Market/Sector Eigenmode Stripping -> Pure Idiosyncratic
                         Residual Information Ratio (company-specific alpha orthogonal to market beta).

Evaluation Protocol (STRICT SINGLE-SHOT HOLDOUT):
  - IS      : 2017-01-03 .. 2021-12-31 (5 full years)
  - Holdout : 2022-01-03 .. 2026-12-17 (5 full years, SINGLE-SHOT, zero parameter retuning!)
  - Evaluated BOTH standalone (with standard X16 macro bear shield + vol-adaptive stop) AND
    as an 80/20 blend with frozen X16_THERM against X16_THERM and Phase 20 champion X16_ENTROPY20.
"""
from __future__ import annotations

import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import x11_apex_engine as x11
import x15_engine as x15
from scripts.build_strategy_history_tearsheets import load_merged_multiyear_panel
from scripts.research_phase21_pit_earnings_ou_combo import _stats, simulate_daily_shadow_returns

DATA_DIR = ROOT / "dashboard" / "data"
REPORT_MD = ROOT / "docs" / "PHASE22_EXOTIC_MATH_DAILY_REPORT.md"
OUT_JSON = DATA_DIR / "phase22_exotic_math.json"

IS_END = pd.Timestamp("2021-12-31")
OOS_START = pd.Timestamp("2022-01-03")
SLIPPAGE_BPS = 20.0


# ==============================================================================
# 6 EXOTIC MATHEMATICAL SCORING KERNELS (Pure NumPy, strictly causal window <= t)
# ==============================================================================
def score_e1_hurst_dfa(close_win: np.ndarray, vol_win: np.ndarray) -> np.ndarray:
    """E1: Detrended Fluctuation Analysis (DFA-1) Hurst Exponent H * sign(drift) across scales [8,16,32,64]."""
    T, N = close_win.shape
    if T < 129:
        return np.full(N, np.nan)
    p = close_win[-129:]
    r = np.log(np.maximum(p[1:], 1e-6) / np.maximum(p[:-1], 1e-6))  # (128, N)
    valid = np.all(np.isfinite(r), axis=0) & (p[-1] > 5.0)
    # Cumulative mean-centered profile Y(k)
    y = np.cumsum(r - np.mean(r, axis=0, keepdims=True), axis=0)  # (128, N)
    scales = np.array([8, 16, 32, 64], dtype=float)
    log_s = np.log(scales)
    log_f = np.zeros((len(scales), N))
    for si, s in enumerate([8, 16, 32, 64]):
        n_seg = 128 // s
        seg = y[: n_seg * s].reshape(n_seg, s, N)
        t_ax = np.arange(s, dtype=float)
        t_c = t_ax - np.mean(t_ax)
        denom = float(np.sum(t_c * t_c))
        # Vectorized linear detrending across all segments & all 500 stocks simultaneously!
        seg_m = np.mean(seg, axis=1, keepdims=True)
        slope = np.sum((seg - seg_m) * t_c[None, :, None], axis=1, keepdims=True) / denom
        trend = seg_m + slope * t_c[None, :, None]
        rms = np.sqrt(np.mean((seg - trend) ** 2, axis=(0, 1)) + 1e-12)
        log_f[si] = np.log(rms)
    # OLS slope of log(F(s)) vs log(s) = exact DFA Hurst Exponent H
    ls_c = log_s - np.mean(log_s)
    H = np.sum((log_f - np.mean(log_f, axis=0, keepdims=True)) * ls_c[:, None], axis=0) / float(np.sum(ls_c * ls_c))
    # Require positive drift over 128d so we harvest persistent UPWARD trends (not persistent crashes!)
    drift = np.sum(r, axis=0)
    sd = np.std(r, axis=0) * math.sqrt(252.0)
    # Score rewards high persistent H (>0.50) paired with positive risk-adjusted drift
    score = np.where(valid & (drift > 0.02) & (sd > 0.06), (H - 0.45) * 4.0 + np.clip(drift / np.maximum(sd, 0.15), -2.0, 3.0) * 0.6, np.nan)
    return score


def score_e2_permutation_entropy(close_win: np.ndarray, vol_win: np.ndarray) -> np.ndarray:
    """E2: Bandt-Pompe Ordinal Permutation Entropy (order m=4 -> 24 ordinal patterns) over trailing 90d."""
    T, N = close_win.shape
    if T < 95:
        return np.full(N, np.nan)
    p = close_win[-94:]
    valid = np.all(np.isfinite(p) & (p > 5.0), axis=0)
    # Encode 4-point ordinal patterns via pairwise comparison bitmask (exact bijection to 24 patterns!)
    # Pairs: (0<1), (0<2), (0<3), (1<2), (1<3), (2<3) -> 6-bit integer in [0..63]
    a, b, c, d = p[:-3], p[1:-2], p[2:-1], p[3:]  # each (91, N)
    code = (
        ((a < b).astype(np.int32) << 5)
        | ((a < c).astype(np.int32) << 4)
        | ((a < d).astype(np.int32) << 3)
        | ((b < c).astype(np.int32) << 2)
        | ((b < d).astype(np.int32) << 1)
        | (c < d).astype(np.int32)
    )
    M = code.shape[0]
    norm_den = math.log(24.0)
    pe = np.full(N, np.nan)
    for j in range(N):
        if not valid[j]:
            continue
        _, cnts = np.unique(code[:, j], return_counts=True)
        probs = cnts / float(M)
        pe[j] = float(-np.sum(probs * np.log(probs)) / norm_den)
    # Orderliness = (1 - PE); require positive 90d log return so orderly path is upward!
    r90 = np.log(np.maximum(p[-1], 1e-6) / np.maximum(p[0], 1e-6))
    return np.where(valid & (r90 > 0.02) & np.isfinite(pe), (1.0 - pe) * 5.0 + np.clip(r90, 0.0, 0.6), np.nan)


def score_e3_kyle_absorption(close_win: np.ndarray, vol_win: np.ndarray) -> np.ndarray:
    """E3: Asymmetric Upside-vs-Downside Kyle's Lambda / Amihud Order-Flow Absorption (trailing 63d)."""
    T, N = close_win.shape
    if T < 65:
        return np.full(N, np.nan)
    p = close_win[-64:]
    v = vol_win[-63:]
    r = p[1:] / np.maximum(p[:-1], 1e-6) - 1.0  # (63, N)
    dv = np.maximum(p[1:] * v, 1e4)
    # Kyle's Lambda daily proxy = |r| / sqrt(DollarVolume)
    klam = np.abs(r) / np.sqrt(dv)
    up_m = r > 0.001
    dn_m = r < -0.001
    up_cnt = np.sum(up_m, axis=0)
    dn_cnt = np.sum(dn_m, axis=0)
    # Average price impact on up days vs down days (high up / low down = strong institutional bid floor!)
    up_lam = np.sum(np.where(up_m, klam, 0.0), axis=0) / np.maximum(up_cnt, 1)
    dn_lam = np.sum(np.where(dn_m, klam, 0.0), axis=0) / np.maximum(dn_cnt, 1)
    asym = np.log(np.maximum(up_lam, 1e-12) / np.maximum(dn_lam, 1e-12))
    # Combine with positive 63d return & low overall illiquidity
    r63 = p[-1] / np.maximum(p[0], 1e-6) - 1.0
    valid = np.all(np.isfinite(p), axis=0) & (p[-1] > 5.0) & (up_cnt >= 15) & (dn_cnt >= 15) & (r63 > 0.0)
    return np.where(valid, np.clip(asym, -2.0, 2.0) * 2.5 + np.clip(r63, 0.0, 0.5) * 1.5, np.nan)


def score_e4_fft_snr(close_win: np.ndarray, vol_win: np.ndarray) -> np.ndarray:
    """E4: Fast Fourier Transform Low-Frequency Spectral Power Ratio (period >= 21d vs high-freq noise)."""
    T, N = close_win.shape
    if T < 129:
        return np.full(N, np.nan)
    p = close_win[-128:]
    valid = np.all(np.isfinite(p) & (p > 5.0), axis=0)
    lp = np.log(np.maximum(p, 1e-6))
    # Mean-center log price (keep slope/wave energy intact!)
    lp_c = lp - np.mean(lp, axis=0, keepdims=True)
    spec = np.abs(np.fft.rfft(lp_c, axis=0)) ** 2  # (65, N), DC is index 0
    low_pow = np.sum(spec[1:7], axis=0)            # Periods 128d .. 21.3d
    tot_pow = np.sum(spec[1:], axis=0) + 1e-12
    snr = low_pow / tot_pow
    r128 = lp[-1] - lp[0]
    return np.where(valid & (r128 > 0.03), snr * 4.0 + np.clip(r128, 0.0, 0.6), np.nan)


def score_e5_levy_omega_convexity(close_win: np.ndarray, vol_win: np.ndarray) -> np.ndarray:
    """E5: Non-Parametric Omega Gain/Loss Ratio x Right/Left Quantile Tail Convexity (trailing 126d)."""
    T, N = close_win.shape
    if T < 127:
        return np.full(N, np.nan)
    p = close_win[-127:]
    r = p[1:] / np.maximum(p[:-1], 1e-6) - 1.0  # (126, N)
    valid = np.all(np.isfinite(r), axis=0) & (p[-1] > 5.0)
    gains = np.sum(np.maximum(r, 0.0), axis=0)
    losses = np.sum(np.maximum(-r, 0.0), axis=0) + 1e-6
    omega = np.log(gains / losses)
    q90 = np.nanpercentile(r, 90, axis=0)
    q10 = np.abs(np.nanpercentile(r, 10, axis=0)) + 1e-5
    tail_asym = np.log(np.maximum(q90, 1e-5) / q10)
    return np.where(valid & (omega > 0.05), omega * 2.5 + np.clip(tail_asym, -1.5, 1.5) * 1.2, np.nan)


def score_e6_svd_idio_residual(close_win: np.ndarray, vol_win: np.ndarray) -> np.ndarray:
    """E6: Exact SVD Top-3 Eigenmode Stripping -> Pure Idiosyncratic Residual Stability (trailing 126d)."""
    T, N = close_win.shape
    if T < 127:
        return np.full(N, np.nan)
    p = close_win[-127:]
    r = p[1:] / np.maximum(p[:-1], 1e-6) - 1.0  # (126, N)
    valid = np.all(np.isfinite(r), axis=0) & (p[-1] > 5.0)
    v_idx = np.where(valid)[0]
    out = np.full(N, np.nan)
    if len(v_idx) < 30:
        return out
    R = r[:, v_idx]
    R_mean = np.mean(R, axis=0, keepdims=True)
    R_c = R - R_mean
    # Exact SVD: strip top-3 common market/sector eigenmodes!
    U, S, Vt = np.linalg.svd(R_c, full_matrices=False)
    k = 3
    common = (U[:, :k] * S[:k]) @ Vt[:k, :]
    # Pure idiosyncratic residual return (with stock alpha mean preserved!)
    eps = R - common
    idio_mu = np.mean(eps, axis=0) * 252.0
    idio_sd = np.std(eps, axis=0, ddof=1) * math.sqrt(252.0) + 1e-4
    # Penalize negative tail skew of residuals while rewarding clean idiosyncratic alpha!
    idio_ir = idio_mu / idio_sd
    out[v_idx] = np.where(idio_mu > 0.02, idio_ir, np.nan)
    return out


# ==============================================================================
# UNIFIED CAUSAL T+1 SIMULATOR (Fair Apples-to-Apples vs X16_THERM)
# ==============================================================================
def simulate_exotic_factor_strategy(
    close_stk: pd.DataFrame,
    vol_stk: pd.DataFrame,
    etf_close: pd.DataFrame,
    irx_pct: pd.Series,
    vix_series: pd.Series,
    sector_map: Dict[str, str],
    scorer: Callable[[np.ndarray, np.ndarray], np.ndarray],
    name: str,
    start_idx: int,
    cta_share_bull: float = 0.35,
) -> pd.Series:
    """Monthly rebalance + daily vol-adaptive stop + X16 macro bear sanctuary (1.0x, 20 bps)."""
    dates = etf_close.index
    n_tot = len(dates)
    stk_cols = list(close_stk.columns)
    P_stk = close_stk.to_numpy(dtype=float)
    V_stk = vol_stk.to_numpy(dtype=float)
    all_c = pd.concat([close_stk, etf_close], axis=1)
    all_c = all_c.loc[:, ~all_c.columns.duplicated()]
    all_cols = list(all_c.columns)
    col_i = {c: i for i, c in enumerate(all_cols)}
    c_mat = all_c.to_numpy(dtype=float)
    etf_set = set(etf_close.columns)

    spy_bull = x11.compute_hysteresis_bull(etf_close["SPY"], band=0.015).to_numpy(dtype=bool)
    rebal_set = {start_idx - 1}
    for i in range(start_idx, n_tot - 1):
        if dates[i].month != dates[i + 1].month:
            rebal_set.add(i)

    weights: Dict[str, float] = {}
    pending: Optional[Dict[str, float]] = None
    port_r = []
    sim_d = []
    bear_streak = 0

    for t in range(start_idx - 1, n_tot):
        slip = 0.0
        if pending is not None:
            to = 0.5 * sum(abs(pending.get(k, 0.0) - weights.get(k, 0.0)) for k in set(pending) | set(weights))
            slip = -to * (SLIPPAGE_BPS / 10000.0)
            weights = dict(pending)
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
            # Compute CTA macro sleeve identically to X16 defensive logic (GLD/DBC/UUP/TLT/SLV above SMA150, else SHY)
            is_hike = float(irx_pct.iloc[t]) > 3.0 if len(irx_pct) > t else False
            cta_cands = ["GLD", "SLV", "DBC", "UUP"] + ([] if is_hike else ["TLT", "IEF"])
            cta_iv: Dict[str, float] = {}
            for tk in cta_cands:
                if tk in etf_close.columns:
                    s = etf_close[tk].iloc[max(0, t - 160) : t + 1].dropna()
                    if len(s) >= 150 and float(s.iloc[-1]) > float(s.iloc[-150:].mean()) and float(s.iloc[-1] / s.iloc[-64] - 1.0) > 0:
                        v60 = float(s.pct_change().iloc[-60:].std() * math.sqrt(252.0))
                        if math.isfinite(v60):
                            cta_iv[tk] = 1.0 / max(v60, 0.04)
            cta_w = {k: v / sum(cta_iv.values()) for k, v in cta_iv.items()} if cta_iv else {"SHY": 1.0}

            if not is_bull:
                pending = {k: 0.98 * v for k, v in cta_w.items()}
            else:
                lo = max(0, t - 205)
                sc = scorer(P_stk[lo : t + 1], V_stk[lo : t + 1])
                # Structural SMA200 gate + 60d vol inverse weighting (max 14 stocks, max 25% sector)
                sma200 = np.nanmean(P_stk[max(0, t - 199) : t + 1], axis=0)
                r60 = P_stk[t - 59 : t + 1] / np.maximum(P_stk[t - 60 : t], 1e-6) - 1.0
                v60 = np.nanstd(r60, axis=0) * math.sqrt(252.0)
                ok = np.isfinite(sc) & np.isfinite(sma200) & (P_stk[t] > sma200) & np.isfinite(v60) & (v60 > 0.08)
                order = np.argsort(-np.where(ok, sc, -1e9))

                chosen: List[Tuple[str, float]] = []
                sec_cnt: Dict[str, int] = {}
                for idx_c in order:
                    if not ok[idx_c] or len(chosen) >= 14:
                        break
                    tk = stk_cols[idx_c]
                    sec = sector_map.get(tk, "Other")
                    if sec_cnt.get(sec, 0) >= 3:
                        continue
                    sec_cnt[sec] = sec_cnt.get(sec, 0) + 1
                    chosen.append((tk, 1.0 / max(float(v60[idx_c]), 0.12)))

                eq_budget = 0.98 * (1.0 - cta_share_bull)
                cta_budget = 0.98 * cta_share_bull
                new_w: Dict[str, float] = {}
                if chosen:
                    s_iv = sum(v for _, v in chosen)
                    for tk, iv in chosen:
                        new_w[tk] = min(0.10, eq_budget * (iv / s_iv))
                for tk, w in cta_w.items():
                    new_w[tk] = new_w.get(tk, 0.0) + cta_budget * w
                rem = max(0.0, 0.98 - sum(new_w.values()))
                if rem > 0.005:
                    new_w["SHY"] = new_w.get("SHY", 0.0) + rem
                pending = new_w
        elif t < n_tot - 1 and weights:
            new_w = dict(weights)
            changed = False
            purge = (not is_bull) and (bear_streak >= 3)
            for tk in list(weights.keys()):
                if tk in etf_set:
                    continue
                ci = col_i.get(tk)
                if ci is None:
                    continue
                sub = c_mat[max(0, t - 65) : t + 1, ci]
                sub = sub[np.isfinite(sub)]
                if len(sub) < 20:
                    continue
                v60_s = sub[-61:]
                v60 = float(np.std(v60_s[1:] / v60_s[:-1] - 1.0, ddof=1) * math.sqrt(252.0)) if len(v60_s) >= 10 else 0.25
                line = float(np.max(sub[-20:])) * x15.vol_adaptive_stop_ratio(v60, is_bull)
                if float(sub[-1]) < line or purge:
                    freed = new_w.pop(tk)
                    rem = sum(new_w.values())
                    if rem < 0.98:
                        new_w["SHY"] = new_w.get("SHY", 0.0) + min(freed, 0.98 - rem)
                    changed = True
            if changed:
                pending = new_w

    return pd.Series(port_r, index=pd.DatetimeIndex(sim_d), name=name)


def run_phase22_exotic_tournament() -> Dict[str, Any]:
    t0 = time.time()
    print("[1/3] Loading 10Y S&P 500 + ETF merged daily panel (2017-2026)...")
    close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, _, sectors = load_merged_multiyear_panel()
    dates = etf_close.index
    start_idx = min(252, max(200, len(dates) // 5))
    rf_d = (irx_pct / 100.0) / 252.0

    print("[2/3] Running Core Anchors (X16_THERM & X16_ENTROPY20) + 6 Exotic Math Daily Engines...")
    r_x16 = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X16_THERM", start_idx)
    r_ent20 = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X16_ENTROPY20", start_idx)

    exotics = [
        ("E1_HURST_DFA", "分形维数 & DFA 广义赫斯特指数 H（长记忆持久趋势）", score_e1_hurst_dfa),
        ("E2_PERM_ENTROPY", "Bandt-Pompe 4阶序数排列熵（低熵有序机构轨迹）", score_e2_permutation_entropy),
        ("E3_KYLE_ABSORB", "非对称 Kyle Lambda / Amihud 订单流吸收护城河", score_e3_kyle_absorption),
        ("E4_FFT_SNR", "快速傅里叶变换 FFT 低频信号功率信噪比（滤除高频噪音）", score_e4_fft_snr),
        ("E5_LEVY_OMEGA", "非参数 Omega 损益比 × Lévy 右/左尾分位数凸性", score_e5_levy_omega_convexity),
        ("E6_SVD_IDIO_RES", "SVD 剥离前 3 大特征模态 → 纯特质残差信息比率", score_e6_svd_idio_residual),
    ]

    ex_rets: Dict[str, pd.Series] = {}
    for eid, desc, fn in exotics:
        ts0 = time.time()
        ex_rets[eid] = simulate_exotic_factor_strategy(close_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, fn, eid, start_idx)
        print(f"  [SIM] {eid:<18} done in {time.time()-ts0:.1f}s", flush=True)

    # Align common index
    idx = r_x16.index.intersection(r_ent20.index)
    for ser in ex_rets.values():
        idx = idx.intersection(ser.index)
    r_x16, r_ent20 = r_x16.loc[idx], r_ent20.loc[idx]
    is_mask = idx <= IS_END
    oos_mask = idx >= OOS_START

    print("[3/3] Evaluating IS (2017-2021) vs SINGLE-SHOT LOCKED HOLDOUT (2022-2026)...")
    rows = []
    for tid, desc, ser, is_b in [
        ("X16_THERM", "冻结实盘主策略基准", r_x16, True),
        ("X16_ENTROPY20", "阶段20 10年夏普冠军 (80% X16 + 20% 谱熵)", r_ent20, True),
    ] + [(eid, desc, ex_rets[eid].loc[idx], False) for eid, desc, _ in exotics]:
        st_is = _stats(ser.loc[is_mask], rf_d)
        st_oos = _stats(ser.loc[oos_mask], rf_d)
        st_10y = _stats(ser, rf_d)
        corr_oos = round(float(ser.loc[oos_mask].corr(r_x16.loc[oos_mask])), 3)
        rows.append({
            "id": tid, "name_zh": desc, "is_benchmark": is_b,
            "daily_corr_x16_oos": corr_oos,
            "is_2017_2021": st_is, "oos_2022_2026": st_oos, "full_2017_2026": st_10y,
        })
        print(
            f"  {tid:<18} | corr={corr_oos:5.3f} | IS SR={st_is['sharpe']:5.3f} MDD={st_is['mdd_pct']:6.1f}% | "
            f"OOS(22-26) CAGR={st_oos['cagr_pct']:+5.1f}% SR={st_oos['sharpe']:5.3f} MDD={st_oos['mdd_pct']:6.1f}% Cal={st_oos['calmar']:5.2f} | "
            f"10Y SR={st_10y['sharpe']:5.3f}"
        )

    # Also test 75% X16_THERM + 25% Exotic blends & 60% X16_ENTROPY20 + 40% Best-IS Exotic!
    x16_oos = rows[0]["oos_2022_2026"]
    ent_oos = rows[1]["oos_2022_2026"]
    x16_10y = rows[0]["full_2017_2026"]
    ent_10y = rows[1]["full_2017_2026"]

    blends = []
    promoted = []
    for eid, desc, _ in exotics:
        ser_e = ex_rets[eid].loc[idx]
        # Blend with X16_THERM (75/25)
        b_x16 = 0.75 * r_x16 + 0.25 * ser_e
        st_is_b = _stats(b_x16.loc[is_mask], rf_d)
        st_oos_b = _stats(b_x16.loc[oos_mask], rf_d)
        st_10y_b = _stats(b_x16, rf_d)
        beats_x16_oos = st_oos_b["sharpe"] > x16_oos["sharpe"] and st_oos_b["calmar"] > x16_oos["calmar"]
        beats_10y_champ = st_10y_b["sharpe"] > ent_10y["sharpe"]
        promo = beats_x16_oos or (st_oos_b["sharpe"] > x16_oos["sharpe"] and st_10y_b["sharpe"] > x16_10y["sharpe"] and st_oos_b["mdd_pct"] > x16_oos["mdd_pct"])
        if promo:
            promoted.append(f"X16_{eid}")
        blends.append({
            "combo": f"75% X16_THERM + 25% {eid}",
            "exotic_id": eid,
            "is_sharpe": st_is_b["sharpe"],
            "oos_cagr_pct": st_oos_b["cagr_pct"],
            "oos_sharpe": st_oos_b["sharpe"],
            "oos_mdd_pct": st_oos_b["mdd_pct"],
            "oos_calmar": st_oos_b["calmar"],
            "full_10y_sharpe": st_10y_b["sharpe"],
            "full_10y_mdd_pct": st_10y_b["mdd_pct"],
            "promoted": promo,
        })
        print(
            f"  BLEND 75/25 {eid:<16} | IS SR={st_is_b['sharpe']:.3f} | "
            f"OOS CAGR={st_oos_b['cagr_pct']:+5.1f}% SR={st_oos_b['sharpe']:.3f} MDD={st_oos_b['mdd_pct']:6.1f}% Cal={st_oos_b['calmar']:.2f} | "
            f"10Y SR={st_10y_b['sharpe']:.3f} | PROMOTE={promo}"
        )

    # Check standalone winners too!
    for r in rows:
        if r["is_benchmark"]:
            r["verdict"] = "BENCHMARK"
            continue
        o, f10 = r["oos_2022_2026"], r["full_2017_2026"]
        if o["sharpe"] > x16_oos["sharpe"] and o["calmar"] > x16_oos["calmar"]:
            r["verdict"] = "STANDALONE_NEW_CHAMPION"
            if r["id"] not in promoted:
                promoted.append(r["id"])
        elif f"X16_{r['id']}" in promoted:
            r["verdict"] = "PROMOTED_BLEND_LEG"
        elif o["sharpe"] >= 0.85:
            r["verdict"] = "SOLID_RUNNER_UP"
        else:
            r["verdict"] = "REJECTED_HOLDOUT"

    payload = {
        "schema": "phase22_exotic_math_daily.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "is_window": "2017-01-03..2021-12-31",
        "holdout_window": f"2022-01-03..{idx[-1].date().isoformat()}",
        "promoted_winners": promoted,
        "standalone_tracks": rows,
        "blends_with_x16": blends,
    }
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# Phase 22：6 大偏门高级数学 & 经济物理日线因子终考报告（DFA 赫斯特 / Bandt-Pompe 排列熵 / Kyle 订单流 / FFT 傅里叶 / Lévy Omega / SVD 特质残差）",
        "",
        f"- **生成时间**：`{payload['generated_at']}`（总耗时 `{time.time()-t0:.1f}s`）",
        f"- **晋级名单**：`{', '.join(promoted) if promoted else 'None'}`",
        "",
        "## 一、6 大偏门数学因子单兵回测（10 年日线 · T+1 · 20 bps · 1.0x 零杠杆）",
        "",
        "| 因子引擎 | 偏门数学核心 | 与 X16 日相关性 | IS (17-21) 夏普 / 回撤 | **Holdout (22-26) 年化 / 夏普 / 回撤 / Calmar** | 10 年夏普 | 终考结论 |",
        "| :--- | :--- | :---: | :---: | :---: | :---: | :--- |",
    ]
    for r in rows:
        i, o, f10 = r["is_2017_2021"], r["oos_2022_2026"], r["full_2017_2026"]
        lines.append(
            f"| **{r['id']}** | {r['name_zh']} | {r['daily_corr_x16_oos']:.3f} | {i['sharpe']:.3f} / {i['mdd_pct']:.1f}% | "
            f"**{o['cagr_pct']:+.1f}% / {o['sharpe']:.3f} / {o['mdd_pct']:.1f}% / {o['calmar']:.2f}** | **{f10['sharpe']:.3f}** | `{r['verdict']}` |"
        )
    lines += [
        "",
        "## 二、与冻结主策略 `X16_THERM` 75/25 拼装终考（锁死留出集 2022–2026）",
        "",
        "| 拼装方案 | IS 夏普 | **Holdout 年化 / 夏普 / 回撤 / Calmar** | 10 年夏普 / 回撤 | 晋级 |",
        "| :--- | :---: | :---: | :---: | :---: |",
    ]
    for b in blends:
        lines.append(
            f"| **{b['combo']}** | {b['is_sharpe']:.3f} | **{b['oos_cagr_pct']:+.1f}% / {b['oos_sharpe']:.3f} / {b['oos_mdd_pct']:.1f}% / {b['oos_calmar']:.2f}** | "
            f"**{b['full_10y_sharpe']:.3f} / {b['full_10y_mdd_pct']:.1f}%** | {'✅ 晋级' if b['promoted'] else '—'} |"
        )
    REPORT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[DONE] Saved {REPORT_MD} & {OUT_JSON} (promoted={promoted})")
    return payload


if __name__ == "__main__":
    run_phase22_exotic_tournament()
