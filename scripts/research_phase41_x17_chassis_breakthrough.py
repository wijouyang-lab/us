#!/usr/bin/env python3
"""Phase 41 Research: X17 Structural Chassis Breakthrough (Convexity/QMJ-in-Thermometer + Vol-Managed BTC + Causal Vol-Scaling).

STRICTLY OFFLINE RESEARCH ONLY:
  - NEVER modifies frozen 1.0x long-only X16_THERM or production US-50000-001 ledgers!
  - 100% REAL MARKET PRICES, strict T+1 causal execution, 20 bps stock/ETF slippage (35 bps crypto),
    75 bps/yr single-stock borrow, daily ^IRX risk-free subtraction.
  - SINGLE-SHOT LOCKED HOLDOUT: IS (2017-2021) vs Blind Holdout (2022-2026).
    All admission gates and static weights are frozen STRICTLY on 2017-2021!

Hypothesis (from Phase 34-40 empirical diagnosis):
  Why did X16_THERM & X16_ENTROPY20 beat all 17 standalone academic engines by +0.70..+1.50 Sharpe?
  Because X16's 5-Factor Macro Thermometer + CTA-MinVar defensive sleeve + daily vol-adaptive trailing stop
  eliminates -20%..-35% bear-market drawdowns. Meanwhile, P34_F11 (Right-Tail Convexity + Idio Frog-in-the-Pan)
  and SEC PIT QMJ had high standalone alpha held back solely by lack of the X16 chassis!
  Phase 41 upgrades BOTH the alpha engines INSIDE the X16 chassis AND applies Barroso-Santa-Clara
  causal volatility targeting (<= 1.0x zero leverage) to BTC and the meta-portfolio!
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

import shadow_race as sr
import x11_apex_engine as x11
import x15_engine as x15
from scripts.build_strategy_history_tearsheets import load_merged_multiyear_panel
from scripts.research_phase21_pit_earnings_ou_combo import (
    SLIPPAGE_BPS,
    _stats,
    simulate_daily_shadow_returns,
)
from scripts.research_phase25_full_permission_150 import (
    IS_END,
    OOS_START,
    load_extras_panel,
    simulate_e2_crypto_trend,
)
from scripts.research_phase38_online_meta_allocator import run_walkforward_meta, simulate_p34_pair
from scripts.research_phase39_global_20_sharpe_sprint import _quantstats_mini, _sim_long_only_etf
from scripts.research_phase40_deep_alpha_engines import (
    _is_dirichlet_opt,
    _load_pit_snapshots,
    _pack_track,
    _zscore_vec,
    sim_s1_vol_managed_mom_ls,
    sim_s6_non_us_real_trend_lo,
)

DATA_DIR = ROOT / "dashboard" / "data"
OUT_JSON = DATA_DIR / "phase41_x17_chassis_breakthrough.json"
REPORT_MD = ROOT / "docs" / "PHASE41_X17_CHASSIS_BREAKTHROUGH_REPORT.md"


def simulate_x17_chassis_engine(
    close_stk: pd.DataFrame,
    open_stk: pd.DataFrame,
    vol_stk: pd.DataFrame,
    etf_close: pd.DataFrame,
    irx_pct: pd.Series,
    vix_series: pd.Series,
    sector_map: Dict[str, str],
    start_idx: int,
    variant: str,
    gpa: Optional[np.ndarray] = None,
    cfq: Optional[np.ndarray] = None,
    sue: Optional[np.ndarray] = None,
) -> pd.Series:
    """Strictly causal X17 Chassis Simulator:
    Inherits X16_THERM's EXACT 5-Factor Thermometer equity budget + CTA-MinVar defensive ETF sleeve
    + daily vol-adaptive trailing stop + 3-day bear purge, and upgrades ONLY the stock alpha leg!

    Variants:
      - 'X17A_CONVEX_THERM'     : Right-Tail Convexity (q90/q10) + Idio Frog-in-the-Pan + Entropy Inv-Vol inside X16 chassis
      - 'X17B_QMJ_CONVEX_THERM' : SEC PIT Quality (GPA+CFQ+SUE) x Right-Tail Convexity x Idio-FIP inside X16 chassis
    """
    dates = etf_close.index
    n_tot = len(dates)
    all_c = pd.concat([close_stk, etf_close], axis=1)
    all_c = all_c.loc[:, ~all_c.columns.duplicated()]
    all_cols = list(all_c.columns)
    col_i = {c: i for i, c in enumerate(all_cols)}
    c_mat = all_c.to_numpy(dtype=float)

    stk_cols = list(close_stk.columns)
    P = close_stk.to_numpy(dtype=float)
    n_t, n_s = P.shape
    ret1 = np.zeros_like(P)
    ret1[1:] = np.where(
        np.isfinite(P[1:]) & np.isfinite(P[:-1]) & (P[:-1] > 0),
        np.clip(P[1:] / np.maximum(P[:-1], 1e-6) - 1.0, -0.35, 0.35),
        0.0,
    )
    spy_r = etf_close["SPY"].pct_change().fillna(0.0).to_numpy(dtype=float)
    stk_map = {c: P[:, i] for i, c in enumerate(stk_cols)}

    rebal_set = {start_idx - 1}
    for i in range(start_idx, n_tot - 1):
        if dates[i].month != dates[i + 1].month:
            rebal_set.add(i)

    spy_bull = x11.compute_hysteresis_bull(etf_close["SPY"], band=0.015).to_numpy(dtype=bool)
    etf_set = set(etf_close.columns)
    deadband = x15.deadband_for_mode("X16_THERM")

    weights: Dict[str, float] = {}
    pending: Optional[Dict[str, float]] = None
    port_r: List[float] = []
    sim_d: List[pd.Timestamp] = []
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
            # Get X16_THERM's EXACT macro thermometer + CTA-MinVar defensive ETF sleeve & equity budget!
            base_tgt, _ = sr._compute_targets(
                close_stk.iloc[lo : t + 1], open_stk.iloc[lo : t + 1], vol_stk.iloc[lo : t + 1],
                etf_close.iloc[lo : t + 1], irx_pct.iloc[lo : t + 1], vix_series.iloc[lo : t + 1],
                sector_map, held=held, mode="X16_THERM", pv20=pv20,
            )
            etf_part = {k: v for k, v in base_tgt.items() if k in etf_set}
            eq_budget = max(0.0, sum(v for k, v in base_tgt.items() if k not in etf_set))

            if eq_budget < 0.03 or t < 130:
                pending = dict(base_tgt)
            else:
                # Compute strictly causal Phase 34 Right-Tail Convexity + Idio Frog-in-the-Pan (+ optional SEC PIT QMJ)
                c0, c21, c126 = P[t], P[t - 21], P[t - 126]
                ok = np.isfinite(c0) & np.isfinite(c126) & (c0 > 10.0) & (c126 > 1.0)
                win126 = ret1[t - 125 : t + 1]
                win60 = ret1[t - 59 : t + 1]
                spy_w = spy_r[t - 125 : t + 1]
                vol60 = np.nanstd(win60, axis=0) * math.sqrt(252.0)

                # Right-tail convexity: (q90 - q50) / max(q50 - q10, 0.005)
                q90 = np.nanpercentile(win126, 90, axis=0)
                q50 = np.nanpercentile(win126, 50, axis=0)
                q10 = np.nanpercentile(win126, 10, axis=0)
                conv = np.where(ok, (q90 - q50) / np.maximum(q50 - q10, 0.005), np.nan)

                # Idiosyncratic Frog-in-the-Pan (smooth residual momentum vs SPY)
                rm_v = float(np.var(spy_w)) + 1e-8
                rm_c = spy_w - float(np.mean(spy_w))
                rs_c = win126 - np.mean(win126, axis=0, keepdims=True)
                beta = np.clip(np.mean(rs_c * rm_c[:, None], axis=0) / rm_v, 0.2, 2.5)
                resid = win126 - beta[None, :] * spy_w[:, None]
                r_sum = np.sum(resid, axis=0)
                r_sd = np.std(resid, axis=0) + 1e-6
                pos_frac = np.mean(resid > 0.0, axis=0)
                # Frog-in-the-pan: high residual Sharpe AND high % positive residual days (steady institutional drift!)
                fip = np.where(ok, (r_sum / r_sd) * (0.5 + pos_frac), np.nan)

                # 126d-21d total trend filter (no catching falling knives)
                r126 = c0 / np.maximum(c126, 1e-6) - 1.0
                r21 = c0 / np.maximum(c21, 1e-6) - 1.0
                z_conv = _zscore_vec(conv)
                z_fip = _zscore_vec(fip)
                z_lv = _zscore_vec(np.where(ok, -vol60, np.nan))

                if variant == "X17B_QMJ_CONVEX_THERM" and gpa is not None and cfq is not None and sue is not None:
                    z_g = _zscore_vec(np.where(ok, gpa[t], np.nan))
                    z_c = _zscore_vec(np.where(ok, cfq[t], np.nan))
                    z_s = _zscore_vec(np.where(ok, sue[t], np.nan))
                    qmj = np.zeros(n_s, dtype=float)
                    cnt = np.zeros(n_s, dtype=float)
                    for z, wt in ((z_g, 1.0), (z_c, 1.0), (z_s, 0.5)):
                        m = np.isfinite(z)
                        qmj[m] += wt * z[m]
                        cnt[m] += wt
                    z_qmj = np.where(cnt >= 1.0, qmj / np.maximum(cnt, 1e-6), 0.0)
                    score = np.where(
                        ok & np.isfinite(z_conv) & np.isfinite(z_fip) & (r126 > 0.0) & (r21 > -0.10),
                        0.38 * z_fip + 0.30 * z_conv + 0.24 * z_qmj + 0.08 * z_lv,
                        np.nan,
                    )
                else:
                    # X17A_CONVEX_THERM
                    score = np.where(
                        ok & np.isfinite(z_conv) & np.isfinite(z_fip) & (r126 > 0.0) & (r21 > -0.10),
                        0.50 * z_fip + 0.38 * z_conv + 0.12 * z_lv,
                        np.nan,
                    )

                # Select top-18 stocks with strict sector cap <= 3/sector & entropy-tilted inv-vol sizing
                order = np.argsort(np.where(np.isfinite(score), score, -1e9))[::-1]
                chosen: List[Tuple[str, float]] = []
                sec_cnt: Dict[str, int] = {}
                for idx in order:
                    if len(chosen) >= 18:
                        break
                    if not np.isfinite(score[idx]):
                        break
                    tk = stk_cols[int(idx)]
                    sec = sector_map.get(tk, "Other")
                    if sec_cnt.get(sec, 0) >= 3:
                        continue
                    sec_cnt[sec] = sec_cnt.get(sec, 0) + 1
                    vv = max(float(vol60[int(idx)]), 0.12)
                    # Blend equal-weight (entropy) + inverse-vol (identical philosophy to X16_ENTROPY20!)
                    chosen.append((tk, 0.50 + 0.50 * (0.20 / vv)))

                if len(chosen) >= 6:
                    s_w = sum(v for _, v in chosen)
                    new_tgt = dict(etf_part)
                    for tk, rv in chosen:
                        new_tgt[tk] = round(min(0.10, eq_budget * rv / s_w), 5)
                    # Top up any cap residual into SHY
                    rem = sum(base_tgt.values()) - sum(new_tgt.values())
                    if rem > 0.005:
                        new_tgt[x11.SAFE] = round(new_tgt.get(x11.SAFE, 0.0) + rem, 5)
                    pending = new_tgt
                else:
                    pending = dict(base_tgt)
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

    return pd.Series(port_r, index=pd.DatetimeIndex(sim_d), name=variant)


def sim_vol_managed_btc(
    extras_close: pd.DataFrame,
    shy_s: pd.Series,
    irx_pct: pd.Series,
    start_idx: int,
    target_vol: float = 0.32,
    use_trail_stop: bool = False,
) -> Tuple[pd.Series, Dict[str, Any]]:
    """1.0x Real-Price Spot BTC Trend with Barroso-Santa-Clara 21d Volatility Targeting (+ optional -12% trail stop)."""
    df = pd.DataFrame({"BTC-USD": extras_close["BTC-USD"], "SHY": shy_s.reindex(extras_close.index)}).ffill()
    P = df.to_numpy(dtype=float)
    btc = P[:, 0]
    w_map: Dict[int, Dict[str, float]] = {}
    last_w = 0.0
    for t in range(max(70, start_idx - 1), len(df) - 1):
        c0 = btc[t]
        c20 = btc[t - 20]
        sma50 = float(np.nanmean(btc[t - 49 : t + 1]))
        hi20 = float(np.nanmax(btc[t - 19 : t + 1]))
        if not (math.isfinite(c0) and math.isfinite(sma50) and math.isfinite(c20) and c20 > 0):
            continue
        dr = btc[t - 21 : t + 1][1:] / np.maximum(btc[t - 21 : t + 1][:-1], 1e-6) - 1.0
        rv21 = max(float(np.nanstd(dr)) * math.sqrt(252.0), 0.25)
        stop_hit = use_trail_stop and (c0 < hi20 * 0.88)
        if c0 > sma50 and c0 > c20 and not stop_hit:
            desired = min(0.98, target_vol / rv21)
        else:
            desired = 0.0
        # 12% deadband to prevent daily micro-churn (saves 35 bps crypto slippage!)
        if abs(desired - last_w) >= 0.12 or (desired == 0.0 and last_w > 0.0) or (desired > 0.0 and last_w == 0.0):
            last_w = round(desired, 4)
            if last_w > 0.02:
                w_map[t] = {"BTC-USD": last_w, "SHY": round(0.98 - last_w, 4)}
            else:
                w_map[t] = {"SHY": 0.98}
    return _sim_long_only_etf(df, irx_pct, w_map, start_idx, slippage_bps=35.0)


def apply_causal_vol_target_1x(rets: pd.Series, rf_d: pd.Series, target_vol: float = 0.10, win: int = 21) -> pd.Series:
    """Strictly causal Barroso-Santa-Clara portfolio volatility targeting capped at 1.0x (ZERO leverage!).
    Uses trailing rv21 up to t-1 (shift(1)) to scale exposure on day t; unused capital earns ^IRX T-bill!
    """
    r = rets.fillna(0.0)
    rf = rf_d.reindex(r.index).ffill().fillna(0.0)
    rv = r.rolling(win, min_periods=10).std().shift(1) * math.sqrt(252.0)
    scale = (target_vol / rv.clip(lower=0.05)).clip(lower=0.25, upper=1.0).fillna(1.0)
    # Apply 10 bps turnover cost when scale changes
    dw = scale.diff().abs().fillna(0.0)
    return scale * r + (1.0 - scale) * rf - dw * 0.0010


def main() -> int:
    t0 = time.time()
    print("[Phase 41] Loading 10Y S&P 500 + ETF + SEC PIT Panel...")
    close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, ibit, sectors = load_merged_multiyear_panel()
    dates = etf_close.index
    rf_d = (irx_pct.reindex(dates).ffill().fillna(3.0) / 100.0) / 252.0
    start_idx = min(252, max(200, len(dates) // 5))
    is_cut = pd.Timestamp(IS_END)
    shy_s = etf_close["SHY"]
    spy_s = etf_close["SPY"]

    print("[1/4] Loading SEC PIT snapshots & running Phase 38 baseline champions...")
    gpa, cfq, sue, _ = _load_pit_snapshots(close_stk.index, list(close_stk.columns))
    x16_r = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X16_THERM", start_idx)
    ent_r = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X16_ENTROPY20", start_idx)
    kal_r = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X16_KALMAN20", start_idx)
    hmm_r = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X16_HMM20", start_idx)
    idx_all = x16_r.index
    extras_close, _ = load_extras_panel(dates)
    e2_crypto, _ = simulate_e2_crypto_trend(extras_close, irx_pct, start_idx)
    p34_f4, p34_f11 = simulate_p34_pair(close_stk, open_stk, vol_stk, etf_close, irx_pct, sectors, start_idx)

    x16_s = x16_r.reindex(idx_all).fillna(0.0)
    ent_s = ent_r.reindex(idx_all).fillna(0.0)
    kal_s = kal_r.reindex(idx_all).fillna(0.0)
    hmm_s = hmm_r.reindex(idx_all).fillna(0.0)
    cry_s = e2_crypto.reindex(idx_all).fillna(0.0)
    f4_s = p34_f4.reindex(idx_all).fillna(0.0)
    f11_s = p34_f11.reindex(idx_all).fillna(0.0)

    m12_s = 0.5991 * ent_s + 0.2432 * cry_s + 0.0904 * f4_s + 0.0395 * x16_s + 0.0278 * f11_s
    pl_base_df = pd.DataFrame({"X16_THERM": x16_s, "X16_ENTROPY20": ent_s, "X16_KALMAN20": kal_s, "X16_HMM20": hmm_s, "P34_F11_CONVEX_LONG": f11_s})
    m8_s, _ = run_walkforward_meta(pl_base_df, rf_d, mode="hrp", window=252, max_w=0.45, smooth=0.45)

    print("[2/4] Running X17 Structural Chassis Upgrades (X17A..X17E + S1 + S6)...")
    x17a = simulate_x17_chassis_engine(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, start_idx, "X17A_CONVEX_THERM").reindex(idx_all).fillna(0.0)
    x17b = simulate_x17_chassis_engine(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, start_idx, "X17B_QMJ_CONVEX_THERM", gpa=gpa, cfq=cfq, sue=sue).reindex(idx_all).fillna(0.0)
    s6_nonus, d_s6 = sim_s6_non_us_real_trend_lo(etf_close, irx_pct, start_idx)
    s6_s = s6_nonus.reindex(idx_all).fillna(0.0)
    # X17C: Pure Long-Only 75% X17A_CONVEX_THERM + 25% Non-US Real-Asset & Pacific-AI Trend (zero crypto, zero shorting!)
    x17c = 0.75 * x17a + 0.25 * s6_s
    x17d_raw, d_x17d = sim_vol_managed_btc(extras_close, shy_s, irx_pct, start_idx, target_vol=0.32, use_trail_stop=False)
    x17e_raw, d_x17e = sim_vol_managed_btc(extras_close, shy_s, irx_pct, start_idx, target_vol=0.35, use_trail_stop=True)
    x17d = x17d_raw.reindex(idx_all).fillna(0.0)
    x17e = x17e_raw.reindex(idx_all).fillna(0.0)
    s1_raw, d_s1 = sim_s1_vol_managed_mom_ls(close_stk, spy_s, vix_series, irx_pct, start_idx)
    s1_s = s1_raw.reindex(idx_all).fillna(0.0)

    # Also test causal Barroso-Santa-Clara 10% vol-targeting on P38_M12_ELITE5_1X
    m12_vm10 = apply_causal_vol_target_1x(m12_s, rf_d, target_vol=0.10, win=21)

    print("[3/4] Running STRICT IS>=0.60 X17 Omega Multi-Engine Fusion (zero OOS peeking!)...")
    full_pool = {
        "X16_ENTROPY20": ent_s,
        "X16_THERM": x16_s,
        "X17A_CONVEX_THERM": x17a,
        "X17B_QMJ_CONVEX_THERM": x17b,
        "X17C_GLOBAL_REAL_THERM": x17c,
        "E2_CRYPTO_TREND": cry_s,
        "X17D_VOL_MANAGED_BTC": x17d,
        "X17E_STOP_VOL_BTC": x17e,
        "P34_F4_CONVEX_LS": f4_s,
        "P34_F11_CONVEX_LONG": f11_s,
        "S1_VM_MOM_LS": s1_s,
    }
    admitted = [k for k, s in full_pool.items() if _stats(s.loc[idx_all <= is_cut], rf_d)["sharpe"] >= 0.60]
    print(f"  -> Strict IS>=0.60 Gate admitted {len(admitted)} pillars: {admitted}")

    om_df = pd.DataFrame({k: full_pool[k] for k in admitted})
    p41_omega_1x, w_om = _is_dirichlet_opt(om_df, rf_d, is_cut, max_single=0.45, max_crypto=0.25, seed=41041, n_draws=60000)
    p41_omega_vm10 = apply_causal_vol_target_1x(p41_omega_1x, rf_d, target_vol=0.10, win=21)
    p41_online_hrp, d_hrp = run_walkforward_meta(om_df, rf_d, mode="hrp", window=252, max_w=0.35, smooth=0.45)
    p41_online_erc, d_erc = run_walkforward_meta(om_df, rf_d, mode="erc", window=252, max_w=0.35, smooth=0.45)

    # Pure Long-Only Zero-Crypto Zero-Shorting Pool (X16 + X17A/B/C + P34_F11)
    pl_pool = {
        "X16_THERM": x16_s,
        "X16_ENTROPY20": ent_s,
        "X16_KALMAN20": kal_s,
        "X16_HMM20": hmm_s,
        "P34_F11_CONVEX_LONG": f11_s,
        "X17A_CONVEX_THERM": x17a,
        "X17B_QMJ_CONVEX_THERM": x17b,
        "X17C_GLOBAL_REAL_THERM": x17c,
    }
    pl_df = pd.DataFrame(pl_pool)
    p41_pl_opt, w_pl = _is_dirichlet_opt(pl_df, rf_d, is_cut, max_single=0.45, max_crypto=0.0, seed=41042, n_draws=45000)
    p41_pl_hrp, d_pl_hrp = run_walkforward_meta(pl_df, rf_d, mode="hrp", window=252, max_w=0.35, smooth=0.45)

    # Zero-Crypto Full-Permission (Stocks + ETFs + L/S Only)
    nc_keys = [k for k in admitted if "CRYPTO" not in k and "BTC" not in k]
    nc_df = pd.DataFrame({k: full_pool[k] for k in nc_keys})
    p41_nc_opt, w_nc = _is_dirichlet_opt(nc_df, rf_d, is_cut, max_single=0.45, max_crypto=0.0, seed=41043, n_draws=45000)

    print("[4/4] Packing metrics & writing JSON / Markdown report...")
    tracks: List[Dict[str, Any]] = [
        _pack_track("P38_M12_ELITE5_1X", "【原#1 零杠杆纪录】P38 五精锐真Alpha (10Y 1.684 / OOS 1.140 / +19.4%)", m12_s, rf_d, x16_s, m12_s, is_benchmark=True),
        _pack_track("P38_M8_PURE_LONG_HRP", "【原#1 纯多零加密】P38 传统5引擎HRP (10Y 1.230 / OOS 1.003 / +14.1%)", m8_s, rf_d, x16_s, m12_s, is_benchmark=True),
        _pack_track("X16_THERM", "【现役冻结实盘】X16_THERM 1.0x 纯多头", x16_s, rf_d, x16_s, m12_s, is_benchmark=True),
        _pack_track("X17A_CONVEX_THERM", "【X17A 凸性温水底盘 纯多】P34右尾凸性+残差FIP 嵌入 X16温度计+CTA护盾 (1.0x零加密)", x17a, rf_d, x16_s, m12_s, diagnostics={"pillar": "CHASSIS_LO"}),
        _pack_track("X17B_QMJ_CONVEX_THERM", "【X17B SEC质量×凸性底盘 纯多】官方SEC PIT质量+右尾凸性 嵌入 X16温度计护盾 (1.0x零加密)", x17b, rf_d, x16_s, m12_s, diagnostics={"pillar": "CHASSIS_LO"}),
        _pack_track("X17C_GLOBAL_REAL_THERM", "【X17C 凸性美股+非美实物 纯多】75% X17A凸性底盘 + 25% 黄金/亚太AI/铀双动量 (1.0x零加密)", x17c, rf_d, x16_s, m12_s, diagnostics={"pillar": "CHASSIS_LO"}),
        _pack_track("X17D_VOL_MANAGED_BTC", "【X17D 动态波动率管理BTC】21日反波动缩放BTC趋势+SHY吃息 (目标波32%·35bps滑点)", x17d, rf_d, x16_s, m12_s, diagnostics=d_x17d),
        _pack_track("X17E_STOP_VOL_BTC", "【X17E 波动缩放+12%止损BTC】21日波动缩放 + -12%移动止损切SHY (35bps滑点)", x17e, rf_d, x16_s, m12_s, diagnostics=d_x17e),
        _pack_track("P38_M12_VM10_1X", "【M12 因果10%波动率目标】Barroso-Santa-Clara 21日策略波动缩放 (<=1.0x零杠杆)", m12_vm10, rf_d, x16_s, m12_s, diagnostics={"pillar": "VOL_TARGET"}),
        _pack_track("P41_X17_OMEGA_1X", "【Phase 41 X17终极合体 1.0x】X17新底盘+波动BTC+精锐腿全融合 (严格IS锁权)", p41_omega_1x, rf_d, x16_s, m12_s, diagnostics={"pillar": "FUSION", "is_frozen_weights": w_om}),
        _pack_track("P41_X17_OMEGA_VM10", "【Phase 41 X17合体×10%缩波】X17终极合体叠加21日因果波动率目标 (<=1.0x零杠杆)", p41_omega_vm10, rf_d, x16_s, m12_s, diagnostics={"pillar": "FUSION"}),
        _pack_track("P41_X17_ONLINE_HRP", "【Phase 41 X17 252日在线HRP】零静态权重·严格无前视在线层级风险平价", p41_online_hrp, rf_d, x16_s, m12_s, diagnostics={**d_hrp, "pillar": "FUSION"}),
        _pack_track("P41_X17_ONLINE_ERC", "【Phase 41 X17 252日在线ERC】零静态权重·严格无前视在线等风险贡献", p41_online_erc, rf_d, x16_s, m12_s, diagnostics={**d_erc, "pillar": "FUSION"}),
        _pack_track("P41_X17_NO_CRYPTO_LS", "【Phase 41 零加密全权限 1.0x】X17新底盘+P34凸性多空 (0加密·strict IS锁权)", p41_nc_opt, rf_d, x16_s, m12_s, diagnostics={"pillar": "FUSION", "is_frozen_weights": w_nc}),
        _pack_track("P41_X17_PURE_LONG_OPT", "【Phase 41 100%纯多零加密零做空】X16+X17A/B/C全球实物融合 (strict IS锁权)", p41_pl_opt, rf_d, x16_s, m12_s, diagnostics={"pillar": "FUSION", "is_frozen_weights": w_pl}),
        _pack_track("P41_X17_PURE_LONG_HRP", "【Phase 41 纯多零加密 252日在线HRP】零静态权重·零做空零加密在线HRP", p41_pl_hrp, rf_d, x16_s, m12_s, diagnostics={**d_pl_hrp, "pillar": "FUSION"}),
    ]

    payload = {
        "schema": "phase41_x17_chassis_breakthrough.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "is_window": f"2017-01-03..{IS_END}",
        "holdout_window": f"{OOS_START}..{str(dates[-1].date())}",
        "is_admitted_pillars": admitted,
        "p41_omega_1x_weights": w_om,
        "p41_no_crypto_weights": w_nc,
        "p41_pure_long_weights": w_pl,
        "tracks": tracks,
    }
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# Phase 41 · X17 结构底盘突破报告（凸性/SEC质量嵌入温度计底盘 + 波动管理BTC）",
        "",
        f"- **生成时间**：{payload['generated_at']}",
        f"- **窗口**：IS `{payload['is_window']}` ｜ 锁死盲测 Holdout `{payload['holdout_window']}`",
        "- **铁律**：100% 真实市场价格、T+1 成交、20 bps 滑点（加密 35 bps）、75 bps 融券费、每日扣除 `^IRX`，绝不触碰冻结实盘 `X16_THERM`。",
        f"- **P41_X17_OMEGA_1X 权重（仅 IS 锁定）**：`{w_om}`",
        f"- **P41_X17_NO_CRYPTO_LS 权重（仅 IS 锁定）**：`{w_nc}`",
        f"- **P41_X17_PURE_LONG_OPT 权重（仅 IS 锁定）**：`{w_pl}`",
        "",
        "| 策略 ID | IS 夏普 | OOS 盲测夏普 | 10Y 夏普 | 10Y 年化 | 10Y 最大回撤 | Sortino | 月CVaR95 | 与M12相关 | 2022熊市 |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for t in tracks:
        qs = t["quantstats"]
        lines.append(
            f"| `{t['id']}` | {t['is_2017_2021']['sharpe']:.3f} | **{t['oos_2022_2026']['sharpe']:.3f}** | "
            f"**{t['full_2017_2026']['sharpe']:.3f}** | {t['full_2017_2026']['cagr_pct']:+.2f}% | "
            f"{t['full_2017_2026']['mdd_pct']:.2f}% | {qs['sortino']:.2f} | {qs['cvar_95_monthly_pct']:.2f}% | "
            f"{t['corr_m12_oos']:+.2f} | {t['stress_2022_pct']:+.2f}% |"
        )
    REPORT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"\n=== PHASE 41 COMPLETE ({time.time() - t0:.1f}s) ===")
    print("P41 Omega 1.0x Weights:", w_om)
    print("P41 No-Crypto Weights:", w_nc)
    print("P41 Pure-Long Weights:", w_pl)
    for t in tracks:
        print(
            f"  {t['id']:<25} | IS={t['is_2017_2021']['sharpe']:+6.3f} | OOS={t['oos_2022_2026']['sharpe']:+6.3f} | "
            f"10Y={t['full_2017_2026']['sharpe']:+6.3f} | CAGR={t['full_2017_2026']['cagr_pct']:+6.2f}% | "
            f"MDD={t['full_2017_2026']['mdd_pct']:+6.2f}% | corrM12={t['corr_m12_oos']:+.2f} | 2022={t['stress_2022_pct']:+6.2f}%"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
