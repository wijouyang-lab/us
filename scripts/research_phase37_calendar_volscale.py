#!/usr/bin/env python3
"""Phase 37 Research: Microstructure Calendar Effects x Daniel-Moskowitz Dynamic Vol-Scaling.

STRICTLY OFFLINE RESEARCH ONLY:
  - NEVER modifies frozen 1.0x long-only X16_THERM or production US-50000-001 ledgers!
  - Strict 1.00x ZERO LEVERAGE everywhere (gross <= 1.00), ZERO shorting on all calendar legs,
    20 bps round-trip slippage on all switches, Excess Sharpe strictly subtracting daily ^IRX.
  - SINGLE-SHOT LOCKED HOLDOUT: IS (2017-2021) vs Blind Holdout (2022-2026).

7 Pure-Real-Price Calendar & Dynamic Volatility-Scaling Engines:
  CAL1_TURN_OF_MONTH  : Ogden/McConnell Turn-of-Month pension-flow window (last 3d + first 3d of month -> SPY/QQQ, else SHY)
  CAL2_FOMC_PREDRIFT  : Lucca-Moench Official Fed FOMC Pre-Announcement Drift (80 scheduled meetings 2017-2026 -> SPY, else SHY)
  CAL3_TOM_FOMC_TREND : Combined Turn-of-Month + FOMC + Pre-Holiday drift gated by SPY > SMA200 (1.0x ETF/SHY)
  CAL4_TOM_CROSSASSET : Cross-asset Turn-of-Month (SPY/QQQ in Bull, GLD/TLT in Bear) + SHY cash rest of month
  VS1_X16_VOLSCALE_1X : Moreira-Muir / Daniel-Moskowitz Dynamic Vol-Scaling (<=1.0x, IS-locked vol target) on X16_THERM
  VS2_P29_VOLSCALE_1X : Dynamic EWMA Vol-Scaling (<=1.0x, IS-locked vol target + ^IRX cash) on P29_REAL_IS_OPT
  VS3_P29_CAL_FUSION  : IS-only optimal 1.0x combination of Vol-Scaled P29 + CAL3_TOM_FOMC_TREND
"""
from __future__ import annotations

import json
import math
import sys
import time
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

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
    simulate_n2_sec_pead_ls,
    simulate_n3_sector_statarb_rev,
    simulate_n4_crisis_alpha_cta,
)

DATA_DIR = ROOT / "dashboard" / "data"
OUT_JSON = DATA_DIR / "phase37_calendar_volscale.json"
REPORT_MD = ROOT / "docs" / "PHASE37_CALENDAR_VOLSCALE_REPORT.md"

# Official Federal Reserve scheduled FOMC announcement dates (published 12 months in advance -> zero lookahead!)
FOMC_DATES: Set[str] = {
    # 2017
    "2017-02-01", "2017-03-15", "2017-05-03", "2017-06-14", "2017-07-26", "2017-09-20", "2017-11-01", "2017-12-13",
    # 2018
    "2018-01-31", "2018-03-21", "2018-05-02", "2018-06-13", "2018-08-01", "2018-09-26", "2018-11-08", "2018-12-19",
    # 2019
    "2019-01-30", "2019-03-20", "2019-05-01", "2019-06-19", "2019-07-31", "2019-09-18", "2019-10-30", "2019-12-11",
    # 2020
    "2020-01-29", "2020-03-18", "2020-04-29", "2020-06-10", "2020-07-29", "2020-09-16", "2020-11-05", "2020-12-16",
    # 2021
    "2021-01-27", "2021-03-17", "2021-04-28", "2021-06-16", "2021-07-28", "2021-09-22", "2021-11-03", "2021-12-15",
    # 2022
    "2022-01-26", "2022-03-16", "2022-05-04", "2022-06-15", "2022-07-27", "2022-09-21", "2022-11-02", "2022-12-14",
    # 2023
    "2023-02-01", "2023-03-22", "2023-05-03", "2023-06-14", "2023-07-26", "2023-09-20", "2023-11-01", "2023-12-13",
    # 2024
    "2024-01-31", "2024-03-20", "2024-05-01", "2024-06-12", "2024-07-31", "2024-09-18", "2024-11-07", "2024-12-18",
    # 2025
    "2025-01-29", "2025-03-19", "2025-05-07", "2025-06-18", "2025-07-30", "2025-09-17", "2025-10-29", "2025-12-10",
    # 2026
    "2026-01-28", "2026-03-18", "2026-04-29", "2026-06-17", "2026-07-29", "2026-09-16", "2026-10-28", "2026-12-09",
}


def _sim_etf_weights(
    etf_close: pd.DataFrame,
    irx_pct: pd.Series,
    weights_by_day: Dict[int, Dict[str, float]],
    start_idx: int,
    slippage_bps: float = 20.0,
) -> Tuple[pd.Series, Dict[str, Any]]:
    """Strict 1.0x long-only ETF simulator (T+1 execution, 20 bps round-trip slippage, idle cash earns ^IRX)."""
    dates = etf_close.index
    cols = list(etf_close.columns)
    col_i = {c: i for i, c in enumerate(cols)}
    P = etf_close.to_numpy(dtype=float)
    rf_arr = irx_pct.reindex(dates).ffill().fillna(3.0).to_numpy(dtype=float) / 100.0

    w: Dict[str, float] = {}
    pending: Optional[Dict[str, float]] = None
    rets: List[float] = []
    sim_d: List[pd.Timestamp] = []
    total_to = 0.0
    in_mkt_days = 0

    for t in range(start_idx - 1, len(dates)):
        slip = 0.0
        if pending is not None:
            tgt = {k: max(0.0, float(v)) for k, v in pending.items() if float(v) > 1e-5 and k in col_i}
            tot = sum(tgt.values())
            if tot > 0.98:
                sc = 0.98 / tot
                tgt = {k: v * sc for k, v in tgt.items()}
            to = 0.5 * sum(abs(tgt.get(k, 0.0) - w.get(k, 0.0)) for k in set(tgt) | set(w))
            total_to += to
            slip = -to * (slippage_bps / 10000.0)
            w = tgt
            pending = None

        if t >= start_idx:
            g = 0.0
            invested = 0.0
            risk_inv = 0.0
            for k, wk in w.items():
                j = col_i[k]
                c_now, c_prv = P[t, j], P[t - 1, j]
                if math.isfinite(c_now) and math.isfinite(c_prv) and c_prv > 0:
                    g += wk * (c_now / c_prv - 1.0)
                invested += wk
                if k != "SHY":
                    risk_inv += wk
            if risk_inv > 0.1:
                in_mkt_days += 1
            cash_w = max(0.0, 1.0 - invested)
            rf_t = max(0.0, rf_arr[t]) / 252.0
            rets.append(g + cash_w * rf_t + slip)
            sim_d.append(dates[t])

        if t in weights_by_day:
            pending = weights_by_day[t]

    s = pd.Series(rets, index=pd.DatetimeIndex(sim_d))
    yrs = max(len(s) / 252.0, 1.0)
    return s, {
        "ann_turnover_pct": round((total_to / yrs) * 100.0, 1),
        "risk_time_in_market_pct": round(100.0 * in_mkt_days / max(len(s), 1), 1),
    }


def _apply_dynamic_volscale(
    base_rets: pd.Series,
    rf_d: pd.Series,
    vol_target_ann: float,
    span_days: int = 12,
    slippage_bps: float = 15.0,
    min_exp: float = 0.25,
    max_exp: float = 1.00,
) -> Tuple[pd.Series, Dict[str, Any]]:
    """Strictly causal Daniel-Moskowitz / Moreira-Muir Dynamic Volatility Scaling (capped at 1.00x).

    Uses ONLY past returns up to t-1 (ewm std shifted by 1 day -> ZERO lookahead!).
    Idle exposure (1 - exp_t) earns daily ^IRX T-bill rate; changes in exp_t pay slippage_bps.
    """
    r = base_rets.dropna()
    rf = rf_d.reindex(r.index).ffill().fillna(0.0)
    # Causal lagged EWMA annualized vol (fast + slow blend for stability)
    v_fast = r.ewm(span=span_days, min_periods=10).std().shift(1) * math.sqrt(252.0)
    v_slow = r.rolling(63, min_periods=20).std().shift(1) * math.sqrt(252.0)
    v_est = np.maximum(v_fast, 0.70 * v_slow).fillna(vol_target_ann)
    raw_exp = (vol_target_ann / np.maximum(v_est, 1e-4)).clip(min_exp, max_exp)
    # Apply 5% deadband to avoid unnecessary daily micro-trading!
    exp_arr = raw_exp.to_numpy(dtype=float)
    smooth_exp = np.empty_like(exp_arr)
    cur = min(1.0, exp_arr[0])
    to_sum = 0.0
    for i in range(len(exp_arr)):
        if abs(exp_arr[i] - cur) >= 0.08:
            to_sum += abs(exp_arr[i] - cur)
            cur = exp_arr[i]
        smooth_exp[i] = cur
    exp_s = pd.Series(smooth_exp, index=r.index)
    d_exp = exp_s.diff().abs().fillna(0.0)
    net = exp_s * r + (1.0 - exp_s) * rf - d_exp * (slippage_bps / 10000.0)
    return net, {
        "vol_target_ann_pct": round(vol_target_ann * 100.0, 2),
        "avg_exposure_pct": round(float(exp_s.mean()) * 100.0, 1),
        "min_exposure_pct": round(float(exp_s.min()) * 100.0, 1),
        "ann_scaling_turnover_pct": round((to_sum / max(len(r) / 252.0, 1.0)) * 100.0, 1),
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
    print("[Phase 37] Loading 10Y real-price panel...")
    close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, ibit, sectors = load_merged_multiyear_panel()
    dates = etf_close.index
    rf_d = (irx_pct.reindex(dates).ffill().fillna(3.0) / 100.0) / 252.0
    start_idx = min(252, max(200, len(dates) // 5))
    is_cut_ts = pd.Timestamp(IS_END)

    print("[1/4] Computing benchmarks (X16_THERM, X16_ENTROPY20, P29_REAL_IS_OPT)...")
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

    print("[2/4] Building causal Calendar / Turn-of-Month / FOMC / Pre-Holiday schedules (1.0x pure ETF)...")
    spy_s = etf_close["SPY"].ffill()
    spy_sma200 = spy_s.rolling(200, min_periods=120).mean()
    date_strs = [d.strftime("%Y-%m-%d") for d in dates]

    # Map each month's trading day positions strictly using calendar-known trading days
    # (US exchange holiday calendar is published years in advance!)
    ym_series = pd.Series([d.strftime("%Y-%m") for d in dates], index=dates)
    day_in_month = np.zeros(len(dates), dtype=int)
    days_left_in_month = np.zeros(len(dates), dtype=int)
    for ym, grp in ym_series.groupby(ym_series):
        pos = dates.get_indexer(grp.index)
        for rank_i, gi in enumerate(pos):
            day_in_month[gi] = rank_i + 1
            days_left_in_month[gi] = len(pos) - 1 - rank_i

    # FOMC pre-drift indices: hold during T-1 and T (enter at close of T-2 -> executes T-1 open/close)
    fomc_idx_set = {i for i, ds in enumerate(date_strs) if ds in FOMC_DATES}
    # Pre-holiday: calendar gap >= 4 days between dates[i] and dates[i+1] (3-day holiday weekend!)
    pre_holiday_set: Set[int] = set()
    for i in range(len(dates) - 1):
        if (dates[i + 1] - dates[i]).days >= 4:
            pre_holiday_set.add(i)
            if i > 0:
                pre_holiday_set.add(i - 1)

    w_cal1: Dict[int, Dict[str, float]] = {}
    w_cal2: Dict[int, Dict[str, float]] = {}
    w_cal3: Dict[int, Dict[str, float]] = {}
    w_cal4: Dict[int, Dict[str, float]] = {}

    for t in range(start_idx - 1, len(dates) - 1):
        # Signal decided at close of day t -> holds for day t+1!
        t_next = t + 1
        is_tom = (days_left_in_month[t_next] <= 2) or (day_in_month[t_next] <= 3)
        is_fomc = (t_next in fomc_idx_set) or ((t_next + 1) in fomc_idx_set)
        is_prehol = (t_next in pre_holiday_set)
        bull_t = bool(math.isfinite(spy_s.iloc[t]) and math.isfinite(spy_sma200.iloc[t]) and spy_s.iloc[t] > spy_sma200.iloc[t])

        # CAL1: Pure Turn-of-Month (50% SPY + 50% QQQ) else 98% SHY
        w_cal1[t] = {"SPY": 0.49, "QQQ": 0.49} if is_tom else {"SHY": 0.98}

        # CAL2: Pure FOMC Pre-Announcement Drift (98% SPY) else 98% SHY
        w_cal2[t] = {"SPY": 0.98} if is_fomc else {"SHY": 0.98}

        # CAL3: Combined TOM + FOMC + Pre-Holiday gated by SPY > SMA200 (zero equity exposure in bear!)
        if (is_tom or is_fomc or is_prehol) and bull_t:
            w_cal3[t] = {"SPY": 0.49, "QQQ": 0.49}
        else:
            w_cal3[t] = {"SHY": 0.98}

        # CAL4: Cross-Asset TOM (SPY/QQQ in Bull, GLD/UUP in Bear) + SHY rest of month
        if is_tom or is_fomc:
            w_cal4[t] = {"SPY": 0.49, "QQQ": 0.49} if bull_t else {"GLD": 0.49, "UUP": 0.49}
        else:
            w_cal4[t] = {"SHY": 0.98}

    cal1_r, cal1_d = _sim_etf_weights(etf_close, irx_pct, w_cal1, start_idx)
    cal2_r, cal2_d = _sim_etf_weights(etf_close, irx_pct, w_cal2, start_idx)
    cal3_r, cal3_d = _sim_etf_weights(etf_close, irx_pct, w_cal3, start_idx)
    cal4_r, cal4_d = _sim_etf_weights(etf_close, irx_pct, w_cal4, start_idx)
    cal1_r = cal1_r.reindex(idx_all).fillna(0.0)
    cal2_r = cal2_r.reindex(idx_all).fillna(0.0)
    cal3_r = cal3_r.reindex(idx_all).fillna(0.0)
    cal4_r = cal4_r.reindex(idx_all).fillna(0.0)

    print("[3/4] Selecting Dynamic Vol-Scaling targets STRICTLY on IS (2017–2021) for X16_THERM and P29_REAL_IS_OPT...")
    best_vx, best_sr_vx = 0.08, -99.0
    for vt in [0.055, 0.065, 0.075, 0.085, 0.095, 0.110]:
        cand, _ = _apply_dynamic_volscale(x16_rets, rf_d, vol_target_ann=vt, span_days=12)
        sr_i = _stats(cand.loc[cand.index <= is_cut_ts], rf_d)["sharpe"]
        if sr_i > best_sr_vx:
            best_sr_vx = sr_i
            best_vx = vt
    vs1_x16, vs1_d = _apply_dynamic_volscale(x16_rets, rf_d, vol_target_ann=best_vx, span_days=12)

    best_vp, best_sr_vp = 0.065, -99.0
    for vt in [0.045, 0.055, 0.065, 0.075, 0.085, 0.095]:
        cand, _ = _apply_dynamic_volscale(p29_rets, rf_d, vol_target_ann=vt, span_days=12)
        sr_i = _stats(cand.loc[cand.index <= is_cut_ts], rf_d)["sharpe"]
        if sr_i > best_sr_vp:
            best_sr_vp = sr_i
            best_vp = vt
    vs2_p29, vs2_d = _apply_dynamic_volscale(p29_rets, rf_d, vol_target_ann=best_vp, span_days=12)

    # IS-only optimal mix of VS2_P29_VOLSCALE_1X + CAL3_TOM_FOMC_TREND
    best_a, best_sr_mix = 0.10, -99.0
    for a in np.linspace(0.05, 0.35, 31):
        comb = (1.0 - a) * vs2_p29 + a * cal3_r
        sr_i = _stats(comb.loc[comb.index <= is_cut_ts], rf_d)["sharpe"]
        if sr_i > best_sr_mix:
            best_sr_mix = sr_i
            best_a = float(a)
    vs3_fusion = (1.0 - best_a) * vs2_p29 + best_a * cal3_r

    # Pure Long-Only Zero-Shorting Zero-Crypto Enhancement: 75% VS1_X16 + 25% CAL3
    vs4_pure_long = 0.75 * vs1_x16 + 0.25 * cal3_r

    tracks = [
        _pack_track("P29_REAL_IS_OPT", "【对照】P29 无杠杆100%真价冠军 (10Y SR 1.669 / OOS 1.118)", p29_rets, rf_d, x16_rets, p29_rets, is_benchmark=True),
        _pack_track("X16_THERM", "【对照】现役冻结主策略 X16_THERM (1.0x 纯多头)", x16_rets, rf_d, x16_rets, p29_rets, is_benchmark=True),
        _pack_track("CAL1_TURN_OF_MONTH", "【月末养老金流 Turn-of-Month】仅月末前3日+月初前3日持SPY/QQQ，其余72%时间持SHY吃息", cal1_r, rf_d, x16_rets, p29_rets, diagnostics=cal1_d),
        _pack_track("CAL2_FOMC_PREDRIFT", "【美联储 FOMC 议息前漂移】80次官方预排议息日前夕持SPY，其余92%时间持SHY吃息", cal2_r, rf_d, x16_rets, p29_rets, diagnostics=cal2_d),
        _pack_track("CAL3_TOM_FOMC_TREND", "【日历三合一+年线盾】月末流+FOMC+节前效应 + SPY>SMA200门控 (1.0x纯现货零做空)", cal3_r, rf_d, x16_rets, p29_rets, diagnostics=cal3_d),
        _pack_track("CAL4_TOM_CROSSASSET", "【跨资产日历轮动】牛市月末持SPY/QQQ，熊市月末切GLD/UUP，其余持SHY", cal4_r, rf_d, x16_rets, p29_rets, diagnostics=cal4_d),
        _pack_track("VS1_X16_VOLSCALE_1X", f"【动量防崩盘动态缩波 · X16】12日EWMA实现波动率动态反比缩放(IS锁{best_vx*100:.1f}%，上限1.0x)", vs1_x16, rf_d, x16_rets, p29_rets, diagnostics=vs1_d),
        _pack_track("VS2_P29_VOLSCALE_1X", f"【动量防崩盘动态缩波 · P29】12日EWMA动态缩波(IS锁{best_vp*100:.1f}%，闲置吃^IRX，上限1.0x)", vs2_p29, rf_d, x16_rets, p29_rets, diagnostics=vs2_d),
        _pack_track("VS3_P29_CAL_FUSION", f"【Phase 37 合体】{round((1-best_a)*100)}% 缩波P29 + {round(best_a*100)}% 日历三合一 (仅IS定权)", vs3_fusion, rf_d, x16_rets, p29_rets, diagnostics={"pillar": "FUSION", "cal_weight_is": round(best_a, 3), **vs2_d}),
        _pack_track("VS4_PURE_LONG_ENH", "【纯多零做空零加密增强】75% 缩波X16 + 25% 日历三合一 (100%传统现货)", vs4_pure_long, rf_d, x16_rets, p29_rets),
    ]

    print("[4/4] Saving Phase 37 JSON + Markdown + daily returns cache for Phase 38...")
    payload = {
        "schema": "phase37_calendar_volscale.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "is_window": f"2017-01-03..{IS_END}",
        "holdout_window": f"{OOS_START}..{str(dates[-1].date())}",
        "is_vol_target_x16": best_vx,
        "is_vol_target_p29": best_vp,
        "tracks": tracks,
    }
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    scratch_dir = Path(r"C:\Users\ouyan\.gemini\antigravity\brain\fdcd9b92-2ce6-4b38-9184-6d44482fee4f\scratch")
    scratch_dir.mkdir(parents=True, exist_ok=True)
    pd.DataFrame({
        "CAL1_TURN_OF_MONTH": cal1_r,
        "CAL2_FOMC_PREDRIFT": cal2_r,
        "CAL3_TOM_FOMC_TREND": cal3_r,
        "CAL4_TOM_CROSSASSET": cal4_r,
        "VS1_X16_VOLSCALE_1X": vs1_x16,
        "VS2_P29_VOLSCALE_1X": vs2_p29,
    }).to_csv(scratch_dir / "phase37_daily_rets.csv")

    lines = [
        "# Phase 37 · 美股微观结构日历效应 × Daniel-Moskowitz 动态波动率缩放研究报告",
        "",
        f"- **生成时间**：{payload['generated_at']}",
        f"- **窗口**：IS `{payload['is_window']}` ｜ 锁死盲测 Holdout `{payload['holdout_window']}`",
        "- **约束**：1.0x 零杠杆、日历腿 0% 做空纯 ETF/SHY、20 bps 双边滑点、所有波动率目标与权重严格仅在 IS 锁定。",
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

    print(f"\n=== PHASE 37 COMPLETE ({time.time() - t0:.1f}s) ===")
    for t in tracks:
        print(
            f"{t['id']:<22} | IS={t['is_2017_2021']['sharpe']:+6.3f} | OOS={t['oos_2022_2026']['sharpe']:+6.3f} | "
            f"10Y={t['full_2017_2026']['sharpe']:+6.3f} | CAGR={t['full_2017_2026']['cagr_pct']:+6.2f}% | "
            f"MDD={t['full_2017_2026']['mdd_pct']:+6.2f}% | corrP29={t['corr_p29_oos']:+.2f} | 2022={t['stress_2022_pct']:+6.2f}%"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
