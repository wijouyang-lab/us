#!/usr/bin/env python3
"""Phase 67 Research: Multi-Horizon Volatility Term-Structure (^VIX/^VIX3M/^VIX6M/^VVIX/^SKEW)
& Bond-Volatility (^MOVE) + Credit-Spread (HYG/IEF) Crisis Shield & Convex Hedge Audit.

STRICTLY OFFLINE RESEARCH ONLY:
  - NEVER modifies frozen live X16_THERM or production CSV ledgers!
  - Strict T+1 causal signal lag (zero .shift(-k), zero future peeking).
  - Realistic friction: 20 bps round-trip ETF slippage, ^IRX + 1.50%/yr financing for CPPI gross > 1.0x.
  - Single-shot locked holdout: IS (2017-2021) vs Blind OOS (2022-2026) + 4 Crisis Window Stress Audit
    (2018-Q4 Vol/Fed Selloff, 2020-03 COVID Crash, 2022 Rate Bear, 2025-04 Tariff Shock).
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
from scripts.research_phase43_sharpe20_multipod import deflated_sharpe_ratio, quantstats_audit
from scripts.research_phase48_mdd25_deep_alpha import apply_causal_cppi_vol_target
from scripts.research_phase50_grand_apex_tournament import blend_series, sim_online_wf_erc

SCRATCH = Path(r"C:\Users\ouyan\.gemini\antigravity\brain\fdcd9b92-2ce6-4b38-9184-6d44482fee4f\scratch")
VOL_CACHE = SCRATCH / "phase67_vol_term_cache.csv"
SERIES_CACHE = SCRATCH / "phase67_vol_shield_series_cache.csv"
DATA_DIR = ROOT / "dashboard" / "data"
OUT_JSON = DATA_DIR / "phase67_vol_term_crisis_shield.json"
REPORT_MD = ROOT / "docs" / "PHASE67_VOL_TERM_CRISIS_SHIELD_REPORT.md"

CRISIS_WINDOWS = [
    ("2018_Q4", "2018-10-01", "2018-12-31"),
    ("2020_COVID", "2020-02-19", "2020-03-31"),
    ("2022_BEAR", "2022-01-01", "2022-12-31"),
    ("2025_TARIFF", "2025-02-19", "2025-04-30"),
]


def _sim_weight_series(w_pos: pd.Series, asset_ret: pd.Series, cash_ret: pd.Series, tc_bps: float = 20.0) -> pd.Series:
    """Simulate a 1-asset + cash strategy with strict T+1 lag (w_pos already shifted or shifted here)."""
    w = w_pos.shift(1).fillna(0.0).clip(0.0, 1.0)
    dw = w.diff().abs().fillna(0.0)
    net = w * asset_ret.fillna(0.0) + (1.0 - w) * cash_ret.fillna(0.0) - dw * (tc_bps / 10000.0)
    return net


def apply_vol_surface_cppi(
    base_ret: pd.Series,
    rf_d: pd.Series,
    stress_score: pd.Series,
    target_vol: float = 0.30,
    max_gross: float = 2.00,
    dd_brake_start: float = -0.07,
    dd_brake_full: float = -0.16,
    margin_spread_ann: float = 0.015,
    stress_cut_mild: float = 0.80,
    stress_cut_high: float = 0.45,
    stress_cut_panic: float = 0.20,
    tc_bps: float = 12.0,
) -> Tuple[pd.Series, Dict[str, float]]:
    """Causal CPPI + Volatility-Surface Early-Warning Throttle (strictly T-1 causal!)."""
    idx = base_ret.index
    r_arr = base_ret.to_numpy(dtype=float)
    rf_arr = rf_d.reindex(idx).ffill().fillna(0.03 / 252.0).to_numpy(dtype=float)
    st_arr = stress_score.reindex(idx).ffill().fillna(0.0).to_numpy(dtype=float)

    roll_vol = base_ret.rolling(20, min_periods=10).std().to_numpy(dtype=float) * math.sqrt(252.0)
    nav = 1.0
    peak = 1.0
    prev_g = 1.0
    out = np.zeros(len(idx), dtype=float)
    gross_hist = np.zeros(len(idx), dtype=float)

    for i in range(len(idx)):
        if i == 0:
            g = 1.0
        else:
            rv = roll_vol[i - 1]
            if not np.isfinite(rv) or rv < 0.04:
                rv = 0.14
            raw_g = min(max_gross, max(0.30, target_vol / rv))
            dd = nav / peak - 1.0
            if dd >= dd_brake_start:
                dd_mult = 1.0
            elif dd <= dd_brake_full:
                dd_mult = 0.25
            else:
                dd_mult = 1.0 - 0.75 * (dd_brake_start - dd) / max(dd_brake_start - dd_brake_full, 1e-6)

            sc = st_arr[i - 1]
            if sc >= 3.0:
                v_mult = stress_cut_panic
            elif sc >= 2.0:
                v_mult = stress_cut_high
            elif sc >= 1.0:
                v_mult = stress_cut_mild
            else:
                v_mult = 1.0

            g = min(max_gross, max(0.20, raw_g * dd_mult * v_mult))

        turn = abs(g - prev_g)
        tc = turn * (tc_bps / 10000.0)
        borrow = max(0.0, g - 1.0) * (rf_arr[i] + margin_spread_ann / 252.0)
        cash_earn = max(0.0, 1.0 - g) * rf_arr[i]
        day_r = g * r_arr[i] + cash_earn - borrow - tc
        out[i] = day_r
        gross_hist[i] = g
        nav *= (1.0 + day_r)
        if nav > peak:
            peak = nav
        prev_g = g

    return pd.Series(out, index=idx), {
        "avg_gross": round(float(np.mean(gross_hist)), 3),
        "max_gross": round(float(np.max(gross_hist)), 3),
        "pct_days_throttled": round(float(np.mean(st_arr >= 2.0) * 100.0), 1),
    }


def _crisis_metrics(r: pd.Series) -> Dict[str, float]:
    out: Dict[str, float] = {}
    for name, s0, s1 in CRISIS_WINDOWS:
        sub = r.loc[s0:s1]
        if len(sub) > 0:
            out[name] = round(float(((1.0 + sub).prod() - 1.0) * 100.0), 2)
        else:
            out[name] = 0.0
    return out


def main() -> int:
    t0 = time.time()
    print("=" * 114)
    print("PHASE 67: MULTI-HORIZON VOLATILITY TERM-STRUCTURE (^VIX/^VIX3M/^VIX6M/^VVIX/^SKEW/^MOVE) CRISIS SHIELD")
    print("=" * 114)

    _, _, _, etf_close, irx_pct, _, _, _ = load_merged_multiyear_panel()
    vol_df = pd.read_csv(VOL_CACHE, index_col=0, parse_dates=True).sort_index()

    bdf = pd.read_csv(SCRATCH / "phase43_baselines_cache.csv", index_col=0, parse_dates=True)
    p49 = pd.read_csv(SCRATCH / "phase49_engine_series_cache.csv", index_col=0, parse_dates=True)
    p51 = pd.read_csv(SCRATCH / "phase51_clenow_series_cache.csv", index_col=0, parse_dates=True)
    p56 = pd.read_csv(SCRATCH / "phase56_frontier_series_cache.csv", index_col=0, parse_dates=True)
    p57 = pd.read_csv(SCRATCH / "phase57_crypto_series_cache.csv", index_col=0, parse_dates=True)
    p60 = pd.read_csv(SCRATCH / "phase60_sec_pit_series_cache.csv", index_col=0, parse_dates=True)
    all_d = pd.concat([bdf, p49, p51, p56, p57, p60], axis=1)
    all_d = all_d.loc[:, ~all_d.columns.duplicated()]
    idx = all_d.index

    rf_d = (irx_pct.reindex(idx).ffill().fillna(3.0) / 100.0) / 252.0
    is_cut = pd.Timestamp(IS_END)
    is_m, oos_m = idx <= is_cut, idx > is_cut

    # Align vol-surface series strictly to idx
    vd = vol_df.reindex(idx).ffill()
    vix = vd["^VIX"]
    vix3m = vd["^VIX3M"]
    vix6m = vd["^VIX6M"]
    vvix = vd["^VVIX"]
    skew = vd["^SKEW"]
    move = vd["^MOVE"]
    hyg_ief = vd["HYG"] / vd["IEF"].replace(0.0, np.nan)

    r_vixm = vd["VIXM"].pct_change().fillna(0.0)
    r_svxy = vd["SVXY"].pct_change().fillna(0.0)
    r_hyg = vd["HYG"].pct_change().fillna(0.0)
    r_ief = vd["IEF"].pct_change().fillna(0.0)
    r_shy = vd["SHY"].pct_change().fillna(0.0)

    # 4-Factor Strictly Causal Early-Warning Macro-Vol Stress Score (0..4)
    f1_inv = ((vix / vix3m) > 0.98) | ((vix3m / vix6m) > 0.99)
    f2_vvix = (vvix > 110.0) & (vvix > vvix.rolling(20, min_periods=10).mean() * 1.04)
    f3_move = (move > 115.0) & (move > move.rolling(50, min_periods=20).mean())
    f4_cred = hyg_ief < hyg_ief.rolling(50, min_periods=20).mean()
    stress_score = f1_inv.astype(float) + f2_vvix.astype(float) + f3_move.astype(float) + f4_cred.astype(float)

    # Also build a sharp Panic-Only Flag (for high-CAGR 1.0x / CPPI preservation without over-throttling bull runs)
    panic_score = (
        ((vix / vix3m) > 1.02).astype(float)
        + ((vvix > 118.0) & (vix > 22.0)).astype(float)
        + ((move > 125.0) & (hyg_ief < hyg_ief.rolling(50, min_periods=20).mean())).astype(float)
        + ((skew > 148.0) & ((vix / vix3m) > 0.95)).astype(float)
    )

    # --- Track A: Standalone Volatility-Surface Engines (Honest Pass/Falsify Audit) ---
    # A1: Tactical Convex VIXM Tail Hedge (long VIXM only on backwardation or VVIX breakout, else T-bills)
    w_vixm = ((vix / vix3m > 1.01) | ((vvix > 118.0) & (vix > vix.rolling(10).mean() * 1.08))).astype(float)
    r_a1_vixm = _sim_weight_series(w_vixm, r_vixm, rf_d, tc_bps=25.0)

    # A2: Credit-Bond MOVE Shield (HYG when MOVE calm & credit healthy, IEF when credit weak & MOVE calm, SHY when MOVE spikes)
    w_hyg = ((move < 110.0) & (hyg_ief > hyg_ief.rolling(50, min_periods=20).mean())).shift(1).fillna(0.0).astype(float)
    w_ief = ((move < 100.0) & (hyg_ief <= hyg_ief.rolling(50, min_periods=20).mean())).shift(1).fillna(0.0).astype(float)
    w_cash = (1.0 - w_hyg - w_ief).clip(0.0, 1.0)
    turn_a2 = (w_hyg.diff().abs().fillna(0.0) + w_ief.diff().abs().fillna(0.0) + w_cash.diff().abs().fillna(0.0)) * 0.5
    r_a2_cred = w_hyg * r_hyg + w_ief * r_ief + w_cash * r_shy - turn_a2 * (20.0 / 10000.0)

    # A3: Ultra-Gated SVXY Carry (triple-green contango + VVIX < 100 + MOVE < 110 + VIX < 18, 50% size max)
    w_svxy = (
        ((vix / vix3m) < 0.88)
        & ((vix3m / vix6m) < 0.95)
        & (vvix < 100.0)
        & (move < 110.0)
        & (vix < 18.0)
    ).astype(float) * 0.50
    r_a3_svxy = _sim_weight_series(w_svxy, r_svxy, r_shy, tc_bps=25.0)

    # --- Track B: Apply Causal Vol-Surface Shield to Phase 63 Champions ---
    c1_pool = [
        "X16_ENTROPY20", "P60_S4_FRESH_10Q_PEAD_CLENOW", "P60_S5_BIWEEKLY_SEC_TOP12",
        "CR1_BTC_CLENOW_R2_SMOOTH", "E7_ADAPTIVE_CRYPTO_DONCH", "P34_F4_CONVEX_LS",
        "E9_MULTI_REGIME_VRP_PUT", "E10_HARD_MONEY_SUPERTREND",
    ]
    r_c1_base = sim_online_wf_erc(all_d[c1_pool], lookback=252, rebal_step=21, max_w=0.35)
    w_c3a = {"P60_S5_BIWEEKLY_SEC_TOP12": 0.32, "P60_S2_CANSLIM_SUE_CLENOW": 0.18, "E7_ADAPTIVE_CRYPTO_DONCH": 0.25, "CR1_BTC_CLENOW_R2_SMOOTH": 0.25}
    r_c3a_base = blend_series(all_d, w_c3a)
    r_c3b_base, _ = apply_causal_cppi_vol_target(r_c3a_base, rf_d, target_vol=0.30, max_gross=2.00, dd_brake_start=-0.08, dd_brake_full=-0.18, margin_spread_ann=0.015)

    # B1: P63_C3A 1.0x + Vol-Surface Panic Throttle (de-risk to 45% when panic_score>=2, 20% when >=3, park in SHY)
    g_c3a = pd.Series(1.0, index=idx)
    g_c3a = g_c3a.where(panic_score < 1.0, 0.85)
    g_c3a = g_c3a.where(panic_score < 2.0, 0.45)
    g_c3a = g_c3a.where(panic_score < 3.0, 0.20)
    r_b1_c3a_shield = _sim_weight_series(g_c3a, r_c3a_base, rf_d, tc_bps=12.0)

    # B2: P63_C3B 2.0x CPPI + 4-Factor Vol-Surface Early Warning Brake (Full Stress Score)
    r_b2_cppi_full, m_b2 = apply_vol_surface_cppi(
        r_c3a_base, rf_d, stress_score, target_vol=0.30, max_gross=2.00,
        dd_brake_start=-0.07, dd_brake_full=-0.16, stress_cut_mild=0.85, stress_cut_high=0.55, stress_cut_panic=0.25,
    )

    # B3: P63_C3B 2.0x CPPI + Sharp Panic-Only Vol-Surface Brake (preserves bull CAGR while cutting crash tail!)
    r_b3_cppi_panic, m_b3 = apply_vol_surface_cppi(
        r_c3a_base, rf_d, panic_score, target_vol=0.30, max_gross=2.00,
        dd_brake_start=-0.08, dd_brake_full=-0.17, stress_cut_mild=0.85, stress_cut_high=0.45, stress_cut_panic=0.20,
    )

    # B4: P63_C3B 2.0x CPPI + Panic Brake + 10% Tactical VIXM Convex Overlay (zero-margin funded from cash buffer)
    r_b4_cppi_vixm = r_b3_cppi_panic + 0.12 * (r_a1_vixm - rf_d)

    # B5: P63_C1 Online WF 1.0x + Vol-Surface Panic Shield (keeps max Sharpe while slashing crash drawdown)
    g_c1 = pd.Series(1.0, index=idx).where(panic_score < 2.0, 0.60).where(panic_score < 3.0, 0.30)
    r_b5_c1_shield = _sim_weight_series(g_c1, r_c1_base, rf_d, tc_bps=10.0)

    # B6: P63_C1 Online WF 1.0x + 8% Credit-MOVE Shield Pod (9-Pod Online WF)
    c1_9pod = pd.concat([all_d[c1_pool], r_a2_cred.rename("P67_A2_CREDIT_MOVE")], axis=1)
    r_b6_c1_cred = sim_online_wf_erc(c1_9pod, lookback=252, rebal_step=21, max_w=0.35)

    series_map = {
        "REF_P63_C1_ONLINE_1X": r_c1_base,
        "REF_P63_C3A_1X_ZERO_LEV": r_c3a_base,
        "REF_P63_C3B_CPPI_200X": r_c3b_base,
        "P67_A1_VIXM_TAIL_HEDGE": r_a1_vixm,
        "P67_A2_CREDIT_MOVE_SHIELD": r_a2_cred,
        "P67_A3_SVXY_TRIPLE_GATED": r_a3_svxy,
        "P67_B1_C3A_1X_VOL_SHIELD": r_b1_c3a_shield,
        "P67_B2_CPPI20_FULL_VOLBRAKE": r_b2_cppi_full,
        "P67_B3_CPPI20_PANIC_BRAKE": r_b3_cppi_panic,
        "P67_B4_CPPI20_PANIC_VIXM": r_b4_cppi_vixm,
        "P67_B5_C1_1X_PANIC_SHIELD": r_b5_c1_shield,
        "P67_B6_C1_9POD_CREDIT_MOVE": r_b6_c1_cred,
    }
    pd.DataFrame(series_map).to_csv(SERIES_CACHE)

    tracks: List[Dict[str, Any]] = []
    meta_map = {
        "REF_P63_C1_ONLINE_1X": ("基准 · Phase 63 美股1.0x在线冠军 (无波动率刹车)", True),
        "REF_P63_C3A_1X_ZERO_LEV": ("基准 · Phase 63 1.0x零杠杆复利王 (+37.1% / -15.1%)", True),
        "REF_P63_C3B_CPPI_200X": ("基准 · Phase 63 2.0x因果CPPI (+49.3% / -19.4%)", True),
        "P67_A1_VIXM_TAIL_HEDGE": ("单腿测试 · 期限结构倒挂/VVIX破位择时买多VIXM (其余现金)", False),
        "P67_A2_CREDIT_MOVE_SHIELD": ("单腿测试 · ^MOVE债市恐慌×HYG/IEF信用利差三态轮动", False),
        "P67_A3_SVXY_TRIPLE_GATED": ("单腿测试 · 三重绿灯(VIX/3M/6M+VVIX+MOVE)半仓SVXY", False),
        "P67_B1_C3A_1X_VOL_SHIELD": ("1.0x 波动率曲面护盾 · C3A遇恐慌曲面自动降仓避险", False),
        "P67_B2_CPPI20_FULL_VOLBRAKE": (f"2.0x CPPI + 4因子全曲面刹车 (平均杠杆 {m_b2['avg_gross']:.2f}x)", False),
        "P67_B3_CPPI20_PANIC_BRAKE": (f"2.0x CPPI + 恐慌极值曲面刹车 (平均杠杆 {m_b3['avg_gross']:.2f}x)", False),
        "P67_B4_CPPI20_PANIC_VIXM": ("2.0x CPPI + 恐慌刹车 + 12% VIXM凸性尾险对冲", False),
        "P67_B5_C1_1X_PANIC_SHIELD": ("1.0x 冠军C1 + 波动率曲面恐慌护盾", False),
        "P67_B6_C1_9POD_CREDIT_MOVE": ("1.0x 冠军C1 + 纳入MOVE信用盾 (9-Pod在线反波动)", False),
    }

    print(f"\n{'Phase 67 Strategy ID':<30} {'IS_SR':>6} {'OOS_SR':>6} {'10Y_SR':>6} {'10Y_CAGR':>8} {'OOS_CAGR':>8} {'MDD':>7} {'2018Q4':>7} {'2020CV':>7} {'2022':>7} {'2025TF':>7}")
    print("-" * 116)
    for sid, sr in series_map.items():
        si, so, sf = _stats(sr.loc[is_m], rf_d), _stats(sr.loc[oos_m], rf_d), _stats(sr, rf_d)
        qs = quantstats_audit(sr, rf_d)
        cr = _crisis_metrics(sr)
        dsr67 = deflated_sharpe_ratio(sr, rf_d, n_trials=67)
        corr_x16 = round(float(sr.loc[oos_m].corr(all_d.loc[oos_m, "X16_THERM"])), 3)
        name_zh, is_bm = meta_map[sid]
        tracks.append({
            "id": sid,
            "name_zh": name_zh,
            "is_benchmark": is_bm,
            "corr_x16_oos": corr_x16,
            "is_2017_2021": si,
            "oos_2022_2026": so,
            "full_2017_2026": sf,
            "stress_2022_pct": cr["2022_BEAR"],
            "crisis_windows": cr,
            "sortino": qs.get("sortino", 0.0),
            "cvar95_month_pct": qs.get("cvar95_month_pct", 0.0),
            "dsr_67": dsr67,
        })
        print(
            f"{sid:<30} {si['sharpe']:>6.3f} {so['sharpe']:>6.3f} {sf['sharpe']:>6.3f} "
            f"{sf['cagr_pct']:>+7.1f}% {so['cagr_pct']:>+7.1f}% {sf['mdd_pct']:>6.1f}% "
            f"{cr['2018_Q4']:>+6.1f}% {cr['2020_COVID']:>+6.1f}% {cr['2022_BEAR']:>+6.1f}% {cr['2025_TARIFF']:>+6.1f}%"
        )

    payload = {
        "schema": "phase67_vol_term_crisis_shield.v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "elapsed_sec": round(time.time() - t0, 2),
        "signal_coverage": {k: int(vol_df[k].notna().sum()) for k in ["^VIX", "^VIX3M", "^VIX6M", "^VVIX", "^SKEW", "^MOVE"]},
        "tracks": tracks,
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    md = [
        "# Phase 67 · 多周期波动率期限结构（^VIX/^VIX3M/^VIX6M/^VVIX/^SKEW/^MOVE）危机护盾实证",
        "",
        "- **数据口径**：2016–2026 全真实 CBOE 波动率曲面（`^VIX / ^VIX3M / ^VIX6M / ^VVIX / ^SKEW`）+ ICE 美债波动率（`^MOVE`）+ 信用利差（`HYG/IEF`），严格 `T+1` 因果滞后执行，零未来函数。",
        "- **四大极端危机窗口全穿透**：2018-Q4 联储急跌、2020-03 疫情熔断、2022 加息熊市、2025-04 关税冲击。",
        "",
        "| 策略 ID | IS / 盲测夏普 | 10Y 夏普 | 10Y / 盲测年化 | 最大回撤 | 2018Q4 | 2020疫情 | 2022熊市 | 2025关税 | DSR(67) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for t in tracks:
        cr = t["crisis_windows"]
        md.append(
            f"| `{t['id']}` | {t['is_2017_2021']['sharpe']:.3f} / **{t['oos_2022_2026']['sharpe']:.3f}** | "
            f"**{t['full_2017_2026']['sharpe']:.3f}** | {t['full_2017_2026']['cagr_pct']:+.1f}% / {t['oos_2022_2026']['cagr_pct']:+.1f}% | "
            f"{t['full_2017_2026']['mdd_pct']:.1f}% | {cr['2018_Q4']:+.1f}% | {cr['2020_COVID']:+.1f}% | "
            f"{cr['2022_BEAR']:+.1f}% | {cr['2025_TARIFF']:+.1f}% | {t['dsr_67']:.3f} |"
        )
    REPORT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"\n[DONE] Phase 67 saved -> {OUT_JSON} & {REPORT_MD} ({time.time() - t0:.2f}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
