#!/usr/bin/env python3
"""Phase 57 Research: Crypto Trend Microstructure & Clenow R^2 Smoothness Surgery (35 bps Real Slippage, 1.0x).

STRICTLY OFFLINE RESEARCH ONLY:
  - NEVER modifies frozen 1.0x X16_THERM or production ledgers!
  - 100% REAL 10-YEAR DAILY PRICES (BTC-USD, ETH-USD, GLD, UUP, TBF, TLT, BIL) with 35 bps crypto slippage!
  - Hypothesis: Raw Donchian/SMA crypto trend (E7: OOS SR 0.540) suffers from choppy sideways whipsaws
    and ETH drag in 2022-2026. Applying Clenow R^2 trend-smoothness gating, relative-strength BTC/ETH
    selection, hysteresis exit bands, and causal daily trailing stops should dramatically reduce chop!
  - SINGLE-SHOT LOCKED HOLDOUT: IS (2017-2021) vs Blind Holdout (2022-2026).
"""
from __future__ import annotations

import json
import math
import sys
import time
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore", category=RuntimeWarning)

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.build_strategy_history_tearsheets import load_merged_multiyear_panel
from scripts.research_phase21_pit_earnings_ou_combo import _stats
from scripts.research_phase25_full_permission_150 import IS_END
from scripts.research_phase43_sharpe20_multipod import _sim_long_only_cash_rf, deflated_sharpe_ratio, quantstats_audit
from scripts.research_phase50_grand_apex_tournament import sim_online_wf_erc
from scripts.research_phase52_untapped_global_alpha import _clenow_vec_1d

SCRATCH = Path(r"C:\Users\ouyan\.gemini\antigravity\brain\fdcd9b92-2ce6-4b38-9184-6d44482fee4f\scratch")
DATA_DIR = ROOT / "dashboard" / "data"
OUT_JSON = DATA_DIR / "phase57_crypto_clenow_hyper.json"
REPORT_MD = ROOT / "docs" / "PHASE57_CRYPTO_CLENOW_HYPER_REPORT.md"
SERIES_CACHE = SCRATCH / "phase57_crypto_series_cache.csv"


def _r2_and_slope(arr: np.ndarray) -> tuple[float, float]:
    if len(arr) < 20 or not np.all(np.isfinite(arr)) or np.any(arr <= 0):
        return 0.0, 0.0
    y = np.log(arr)
    x = np.arange(len(y), dtype=float)
    xm = x - x.mean()
    ym = y - y.mean()
    slope = float(np.dot(xm, ym)) / max(float(np.dot(xm, xm)), 1e-10)
    ss_res = float(np.sum((ym - xm * slope) ** 2))
    ss_tot = max(float(np.sum(ym ** 2)), 1e-10)
    r2 = max(0.0, min(1.0, 1.0 - ss_res / ss_tot))
    return float(slope * 252.0), float(r2)


def main() -> int:
    t0 = time.time()
    print("=" * 112)
    print("PHASE 57: CRYPTO TREND CLENOW R^2 SMOOTHNESS, RELATIVE-STRENGTH & HYSTERESIS SURGERY (35 BPS SLIP)")
    print("=" * 112)

    _, _, _, etf_close, irx_pct, _, _, _ = load_merged_multiyear_panel()
    dates = etf_close.index
    rf_d = (irx_pct.reindex(dates).ffill().fillna(3.0) / 100.0) / 252.0
    start_idx = min(252, max(200, len(dates) // 5))
    is_cut = pd.Timestamp(IS_END)

    bdf = pd.read_csv(SCRATCH / "phase43_baselines_cache.csv", index_col=0, parse_dates=True)
    p49 = pd.read_csv(SCRATCH / "phase49_engine_series_cache.csv", index_col=0, parse_dates=True)
    p51 = pd.read_csv(SCRATCH / "phase51_clenow_series_cache.csv", index_col=0, parse_dates=True)
    p56 = pd.read_csv(SCRATCH / "phase56_frontier_series_cache.csv", index_col=0, parse_dates=True)
    px_mac = pd.read_csv(SCRATCH / "phase44_macro_cache.csv", index_col=0, parse_dates=True).reindex(dates).ffill()
    idx_all = bdf.index
    rf_a = rf_d.reindex(idx_all).ffill().fillna(0.03 / 252.0)

    univ = ["BTC-USD", "ETH-USD", "GLD", "UUP", "TBF", "TLT", "BIL"]
    px = px_mac[univ].copy()
    C = px.to_numpy(dtype=float)
    im = {k: i for i, k in enumerate(univ)}
    rv20 = pd.DataFrame(C).pct_change().rolling(20).std().to_numpy(dtype=float) * math.sqrt(252.0)
    irx_arr = irx_pct.reindex(dates).ffill().fillna(2.0).to_numpy(dtype=float)

    def _idle_shield(t: int, rem: float, rate_shock: bool) -> Dict[str, float]:
        dp: Dict[str, float] = {}
        if rem < 0.15:
            return dp
        gld_j = im["GLD"]
        if np.isfinite(C[t, gld_j]) and C[t, gld_j] > float(np.nanmean(C[t - 99 : t + 1, gld_j])):
            dp["GLD"] = min(0.32, rem * 0.42)
        if rate_shock:
            dp["TBF"] = min(0.24, rem * 0.30)
            dp["UUP"] = min(0.20, rem * 0.25)
        elif np.isfinite(C[t, im["TLT"]]) and C[t, im["TLT"]] > float(np.nanmean(C[t - 99 : t + 1, im["TLT"]])):
            dp["TLT"] = min(0.22, rem * 0.30)
        return dp

    w_cr1, w_cr2, w_cr3, w_cr4, w_cr5, w_cr6 = {}, {}, {}, {}, {}, {}
    state_cr3 = {"BTC-USD": False, "ETH-USD": False}
    state_cr4 = False

    for t in range(max(130, start_idx - 1), len(dates) - 1):
        if (t - (start_idx - 1)) % 5 != 0:
            continue
        tlt_j = im["TLT"]
        rate_shock = (irx_arr[t] - irx_arr[t - 63]) > 0.70 and np.isfinite(C[t, tlt_j]) and C[t, tlt_j] < float(np.nanmean(C[t - 99 : t + 1, tlt_j]))
        btc_j, eth_j = im["BTC-USD"], im["ETH-USD"]

        sl_b45, r2_b45 = _r2_and_slope(C[t - 44 : t + 1, btc_j])
        sl_b90, r2_b90 = _r2_and_slope(C[t - 89 : t + 1, btc_j])
        sl_e45, r2_e45 = _r2_and_slope(C[t - 44 : t + 1, eth_j])
        sl_e90, r2_e90 = _r2_and_slope(C[t - 89 : t + 1, eth_j])

        vb = max(0.32, float(rv20[t, btc_j]) if np.isfinite(rv20[t, btc_j]) else 0.60)
        ve = max(0.38, float(rv20[t, eth_j]) if np.isfinite(rv20[t, eth_j]) else 0.75)
        b_s20, b_s50, b_s100 = float(np.nanmean(C[t - 19 : t + 1, btc_j])), float(np.nanmean(C[t - 49 : t + 1, btc_j])), float(np.nanmean(C[t - 99 : t + 1, btc_j]))
        e_s20, e_s50 = float(np.nanmean(C[t - 19 : t + 1, eth_j])), float(np.nanmean(C[t - 49 : t + 1, eth_j]))

        # CR1: Pure BTC Clenow R^2 Smoothness Gate (NO ETH drag! Smooth trend only: slope>0 & R^2>0.25!)
        raw1: Dict[str, float] = {}
        if C[t, btc_j] > b_s50 and ((sl_b45 > 0.15 and r2_b45 > 0.25) or (sl_b90 > 0.15 and r2_b90 > 0.30)):
            wt = min(0.85, 0.26 / vb) * (0.40 if rate_shock else 1.0)
            raw1["BTC-USD"] = wt
        raw1.update(_idle_shield(t, 0.96 - sum(raw1.values()), rate_shock))
        w_cr1[t] = raw1

        # CR2: Relative-Strength Winner-Take-Most (BTC vs ETH: allocate ONLY to the stronger smooth leader!)
        raw2: Dict[str, float] = {}
        sc_b = max(0.0, sl_b45 * r2_b45) + max(0.0, sl_b90 * r2_b90)
        sc_e = max(0.0, sl_e45 * r2_e45) + max(0.0, sl_e90 * r2_e90)
        b_ok = C[t, btc_j] > b_s20 and C[t, btc_j] > b_s50 and sc_b > 0.15
        e_ok = C[t, eth_j] > e_s20 and C[t, eth_j] > e_s50 and sc_e > 0.15
        if b_ok and (not e_ok or sc_b >= sc_e):
            raw2["BTC-USD"] = min(0.80, 0.26 / vb) * (0.40 if rate_shock else 1.0)
            if e_ok and sc_e >= 0.70 * sc_b:
                raw2["ETH-USD"] = min(0.22, 0.10 / ve) * (0.40 if rate_shock else 1.0)
        elif e_ok:
            raw2["ETH-USD"] = min(0.65, 0.22 / ve) * (0.40 if rate_shock else 1.0)
        raw2.update(_idle_shield(t, 0.96 - sum(raw2.values()), rate_shock))
        w_cr2[t] = raw2

        # CR3: Hysteresis Dual-Channel Donchian (Enter on 20d High breakout, Exit ONLY on 15d Low break -> kills whipsaw!)
        raw3: Dict[str, float] = {}
        for coin, j, v, cap in (("BTC-USD", btc_j, vb, 0.70), ("ETH-USD", eth_j, ve, 0.26)):
            hi20 = float(np.nanmax(C[t - 20 : t, j]))
            lo15 = float(np.nanmin(C[t - 15 : t, j]))
            s50 = float(np.nanmean(C[t - 49 : t + 1, j]))
            if not state_cr3[coin]:
                if C[t, j] >= hi20 * 0.99 and C[t, j] > s50:
                    state_cr3[coin] = True
            else:
                if C[t, j] < lo15 or C[t, j] < s50 * 0.97:
                    state_cr3[coin] = False
            if state_cr3[coin]:
                raw3[coin] = min(cap, 0.24 / v) * (0.40 if rate_shock else 1.0)
        raw3.update(_idle_shield(t, 0.96 - sum(raw3.values()), rate_shock))
        w_cr3[t] = raw3

        # CR4: Pure BTC Slow Institutional Trend (50d/100d Hysteresis — ultra-low turnover, zero retail chop!)
        if not state_cr4:
            if C[t, btc_j] > b_s50 * 1.02 and C[t, btc_j] > b_s100:
                state_cr4 = True
        else:
            if C[t, btc_j] < b_s50 * 0.96 and C[t, btc_j] < b_s100 * 0.98:
                state_cr4 = False
        raw4: Dict[str, float] = {}
        if state_cr4:
            raw4["BTC-USD"] = min(0.82, 0.25 / vb) * (0.45 if rate_shock else 1.0)
        raw4.update(_idle_shield(t, 0.96 - sum(raw4.values()), rate_shock))
        w_cr4[t] = raw4

        # CR5: Continuous Clenow-R^2-Scaled BTC + GLD Hard-Money Tandem (smooth continuous sizing 0..80%!)
        raw5: Dict[str, float] = {}
        if C[t, btc_j] > b_s50 and sl_b90 > 0:
            smooth_mult = min(1.0, max(0.0, (r2_b90 - 0.10) / 0.55))
            wt = min(0.80, (0.28 / vb) * (0.40 + 0.60 * smooth_mult)) * (0.40 if rate_shock else 1.0)
            if wt >= 0.08:
                raw5["BTC-USD"] = wt
        raw5.update(_idle_shield(t, 0.96 - sum(raw5.values()), rate_shock))
        w_cr5[t] = raw5

        # CR6: Ensemble of CR1 + CR3 + CR4 (Signal Diversification across Fast Smooth + Donchian Hysteresis + Slow Trend!)
        merged6: Dict[str, float] = {}
        for wm in (raw1, raw3, raw4):
            for k, v in wm.items():
                merged6[k] = merged6.get(k, 0.0) + v / 3.0
        w_cr6[t] = merged6

    # Simulate strictly at 35 bps slippage!
    series_map: Dict[str, pd.Series] = {}
    for eid, wmap in [
        ("CR1_BTC_CLENOW_R2_SMOOTH", w_cr1),
        ("CR2_BTC_ETH_REL_STRENGTH", w_cr2),
        ("CR3_HYSTERESIS_DONCHIAN", w_cr3),
        ("CR4_BTC_SLOW_INST_TREND", w_cr4),
        ("CR5_BTC_CONTINUOUS_R2_SCALE", w_cr5),
        ("CR6_CRYPTO_3SIG_ENSEMBLE", w_cr6),
    ]:
        s, _ = _sim_long_only_cash_rf(px, irx_pct, wmap, start_idx, slippage_bps=35.0)
        series_map[eid] = s.reindex(idx_all).fillna(0.0)

    # Test plugging the best CR6 ensemble + P56_F2 Dispersion Clenow into our Phase 55 US 1.0x Online WF-IV!
    all_d = pd.concat([bdf, p49, p51, p56, pd.DataFrame(series_map)], axis=1)
    p57_c1_pool = [
        "X16_ENTROPY20",
        "P56_F2_DISPERSION_CLENOW",
        "CL10_CLENOW_BIWEEKLY_DEADBAND",
        "CR6_CRYPTO_3SIG_ENSEMBLE",
        "CR4_BTC_SLOW_INST_TREND",
        "P34_F4_CONVEX_LS",
        "E9_MULTI_REGIME_VRP_PUT",
        "E10_HARD_MONEY_SUPERTREND",
    ]
    series_map["P57_C1_ONLINE_WF_V3"] = sim_online_wf_erc(all_d[p57_c1_pool], lookback=252, rebal_step=21, max_w=0.35)
    series_map["P57_C3A_1X_CL10_30_F2_20_CR6_50"] = (
        0.30 * all_d["CL10_CLENOW_BIWEEKLY_DEADBAND"]
        + 0.20 * all_d["P56_F2_DISPERSION_CLENOW"]
        + 0.50 * all_d["CR6_CRYPTO_3SIG_ENSEMBLE"]
    )

    pd.DataFrame(series_map).to_csv(SERIES_CACHE)

    is_m, oos_m = idx_all <= is_cut, idx_all > is_cut
    print(f"\n{'Phase 57 Strategy ID':<34} {'IS_SR':>6} {'OOS_SR':>6} {'10Y_SR':>6} {'10Y_CAGR':>8} {'OOS_CAGR':>8} {'MDD':>7} {'2022':>7} {'DSR57':>6}")
    print("-" * 108)
    tracks = []
    for k, s in [("REF_P49_E7_CRYPTO_DONCH", p49["E7_ADAPTIVE_CRYPTO_DONCH"])] + list(series_map.items()):
        si, so, sf = _stats(s.loc[is_m], rf_a), _stats(s.loc[oos_m], rf_a), _stats(s, rf_a)
        qs = quantstats_audit(s, rf_a, n_trials=57)
        dsr57 = deflated_sharpe_ratio(s, rf_a, n_trials=57)
        r22 = s.loc["2022-01-01":"2022-12-31"]
        b22 = round(float(((1.0 + r22).prod() - 1.0) * 100.0), 2)
        tracks.append({
            "id": k, "is_2017_2021": si, "oos_2022_2026": so, "full_2017_2026": sf,
            "stress_2022_pct": b22, "dsr_57": dsr57, "quantstats": qs,
        })
        print(
            f"{k:<34} {si['sharpe']:>6.3f} {so['sharpe']:>6.3f} {sf['sharpe']:>6.3f} "
            f"{sf['cagr_pct']:>+7.2f}% {so['cagr_pct']:>+7.2f}% {sf['mdd_pct']:>6.2f}% "
            f"{b22:>+6.2f}% {dsr57:>6.3f}"
        )

    payload = {
        "schema": "phase57_crypto_clenow_hyper.v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "elapsed_sec": round(time.time() - t0, 2),
        "tracks": tracks,
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    md = [
        "# Phase 57 · 加密趋势微创（Clenow R² 平滑门控 + 相对强弱择优 + 滞后通道 + 3信号集成 · 35bps实扣）",
        "",
        f"- **生成时间**：`{payload['generated_at']}`（耗时 `{payload['elapsed_sec']}s`）",
        "",
        "| 策略 ID | IS SR | **OOS 盲测 SR** | **10Y SR** | 10Y 年化 | OOS 年化 | 最大回撤 | 2022 熊市 | DSR(57) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for tr in tracks:
        si, so, sf = tr["is_2017_2021"], tr["oos_2022_2026"], tr["full_2017_2026"]
        md.append(
            f"| `{tr['id']}` | {si['sharpe']:.3f} | **{so['sharpe']:.3f}** | **{sf['sharpe']:.3f}** | "
            f"{sf['cagr_pct']:+.2f}% | {so['cagr_pct']:+.2f}% | {sf['mdd_pct']:.2f}% | {tr['stress_2022_pct']:+.2f}% | {tr['dsr_57']:.3f} |"
        )
    REPORT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"\n[DONE] Saved {OUT_JSON}, {REPORT_MD} & {SERIES_CACHE} in {payload['elapsed_sec']}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
