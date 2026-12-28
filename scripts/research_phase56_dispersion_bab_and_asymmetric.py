#!/usr/bin/env python3
"""Phase 56 Research: Academic Factor Frontiers (BAB Quality, Upside/Downside Beta Asymmetry, Dispersion Timing,
All-11-Sector Leaders & Zero-Margin-Interest VRP Collateral Stacking).

STRICTLY OFFLINE RESEARCH ONLY:
  - NEVER modifies frozen 1.0x X16_THERM or production ledgers!
  - 100% REAL 10-YEAR MARKET DATA (503 S&P 500 stocks + CBOE ^PUT + Macro ETFs).
  - Strict T+1 causal execution, 20 bps slippage, daily ^IRX subtraction.
  - SINGLE-SHOT LOCKED HOLDOUT: IS (2017-2021) vs Blind Holdout (2022-2026).
  - Saves all daily return series to scratch/phase56_frontier_series_cache.csv for Phase 57-58!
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
from scripts.research_phase49_apex_alpha_factory import _smart_defensive_parking, _zscore_cross_sec
from scripts.research_phase50_grand_apex_tournament import sim_online_wf_erc
from scripts.research_phase51_clenow_hyper_alpha import _clenow_slope_r2, _residual_clenow_r2

SCRATCH = Path(r"C:\Users\ouyan\.gemini\antigravity\brain\fdcd9b92-2ce6-4b38-9184-6d44482fee4f\scratch")
DATA_DIR = ROOT / "dashboard" / "data"
OUT_JSON = DATA_DIR / "phase56_academic_frontier_and_stacking.json"
REPORT_MD = ROOT / "docs" / "PHASE56_ACADEMIC_FRONTIER_REPORT.md"
SERIES_CACHE = SCRATCH / "phase56_frontier_series_cache.csv"


def main() -> int:
    t0 = time.time()
    print("=" * 114)
    print("PHASE 56: BAB QUALITY, ASYMMETRIC BETA, DISPERSION TIMING, ALL-11-SECTOR LEADERS & VRP COLLATERAL STACKING")
    print("=" * 114)

    close_stk, open_stk, vol_stk, etf_close, irx_pct, _, _, sectors = load_merged_multiyear_panel()
    dates = etf_close.index
    rf_d = (irx_pct.reindex(dates).ffill().fillna(3.0) / 100.0) / 252.0
    start_idx = min(252, max(200, len(dates) // 5))
    is_cut = pd.Timestamp(IS_END)

    bdf = pd.read_csv(SCRATCH / "phase43_baselines_cache.csv", index_col=0, parse_dates=True)
    p49 = pd.read_csv(SCRATCH / "phase49_engine_series_cache.csv", index_col=0, parse_dates=True)
    p51 = pd.read_csv(SCRATCH / "phase51_clenow_series_cache.csv", index_col=0, parse_dates=True)
    px_mac = pd.read_csv(SCRATCH / "phase44_macro_cache.csv", index_col=0, parse_dates=True).reindex(dates).ffill()
    idx_all = bdf.index
    rf_a = rf_d.reindex(idx_all).ffill().fillna(0.03 / 252.0)

    cols = list(close_stk.columns)
    P = close_stk.to_numpy(dtype=float)
    V = vol_stk.reindex(index=dates, columns=cols).fillna(0.0).to_numpy(dtype=float)
    R1 = np.full_like(P, np.nan)
    ok_p = np.isfinite(P[1:]) & np.isfinite(P[:-1]) & (P[:-1] > 1.0)
    R1[1:] = np.where(ok_p, P[1:] / np.where(ok_p, P[:-1], 1.0) - 1.0, np.nan)
    rv20 = pd.DataFrame(R1).rolling(20, min_periods=12).std().to_numpy(dtype=float) * math.sqrt(252.0)
    sma50_stk = pd.DataFrame(P).rolling(50, min_periods=40).mean().to_numpy(dtype=float)
    breadth50 = np.nanmean(P > sma50_stk, axis=1)

    # Cross-sectional 20-day return dispersion (strictly causal!)
    r20_stk = pd.DataFrame(P).pct_change(20).to_numpy(dtype=float)
    cs_disp = np.nanstd(r20_stk, axis=1)
    cs_disp_med = pd.Series(cs_disp).rolling(252, min_periods=60).median().to_numpy(dtype=float)

    spy = px_mac["SPY"].to_numpy(dtype=float)
    vix = px_mac["^VIX"].fillna(18.0).to_numpy(dtype=float)
    vix3m = px_mac["^VIX3M"].fillna(20.0).to_numpy(dtype=float)
    spy_s50 = pd.Series(spy).rolling(50).mean().to_numpy(dtype=float)
    spy_s200 = pd.Series(spy).rolling(200, min_periods=120).mean().to_numpy(dtype=float)
    spy_r1 = pd.Series(spy).pct_change().fillna(0.0).to_numpy(dtype=float)

    sec_list = sorted(set(sectors.get(c, "Other") for c in cols))
    sec_groups = {s: np.array([i for i, c in enumerate(cols) if sectors.get(c, "Other") == s], dtype=int) for s in sec_list}
    sec_groups = {s: arr for s, arr in sec_groups.items() if len(arr) >= 6}

    def _eq_budget(t: int) -> float:
        vr = vix[t] / max(vix3m[t], 1e-6)
        br = float(breadth50[t]) if np.isfinite(breadth50[t]) else 0.55
        a200 = bool(np.isfinite(spy_s200[t]) and spy[t] > spy_s200[t])
        a50 = bool(np.isfinite(spy_s50[t]) and spy[t] > spy_s50[t])
        if a200 and a50 and vr < 0.97:
            return 0.96
        if a200 and vr < 1.03:
            return 0.72
        if (not a200) and a50 and vr < 0.92 and br > 0.52:
            return 0.40
        return 0.0

    def _blend_def(picks: Dict[str, float], eq_b: float, dp: Dict[str, float]) -> Dict[str, float]:
        out = {k: v * eq_b for k, v in picks.items()}
        rem = max(0.0, 0.96 - eq_b)
        if rem > 0.05 and dp:
            td = sum(dp.values())
            sc = min(1.0, rem / max(td, 1e-6)) if td > rem else 1.0
            for dk, dv in dp.items():
                out[dk] = out.get(dk, 0.0) + dv * sc * (rem / 0.96)
        return out

    w_f1, w_f2, w_f3, w_f4, w_f5 = {}, {}, {}, {}, {}

    for t in range(start_idx - 1, len(dates) - 1, 20):
        eq_b = _eq_budget(t)
        dp = _smart_defensive_parking(t, px_mac)

        sc90, _, _ = _clenow_slope_r2(P[t - 89 : t + 1])
        sc45_id = _residual_clenow_r2(R1[t - 44 : t + 1], spy_r1[t - 44 : t + 1])
        sc90_id = _residual_clenow_r2(R1[t - 89 : t + 1], spy_r1[t - 89 : t + 1])
        sc180_id = _residual_clenow_r2(R1[t - 179 : t + 1], spy_r1[t - 179 : t + 1])

        # Compute 126d standard beta, Upside Beta (spy_r > 0), Downside Beta (spy_r < 0)
        R126 = R1[t - 125 : t + 1]
        sm126 = spy_r1[t - 125 : t + 1]
        valid126 = (np.isfinite(R126).sum(axis=0) >= 115) & np.isfinite(sc90)
        beta_all = np.full(len(cols), np.nan)
        beta_asym = np.full(len(cols), np.nan)
        if valid126.sum() >= 40:
            Rs = np.nan_to_num(R126[:, valid126], nan=0.0)
            ms = sm126 - sm126.mean()
            beta_all[valid126] = (ms @ (Rs - Rs.mean(axis=0, keepdims=True))) / max(float(np.dot(ms, ms)), 1e-10)
            up_m = sm126 > 0.002
            dn_m = sm126 < -0.002
            if up_m.sum() >= 20 and dn_m.sum() >= 20:
                mu_u = sm126[up_m] - sm126[up_m].mean()
                mu_d = sm126[dn_m] - sm126[dn_m].mean()
                b_up = (mu_u @ (Rs[up_m] - Rs[up_m].mean(axis=0, keepdims=True))) / max(float(np.dot(mu_u, mu_u)), 1e-10)
                b_dn = (mu_d @ (Rs[dn_m] - Rs[dn_m].mean(axis=0, keepdims=True))) / max(float(np.dot(mu_d, mu_d)), 1e-10)
                beta_asym[valid126] = np.clip(b_up, -1, 3) - np.clip(b_dn, -1, 3)

        # F1: Betting-Against-Beta (BAB) Quality Compounders (beta < 0.90 & positive smooth Clenow R^2!)
        ok1 = valid126 & (beta_all > 0.10) & (beta_all < 0.92) & (sc90 > 0.05)
        if eq_b > 0 and ok1.sum() >= 15:
            gi = np.where(ok1)[0]
            # Combine low-beta rank + Clenow R^2 smoothness
            sc1 = 0.65 * _zscore_cross_sec(sc90)[gi] - 0.35 * _zscore_cross_sec(beta_all)[gi]
            top = gi[np.argsort(sc1)[-18:]]
            ivs = [1.0 / max(0.12, float(rv20[t, i]) if np.isfinite(rv20[t, i]) else 0.22) for i in top]
            w_f1[t] = _blend_def({cols[i]: v / sum(ivs) for i, v in zip(top, ivs)}, eq_b, dp)
        else:
            w_f1[t] = dict(dp)

        # F2: Cross-Sectional Dispersion-Timed Idio Clenow (boost when stock dispersion > median, trim when compressed!)
        disp_ratio = float(cs_disp[t] / max(cs_disp_med[t], 1e-6)) if (np.isfinite(cs_disp[t]) and np.isfinite(cs_disp_med[t])) else 1.0
        eq_b2 = min(0.96, eq_b * min(1.15, max(0.55, disp_ratio)))
        ok2 = np.isfinite(sc90_id)
        if eq_b2 >= 0.15 and ok2.sum() >= 25:
            gi = np.where(ok2)[0]
            top = gi[np.argsort(sc90_id[gi])[-15:]]
            w_f2[t] = _blend_def({cols[i]: 1.0 / len(top) for i in top}, eq_b2, dp)
        else:
            w_f2[t] = dict(dp)

        # F3: Ang-Chen-Xing Asymmetric Upside-vs-Downside Beta x Idio Clenow R^2
        z_asym = _zscore_cross_sec(beta_asym)
        z_id90 = _zscore_cross_sec(sc90_id)
        ok3 = np.isfinite(z_asym) & np.isfinite(z_id90)
        if eq_b > 0 and ok3.sum() >= 25:
            gi = np.where(ok3)[0]
            s3 = 0.65 * z_id90[gi] + 0.35 * z_asym[gi]
            top = gi[np.argsort(s3)[-15:]]
            w_f3[t] = _blend_def({cols[i]: 1.0 / len(top) for i in top}, eq_b, dp)
        else:
            w_f3[t] = dict(dp)

        # F4: Accelerating Idiosyncratic Alpha (Clenow45_Idio + 0.5*(Clenow45_Idio - Clenow180_Idio)!)
        z_id45 = _zscore_cross_sec(sc45_id)
        z_id180 = _zscore_cross_sec(sc180_id)
        ok4 = np.isfinite(z_id45) & np.isfinite(z_id90) & np.isfinite(z_id180)
        if eq_b > 0 and ok4.sum() >= 25:
            gi = np.where(ok4)[0]
            accel = 0.50 * z_id90[gi] + 0.35 * z_id45[gi] + 0.15 * (z_id45[gi] - z_id180[gi])
            top = gi[np.argsort(accel)[-15:]]
            w_f4[t] = _blend_def({cols[i]: 1.0 / len(top) for i in top}, eq_b, dp)
        else:
            w_f4[t] = dict(dp)

        # F5: All-11-Sector Equal-Sector-Risk Clenow Leaders (Top-2 smooth compounders per GICS sector -> ZERO sector bet!)
        if eq_b > 0 and ok2.sum() >= 40:
            picks5 = []
            for sname, idxs in sec_groups.items():
                v_idx = idxs[ok2[idxs]]
                if len(v_idx) >= 4:
                    top2 = v_idx[np.argsort(sc90_id[v_idx])[-2:]]
                    picks5.extend(int(i) for i in top2)
            if picks5:
                ivs = [1.0 / max(0.14, float(rv20[t, i]) if np.isfinite(rv20[t, i]) else 0.25) for i in picks5]
                w_f5[t] = _blend_def({cols[i]: v / sum(ivs) for i, v in zip(picks5, ivs)}, eq_b, dp)
            else:
                w_f5[t] = dict(dp)
        else:
            w_f5[t] = dict(dp)

    all_px = pd.concat([close_stk, px_mac[["GLD", "UUP", "TBF", "TLT", "BIL"]].reindex(dates).ffill()], axis=1)
    all_px = all_px.loc[:, ~all_px.columns.duplicated()]

    series_map: Dict[str, pd.Series] = {}
    for eid, wmap in [
        ("P56_F1_BAB_QUALITY_SHIELD", w_f1),
        ("P56_F2_DISPERSION_CLENOW", w_f2),
        ("P56_F3_ASYMMETRIC_UPSIDE_BETA", w_f3),
        ("P56_F4_ACCEL_IDIO_CLENOW", w_f4),
        ("P56_F5_ALL11_SECTOR_LEADERS", w_f5),
    ]:
        s, _ = _sim_long_only_cash_rf(all_px, irx_pct, wmap, start_idx, slippage_bps=20.0)
        series_map[eid] = s.reindex(idx_all).fillna(0.0)

    # F6/F7: REAL ZERO-MARGIN-INTEREST VRP COLLATERAL STACKING!
    # Excess return of Gated CBOE ^PUT over ^IRX T-bills stacked at 30% notional on top of P55_C1 & P55_C2_TRAD
    # (uses existing portfolio as collateral — ZERO borrowed cash, ZERO margin interest, explicit 5bps options friction/mo!)
    vrp_excess = (p49["E9_MULTI_REGIME_VRP_PUT"].reindex(idx_all).fillna(0.0) - rf_a) - (0.0060 / 252.0)

    all_d = pd.concat([bdf, p49, p51], axis=1)
    c1_v2_pool = [
        "X16_ENTROPY20", "CL2_RESIDUAL_IDIO_CLENOW", "CL10_CLENOW_BIWEEKLY_DEADBAND",
        "E7_ADAPTIVE_CRYPTO_DONCH", "E2_CRYPTO_TREND", "P34_F4_CONVEX_LS",
        "E9_MULTI_REGIME_VRP_PUT", "E10_HARD_MONEY_SUPERTREND",
    ]
    c2_v2_pool = [
        "X16_ENTROPY20", "CL2_RESIDUAL_IDIO_CLENOW", "CL5_CLENOW_CONC_TOP8_STOP",
        "CL10_CLENOW_BIWEEKLY_DEADBAND", "E9_MULTI_REGIME_VRP_PUT", "E10_HARD_MONEY_SUPERTREND",
    ]
    p55_c1 = sim_online_wf_erc(all_d[c1_v2_pool], lookback=252, rebal_step=21, max_w=0.35)
    p55_c2 = sim_online_wf_erc(all_d[c2_v2_pool], lookback=252, rebal_step=21, max_w=0.38)
    p55_c3a = 0.30 * all_d["CL10_CLENOW_BIWEEKLY_DEADBAND"] + 0.20 * all_d["CL2_RESIDUAL_IDIO_CLENOW"] + 0.50 * all_d["E7_ADAPTIVE_CRYPTO_DONCH"]

    series_map["P56_F6_C1_VRP_STACK30_0MARGIN"] = p55_c1 + 0.30 * vrp_excess
    series_map["P56_F7_TRAD_VRP_STACK30_0MARGIN"] = p55_c2 + 0.30 * vrp_excess
    series_map["P56_F8_C3A_VRP_STACK30_0MARGIN"] = p55_c3a + 0.30 * vrp_excess
    # Also test adding BAB_QUALITY + ALL11_SECTOR_LEADERS to Pure-Trad Online WF!
    c2_v3_pool = pd.concat([all_d[c2_v2_pool], series_map["P56_F1_BAB_QUALITY_SHIELD"].rename("F1_BAB"), series_map["P56_F5_ALL11_SECTOR_LEADERS"].rename("F5_ALL11")], axis=1)
    series_map["P56_F9_TRAD_8POD_WITH_BAB"] = sim_online_wf_erc(c2_v3_pool, lookback=252, rebal_step=21, max_w=0.35)

    pd.DataFrame(series_map).to_csv(SERIES_CACHE)

    is_m, oos_m = idx_all <= is_cut, idx_all > is_cut
    x16 = bdf["X16_THERM"]
    print(f"\n{'Phase 56 Strategy ID':<34} {'IS_SR':>6} {'OOS_SR':>6} {'10Y_SR':>6} {'10Y_CAGR':>8} {'OOS_CAGR':>8} {'MDD':>7} {'2022':>7} {'DSR56':>6}")
    print("-" * 108)
    tracks = []
    for k, s in series_map.items():
        si, so, sf = _stats(s.loc[is_m], rf_a), _stats(s.loc[oos_m], rf_a), _stats(s, rf_a)
        qs = quantstats_audit(s, rf_a, n_trials=56)
        dsr56 = deflated_sharpe_ratio(s, rf_a, n_trials=56)
        r22 = s.loc["2022-01-01":"2022-12-31"]
        b22 = round(float(((1.0 + r22).prod() - 1.0) * 100.0), 2)
        cx16 = round(float(s.loc[oos_m].corr(x16.loc[oos_m])), 3)
        tracks.append({
            "id": k, "is_2017_2021": si, "oos_2022_2026": so, "full_2017_2026": sf,
            "corr_x16_oos": cx16, "stress_2022_pct": b22, "dsr_56": dsr56, "quantstats": qs,
        })
        print(
            f"{k:<34} {si['sharpe']:>6.3f} {so['sharpe']:>6.3f} {sf['sharpe']:>6.3f} "
            f"{sf['cagr_pct']:>+7.2f}% {so['cagr_pct']:>+7.2f}% {sf['mdd_pct']:>6.2f}% "
            f"{b22:>+6.2f}% {dsr56:>6.3f}"
        )

    payload = {
        "schema": "phase56_academic_frontier_and_stacking.v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "elapsed_sec": round(time.time() - t0, 2),
        "tracks": tracks,
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    md = [
        "# Phase 56 · 顶级学术因子前沿（BAB低Beta质量 / 上下行Beta不对称 / 离散度择时 / 全11行业龙头 / 零融资息期权抵押复用）",
        "",
        f"- **生成时间**：`{payload['generated_at']}`（耗时 `{payload['elapsed_sec']}s`）",
        "",
        "| 策略 ID | IS SR | OOS SR | 10Y SR | 10Y 年化 | OOS 年化 | 最大回撤 | 2022 熊市 | DSR(56) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for tr in tracks:
        si, so, sf = tr["is_2017_2021"], tr["oos_2022_2026"], tr["full_2017_2026"]
        md.append(
            f"| `{tr['id']}` | {si['sharpe']:.3f} | **{so['sharpe']:.3f}** | **{sf['sharpe']:.3f}** | "
            f"{sf['cagr_pct']:+.2f}% | {so['cagr_pct']:+.2f}% | {sf['mdd_pct']:.2f}% | {tr['stress_2022_pct']:+.2f}% | {tr['dsr_56']:.3f} |"
        )
    REPORT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"\n[DONE] Saved {OUT_JSON}, {REPORT_MD} & {SERIES_CACHE} in {payload['elapsed_sec']}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
