#!/usr/bin/env python3
"""Phase 63 Grand Finale: All-63-Phase SEC-PIT-Enhanced Apex Synthesis & Institutional Torture Validation.

STRICTLY OFFLINE RESEARCH ONLY:
  - NEVER modifies frozen 1.0x X16_THERM (US) or A_DIVIDEND_DEF (CN) production ledgers!
  - Integrates Phase 60 Official SEC EDGAR PIT breakthroughs (P60_S2 CAN-SLIM OOS 1.045,
    P60_S4 Fresh 10-Q PEAD 1.137, P60_S5 Bi-Weekly SEC Quality-Growth +35.62% / SR 1.184)
    with Phase 57 CR1 Smooth-R^2 BTC (+1.76% in 2022), Phase 56 VRP Collateral Stacking,
    Phase 49 Hard-Money & VRP, Phase 34 F4 Convex L/S, Phase 19 ENTROPY20 & Phase 45 China PBOC!
  - Full 1,000-Path Stationary Block Bootstrap + DSR(63) + 40bps Slippage + Ex-Best-Year Anti-Fluke Audit!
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
from scripts.research_phase43_sharpe20_multipod import deflated_sharpe_ratio, quantstats_audit
from scripts.research_phase48_mdd25_deep_alpha import apply_causal_cppi_vol_target
from scripts.research_phase50_grand_apex_tournament import (
    apply_monthly_causal_cppi,
    blend_series,
    fit_is_max_sharpe,
    monthly_stats,
    sim_online_wf_erc,
    stationary_block_bootstrap,
)
from scripts.research_phase55_ultimate_55phase_synthesis import _monthly_dsr

SCRATCH = Path(r"C:\Users\ouyan\.gemini\antigravity\brain\fdcd9b92-2ce6-4b38-9184-6d44482fee4f\scratch")
DATA_DIR = ROOT / "dashboard" / "data"
OUT_JSON = DATA_DIR / "phase63_grand_63phase_apex.json"
REPORT_MD = ROOT / "docs" / "PHASE63_GRAND_63PHASE_APEX_REPORT.md"
CN_RACE_JSON = Path(r"C:\Users\ouyan\.gemini\antigravity\scratch\a\dashboard\data\shadow_race_cn.json")


def _ex_best_year_sharpe(s: pd.Series, rf: pd.Series) -> tuple[float, str]:
    yrs = sorted(set(s.index.year))
    best_y = max(yrs, key=lambda y: float(((1.0 + s.loc[s.index.year == y]).prod() - 1.0)))
    sub = s.loc[s.index.year != best_y]
    rf_s = rf.reindex(sub.index).fillna(0.0)
    sr = float((sub - rf_s).mean() / max(float(sub.std(ddof=1)), 1e-9) * math.sqrt(252.0))
    return round(sr, 3), str(best_y)


def main() -> int:
    t0 = time.time()
    print("=" * 116)
    print("PHASE 63 GRAND FINALE: ALL-63-PHASE SEC-PIT-ENHANCED APEX SYNTHESIS + 1,000-PATH TORTURE & EX-BEST-YEAR")
    print("=" * 116)

    _, _, _, etf_close, irx_pct, _, _, _ = load_merged_multiyear_panel()
    dates = etf_close.index
    rf_d = (irx_pct.reindex(dates).ffill().fillna(3.0) / 100.0) / 252.0

    bdf = pd.read_csv(SCRATCH / "phase43_baselines_cache.csv", index_col=0, parse_dates=True)
    p49 = pd.read_csv(SCRATCH / "phase49_engine_series_cache.csv", index_col=0, parse_dates=True)
    p51 = pd.read_csv(SCRATCH / "phase51_clenow_series_cache.csv", index_col=0, parse_dates=True)
    p56 = pd.read_csv(SCRATCH / "phase56_frontier_series_cache.csv", index_col=0, parse_dates=True)
    p57 = pd.read_csv(SCRATCH / "phase57_crypto_series_cache.csv", index_col=0, parse_dates=True)
    p60 = pd.read_csv(SCRATCH / "phase60_sec_pit_series_cache.csv", index_col=0, parse_dates=True)
    px_cm = pd.read_csv(SCRATCH / "phase44_cross_market_cache.csv", index_col=0, parse_dates=True)

    all_d = pd.concat([bdf, p49, p51, p56, p57, p60], axis=1)
    all_d = all_d.loc[:, ~all_d.columns.duplicated()]
    idx_all = all_d.index
    rf_a = rf_d.reindex(idx_all).ffill().fillna(0.03 / 252.0)
    is_cut = pd.Timestamp(IS_END)
    is_m, oos_m = idx_all <= is_cut, idx_all > is_cut

    vrp_excess = (all_d["E9_MULTI_REGIME_VRP_PUT"].fillna(0.0) - rf_a) - (0.0060 / 252.0)

    def audit_d(nm: str, trk: str, r: pd.Series, w: Dict[str, float], gcap: float = 1.0) -> Dict[str, Any]:
        si, so, sf = _stats(r.loc[is_m], rf_a), _stats(r.loc[oos_m], rf_a), _stats(r, rf_a)
        qs = quantstats_audit(r, rf_a)
        dsr63 = deflated_sharpe_ratio(r, rf_a, n_trials=63)
        r22 = r.loc["2022-01-01":"2022-12-31"]
        b22 = round(float(((1.0 + r22).prod() - 1.0) * 100.0), 2)
        ex_sr, best_y = _ex_best_year_sharpe(r, rf_a)
        end50k = round(float(50000.0 * (1.0 + r).prod()), 0)
        return {
            "id": nm, "track": trk, "gross_cap": gcap, "weights": w,
            "is_sharpe": si["sharpe"], "oos_sharpe": so["sharpe"], "full_sharpe": sf["sharpe"],
            "is_cagr_pct": si["cagr_pct"], "oos_cagr_pct": so["cagr_pct"], "full_cagr_pct": sf["cagr_pct"],
            "full_vol_pct": sf["vol_pct"], "full_mdd_pct": sf["mdd_pct"], "oos_mdd_pct": so["mdd_pct"],
            "full_calmar": sf["calmar"], "sortino": qs.get("sortino", 0.0),
            "cvar95_month_pct": qs.get("cvar95_month_pct", 0.0), "bear_2022_pct": b22,
            "dsr_63": dsr63, "ex_best_year_sharpe": ex_sr, "best_year_dropped": best_y,
            "end_50k_usd": end50k, "passes_mdd25": bool(sf["mdd_pct"] >= -25.0),
        }

    # 1) US 1.0x Max-Sharpe V5 (Upgraded with Phase 60 Official SEC PIT CAN-SLIM & Bi-Weekly SEC Quality-Growth!)
    c1_v5_pool = [
        "X16_ENTROPY20",
        "P60_S4_FRESH_10Q_PEAD_CLENOW",
        "P60_S5_BIWEEKLY_SEC_TOP12",
        "CR1_BTC_CLENOW_R2_SMOOTH",
        "E7_ADAPTIVE_CRYPTO_DONCH",
        "P34_F4_CONVEX_LS",
        "E9_MULTI_REGIME_VRP_PUT",
        "E10_HARD_MONEY_SUPERTREND",
    ]
    r_c1_wf = sim_online_wf_erc(all_d[c1_v5_pool], lookback=252, rebal_step=21, max_w=0.35)
    w_c1_is = fit_is_max_sharpe(all_d.loc[is_m, c1_v5_pool], rf_a.loc[is_m], max_w=0.36, l2_reg=0.10)
    r_c1_is = blend_series(all_d, w_c1_is)
    r_c1_noshort = blend_series(
        all_d,
        {
            "X16_ENTROPY20": 0.28,
            "P60_S2_CANSLIM_SUE_CLENOW": 0.14,
            "P60_S5_BIWEEKLY_SEC_TOP12": 0.10,
            "CR1_BTC_CLENOW_R2_SMOOTH": 0.14,
            "E7_ADAPTIVE_CRYPTO_DONCH": 0.10,
            "E9_MULTI_REGIME_VRP_PUT": 0.14,
            "E10_HARD_MONEY_SUPERTREND": 0.10,
        },
    )

    # 2) Pure-Traditional V5 (ZERO Crypto, ZERO Shorting, ZERO Leverage — Official SEC PIT Powered!)
    c2_v5_pool = [
        "X16_ENTROPY20",
        "P60_S2_CANSLIM_SUE_CLENOW",
        "P60_S5_BIWEEKLY_SEC_TOP12",
        "CL5_CLENOW_CONC_TOP8_STOP",
        "E9_MULTI_REGIME_VRP_PUT",
        "E10_HARD_MONEY_SUPERTREND",
    ]
    r_c2_wf = sim_online_wf_erc(all_d[c2_v5_pool], lookback=252, rebal_step=21, max_w=0.38)
    r_c2_rocket = blend_series(
        all_d,
        {"P60_S5_BIWEEKLY_SEC_TOP12": 0.38, "P60_S2_CANSLIM_SUE_CLENOW": 0.22, "CL5_CLENOW_CONC_TOP8_STOP": 0.20, "E10_HARD_MONEY_SUPERTREND": 0.20},
    )

    # 3) MaxDD <= -25% 1.0x Zero-Leverage + Zero-Margin VRP Stack + Causal CPPI <= 2.0x!
    w_c3a_v5 = {"P60_S5_BIWEEKLY_SEC_TOP12": 0.32, "P60_S2_CANSLIM_SUE_CLENOW": 0.18, "E7_ADAPTIVE_CRYPTO_DONCH": 0.25, "CR1_BTC_CLENOW_R2_SMOOTH": 0.25}
    r_c3a_v5 = blend_series(all_d, w_c3a_v5)
    r_c3a_stack30 = r_c3a_v5 + 0.30 * vrp_excess
    r_c3b_175, _ = apply_causal_cppi_vol_target(r_c3a_v5, rf_a, target_vol=0.28, max_gross=1.75, dd_brake_start=-0.08, dd_brake_full=-0.18, margin_spread_ann=0.015)
    r_c3b_200, _ = apply_causal_cppi_vol_target(r_c3a_v5, rf_a, target_vol=0.30, max_gross=2.00, dd_brake_start=-0.08, dd_brake_full=-0.18, margin_spread_ann=0.015)

    d_res: List[Dict[str, Any]] = []
    d_ser: Dict[str, pd.Series] = {}
    for nm, trk, sr, w, gc in [
        ("REF_X16_THERM_LIVE", "PRIOR_BENCH", all_d["X16_THERM"], {"X16_THERM": 1.0}, 1.0),
        ("P63_C1_ONLINE_WF_SEC_1X", "CROWN1_US_1X_SHARPE", r_c1_wf, {"ONLINE_WF_252D_SEC_V5": 1.0}, 1.0),
        ("P63_C1_IS_OPT_SEC_1X", "CROWN1_US_1X_SHARPE", r_c1_is, w_c1_is, 1.0),
        ("P63_C1_NOSHORT_SEC_1X", "CROWN1_US_1X_SHARPE", r_c1_noshort, {"NOSHORT_SEC_V5": 1.0}, 1.0),
        ("P63_C2_TRAD_ONLINE_SEC_1X", "CROWN2_PURE_TRAD_1X", r_c2_wf, {"ONLINE_WF_252D_TRAD_SEC": 1.0}, 1.0),
        ("P63_C2_TRAD_ROCKET_SEC_1X", "CROWN2_PURE_TRAD_1X", r_c2_rocket, {"SEC_S5+S2+CL5+HM": 1.0}, 1.0),
        ("P63_C3A_1X_ZERO_LEV_SEC", "CROWN3A_MDD25_1X", r_c3a_v5, w_c3a_v5, 1.0),
        ("P63_C3A_VRP_STACK30_0MARGIN", "CROWN3A_VRP_STACK", r_c3a_stack30, {"P63_C3A + 30% VRP_EXCESS": 1.0}, 1.0),
        ("P63_C3B_CPPI_SEC_175X", "CROWN3B_MDD25_CPPI", r_c3b_175, {"CAUSAL_CPPI(P63_C3A, 1.75x)": 1.0}, 1.75),
        ("P63_C3B_CPPI_SEC_200X", "CROWN3B_MDD25_CPPI", r_c3b_200, {"CAUSAL_CPPI(P63_C3A, 2.00x)": 1.0}, 2.00),
    ]:
        d_ser[nm] = sr
        d_res.append(audit_d(nm, trk, sr, w, gc))

    print(f"\n{'Phase 63 SEC-Enhanced ID':<30} {'IS_SR':>6} {'OOS_SR':>6} {'10Y_SR':>6} {'10Y_CAGR':>8} {'OOS_CAGR':>8} {'MDD':>7} {'2022':>7} {'ExBestSR':>8} {'$50K->':>11}")
    print("-" * 124)
    for r in d_res:
        print(
            f"{r['id']:<30} {r['is_sharpe']:>6.3f} {r['oos_sharpe']:>6.3f} {r['full_sharpe']:>6.3f} "
            f"{r['full_cagr_pct']:>+7.2f}% {r['oos_cagr_pct']:>+7.2f}% {r['full_mdd_pct']:>6.2f}% "
            f"{r['bear_2022_pct']:>+6.2f}% {r['ex_best_year_sharpe']:>8.3f} ${r['end_50k_usd']:>10,.0f}"
        )

    # Global Cross-Monetary-Cycle V5
    us_wf_m = (1.0 + r_c1_wf).resample("ME").prod() - 1.0
    us_c3_m = (1.0 + r_c3a_v5).resample("ME").prod() - 1.0
    us_vrp_m = (1.0 + all_d["E9_MULTI_REGIME_VRP_PUT"]).resample("ME").prod() - 1.0
    rf_m = (1.0 + rf_a).resample("ME").prod() - 1.0

    cn_sr = json.loads(CN_RACE_JSON.read_text(encoding="utf-8"))
    cn_navs = {}
    for s in cn_sr["strategies"]:
        if s["id"] in ("A17_DOM_HRP_PIT", "A18_GLB_SOFT_ERC"):
            ser = pd.Series({pd.Timestamp(p["date"]): float(p["nav"]) for p in s["bt_nav_points"]}).sort_index()
            cn_navs[s["id"]] = ser.resample("ME").last().pct_change().dropna()
    common = us_wf_m.index.intersection(cn_navs["A18_GLB_SOFT_ERC"].index).intersection(cn_navs["A17_DOM_HRP_PIT"].index).sort_values()
    rf_c = rf_m.reindex(common).ffill().fillna(0.0)
    is_mc, oos_mc = common <= is_cut, common > is_cut
    a18_h = cn_navs["A18_GLB_SOFT_ERC"].reindex(common).fillna(0.0) - (0.0025 / 12.0)
    a17_h = cn_navs["A17_DOM_HRP_PIT"].reindex(common).fillna(0.0) - (0.0025 / 12.0)
    gdf = pd.DataFrame({"US_WF": us_wf_m.reindex(common), "US_C3A": us_c3_m.reindex(common), "US_VRP": us_vrp_m.reindex(common), "A18_H": a18_h, "A17_H": a17_h}, index=common)

    w_gh = fit_is_max_sharpe(gdf.loc[is_mc, ["US_WF", "A18_H", "A17_H", "US_VRP"]], rf_c.loc[is_mc], max_w=0.50, l2_reg=0.06, ann_factor=12.0)
    g_opt_h = sum(gdf[k] * v for k, v in w_gh.items())
    g_gr_h = 0.55 * gdf["US_C3A"] + 0.30 * gdf["A18_H"] + 0.15 * gdf["A17_H"]
    g_cppi_gr, gm_gr = apply_monthly_causal_cppi(g_gr_h, rf_c, target_vol=0.22, max_gross=2.00, margin_spread_ann=0.015)

    g_res: List[Dict[str, Any]] = []
    g_ser: Dict[str, pd.Series] = {}
    print(f"\n{'Phase 63 Global Dual-Cycle':<30} {'IS_SR':>6} {'OOS_SR':>6} {'9.5Y_SR':>7} {'CAGR':>8} {'OOS_CAGR':>8} {'MDD':>7} {'2022':>7} {'DSR63':>6}")
    print("-" * 100)
    for nm, trk, sr, w, gc in [
        ("P63_C4_GLOBAL_1X_SEC_H", "CROWN4_GLOBAL_1X", g_opt_h, w_gh, 1.0),
        ("P63_C4_GLOBAL_1X_GROWTH_SEC", "CROWN4_GLOBAL_1X_GR", g_gr_h, {"US_C3A_SEC": 0.55, "CN_A18_H": 0.30, "CN_A17_H": 0.15}, 1.0),
        ("P63_C4_GLOBAL_CPPI_SEC_20X", "CROWN4_GLOBAL_CPPI", g_cppi_gr, {"CAUSAL_CPPI(GLOBAL_SEC)": 1.0, **gm_gr}, 2.0),
    ]:
        g_ser[nm] = sr
        si, so, sa = monthly_stats(sr.loc[is_mc], rf_c), monthly_stats(sr.loc[oos_mc], rf_c), monthly_stats(sr, rf_c)
        dsr63 = _monthly_dsr(sr, rf_c, 63)
        g_res.append({
            "id": nm, "track": trk, "gross_cap": gc, "weights": w,
            "is_sharpe": si["sharpe"], "oos_sharpe": so["sharpe"], "full_sharpe": sa["sharpe"],
            "is_cagr_pct": si["cagr_pct"], "oos_cagr_pct": so["cagr_pct"], "full_cagr_pct": sa["cagr_pct"],
            "full_mdd_pct": sa["mdd_pct"], "bear_2022_pct": sa["bear_2022_pct"], "dsr_63": dsr63,
        })
        print(f"{nm:<30} {si['sharpe']:>6.3f} {so['sharpe']:>6.3f} {sa['sharpe']:>7.3f} {sa['cagr_pct']:>+7.2f}% {so['cagr_pct']:>+7.2f}% {sa['mdd_pct']:>6.2f}% {sa['bear_2022_pct']:>+6.2f}% {dsr63:>6.3f}")

    # 1,000-Path Torture Audit
    torture: Dict[str, Any] = {}
    print("\n=== PHASE 63 TORTURE AUDIT (1,000-PATH STATIONARY BLOCK BOOTSTRAP + 40bps SLIPPAGE) ===")
    for sid in ["P63_C1_ONLINE_WF_SEC_1X", "P63_C1_IS_OPT_SEC_1X", "P63_C2_TRAD_ONLINE_SEC_1X", "P63_C2_TRAD_ROCKET_SEC_1X", "P63_C3A_1X_ZERO_LEV_SEC", "P63_C3A_VRP_STACK30_0MARGIN", "P63_C3B_CPPI_SEC_200X"]:
        sr = d_ser[sid]
        boot = stationary_block_bootstrap(sr, rf_a, n_paths=1000, avg_block=21, ann_factor=252.0, seed=2026063)
        s40 = _stats(sr - (0.0120 / 252.0), rf_a)
        torture[sid] = {"bootstrap_1000": boot, "stress": {"slip_40bps_sharpe": s40["sharpe"], "slip_40bps_cagr_pct": s40["cagr_pct"]}}
        print(f"  {sid:<28} | Boot P5_SR={boot['sharpe_p05']:.3f} P50={boot['sharpe_p50']:.3f} P95_MDD={boot['mdd_p95_worst_pct']:.2f}% P(SR>1)={boot['prob_sharpe_gt_1_pct']:.1f}% | 40bps_SR={s40['sharpe']:.3f}")
    for sid in ["P63_C4_GLOBAL_1X_SEC_H", "P63_C4_GLOBAL_CPPI_SEC_20X"]:
        sr = g_ser[sid]
        boot = stationary_block_bootstrap(sr, rf_c, n_paths=1000, avg_block=3, ann_factor=12.0, seed=2026064)
        s40 = monthly_stats(sr - (0.0120 / 12.0), rf_c)
        torture[sid] = {"bootstrap_1000": boot, "stress": {"slip_40bps_sharpe": s40["sharpe"], "slip_40bps_cagr_pct": s40["cagr_pct"]}}
        print(f"  {sid:<28} | Boot P5_SR={boot['sharpe_p05']:.3f} P50={boot['sharpe_p50']:.3f} P95_MDD={boot['mdd_p95_worst_pct']:.2f}% P(SR>1)={boot['prob_sharpe_gt_1_pct']:.1f}% | 40bps_SR={s40['sharpe']:.3f}")

    payload = {
        "schema": "phase63_grand_63phase_apex.v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "elapsed_sec": round(time.time() - t0, 2),
        "daily_results": d_res,
        "global_results": g_res,
        "torture_audit": torture,
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    md = [
        "# Phase 63 Grand Finale · 全 63 期 SEC EDGAR PIT 基本面赋能终极封神榜",
        "",
        f"- **生成时间**：`{payload['generated_at']}`（耗时 `{payload['elapsed_sec']}s`）",
        "",
        "| 策略 ID | 轨道 | IS SR | **盲测 OOS SR** | **全期 SR** | **全期年化** | 盲测年化 | **最大回撤** | **2022熊市** | **DSR(63)** |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in d_res + g_res:
        md.append(
            f"| `{r['id']}` | {r['track']} | {r['is_sharpe']:.3f} | **{r['oos_sharpe']:.3f}** | **{r['full_sharpe']:.3f}** | "
            f"**{r['full_cagr_pct']:+.2f}%** | {r['oos_cagr_pct']:+.2f}% | {r['full_mdd_pct']:.2f}% | {r['bear_2022_pct']:+.2f}% | {r['dsr_63']:.3f} |"
        )
    REPORT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"\n[DONE] Saved {OUT_JSON} & {REPORT_MD} in {payload['elapsed_sec']}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
