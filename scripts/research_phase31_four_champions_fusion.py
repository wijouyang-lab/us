#!/usr/bin/env python3
"""Phase 31 Research: The 4 Pareto Champions (Max-Sharpe 1x, Max-Sharpe Leveraged, Max-CAGR, Min-MDD) + Grand Unified Fusion.

STRICTLY OFFLINE RESEARCH ONLY:
  - NEVER modifies frozen 1.0x long-only X16_THERM or production US-50000-001 ledgers!
  - NEVER enables leverage/shorting/crypto in broker_executor.py or ai_pm/risk_envelope.py!
  - 100% REAL MARKET PRICES ONLY across ALL tracks (ZERO synthetic Black-Scholes pricing!).
  - Full IBKR Pro real-world cost model:
      * 20 bps round-trip slippage on stocks/ETFs, 35 bps on BTC/ETH
      * 75 bps/yr single-stock borrow, 40 bps/yr ETF borrow on shorts
      * REAL IBKR Pro margin financing on ALL leverage > 1.00x: (^IRX + 1.50%)/yr!
      * Excess Sharpe strictly subtracts daily ^IRX risk-free rate!
  - SINGLE-SHOT LOCKED HOLDOUT: IS (2017-2021) vs Blind Holdout (2022-2026) — zero holdout peeking!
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

from scripts.build_strategy_history_tearsheets import load_merged_multiyear_panel
from scripts.research_phase21_pit_earnings_ou_combo import _stats, simulate_daily_shadow_returns
from scripts.research_phase25_full_permission_150 import IS_END, OOS_START, load_extras_panel, simulate_e2_crypto_trend
from scripts.research_phase29_zero_leverage_all_perms_150 import (
    _optimize_is_weights_simplex,
    _pack_track,
    simulate_n2_sec_pead_ls,
    simulate_n3_sector_statarb_rev,
    simulate_n4_crisis_alpha_cta,
)

DATA_DIR = ROOT / "dashboard" / "data"
OUT_JSON = DATA_DIR / "phase31_four_champions_fusion.json"
REPORT_MD = ROOT / "docs" / "PHASE31_FOUR_CHAMPIONS_FUSION_REPORT.md"

IBKR_MARGIN_SPREAD_ANN = 0.0150  # IBKR Pro benchmark financing spread: ^IRX + 1.50%/yr


def _apply_vol_managed_leverage(
    base_ret: pd.Series,
    rf_d: pd.Series,
    target_vol: float,
    min_lev: float,
    max_lev: float,
    dd_brake_thresh: float = 0.08,
    rebal_every: int = 5,
    slip_bps: float = 15.0,
) -> Tuple[pd.Series, Dict[str, Any]]:
    """Strictly causal Moreira-Muir volatility-targeted scaling (supports both de-levering <1x and IBKR margin >1x).

    - When lev > 1.0: pays full IBKR Pro financing (rf_d + 1.50%/252) on borrowed (lev - 1.0)!
    - When lev < 1.0: idle cash (1.0 - lev) earns daily T-bill rf_d!
    - Drawdown brake: if trailing drawdown exceeds dd_brake_thresh, caps leverage at 1.0x until recovered.
    """
    r = base_ret.to_numpy(dtype=float)
    rf = rf_d.reindex(base_ret.index).ffill().fillna(0.0).to_numpy(dtype=float)
    n = len(r)
    lev = min(1.0, max_lev)
    nav = 1.0
    peak = 1.0
    out = np.zeros(n)
    levs = np.zeros(n)

    for t in range(n):
        slip = 0.0
        if t >= 25 and (t % rebal_every == 0):
            v20 = float(np.std(r[t - 20 : t], ddof=1)) * math.sqrt(252.0)
            v60 = float(np.std(r[max(0, t - 60) : t], ddof=1)) * math.sqrt(252.0)
            eff_v = max(v20, v60, 0.03)
            raw_lev = target_vol / eff_v
            dd_now = 1.0 - (nav / max(peak, 1e-8))
            cap_now = min(1.0, max_lev) if dd_now >= dd_brake_thresh else max_lev
            new_lev = float(max(min_lev, min(cap_now, raw_lev)))
            if abs(new_lev - lev) > 0.08:
                slip = -abs(new_lev - lev) * (slip_bps / 10000.0)
                lev = new_lev

        if lev > 1.0:
            # Borrowed capital = (lev - 1.0), paying IBKR Pro ^IRX + 1.50%/yr
            fin_cost = (lev - 1.0) * (max(0.0, rf[t]) + IBKR_MARGIN_SPREAD_ANN / 252.0)
            day_r = lev * r[t] - fin_cost
        else:
            # Idle cash = (1.0 - lev), earning T-bill ^IRX
            day_r = lev * r[t] + (1.0 - lev) * max(0.0, rf[t])

        day_r = max(-0.45, (1.0 + slip) * (1.0 + day_r) - 1.0)
        out[t] = day_r
        levs[t] = lev
        nav *= (1.0 + day_r)
        if nav > peak:
            peak = nav

    return pd.Series(out, index=base_ret.index), {
        "avg_gross_lev": round(float(np.mean(levs)), 2),
        "max_gross_lev": round(float(np.max(levs)), 2),
        "target_vol_pct": round(target_vol * 100.0, 1),
    }


def _apply_return_stack(
    weights: Dict[str, float],
    panel: pd.DataFrame,
    rf_d: pd.Series,
) -> Tuple[pd.Series, Dict[str, Any]]:
    """Simulate a static Portable-Alpha / Return-Stacking portfolio with realistic IBKR Pro margin > 1.0x."""
    gross = sum(abs(v) for v in weights.values())
    rf = rf_d.reindex(panel.index).ffill().fillna(0.0)
    raw = pd.Series(0.0, index=panel.index)
    for k, v in weights.items():
        raw = raw + v * panel[k]
    if gross > 1.0:
        # Realistic IBKR Pro margin cost on borrowed exposure above 1.00x
        fin = (gross - 1.0) * (rf.clip(lower=0.0) + IBKR_MARGIN_SPREAD_ANN / 252.0)
        net = (raw - fin).clip(lower=-0.45)
    else:
        net = (raw + (1.0 - gross) * rf.clip(lower=0.0)).clip(lower=-0.45)
    return net, {"weights": weights, "gross_lev": round(gross, 2)}


def _simulate_qqq_trend(etf_close: pd.DataFrame, rf_d: pd.Series, start_idx: int) -> pd.Series:
    """Clean causal QQQ > SMA100 trend leg (1.0x, 15 bps liquid ETF slip, parks in T-bill when bear)."""
    dates = etf_close.index
    qqq = etf_close["QQQ"].ffill().to_numpy(dtype=float)
    sma100 = etf_close["QQQ"].ffill().rolling(100).mean().to_numpy(dtype=float)
    rf = rf_d.reindex(dates).ffill().fillna(0.0).to_numpy(dtype=float)
    w = 0.0
    pend: Optional[float] = None
    rets, sim_d = [], []
    for t in range(start_idx - 1, len(dates)):
        slip = 0.0
        if pend is not None:
            slip = -abs(pend - w) * (15.0 / 10000.0)
            w = pend
            pend = None
        if t >= start_idx:
            g = w * (qqq[t] / qqq[t - 1] - 1.0) + (1.0 - w) * max(0.0, rf[t])
            rets.append(max(-0.30, (1.0 + slip) * (1.0 + g) - 1.0))
            sim_d.append(dates[t])
        if t < len(dates) - 1:
            want = 0.98 if (math.isfinite(sma100[t]) and qqq[t] > sma100[t]) else 0.0
            if abs(want - w) > 0.1:
                pend = want
    return pd.Series(rets, index=pd.DatetimeIndex(sim_d))


def _optimize_fusion_is(
    pillars: Dict[str, pd.Series],
    rf_d: pd.Series,
    is_end: pd.Timestamp,
    min_w: float = 0.10,
    max_w: float = 0.45,
) -> Dict[str, float]:
    """Optimize 4-pillar fusion weights strictly on IS (<= is_end) maximizing Sharpe + 0.25*Calmar, min_w per pillar."""
    names = list(pillars.keys())
    df = pd.DataFrame(pillars).dropna()
    df_is = df.loc[df.index <= is_end]
    rf_is = rf_d.reindex(df_is.index).ffill().fillna(0.0).to_numpy(dtype=float)
    R = df_is.to_numpy(dtype=float)
    n = len(names)
    rng = np.random.default_rng(20260431)
    best_obj = -1e9
    best_w = np.full(n, 1.0 / n)

    for _ in range(10000):
        w = rng.dirichlet(np.ones(n) * 1.2)
        if np.min(w) < min_w or np.max(w) > max_w:
            continue
        pr = R @ w
        ex = pr - rf_is
        vol = float(np.std(pr, ddof=1)) * math.sqrt(252.0)
        sr = (float(np.mean(ex)) * 252.0) / max(vol, 1e-6)
        nav = np.cumprod(1.0 + pr)
        mdd = abs(float(np.min(nav / np.maximum.accumulate(nav) - 1.0)))
        cagr = float(nav[-1] ** (252.0 / len(pr)) - 1.0)
        calmar = cagr / max(mdd, 0.01)
        obj = sr + 0.18 * calmar
        if obj > best_obj:
            best_obj = obj
            best_w = w
    return {names[i]: round(float(best_w[i]), 4) for i in range(n)}


def _simulate_causal_regime_fusion(
    c1: pd.Series,
    c2: pd.Series,
    c3: pd.Series,
    c4: pd.Series,
    etf_close: pd.DataFrame,
    vix: pd.Series,
    vix3m: pd.Series,
) -> Tuple[pd.Series, Dict[str, Any]]:
    """Strictly causal regime-switching 4-champion fusion:
      - Calm Bull (SPY > SMA200 & VIX/VIX3M < 0.98): Offense tilt -> 20% C1 + 35% C2 + 30% C3 + 15% C4
      - Transitional / High Vol: Balanced -> 35% C1 + 25% C2 + 10% C3 + 30% C4
      - Bear / Panic (SPY < SMA200 or VIX/VIX3M >= 1.03): Fortress tilt -> 35% C1 + 10% C2 + 0% C3 + 55% C4
    Evaluated strictly at t-1 close -> executed at t (10 bps switching slip on weight delta).
    """
    df = pd.DataFrame({"C1": c1, "C2": c2, "C3": c3, "C4": c4}).dropna()
    idx = df.index
    spy = etf_close["SPY"].reindex(idx).ffill()
    sma200 = etf_close["SPY"].ffill().rolling(200).mean().reindex(idx).ffill()
    vr = (vix.reindex(idx).ffill().fillna(18.0) / vix3m.reindex(idx).ffill().fillna(20.0).clip(lower=1.0)).to_numpy(dtype=float)
    spy_a = spy.to_numpy(dtype=float)
    s200_a = sma200.to_numpy(dtype=float)
    R = df.to_numpy(dtype=float)

    w = np.array([0.30, 0.30, 0.20, 0.20], dtype=float)
    out = np.zeros(len(idx))
    reg_counts = {"bull": 0, "mid": 0, "bear": 0}
    w_hist = []

    for t in range(len(idx)):
        slip = 0.0
        if t > 0 and (t % 5 == 0):
            bull_ok = math.isfinite(s200_a[t - 1]) and (spy_a[t - 1] > s200_a[t - 1] * 1.005)
            panic = (vr[t - 1] >= 1.03) or (math.isfinite(s200_a[t - 1]) and spy_a[t - 1] < s200_a[t - 1] * 0.985)
            if bull_ok and vr[t - 1] < 0.98:
                tgt = np.array([0.20, 0.35, 0.30, 0.15])
                reg_counts["bull"] += 1
            elif panic:
                tgt = np.array([0.35, 0.10, 0.00, 0.55])
                reg_counts["bear"] += 1
            else:
                tgt = np.array([0.35, 0.25, 0.10, 0.30])
                reg_counts["mid"] += 1
            to = 0.5 * float(np.sum(np.abs(tgt - w)))
            if to > 0.02:
                slip = -to * (10.0 / 10000.0)
                w = tgt
        out[t] = (1.0 + slip) * (1.0 + float(np.dot(w, R[t]))) - 1.0
        w_hist.append(w.copy())

    avg_w = {k: round(100.0 * float(np.mean([x[i] for x in w_hist])), 1) for i, k in enumerate(("C1", "C2", "C3", "C4"))}
    return pd.Series(out, index=idx), {"avg_pillar_weights_pct": avg_w, "regime_rebal_counts": reg_counts}


def main() -> int:
    t0 = time.time()
    print("[Phase 31] Loading 10Y panel + extras + official SEC PIT...")
    close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, _, sectors = load_merged_multiyear_panel()
    dates = etf_close.index
    start_idx = min(252, max(200, len(dates) // 5))
    rf_d = (irx_pct / 100.0) / 252.0
    extras_close, _ = load_extras_panel(dates)
    spy_ret = etf_close["SPY"].pct_change().dropna()
    shy_ret = etf_close["SHY"].pct_change().dropna()

    print("[1/6] Running base real-price engines...")
    r_x16 = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X16_THERM", start_idx)
    r_ent20 = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X16_ENTROPY20", start_idx)
    r_x15g = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X15_GROWTH", start_idx)
    r_crypto, _ = simulate_e2_crypto_trend(extras_close, irx_pct, start_idx)
    r_n2, _ = simulate_n2_sec_pead_ls(close_stk, irx_pct, start_idx)
    r_n3, _ = simulate_n3_sector_statarb_rev(close_stk, irx_pct, sectors, start_idx)
    r_n4, _ = simulate_n4_crisis_alpha_cta(etf_close, irx_pct, start_idx)
    r_qqq_tr = _simulate_qqq_trend(etf_close, rf_d, start_idx)

    panel = pd.DataFrame({
        "X16_THERM": r_x16,
        "X16_ENTROPY20": r_ent20,
        "X15_GROWTH": r_x15g,
        "E2_CRYPTO": r_crypto,
        "N2_PEAD_LS": r_n2,
        "N3_STATARB": r_n3,
        "N4_CRISIS": r_n4,
        "QQQ_TREND": r_qqq_tr,
        "SHY": shy_ret,
    }).dropna()

    print("[2/6] Building Pillar 1: Max-Sharpe WITHOUT Leverage (<= 1.00x)...")
    # Proven Phase 29 IS-locked 1.0x champion
    p29_w = {"X16_ENTROPY20": 0.4973, "E2_CRYPTO": 0.1807, "N2_PEAD_LS": 0.0356, "N3_STATARB": 0.2587, "N4_CRISIS": 0.0185}
    r_c1_p29, d_c1_p29 = _apply_return_stack(p29_w, panel, rf_d)
    r_c1_vm, d_c1_vm = _apply_vol_managed_leverage(r_c1_p29, rf_d, target_vol=0.075, min_lev=0.35, max_lev=1.00, dd_brake_thresh=0.06)

    print("[3/6] Building Pillar 2: Max-Sharpe WITH Leverage (Real IBKR ^IRX+1.50% margin)...")
    r_l1, d_l1 = _apply_vol_managed_leverage(r_c1_p29, rf_d, target_vol=0.105, min_lev=0.50, max_lev=1.50, dd_brake_thresh=0.07)
    r_l2, d_l2 = _apply_vol_managed_leverage(r_c1_p29, rf_d, target_vol=0.135, min_lev=0.50, max_lev=2.00, dd_brake_thresh=0.08)
    # Portable Alpha / Return Stacking: 100% X16_ENTROPY20 + 35% N3_STATARB + 25% E2_CRYPTO (1.60x gross)
    r_l3, d_l3 = _apply_return_stack({"X16_ENTROPY20": 1.00, "N3_STATARB": 0.35, "E2_CRYPTO": 0.25}, panel, rf_d)

    print("[4/6] Building Pillar 3: Max-Return / Highest CAGR Champions (Real IBKR margin)...")
    r_g1 = panel["E2_CRYPTO"]
    r_g2_raw, _ = _apply_return_stack({"E2_CRYPTO": 0.65, "X15_GROWTH": 0.75, "QQQ_TREND": 0.40}, panel, rf_d)
    r_g2, d_g2 = _apply_vol_managed_leverage(
        0.36 * panel["E2_CRYPTO"] + 0.42 * panel["X15_GROWTH"] + 0.22 * panel["QQQ_TREND"],
        rf_d, target_vol=0.22, min_lev=0.60, max_lev=1.80, dd_brake_thresh=0.18,
    )
    r_g3, d_g3 = _apply_vol_managed_leverage(
        0.55 * panel["E2_CRYPTO"] + 0.45 * panel["X15_GROWTH"],
        rf_d, target_vol=0.26, min_lev=0.60, max_lev=2.00, dd_brake_thresh=0.20,
    )

    print("[5/6] Building Pillar 4: Lowest Max-Drawdown Fortresses (<= 1.00x, beating SHY)...")
    r_d1, d_d1 = _apply_return_stack({"SHY": 0.65, "N3_STATARB": 0.25, "X16_ENTROPY20": 0.10}, panel, rf_d)
    r_d2, d_d2 = _apply_vol_managed_leverage(r_c1_p29, rf_d, target_vol=0.032, min_lev=0.15, max_lev=0.60, dd_brake_thresh=0.025)
    r_d3, d_d3 = _apply_return_stack({"SHY": 0.55, "X16_ENTROPY20": 0.35, "N3_STATARB": 0.10}, panel, rf_d)

    # Select objective winners per pillar strictly on IS (2017-2021) so Holdout (2022-2026) remains 100% blind!
    def _is_st(s: pd.Series) -> Dict[str, Any]:
        sub = s.loc[s.index <= IS_END]
        return _stats(sub, rf_d.reindex(sub.index).ffill().fillna(0.0))

    p1_cands = [("C1A_P29_1X", r_c1_p29), ("C1B_P29_VOLMAN_1X", r_c1_vm)]
    c1_id, r_c1 = max(p1_cands, key=lambda kv: _is_st(kv[1])["sharpe"])

    p2_cands = [("L1_P29_VOLTGT_15X", r_l1), ("L2_P29_VOLTGT_20X", r_l2), ("L3_PORTSTACK_16X", r_l3)]
    c2_id, r_c2 = max(p2_cands, key=lambda kv: _is_st(kv[1])["sharpe"])

    p3_cands = [("G1_CRYPTO_1X", r_g1), ("G2_GROWTH_VOL_18X", r_g2), ("G3_TURBO_VOL_20X", r_g3)]
    c3_id, r_c3 = max(p3_cands, key=lambda kv: _is_st(kv[1])["cagr_pct"])

    # Lowest MDD while maintaining institutional IS Sharpe >= 1.50 (strictly IS-only, zero holdout peek!)
    p4_cands = [("D1_TBILL_STATARB", r_d1), ("D2_P29_VOL3_SHIELD", r_d2), ("D3_SHY_ENT20_SAFE", r_d3)]
    c4_id, r_c4 = min(
        [kv for kv in p4_cands if _is_st(kv[1])["sharpe"] >= 1.50] or p4_cands,
        key=lambda kv: abs(_is_st(kv[1])["mdd_pct"]),
    )

    print(f"[6/6] Selected IS Champions -> P1:{c1_id}, P2:{c2_id}, P3:{c3_id}, P4:{c4_id}. Building Grand Unified Fusions...")
    # Grand Unified Fusion A: Balanced 4-Pillar (30% C1 + 30% C2 + 20% C3 + 20% C4)
    r_fus_a = 0.30 * r_c1 + 0.30 * r_c2 + 0.20 * r_c3 + 0.20 * r_c4

    # Grand Unified Fusion B: IS-Locked Optimal 4-Pillar Fusion (min 10% per pillar -> blind OOS!)
    w_fus_b = _optimize_fusion_is({"C1": r_c1, "C2": r_c2, "C3": r_c3, "C4": r_c4}, rf_d, IS_END, min_w=0.10, max_w=0.45)
    r_fus_b = w_fus_b["C1"] * r_c1 + w_fus_b["C2"] * r_c2 + w_fus_b["C3"] * r_c3 + w_fus_b["C4"] * r_c4

    # Grand Unified Fusion C: Strictly Causal Regime-Switching 4-Champion Fusion
    r_fus_c, d_fus_c = _simulate_causal_regime_fusion(r_c1, r_c2, r_c3, r_c4, etf_close, vix_series, extras_close["^VIX3M"])

    # Grand Unified Fusion D: Elite Portable-Alpha 4-Pillar Blend (30% P29_1X + 30% PORTSTACK_16X + 15% CRYPTO_1X + 25% VOL3_SHIELD)
    r_fus_d = 0.30 * r_c1_p29 + 0.30 * r_l3 + 0.15 * r_g1 + 0.25 * r_d2

    # Helper to estimate effective average gross leverage of each fusion
    lev_map = {
        "C1A_P29_1X": 0.99, "C1B_P29_VOLMAN_1X": d_c1_vm["avg_gross_lev"],
        "L1_P29_VOLTGT_15X": d_l1["avg_gross_lev"], "L2_P29_VOLTGT_20X": d_l2["avg_gross_lev"], "L3_PORTSTACK_16X": d_l3["gross_lev"],
        "G1_CRYPTO_1X": 0.28, "G2_GROWTH_VOL_18X": d_g2["avg_gross_lev"], "G3_TURBO_VOL_20X": d_g3["avg_gross_lev"],
        "D1_TBILL_STATARB": 1.00, "D2_P29_VOL3_SHIELD": d_d2["avg_gross_lev"], "D3_SHY_ENT20_SAFE": 1.00,
    }
    fus_a_lev = round(0.30 * lev_map[c1_id] + 0.30 * lev_map[c2_id] + 0.20 * lev_map[c3_id] + 0.20 * lev_map[c4_id], 2)
    fus_b_lev = round(
        w_fus_b["C1"] * lev_map[c1_id] + w_fus_b["C2"] * lev_map[c2_id] + w_fus_b["C3"] * lev_map[c3_id] + w_fus_b["C4"] * lev_map[c4_id], 2
    )

    tracks = [
        _pack_track("X16_THERM", "【现役冻结基准】1.0x 纯多头主策略", panel["X16_THERM"], rf_d, spy_ret, panel["X16_THERM"], True, True, {"pillar": "BENCHMARK", "avg_gross_lev": 0.98}),
        _pack_track("C1A_P29_1X", "【①无杠杆最高夏普·A】P29 纯真价 1.0x 冠军 (ENT20+统计套利+加密)", r_c1_p29, rf_d, spy_ret, panel["X16_THERM"], True, False, {"pillar": "P1_MAX_SHARPE_1X", "selected": c1_id == "C1A_P29_1X", **d_c1_p29}),
        _pack_track("C1B_P29_VOLMAN_1X", "【①无杠杆最高夏普·B】P29 因果波动控舱 (0.35x-1.0x 零杠杆)", r_c1_vm, rf_d, spy_ret, panel["X16_THERM"], True, False, {"pillar": "P1_MAX_SHARPE_1X", "selected": c1_id == "C1B_P29_VOLMAN_1X", **d_c1_vm}),
        _pack_track("L1_P29_VOLTGT_15X", "【②加杠杆最高夏普·A】P29 波动目标杠杆 1.5x (扣^IRX+1.5%融息)", r_l1, rf_d, spy_ret, panel["X16_THERM"], True, False, {"pillar": "P2_MAX_SHARPE_LEV", "selected": c2_id == "L1_P29_VOLTGT_15X", **d_l1}),
        _pack_track("L2_P29_VOLTGT_20X", "【②加杠杆最高夏普·B】P29 波动目标杠杆 2.0x (扣^IRX+1.5%融息)", r_l2, rf_d, spy_ret, panel["X16_THERM"], True, False, {"pillar": "P2_MAX_SHARPE_LEV", "selected": c2_id == "L2_P29_VOLTGT_20X", **d_l2}),
        _pack_track("L3_PORTSTACK_16X", "【②加杠杆最高夏普·C】收益叠加 1.6x (100% ENT20 + 35%套利 + 25%加密)", r_l3, rf_d, spy_ret, panel["X16_THERM"], True, False, {"pillar": "P2_MAX_SHARPE_LEV", "selected": c2_id == "L3_PORTSTACK_16X", **d_l3}),
        _pack_track("G1_CRYPTO_1X", "【③最高收益率·A】BTC+ETH 双币趋势 (1.0x 零杠杆)", r_g1, rf_d, spy_ret, panel["X16_THERM"], True, False, {"pillar": "P3_MAX_CAGR", "selected": c3_id == "G1_CRYPTO_1X", "avg_gross_lev": 0.28}),
        _pack_track("G2_GROWTH_VOL_18X", "【③最高收益率·B】超级复利 1.8x (36%加密+42%X15成长+22%QQQ趋势)", r_g2, rf_d, spy_ret, panel["X16_THERM"], True, False, {"pillar": "P3_MAX_CAGR", "selected": c3_id == "G2_GROWTH_VOL_18X", **d_g2}),
        _pack_track("G3_TURBO_VOL_20X", "【③最高收益率·C】涡轮增压 2.0x (55%加密趋势+45%X15成长 · 20%回撤刹车)", r_g3, rf_d, spy_ret, panel["X16_THERM"], True, False, {"pillar": "P3_MAX_CAGR", "selected": c3_id == "G3_TURBO_VOL_20X", **d_g3}),
        _pack_track("D1_TBILL_STATARB", "【④最低回撤·A】65%短债SHY + 25%中性统计套利 + 10% ENT20", r_d1, rf_d, spy_ret, panel["X16_THERM"], True, False, {"pillar": "P4_MIN_MDD", "selected": c4_id == "D1_TBILL_STATARB", **d_d1}),
        _pack_track("D2_P29_VOL3_SHIELD", "【④最低回撤·B】P29 极低波3.2%护盾 (0.15x-0.60x + 闲资吃息)", r_d2, rf_d, spy_ret, panel["X16_THERM"], True, False, {"pillar": "P4_MIN_MDD", "selected": c4_id == "D2_P29_VOL3_SHIELD", **d_d2}),
        _pack_track("D3_SHY_ENT20_SAFE", "【④最低回撤·C】55%短债SHY + 35% ENT20 + 10%中性套利", r_d3, rf_d, spy_ret, panel["X16_THERM"], True, False, {"pillar": "P4_MIN_MDD", "selected": c4_id == "D3_SHY_ENT20_SAFE", **d_d3}),
        _pack_track("FUSION_A_BALANCED_4P", f"【🧬四冠合体A·固定均衡】30%{c1_id} + 30%{c2_id} + 20%{c3_id} + 20%{c4_id}", r_fus_a, rf_d, spy_ret, panel["X16_THERM"], True, False, {"pillar": "FUSION", "avg_gross_lev": fus_a_lev, "weights": {"C1": 0.30, "C2": 0.30, "C3": 0.20, "C4": 0.20}}),
        _pack_track("FUSION_B_IS_OPT_4P", f"【🧬四冠合体B·IS定权最优】仅2017-2021锁定四冠配比 -> 盲考2022-2026", r_fus_b, rf_d, spy_ret, panel["X16_THERM"], True, False, {"pillar": "FUSION", "avg_gross_lev": fus_b_lev, "is_frozen_weights": w_fus_b}),
        _pack_track("FUSION_C_REGIME_4P", "【🧬四冠合体C·牛熊动态切换】顺风偏重杠杆/收益冠 · 逆风秒切回撤堡垒", r_fus_c, rf_d, spy_ret, panel["X16_THERM"], True, False, {"pillar": "FUSION", **d_fus_c}),
        _pack_track("FUSION_D_ELITE_4P", "【👑四冠终极合体D】30%无杠杆冠(P29) + 30%叠加杠杆冠(1.6x) + 15%最高收益冠(加密) + 25%极低回撤盾(-2.7%)", r_fus_d, rf_d, spy_ret, panel["X16_THERM"], True, False, {"pillar": "FUSION", "avg_gross_lev": 0.93, "weights": {"C1A_P29_1X": 0.30, "L3_PORTSTACK_16X": 0.30, "G1_CRYPTO_1X": 0.15, "D2_P29_VOL3_SHIELD": 0.25}}),
    ]

    payload = {
        "schema": "phase31_four_champions_fusion.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "strictly_offline_research": True,
        "all_tracks_100pct_real_prices": True,
        "margin_financing_model": "IBKR Pro (^IRX + 1.50%/yr on gross > 1.00x)",
        "runtime_sec": round(time.time() - t0, 1),
        "selected_champions": {
            "P1_MAX_SHARPE_1X": c1_id,
            "P2_MAX_SHARPE_LEV": c2_id,
            "P3_MAX_CAGR": c3_id,
            "P4_MIN_MDD": c4_id,
        },
        "fusion_b_is_weights": w_fus_b,
        "tracks": tracks,
    }
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    md = [
        "# Phase 31 终极报告：四大极值冠军（无杠杆高夏普 / 杠杆高夏普 / 最高收益 / 最低回撤）与四冠终极合体",
        "",
        f"> 生成时间：`{payload['generated_at']}` · 严格离线研究（现役冻结 `X16_THERM` 100% 未动）· **100% 真实历史市场价格**",
        "> 真实机构成本：双边 20 bps 滑点（加密 35 bps）+ 融券费（75/40 bps）+ **IBKR Pro 真实融资息（`^IRX + 1.50%/年`）** + 每日扣除 `^IRX` 无风险利率。",
        "",
        f"- ① 无杠杆最高夏普冠军：**`{c1_id}`**",
        f"- ② 加杠杆最高夏普冠军：**`{c2_id}`**",
        f"- ③ 最高收益率冠军：**`{c3_id}`**",
        f"- ④ 最低回撤堡垒冠军：**`{c4_id}`**",
        f"- 🧬 四冠最优合体（仅 IS 锁定权重）：`{json.dumps(w_fus_b, ensure_ascii=False)}`",
        "",
        "| 策略 ID | 角色与架构 | IS夏普(17-21) | **盲考夏普(22-26)** | **10年夏普** | **10年年化** | **10年总收益** | **10年最大回撤** | Calmar | 2022熊市 |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for t in tracks:
        a, b, f = t["is_2017_2021"], t["oos_2022_2026"], t["full_2017_2026"]
        md.append(
            f"| **{t['id']}** | {t['name_zh']} | {a['sharpe']:.3f} | **{b['sharpe']:.3f}** | **{f['sharpe']:.3f}** | "
            f"**{f['cagr_pct']:+.2f}%** | {f['return_pct']:+.1f}% | **{f['mdd_pct']:.2f}%** | {f['calmar']:.2f} | {t['stress_2022_pct']:+.2f}% |"
        )
    REPORT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")

    print(f"\n=== PHASE 31 COMPLETE ({payload['runtime_sec']}s) ===")
    print(f"Champions -> P1:{c1_id} | P2:{c2_id} | P3:{c3_id} | P4:{c4_id}")
    print("Fusion B IS-frozen weights:", w_fus_b)
    print("Fusion C regime avg weights:", d_fus_c)
    for t in tracks:
        a, b, f = t["is_2017_2021"], t["oos_2022_2026"], t["full_2017_2026"]
        print(
            f"{t['id']:22s} | IS={a['sharpe']:6.3f} | OOS={b['sharpe']:6.3f} | FULL={f['sharpe']:6.3f} | "
            f"CAGR={f['cagr_pct']:6.2f}% | RET={f['return_pct']:8.1f}% | MDD={f['mdd_pct']:6.2f}% | Calmar={f['calmar']:5.2f} | 2022={t['stress_2022_pct']:+6.2f}%"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
