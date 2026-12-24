#!/usr/bin/env python3
"""Phase 34 Research: Institutional 11-Factor Alpha Factory (IC/ICIR Audit + Orthogonality + IS-Frozen Fusion).

STRICTLY OFFLINE RESEARCH ONLY:
  - NEVER modifies frozen 1.0x long-only X16_THERM or production US-50000-001 ledgers!
  - Strict 1.00x ZERO LEVERAGE everywhere (gross = sum(|w_i|) <= 1.00), T+1 execution,
    20 bps round-trip slippage, 75 bps/yr single-stock borrow (40 bps ETF borrow),
    +15% short-squeeze stop, Excess Sharpe strictly subtracting daily ^IRX.
  - SINGLE-SHOT LOCKED HOLDOUT: IS (2017-2021) vs Blind Holdout (2022-2026).

11 Distinct Academic, Microstructure & Multi-Asset Factors Tested Honestly:
  [Cross-Sectional Equity L/S Factors (1.0x Market-Neutral, 20 bps + 75 bps borrow)]
  F1_IDIO_MOM           : Idiosyncratic Momentum (Blitz-Huij-Martens JFE 2011) — CAPM+Sector residual trend / res-vol
  F2_FROG_IN_THE_PAN    : Information Discreteness / Frog-in-the-Pan (Da-Gurun-Warachka RFS 2014) — steady continuous gains
  F3_AMIHUD_VOL_CONFIRM : Amihud Illiquidity & Relative Volume-Confirmed Trend (Amihud 2002 / WorldQuant)
  F4_RIGHT_TAIL_CONVEX  : Large-Cap Right-Tail Convexity Breakout (Positive MAX5 + Upside Skewness; anti-sleeper)
  F5_ASYM_BETA_SEMI     : Upside-minus-Downside Beta & Semivariance Asymmetry (Ang-Chen-Xing RFS 2006)
  F6_52W_HIGH_ANCHOR    : 52-Week High Behavioral Anchoring (George-Hwang JF 2004)
  F7_INTRADAY_OVERNIGHT : Institutional Intraday minus Overnight Gap Flow (Lou-Polk-Skouras JFE 2019)
  F8_HURST_VR_ADAPTIVE  : Rolling 63d Variance-Ratio VR(5) Adaptive Trend / Reversion Regime Switch
  F9_INTRADAY_3D_REV    : Gap-Stripped 3-Day Intraday Liquidity Reversal (fades pure regular-hours overshoot, ignores earnings gaps)

  [Long-Only / Cross-Asset Factor Engines (1.0x Zero Leverage, 0 Shorting)]
  F10_MULTI_HORIZON_CTA : 12-ETF Multi-Horizon (20d/63d/126d) Inv-Vol Long-Only Trend + SHY Cash Floor
  F11_IDIO_FROG_LONG    : 1.0x Long-Only S&P 500 Top-15 [F1 Idio-Mom + F2 Frog-in-Pan + F4 Convexity] (Bull) / UUP+GLD+SHY (Bear)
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
from scipy.stats import spearmanr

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
OUT_JSON = DATA_DIR / "phase34_factor_factory.json"
REPORT_MD = ROOT / "docs" / "PHASE34_FACTOR_ALPHA_FACTORY_REPORT.md"

FACTOR_META: Dict[str, Tuple[str, str, int]] = {
    "F1_IDIO_MOM": ("残差特质动量 (Blitz-Huij JFE)", "剥离大盘SPY与行业Beta后的126日纯特质残差动量/残差波动率", 20),
    "F2_FROG_IN_THE_PAN": ("温水煮青蛙连续信息 (Da-Gurun RFS)", "126日累计收益 × 每日小幅稳步连涨离散度(惩罚单日暴涨脉冲股)", 20),
    "F3_AMIHUD_VOL_CONFIRM": ("Amihud流动性量价确认 (Amihud/WQ)", "20日趋势 × 相对成交额放量比率 × 流动性冲击倒数", 10),
    "F4_RIGHT_TAIL_CONVEX": ("大盘右尾凸性突破 (MAX5正偏度)", "做多近42日具强右尾脉冲突破(MAX5高+正偏度)的AI/科技爆发股，做空滞涨死水股", 20),
    "F5_ASYM_BETA_SEMI": ("上下行Beta不对称度 (Ang-Chen RFS)", "126日大盘涨跌分拆：上行参与Beta减下行杀跌Beta + 半方差不对称", 20),
    "F6_52W_HIGH_ANCHOR": ("52周新高行为锚定 (George-Hwang JF)", "收盘价/过去252日最高价比率(行业中性化)，检验锚定效应", 20),
    "F7_INTRADAY_OVERNIGHT": ("盘中机构vs隔夜散户流 (Lou-Polk JFE)", "20日累计盘中收益(Close/Open)减隔夜跳空(Open/PrevClose)差值", 10),
    "F8_HURST_VR_ADAPTIVE": ("赫斯特方差比自适应 (VR5 Fractal)", "63日Lo-MacKinlay方差比VR(5)>1追趋势、<1做均值回归的体制切换", 10),
    "F9_INTRADAY_3D_REV": ("剔除隔夜缺口·3日盘中流动性反转", "剥离财报隔夜跳空陷阱，仅对过去3日盘中(Close/Open)超跌/超涨做行业中性反转", 5),
}


def _rank_zscore_sector(scores: np.ndarray, sector_ids: np.ndarray) -> np.ndarray:
    """Within-sector rank-normalised score in [-1, +1] (strictly cross-sectional at time t)."""
    out = np.full_like(scores, np.nan, dtype=float)
    valid = np.isfinite(scores)
    if valid.sum() < 20:
        return out
    for sid in np.unique(sector_ids[valid]):
        m = valid & (sector_ids == sid)
        cnt = int(m.sum())
        if cnt < 4:
            continue
        vals = scores[m]
        order = np.argsort(vals)
        ranks = np.empty(cnt, dtype=float)
        ranks[order] = np.linspace(-1.0, 1.0, cnt)
        out[m] = ranks
    return out


def _compute_all_9_factors_at_t(
    t: int,
    P: np.ndarray,
    O: np.ndarray,
    V: np.ndarray,
    R1: np.ndarray,
    spy_r1: np.ndarray,
    sector_ids: np.ndarray,
) -> Dict[str, np.ndarray]:
    """Compute all 9 strictly causal cross-sectional equity factor vectors at close of session t."""
    n = P.shape[1]
    c_now = P[t]
    base_ok = np.isfinite(c_now) & (c_now > 5.0) & np.isfinite(P[t - 252]) & (P[t - 252] > 1.0)
    r126_win = R1[t - 125 : t + 1]
    valid_cnt = np.isfinite(r126_win).sum(axis=0)
    ok = base_ok & (valid_cnt >= 110)

    out: Dict[str, np.ndarray] = {}
    if ok.sum() < 40:
        for fid in FACTOR_META:
            out[fid] = np.full(n, np.nan)
        return out

    r126_clean = np.where(np.isfinite(r126_win), r126_win, 0.0)
    r63_win = r126_clean[-63:]
    r42_win = r126_clean[-42:]
    r20_win = r126_clean[-20:]
    r5_win = r126_clean[-5:]

    # --- F1: Idiosyncratic Momentum ---
    spy126 = np.nan_to_num(spy_r1[t - 125 : t + 1], nan=0.0)
    spy_c = spy126 - spy126.mean()
    spy_var = max(float(np.dot(spy_c, spy_c)), 1e-8)
    stk_c = r126_clean - r126_clean.mean(axis=0, keepdims=True)
    beta_m = (spy_c @ stk_c) / spy_var
    res_m = r126_clean - np.outer(spy126, beta_m)
    res_sec = res_m.copy()
    for sid in np.unique(sector_ids[ok]):
        ms = ok & (sector_ids == sid)
        if ms.sum() >= 4:
            res_sec[:, ms] -= np.mean(res_m[:, ms], axis=1, keepdims=True)
    res_use = res_sec[:-5]
    idio_sum = res_use.sum(axis=0)
    idio_vol = np.std(res_use, axis=0) * math.sqrt(len(res_use)) + 1e-4
    out["F1_IDIO_MOM"] = _rank_zscore_sector(np.where(ok, idio_sum / idio_vol, np.nan), sector_ids)

    # --- F2: Frog-in-the-Pan Information Discreteness ---
    cum126 = P[t - 5] / np.maximum(P[t - 126], 1e-6) - 1.0
    pos_frac = (r126_clean[:-5] > 0.0).mean(axis=0)
    neg_frac = (r126_clean[:-5] < 0.0).mean(axis=0)
    id_disc = np.sign(cum126) * (neg_frac - pos_frac)
    out["F2_FROG_IN_THE_PAN"] = _rank_zscore_sector(np.where(ok, cum126 * (1.0 - 1.5 * id_disc), np.nan), sector_ids)

    # --- F3: Amihud Illiquidity & Volume-Confirmed Trend ---
    dvol = np.nan_to_num(P[t - 59 : t + 1] * np.maximum(V[t - 59 : t + 1], 0.0), nan=0.0)
    dvol_20 = np.mean(dvol[-20:], axis=0)
    dvol_60 = np.mean(dvol, axis=0)
    dvol_5 = np.mean(dvol[-5:], axis=0)
    amihud20 = np.mean(np.abs(r20_win) / np.maximum(dvol[-20:], 1e4), axis=0)
    rel_vol = np.clip(dvol_5 / np.maximum(dvol_60, 1e4), 0.3, 3.0)
    ret20 = P[t] / np.maximum(P[t - 20], 1e-6) - 1.0
    out["F3_AMIHUD_VOL_CONFIRM"] = _rank_zscore_sector(
        np.where(ok & (dvol_20 > 1e6), ret20 * np.log1p(rel_vol) - 0.25 * np.log1p(amihud20 * 1e9), np.nan),
        sector_ids,
    )

    # --- F4: Large-Cap Right-Tail Convexity Breakout (Positive MAX5 + Upside Skewness) ---
    sorted42 = np.sort(r42_win, axis=0)
    max5 = sorted42[-5:].mean(axis=0)
    vol42 = np.std(r42_win, axis=0) + 1e-5
    z42 = (r42_win - r42_win.mean(axis=0, keepdims=True)) / vol42
    skew42 = np.mean(z42 ** 3, axis=0)
    med_m5 = max(float(np.median(max5[ok])), 1e-4)
    out["F4_RIGHT_TAIL_CONVEX"] = _rank_zscore_sector(
        np.where(ok, (max5 / med_m5) + 0.15 * np.clip(skew42, -3, 3), np.nan),
        sector_ids,
    )

    # --- F5: Upside-minus-Downside Beta & Semivariance Asymmetry ---
    up_mask = spy126 > 0.0
    dn_mask = spy126 < 0.0
    if up_mask.sum() >= 20 and dn_mask.sum() >= 20:
        su = spy126[up_mask] - spy126[up_mask].mean()
        sd = spy126[dn_mask] - spy126[dn_mask].mean()
        ru = r126_clean[up_mask] - r126_clean[up_mask].mean(axis=0, keepdims=True)
        rd = r126_clean[dn_mask] - r126_clean[dn_mask].mean(axis=0, keepdims=True)
        beta_up = (su @ ru) / max(float(np.dot(su, su)), 1e-8)
        beta_dn = (sd @ rd) / max(float(np.dot(sd, sd)), 1e-8)
        rs_up = np.mean(np.maximum(0.0, r63_win) ** 2, axis=0)
        rs_dn = np.mean(np.minimum(0.0, r63_win) ** 2, axis=0)
        semi_asym = (rs_up - rs_dn) / np.maximum(rs_up + rs_dn, 1e-8)
        f5_raw = np.where(ok, (beta_up - beta_dn) + 1.5 * semi_asym, np.nan)
    else:
        f5_raw = np.full(n, np.nan)
    out["F5_ASYM_BETA_SEMI"] = _rank_zscore_sector(f5_raw, sector_ids)

    # --- F6: 52-Week High Behavioral Anchoring ---
    p252 = np.where(np.isfinite(P[t - 252 : t + 1]), P[t - 252 : t + 1], -1.0)
    hi252 = np.max(p252, axis=0)
    out["F6_52W_HIGH_ANCHOR"] = _rank_zscore_sector(np.where(ok & (hi252 > 0), c_now / np.maximum(hi252, 1e-6), np.nan), sector_ids)

    # --- F7: Institutional Intraday minus Overnight Gap Flow (20d) ---
    o_w = O[t - 19 : t + 1]
    c_w = P[t - 19 : t + 1]
    pc_w = P[t - 20 : t]
    intra_r = np.where((o_w > 0) & np.isfinite(o_w) & np.isfinite(c_w), c_w / np.maximum(o_w, 1e-6) - 1.0, 0.0)
    over_r = np.where((pc_w > 0) & np.isfinite(pc_w) & np.isfinite(o_w), o_w / np.maximum(pc_w, 1e-6) - 1.0, 0.0)
    intra_sum = np.clip(intra_r, -0.15, 0.15).sum(axis=0)
    over_sum = np.clip(over_r, -0.15, 0.15).sum(axis=0)
    out["F7_INTRADAY_OVERNIGHT"] = _rank_zscore_sector(np.where(ok, intra_sum - over_sum, np.nan), sector_ids)

    # --- F8: Rolling 63d Variance-Ratio VR(5) Adaptive Switch ---
    v1 = np.var(r63_win, axis=0) + 1e-8
    r5_roll = np.array([r63_win[i : i + 5].sum(axis=0) for i in range(0, len(r63_win) - 4)])
    vr5 = np.var(r5_roll, axis=0) / (5.0 * v1)
    r20_sum = r20_win.sum(axis=0)
    r5_sum = r5_win.sum(axis=0)
    adapt = np.where(vr5 > 1.05, r20_sum, np.where(vr5 < 0.95, -r5_sum, 0.3 * r20_sum - 0.3 * r5_sum))
    out["F8_HURST_VR_ADAPTIVE"] = _rank_zscore_sector(np.where(ok, adapt, np.nan), sector_ids)

    # --- F9: Gap-Stripped 3-Day Intraday Liquidity Reversal (pure regular-hours overshoot fade) ---
    o3 = O[t - 2 : t + 1]
    c3 = P[t - 2 : t + 1]
    ir3 = np.where((o3 > 0) & np.isfinite(o3) & np.isfinite(c3), c3 / np.maximum(o3, 1e-6) - 1.0, 0.0)
    # Strip stocks with huge overnight earnings gap (>4% abs) so we never fade earnings shocks!
    ov3 = np.abs(np.where((P[t - 3 : t] > 0) & np.isfinite(P[t - 3 : t]) & np.isfinite(o3), o3 / np.maximum(P[t - 3 : t], 1e-6) - 1.0, 0.0))
    no_gap_shock = np.max(ov3, axis=0) < 0.04
    vol20 = np.std(r20_win, axis=0) + 1e-4
    # Fade negative 3-day intraday liquidity overshoot (z-scored by stock's own 20d vol)
    f9_raw = np.where(ok & no_gap_shock, -np.clip(ir3, -0.10, 0.10).sum(axis=0) / (vol20 * math.sqrt(3.0)), np.nan)
    out["F9_INTRADAY_3D_REV"] = _rank_zscore_sector(f9_raw, sector_ids)

    return out


def _simulate_f10_multi_horizon_cta(etf_close: pd.DataFrame, irx_pct: pd.Series, start_idx: int) -> Tuple[pd.Series, Dict[str, Any]]:
    """1.0x Long-Only 12-ETF Multi-Horizon (20d/63d/126d) Inv-Vol Trend with SHY Cash Floor."""
    universe = [c for c in ("SPY", "QQQ", "EFA", "EEM", "GLD", "SLV", "DBC", "UUP", "TLT", "IEF", "TIP", "LQD") if c in etf_close.columns]
    dates = etf_close.index
    P = etf_close[universe].ffill().to_numpy(dtype=float)
    weights_by_day: Dict[int, Dict[str, float]] = {}

    for t in range(start_idx - 1, len(dates) - 1, 5):
        if t < 130:
            continue
        iv: Dict[str, float] = {}
        for j, tk in enumerate(universe):
            p_now = P[t, j]
            if not (math.isfinite(p_now) and p_now > 0):
                continue
            r20 = p_now / max(P[t - 20, j], 1e-6) - 1.0
            r63 = p_now / max(P[t - 63, j], 1e-6) - 1.0
            r126 = p_now / max(P[t - 126, j], 1e-6) - 1.0
            # Multi-horizon trend conviction score in [0, 1]
            sig = (1.0 if r20 > 0 else 0.0) * 0.25 + (1.0 if r63 > 0 else 0.0) * 0.40 + (1.0 if r126 > 0 else 0.0) * 0.35
            if sig >= 0.60:
                dr = P[t - 59 : t + 1, j] / np.maximum(P[t - 60 : t, j], 1e-6) - 1.0
                v60 = float(np.std(dr, ddof=1) * math.sqrt(252.0))
                iv[tk] = sig / max(v60, 0.05)
        w_t: Dict[str, float] = {}
        if iv:
            # Cap single ETF <= 28%, allocate up to 96% proportional to trend breadth
            scale = min(0.96, 0.16 * len(iv))
            tot = sum(iv.values())
            for k, v in iv.items():
                w_t[k] = min(0.28, (v / tot) * scale)
        rem = max(0.0, 0.98 - sum(w_t.values()))
        if rem > 0.01 and "SHY" in etf_close.columns:
            w_t["SHY"] = rem
        weights_by_day[t] = w_t

    return _simulate_gross1_ls_engine(etf_close, irx_pct, weights_by_day, start_idx=start_idx, borrow_ann=ETF_BORROW_ANN)


def _quantstats_brief(rets: pd.Series) -> Dict[str, Any]:
    r = rets.dropna()
    if len(r) < 40:
        return {}
    m = (1.0 + r).resample("ME").prod() - 1.0
    arr = m.to_numpy(dtype=float)
    rf_m = (1.0 + 0.026) ** (1.0 / 12.0) - 1.0
    ex = arr - rf_m
    ann_ret = float((np.prod(1.0 + arr) ** (12.0 / max(len(arr), 1)) - 1.0))
    down = np.minimum(0.0, ex)
    dd_ann = float(np.sqrt(np.mean(down ** 2)) * math.sqrt(12.0))
    sortino = (ann_ret - 0.026) / dd_ann if dd_ann > 1e-8 else 0.0
    p05 = float(np.percentile(arr, 5))
    cvar95 = float(np.mean(arr[arr <= p05])) if np.any(arr <= p05) else p05
    eq = np.cumprod(1.0 + arr)
    ulcer = float(np.sqrt(np.mean((eq / np.maximum.accumulate(eq) - 1.0) ** 2)))
    gains = float(np.sum(np.maximum(0.0, ex)))
    losses = float(np.sum(np.maximum(0.0, -ex)))
    omega = min(9.99, gains / losses) if losses > 1e-8 else 9.99
    return {
        "sortino": round(sortino, 2),
        "omega": round(omega, 2),
        "cvar_95_monthly_pct": round(cvar95 * 100.0, 2),
        "ulcer_index_pct": round(ulcer * 100.0, 2),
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
    s2022 = r.loc[(r.index >= "2022-01-01") & (r.index <= "2022-12-31")]
    stress_2022 = round((float((1.0 + s2022).prod()) - 1.0) * 100.0, 2) if len(s2022) > 10 else 0.0
    common_x = oos_r.index.intersection(x16_rets.index)
    corr_x = round(float(oos_r.loc[common_x].corr(x16_rets.loc[common_x])), 3) if len(common_x) > 30 else 0.0
    common_p = oos_r.index.intersection(p29_rets.index)
    corr_p = round(float(oos_r.loc[common_p].corr(p29_rets.loc[common_p])), 3) if len(common_p) > 30 else 0.0
    return {
        "id": tid,
        "name_zh": name_zh,
        "is_benchmark": is_benchmark,
        "all_real_market_prices": True,
        "corr_x16_oos": corr_x,
        "corr_p29_oos": corr_p,
        "stress_2022_pct": stress_2022,
        "is_2017_2021": _stats(is_r, rf_d.reindex(is_r.index).ffill().fillna(0.0)),
        "oos_2022_2026": _stats(oos_r, rf_d.reindex(oos_r.index).ffill().fillna(0.0)),
        "full_2017_2026": _stats(r, rf_d.reindex(r.index).ffill().fillna(0.0)),
        "quantstats": _quantstats_brief(r),
        "diagnostics": diagnostics or {},
    }


def main() -> int:
    t0 = time.time()
    print("[Phase 34] Loading 10Y S&P 500 + ETF multi-year panel...")
    close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, ibit, sectors = load_merged_multiyear_panel()
    dates = etf_close.index
    start_idx = min(252, max(200, len(dates) // 5))
    rf_d = (irx_pct / 100.0) / 252.0
    cols = list(close_stk.columns)
    P = close_stk.to_numpy(dtype=float)
    O = open_stk.reindex(index=dates, columns=cols).fillna(close_stk).to_numpy(dtype=float)
    V = vol_stk.reindex(index=dates, columns=cols).fillna(0.0).to_numpy(dtype=float)
    R1 = np.zeros_like(P)
    R1[1:] = P[1:] / np.maximum(P[:-1], 1e-6) - 1.0
    R1[~np.isfinite(R1)] = np.nan

    spy_s = etf_close["SPY"].ffill()
    spy_r1 = spy_s.pct_change().fillna(0.0).to_numpy(dtype=float)
    spy_sma200 = spy_s.rolling(200, min_periods=120).mean().to_numpy(dtype=float)
    spy_px = spy_s.to_numpy(dtype=float)

    sec_list = sorted(set(sectors.get(c, "Other") for c in cols))
    sec_to_id = {s: i for i, s in enumerate(sec_list)}
    sector_ids = np.array([sec_to_id[sectors.get(c, "Other")] for c in cols], dtype=int)

    fwd5 = np.full_like(P, np.nan)
    fwd20 = np.full_like(P, np.nan)
    fwd5[:-6] = P[6:] / np.maximum(P[1:-5], 1e-6) - 1.0
    fwd20[:-21] = P[21:] / np.maximum(P[1:-20], 1e-6) - 1.0

    print("[1/5] Running frozen benchmarks (X16_THERM, X16_ENTROPY20) & Phase 29 champion (P29_REAL_IS_OPT)...")
    x16_rets = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X16_THERM", start_idx)
    ent_rets = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X16_ENTROPY20", start_idx)
    extras_close, _ = load_extras_panel(dates)
    e2_crypto, _ = simulate_e2_crypto_trend(extras_close, irx_pct, start_idx)
    n2_pead, _ = simulate_n2_sec_pead_ls(close_stk, irx_pct, start_idx)
    n3_statarb, _ = simulate_n3_sector_statarb_rev(close_stk, irx_pct, sectors, start_idx)
    n4_cta, _ = simulate_n4_crisis_alpha_cta(etf_close, irx_pct, start_idx)

    idx_all = x16_rets.index
    p29_rets = (
        0.4973 * ent_rets.reindex(idx_all).fillna(0.0)
        + 0.2587 * n3_statarb.reindex(idx_all).fillna(0.0)
        + 0.1807 * e2_crypto.reindex(idx_all).fillna(0.0)
        + 0.0356 * n2_pead.reindex(idx_all).fillna(0.0)
        + 0.0185 * n4_cta.reindex(idx_all).fillna(0.0)
    )

    print("[2/5] Computing all 9 equity factors + F11 Long-Only Bull/Bear weights across 10 years...")
    ic5_is: Dict[str, List[float]] = {k: [] for k in FACTOR_META}
    ic5_oos: Dict[str, List[float]] = {k: [] for k in FACTOR_META}
    ic20_is: Dict[str, List[float]] = {k: [] for k in FACTOR_META}
    ic20_oos: Dict[str, List[float]] = {k: [] for k in FACTOR_META}
    ls_weights: Dict[str, Dict[int, Dict[str, float]]] = {k: {} for k in FACTOR_META}
    f11_lo_weights: Dict[int, Dict[str, float]] = {}

    is_cut_ts = pd.Timestamp(IS_END)
    oos_cut_ts = pd.Timestamp(OOS_START)
    all_px_df = pd.concat([close_stk, etf_close], axis=1)
    all_px_df = all_px_df.loc[:, ~all_px_df.columns.duplicated()]

    for step_k, t in enumerate(range(start_idx - 1, len(dates) - 1, 5)):
        f_map = _compute_all_9_factors_at_t(t, P, O, V, R1, spy_r1, sector_ids)
        dt_t = dates[t]
        f5 = fwd5[t]
        f20 = fwd20[t]

        for fid, (_, _, reb_days) in FACTOR_META.items():
            vec = f_map[fid]
            m5 = np.isfinite(vec) & np.isfinite(f5)
            if m5.sum() >= 30:
                c5 = float(spearmanr(vec[m5], f5[m5]).statistic)
                if math.isfinite(c5):
                    (ic5_is[fid] if dt_t <= is_cut_ts else ic5_oos[fid]).append(c5)
            if step_k % 4 == 0:
                m20 = np.isfinite(vec) & np.isfinite(f20)
                if m20.sum() >= 30:
                    c20 = float(spearmanr(vec[m20], f20[m20]).statistic)
                    if math.isfinite(c20):
                        (ic20_is[fid] if dt_t <= is_cut_ts else ic20_oos[fid]).append(c20)

            reb_mult = max(1, reb_days // 5)
            if step_k % reb_mult == 0:
                good = np.where(np.isfinite(vec))[0]
                if len(good) >= 60:
                    ord_g = good[np.argsort(vec[good])]
                    k_leg = min(25, len(ord_g) // 4)
                    w_t: Dict[str, float] = {}
                    per_w = 0.48 / k_leg
                    for i in ord_g[-k_leg:]:
                        w_t[cols[i]] = per_w
                    for i in ord_g[:k_leg]:
                        w_t[cols[i]] = -per_w
                    ls_weights[fid][t] = w_t

        # F11: Monthly (every 20 trading days) 1.0x Long-Only Stock Selection using [0.40*F1 + 0.35*F2 + 0.25*F4_CONVEX]
        if step_k % 4 == 0:
            is_bull_t = math.isfinite(spy_sma200[t]) and (spy_px[t] > spy_sma200[t])
            if is_bull_t:
                combo = 0.40 * f_map["F1_IDIO_MOM"] + 0.35 * f_map["F2_FROG_IN_THE_PAN"] + 0.25 * f_map["F4_RIGHT_TAIL_CONVEX"]
                # Also require stock > its own 200d SMA
                sma200_stk = np.nanmean(P[max(0, t - 199) : t + 1], axis=0)
                elig = np.where(np.isfinite(combo) & (P[t] > sma200_stk))[0]
                if len(elig) >= 15:
                    top15 = elig[np.argsort(combo[elig])[-15:]]
                    # Inv-vol weight top 15 + 2% cash floor
                    vol60 = np.std(np.nan_to_num(R1[t - 59 : t + 1, top15], nan=0.0), axis=0) + 1e-4
                    inv_v = 1.0 / np.maximum(vol60, 0.01)
                    inv_v /= inv_v.sum()
                    f11_lo_weights[t] = {cols[top15[k]]: float(inv_v[k] * 0.96) for k in range(len(top15))}
                else:
                    f11_lo_weights[t] = {"SHY": 0.98}
            else:
                # Defensive shield: UUP / GLD positive 63d trend, rest SHY
                dw: Dict[str, float] = {}
                for dtk in ("UUP", "GLD"):
                    if dtk in etf_close.columns and float(etf_close[dtk].iloc[t]) > float(etf_close[dtk].iloc[t - 63]):
                        dw[dtk] = 0.35
                dw["SHY"] = 0.98 - sum(dw.values())
                f11_lo_weights[t] = dw

    print("[3/5] Running strict 1.0x Zero-Leverage L/S & Long-Only simulations...")
    factor_reports: List[Dict[str, Any]] = []
    pod_rets: Dict[str, pd.Series] = {}
    tracks: List[Dict[str, Any]] = [
        _pack_track("X16_THERM", "【现役冻结基准】1.0x 纯多头主策略", x16_rets, rf_d, x16_rets, p29_rets, is_benchmark=True),
        _pack_track("P29_REAL_IS_OPT", "【现役无杠杆冠军】100%真价 1.0x 零杠杆 (SR 1.67)", p29_rets, rf_d, x16_rets, p29_rets, is_benchmark=True),
    ]

    def _ic_summary(arr: List[float], periods_yr: float) -> Tuple[float, float, float]:
        if len(arr) < 5:
            return 0.0, 0.0, 0.0
        a = np.asarray(arr, dtype=float)
        mu = float(np.mean(a))
        sd = float(np.std(a, ddof=1))
        icir = (mu / sd) * math.sqrt(periods_yr) if sd > 1e-8 else 0.0
        return round(mu, 4), round(icir, 2), round(float((a > 0).mean() * 100.0), 1)

    survivors_is: List[Tuple[str, float]] = []

    for fid, (title_zh, desc_zh, reb_days) in FACTOR_META.items():
        r_ls, diag_ls = _simulate_gross1_ls_engine(
            close_stk, irx_pct, ls_weights[fid], start_idx=start_idx, borrow_ann=STOCK_BORROW_ANN,
        )
        pod_rets[fid] = r_ls.reindex(idx_all).fillna(0.0)
        tr = _pack_track(fid, f"【新因子L/S·{reb_days}日】{title_zh}", pod_rets[fid], rf_d, x16_rets, p29_rets, diagnostics=diag_ls)

        ic5_i_mu, ic5_i_ir, _ = _ic_summary(ic5_is[fid], 50.4)
        ic5_o_mu, ic5_o_ir, _ = _ic_summary(ic5_oos[fid], 50.4)
        ic20_i_mu, ic20_i_ir, _ = _ic_summary(ic20_is[fid], 12.6)
        ic20_o_mu, ic20_o_ir, _ = _ic_summary(ic20_oos[fid], 12.6)

        is_sr = float(tr["is_2017_2021"]["sharpe"])
        oos_sr = float(tr["oos_2022_2026"]["sharpe"])
        passed_is = (is_sr >= 0.35) and (max(ic5_i_mu, ic20_i_mu) > 0.004)
        if passed_is:
            survivors_is.append((fid, is_sr))

        if passed_is and oos_sr >= 0.35:
            verdict_zh = "✅ 双样本通过 (真Alpha)"
        elif passed_is and oos_sr >= 0.0:
            verdict_zh = "🟡 IS通过 / OOS偏弱"
        elif (not passed_is) and oos_sr >= 0.30 and (ic5_i_mu > 0.008 and ic5_o_mu > 0.008):
            verdict_zh = "🟢 多头选股正IC (适合纯多)"
        else:
            verdict_zh = "❌ 证伪淘汰"

        factor_reports.append({
            "id": fid,
            "name_zh": title_zh,
            "formula_zh": desc_zh,
            "rebalance_days": reb_days,
            "ic5_is": ic5_i_mu, "ic5_is_ir": ic5_i_ir, "ic5_oos": ic5_o_mu, "ic5_oos_ir": ic5_o_ir,
            "ic20_is": ic20_i_mu, "ic20_is_ir": ic20_i_ir, "ic20_oos": ic20_o_mu, "ic20_oos_ir": ic20_o_ir,
            "is_sharpe": is_sr,
            "oos_sharpe": oos_sr,
            "full_sharpe": float(tr["full_2017_2026"]["sharpe"]),
            "full_cagr_pct": float(tr["full_2017_2026"]["cagr_pct"]),
            "full_mdd_pct": float(tr["full_2017_2026"]["mdd_pct"]),
            "corr_x16_oos": tr["corr_x16_oos"],
            "corr_p29_oos": tr["corr_p29_oos"],
            "passed_is_gate": passed_is,
            "verdict_zh": verdict_zh,
        })
        tracks.append(tr)

    # F10: Multi-Horizon 12-ETF Long-Only CTA & F11: Long-Only Idio-Frog-Convexity Top15
    r_f10, d_f10 = _simulate_f10_multi_horizon_cta(etf_close, irx_pct, start_idx=start_idx)
    pod_rets["F10_MULTI_HORIZON_CTA"] = r_f10.reindex(idx_all).fillna(0.0)
    tracks.append(_pack_track(
        "F10_MULTI_HORIZON_CTA",
        "【1.0x纯多·跨资产】12大ETF多周期(20/63/126日)逆波CTA + SHY底仓",
        pod_rets["F10_MULTI_HORIZON_CTA"], rf_d, x16_rets, p29_rets, diagnostics=d_f10,
    ))

    r_f11, d_f11 = _simulate_gross1_ls_engine(all_px_df, irx_pct, f11_lo_weights, start_idx=start_idx, borrow_ann=0.0)
    pod_rets["F11_IDIO_FROG_LONG"] = r_f11.reindex(idx_all).fillna(0.0)
    tracks.append(_pack_track(
        "F11_IDIO_FROG_LONG",
        "【1.0x纯多·新因子选股】标普Top15 [残差动量F1+连续信息F2+右尾凸性F4] + 熊市防盾",
        pod_rets["F11_IDIO_FROG_LONG"], rf_d, x16_rets, p29_rets, diagnostics=d_f11,
    ))

    print(f"[4/5] Assembling IS-frozen multi-factor alpha pods (IS L/S survivors: {[x[0] for x in survivors_is]})...")
    if not survivors_is:
        ranked_is = sorted(factor_reports, key=lambda x: -x["is_sharpe"])[:2]
        survivors_is = [(x["id"], max(0.1, x["is_sharpe"])) for x in ranked_is]
    tot_sc = sum(w for _, w in survivors_is)
    surv_weights = {fid: round(w / tot_sc, 4) for fid, w in survivors_is}
    p34_ls_pod = sum(w * pod_rets[fid] for fid, w in surv_weights.items())

    tracks.append(_pack_track(
        "P34_SURVIVOR_LS_POD",
        f"【Phase 34 胜出新因子L/S池】IS定权({', '.join(surv_weights.keys())}) 1.0x市场中性",
        p34_ls_pod, rf_d, x16_rets, p29_rets, diagnostics={"is_frozen_weights": surv_weights},
    ))

    # Pure Long-Only Enhancement for X16_THERM (ZERO shorting, ZERO crypto, 1.0x zero leverage!): 60% X16 + 25% F11 + 15% F10
    p34_pure_long = 0.60 * x16_rets + 0.25 * pod_rets["F11_IDIO_FROG_LONG"] + 0.15 * pod_rets["F10_MULTI_HORIZON_CTA"]
    tracks.append(_pack_track(
        "P34_PURE_LONG_ENH",
        "【Phase 34 纯多零做空增强】60% X16_THERM + 25% 新因子选股F11 + 15% 跨资产CTA F10",
        p34_pure_long, rf_d, x16_rets, p29_rets,
    ))

    # IS-only optimization adding surviving Phase 34 new factor L/S pod + F11 to P29_REAL_IS_OPT (strictly 1.0x zero leverage!)
    rng = np.random.default_rng(34034)
    legs_7 = [
        ent_rets.reindex(idx_all).fillna(0.0),
        n3_statarb.reindex(idx_all).fillna(0.0),
        e2_crypto.reindex(idx_all).fillna(0.0),
        n2_pead.reindex(idx_all).fillna(0.0),
        n4_cta.reindex(idx_all).fillna(0.0),
        p34_ls_pod.reindex(idx_all).fillna(0.0),
        pod_rets["F11_IDIO_FROG_LONG"].reindex(idx_all).fillna(0.0),
    ]
    leg_names = ["X16_ENTROPY20", "N3_STATARB", "E2_IBIT", "N2_PEAD_LS", "N4_CTA", "P34_LS_POD", "F11_IDIO_FROG"]
    is_mat = np.column_stack([s.loc[s.index <= is_cut_ts].to_numpy(dtype=float) for s in legs_7])
    rf_is = rf_d.reindex(idx_all).ffill().fillna(0.0).loc[idx_all <= is_cut_ts].to_numpy(dtype=float)
    best_w = np.array([0.38, 0.20, 0.17, 0.03, 0.02, 0.12, 0.08])
    best_sr = -99.0
    W_draws = rng.dirichlet(np.ones(7), size=12000)
    mask_w = (W_draws.max(axis=1) <= 0.45) & ((W_draws[:, 5] + W_draws[:, 6]) >= 0.15) & (W_draws[:, 2] <= 0.20)
    for w_cand in W_draws[mask_w]:
        pr = is_mat @ w_cand
        ex = pr - rf_is
        sd = float(np.std(ex, ddof=1))
        sr = (float(np.mean(ex)) / sd) * math.sqrt(252.0) if sd > 1e-8 else -99.0
        if sr > best_sr:
            best_sr = sr
            best_w = w_cand
    best_w = best_w / best_w.sum()
    p34_super = sum(float(best_w[i]) * legs_7[i] for i in range(7))
    w7_dict = {leg_names[i]: round(float(best_w[i]), 4) for i in range(7)}
    tracks.append(_pack_track(
        "P34_SUPER_7PILLAR_1X",
        "【Phase 34 七引擎1.0x零杠杆终极合体】P29五腿 + 胜出新因子L/S池 + F11新因子选股 (仅IS定权)",
        p34_super, rf_d, x16_rets, p29_rets,
        diagnostics={"pillar": "FUSION", "is_frozen_weights": w7_dict},
    ))

    print("[5/5] Writing JSON and Markdown research report...")
    factor_reports.sort(key=lambda x: (-float(x["full_sharpe"]), -float(x["oos_sharpe"])))
    payload = {
        "schema": "phase34_factor_factory.v2",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "is_window": f"2017-01-03..{IS_END}",
        "holdout_window": f"{OOS_START}..{str(dates[-1].date())}",
        "is_survivor_weights": surv_weights,
        "p34_super_is_weights": w7_dict,
        "factor_diagnostics": factor_reports,
        "tracks": tracks,
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# Phase 34 · 11 大机构新因子挖掘工厂研究报告（100% 真价 · 1.0x 零杠杆 · 单次留出集终考）",
        "",
        f"- **生成时间**：{payload['generated_at']}",
        f"- **样本内 IS**：`{payload['is_window']}` ｜ **锁死盲测 Holdout**：`{payload['holdout_window']}`",
        "- **严苛扣费**：T+1 成交、20 bps 双边滑点、75 bps/年个股融券费、+15% 空头硬止损、每日扣除真实 `^IRX` 无风险利率。",
        f"- **严格仅按 IS 筛选通过的 L/S 新因子**：`{surv_weights}`",
        f"- **Phase 34 七引擎 IS 锁定权重**：`{w7_dict}`",
        "",
        "## 一、9 大截面新因子 Rank IC / ICIR 与样本外稳定性诊断（L/S 市场中性）",
        "",
        "| 因子 ID | 名称 | 换仓 | 5日IC(IS/OOS) | 20日IC(IS/OOS) | IS夏普 | OOS夏普 | 10年夏普 | 与X16相关 | 与P29相关 | 结论 |",
        "| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |",
    ]
    for f in factor_reports:
        lines.append(
            f"| `{f['id']}` | {f['name_zh']} | {f['rebalance_days']}d | "
            f"{f['ic5_is']:+.4f} / {f['ic5_oos']:+.4f} | {f['ic20_is']:+.4f} / {f['ic20_oos']:+.4f} | "
            f"{f['is_sharpe']:.3f} | **{f['oos_sharpe']:.3f}** | **{f['full_sharpe']:.3f}** | "
            f"{f['corr_x16_oos']:+.2f} | {f['corr_p29_oos']:+.2f} | {f['verdict_zh']} |"
        )
    lines += [
        "",
        "## 二、新因子策略与冠军基准 10 年实测对比（1.0x 零杠杆）",
        "",
        "| 策略 ID | IS夏普 | OOS夏普 | 10年夏普 | 10年年化 | 10年回撤 | Sortino | 月CVaR95 | 2022熊市 |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for t in tracks:
        qs = t.get("quantstats") or {}
        lines.append(
            f"| `{t['id']}` | {t['is_2017_2021']['sharpe']:.3f} | **{t['oos_2022_2026']['sharpe']:.3f}** | "
            f"**{t['full_2017_2026']['sharpe']:.3f}** | {t['full_2017_2026']['cagr_pct']:+.2f}% | "
            f"{t['full_2017_2026']['mdd_pct']:.2f}% | {qs.get('sortino', '—')} | "
            f"{qs.get('cvar_95_monthly_pct', '—')}% | {t['stress_2022_pct']:+.2f}% |"
        )
    REPORT_MD.parent.mkdir(parents=True, exist_ok=True)
    REPORT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")

    elapsed = time.time() - t0
    print(f"\n=== PHASE 34 v2 COMPLETE ({elapsed:.1f}s) ===")
    print("IS Survivor Weights:", surv_weights)
    print("7-Pillar IS Weights:", w7_dict)
    print("\n--- FACTOR IC & L/S POD DIAGNOSTICS ---")
    for f in factor_reports:
        print(
            f"{f['id']:<22} | IC5(IS/OOS)={f['ic5_is']:+.4f}/{f['ic5_oos']:+.4f} | "
            f"IC20={f['ic20_is']:+.4f}/{f['ic20_oos']:+.4f} | "
            f"SR(IS/OOS/10Y)={f['is_sharpe']:+.3f}/{f['oos_sharpe']:+.3f}/{f['full_sharpe']:+.3f} | "
            f"corrP29={f['corr_p29_oos']:+.2f} | {f['verdict_zh']}"
        )
    print("\n--- PORTFOLIO TRACKS ---")
    for t in tracks:
        print(
            f"{t['id']:<22} | IS={t['is_2017_2021']['sharpe']:6.3f} | OOS={t['oos_2022_2026']['sharpe']:6.3f} | "
            f"FULL={t['full_2017_2026']['sharpe']:6.3f} | CAGR={t['full_2017_2026']['cagr_pct']:+6.2f}% | "
            f"MDD={t['full_2017_2026']['mdd_pct']:+6.2f}% | 2022={t['stress_2022_pct']:+6.2f}%"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
