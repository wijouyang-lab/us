#!/usr/bin/env python3
"""Phase 69 Grand Synthesis: All-69-Phase Apex Re-Tournament.

Takes the only two Phase 64-68 additions that survived honest audit and tests whether they
improve the Phase 63 champions under the SAME pre-registered construction rules:
  + P65_SP500_PLUS_MID_NET_HC250 (582-stock Clenow R^2, 25 bps slip, -2.5%/yr survivorship haircut)
  + BOJ_JAPAN_DXJ_TREND (FX-hedged Japan trend leg, corr to X16 +0.28)
Phase 67 (vol-surface brakes) and Phase 68 (SEC 8-K PEAD / forensic veto) were falsified in OOS
and are deliberately EXCLUDED (no cherry-picking back in).

STRICTLY OFFLINE RESEARCH ONLY: never touches frozen X16_THERM or production ledgers.
Pre-registered candidates only (11 tracks); DSR uses n_trials=69; 1,000-path block bootstrap + 40 bps stress.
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
    blend_series,
    fit_is_max_sharpe,
    sim_online_wf_erc,
    stationary_block_bootstrap,
)

SCRATCH = Path(r"C:\Users\ouyan\.gemini\antigravity\brain\fdcd9b92-2ce6-4b38-9184-6d44482fee4f\scratch")
DATA_DIR = ROOT / "dashboard" / "data"
OUT_JSON = DATA_DIR / "phase69_grand_69phase_apex.json"
REPORT_MD = ROOT / "docs" / "PHASE69_GRAND_69PHASE_APEX_REPORT.md"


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
    print("PHASE 69: ALL-69-PHASE APEX RE-TOURNAMENT (+P65 MIDCAP NET-HAIRCUT, +BOJ DXJ; P67/P68 EXCLUDED AS FALSIFIED)")
    print("=" * 116)

    _, _, _, etf_close, irx_pct, _, _, _ = load_merged_multiyear_panel()
    dates = etf_close.index
    rf_d = (irx_pct.reindex(dates).ffill().fillna(3.0) / 100.0) / 252.0

    frames = [pd.read_csv(SCRATCH / f, index_col=0, parse_dates=True) for f in (
        "phase43_baselines_cache.csv", "phase49_engine_series_cache.csv", "phase51_clenow_series_cache.csv",
        "phase56_frontier_series_cache.csv", "phase57_crypto_series_cache.csv", "phase60_sec_pit_series_cache.csv",
    )]
    all_d = pd.concat(frames, axis=1)
    all_d = all_d.loc[:, ~all_d.columns.duplicated()]
    idx = all_d.index
    p65 = pd.read_csv(SCRATCH / "phase65_midcap_series_cache.csv", index_col=0, parse_dates=True).reindex(idx).fillna(0.0)
    p64 = pd.read_csv(SCRATCH / "phase64_sovereign_series_cache.csv", index_col=0, parse_dates=True).reindex(idx).fillna(0.0)
    all_d["P65_MID_NET"] = p65["P65_SP500_PLUS_MID_NET_HC250"]
    all_d["P65_TRAD_COMB"] = p65["P65_TRAD_COMB_ENT_HM_HC250"]
    all_d["BOJ_DXJ"] = p64["BOJ_JAPAN_DXJ_TREND"]

    rf_a = rf_d.reindex(idx).ffill().fillna(0.03 / 252.0)
    is_cut = pd.Timestamp(IS_END)
    is_m, oos_m = idx <= is_cut, idx > is_cut
    vrp_excess = (all_d["E9_MULTI_REGIME_VRP_PUT"].fillna(0.0) - rf_a) - (0.0060 / 252.0)

    c1_pool = ["X16_ENTROPY20", "P60_S4_FRESH_10Q_PEAD_CLENOW", "P60_S5_BIWEEKLY_SEC_TOP12", "CR1_BTC_CLENOW_R2_SMOOTH",
               "E7_ADAPTIVE_CRYPTO_DONCH", "P34_F4_CONVEX_LS", "E9_MULTI_REGIME_VRP_PUT", "E10_HARD_MONEY_SUPERTREND"]
    c2_pool = ["X16_ENTROPY20", "P60_S2_CANSLIM_SUE_CLENOW", "P60_S5_BIWEEKLY_SEC_TOP12", "CL5_CLENOW_CONC_TOP8_STOP",
               "E9_MULTI_REGIME_VRP_PUT", "E10_HARD_MONEY_SUPERTREND"]
    add = ["P65_MID_NET", "BOJ_DXJ"]

    # Crown 1 (US 1.0x max Sharpe)
    r_c1_ref = sim_online_wf_erc(all_d[c1_pool], lookback=252, rebal_step=21, max_w=0.35)
    r_c1_new = sim_online_wf_erc(all_d[c1_pool + add], lookback=252, rebal_step=21, max_w=0.35)
    w_c1_is = fit_is_max_sharpe(all_d.loc[is_m, c1_pool + add], rf_a.loc[is_m], max_w=0.36, l2_reg=0.10)
    r_c1_is = blend_series(all_d, w_c1_is)

    # Crown 2 (pure traditional: 0 crypto / 0 short / 1.0x)
    r_c2_ref = sim_online_wf_erc(all_d[c2_pool], lookback=252, rebal_step=21, max_w=0.38)
    r_c2_new = sim_online_wf_erc(all_d[c2_pool + add], lookback=252, rebal_step=21, max_w=0.38)
    w_c2_is = fit_is_max_sharpe(all_d.loc[is_m, c2_pool + add], rf_a.loc[is_m], max_w=0.38, l2_reg=0.10)
    r_c2_is = blend_series(all_d, w_c2_is)

    # Crown 3 (MDD <= 25%): pre-registered symmetric split of the 0.32 P60_S5 slot into 0.16 S5 + 0.16 P65
    w_c3a_ref = {"P60_S5_BIWEEKLY_SEC_TOP12": 0.32, "P60_S2_CANSLIM_SUE_CLENOW": 0.18, "E7_ADAPTIVE_CRYPTO_DONCH": 0.25, "CR1_BTC_CLENOW_R2_SMOOTH": 0.25}
    w_c3a_new = {"P60_S5_BIWEEKLY_SEC_TOP12": 0.16, "P65_MID_NET": 0.16, "P60_S2_CANSLIM_SUE_CLENOW": 0.18, "E7_ADAPTIVE_CRYPTO_DONCH": 0.25, "CR1_BTC_CLENOW_R2_SMOOTH": 0.25}
    r_c3a_ref = blend_series(all_d, w_c3a_ref)
    r_c3a_new = blend_series(all_d, w_c3a_new)
    r_c3a_stack = r_c3a_new + 0.30 * vrp_excess
    r_c3b_new, _ = apply_causal_cppi_vol_target(r_c3a_new, rf_a, target_vol=0.30, max_gross=2.00, dd_brake_start=-0.08, dd_brake_full=-0.18, margin_spread_ann=0.015)

    cands = [
        ("REF_P63_C1_ONLINE_8POD", "REF", r_c1_ref, {"P63 8-Pod online": 1.0}, 1.0),
        ("P69_C1_ONLINE_10POD", "CROWN1_US_1X", r_c1_new, {"8-Pod + P65_MID_NET + BOJ_DXJ online": 1.0}, 1.0),
        ("P69_C1_IS_OPT_10POD", "CROWN1_US_1X", r_c1_is, w_c1_is, 1.0),
        ("REF_P63_C2_TRAD_ONLINE", "REF", r_c2_ref, {"P63 trad 6-Pod online": 1.0}, 1.0),
        ("REF_P65_TRAD_COMB_ENT_HM", "REF", all_d["P65_TRAD_COMB"], {"55% P65 + 25% ENT20 + 20% HM": 1.0}, 1.0),
        ("P69_C2_TRAD_ONLINE_8POD", "CROWN2_PURE_TRAD", r_c2_new, {"6-Pod + P65_MID_NET + BOJ_DXJ online": 1.0}, 1.0),
        ("P69_C2_TRAD_IS_OPT_8POD", "CROWN2_PURE_TRAD", r_c2_is, w_c2_is, 1.0),
        ("REF_P63_C3A_1X", "REF", r_c3a_ref, w_c3a_ref, 1.0),
        ("P69_C3A_1X_MID_SPLIT", "CROWN3A_MDD25_1X", r_c3a_new, w_c3a_new, 1.0),
        ("P69_C3A_VRP_STACK30", "CROWN3A_VRP_STACK", r_c3a_stack, {"P69_C3A + 30% VRP excess (0 margin)": 1.0}, 1.0),
        ("P69_C3B_CPPI_200X", "CROWN3B_CPPI", r_c3b_new, {"CAUSAL_CPPI(P69_C3A, 2.0x, ^IRX+1.5%)": 1.0}, 2.0),
    ]

    res: List[Dict[str, Any]] = []
    torture: Dict[str, Any] = {}
    print(f"\n{'Phase 69 ID':<28} {'IS_SR':>6} {'OOS_SR':>6} {'10Y_SR':>6} {'10Y_CAGR':>8} {'OOS_CAGR':>8} {'MDD':>7} {'2022':>7} {'ExBest':>6} {'BootP5':>6} {'40bps':>6}")
    print("-" * 118)
    for nm, trk, sr, w, gc in cands:
        sr = sr.reindex(idx).fillna(0.0)
        si, so, sf = _stats(sr.loc[is_m], rf_a), _stats(sr.loc[oos_m], rf_a), _stats(sr, rf_a)
        qs = quantstats_audit(sr, rf_a)
        r22 = sr.loc["2022-01-01":"2022-12-31"]
        b22 = round(float(((1.0 + r22).prod() - 1.0) * 100.0), 2)
        ex_sr, best_y = _ex_best_year_sharpe(sr, rf_a)
        boot = stationary_block_bootstrap(sr, rf_a, n_paths=1000, avg_block=21, ann_factor=252.0, seed=2026069)
        s40 = _stats(sr - (0.0120 / 252.0), rf_a)
        torture[nm] = {"bootstrap_1000": boot, "stress": {"slip_40bps_sharpe": s40["sharpe"], "slip_40bps_cagr_pct": s40["cagr_pct"]}}
        res.append({
            "id": nm, "track": trk, "gross_cap": gc, "weights": {k: (round(float(v), 4) if isinstance(v, (int, float)) else v) for k, v in w.items()},
            "is_sharpe": si["sharpe"], "oos_sharpe": so["sharpe"], "full_sharpe": sf["sharpe"],
            "is_cagr_pct": si["cagr_pct"], "oos_cagr_pct": so["cagr_pct"], "full_cagr_pct": sf["cagr_pct"],
            "full_mdd_pct": sf["mdd_pct"], "oos_mdd_pct": so["mdd_pct"], "sortino": qs.get("sortino", 0.0),
            "cvar95_month_pct": qs.get("cvar95_month_pct", 0.0), "bear_2022_pct": b22,
            "dsr_69": deflated_sharpe_ratio(sr, rf_a, n_trials=69), "ex_best_year_sharpe": ex_sr, "best_year_dropped": best_y,
            "end_50k_usd": round(float(50000.0 * (1.0 + sr).prod()), 0), "passes_mdd25": bool(sf["mdd_pct"] >= -25.0),
        })
        print(f"{nm:<28} {si['sharpe']:>6.3f} {so['sharpe']:>6.3f} {sf['sharpe']:>6.3f} {sf['cagr_pct']:>+7.2f}% {so['cagr_pct']:>+7.2f}% "
              f"{sf['mdd_pct']:>6.2f}% {b22:>+6.2f}% {ex_sr:>6.3f} {boot['sharpe_p05']:>6.3f} {s40['sharpe']:>6.3f}")

    payload = {
        "schema": "phase69_grand_69phase_apex.v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "elapsed_sec": round(time.time() - t0, 2),
        "included_new_legs": ["P65_SP500_PLUS_MID_NET_HC250", "BOJ_JAPAN_DXJ_TREND"],
        "excluded_falsified": ["Phase 67 vol-surface brakes (OOS SR dropped)", "Phase 68 SEC 8-K PEAD / forensic veto (OOS below reference)"],
        "daily_results": res,
        "torture_audit": torture,
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    md = [
        "# Phase 69 · 全 69 期终极重赛（纳入 P65 中盘扩池净值 + BOJ DXJ；P67/P68 证伪不纳入）",
        "",
        f"- 生成时间：`{payload['generated_at']}`；预注册 11 条轨道，DSR 按 69 次试验折减；1,000 路径区块抽样 + 40 bps 压测。",
        "",
        "| 策略 ID | 轨道 | IS SR | **盲测 SR** | **10Y SR** | 10Y 年化 | 盲测年化 | 最大回撤 | 2022 | 剔最佳年 SR | 抽样 P5 | DSR(69) |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in res:
        b = torture[r["id"]]["bootstrap_1000"]
        md.append(f"| `{r['id']}` | {r['track']} | {r['is_sharpe']:.3f} | **{r['oos_sharpe']:.3f}** | **{r['full_sharpe']:.3f}** | "
                  f"{r['full_cagr_pct']:+.2f}% | {r['oos_cagr_pct']:+.2f}% | {r['full_mdd_pct']:.2f}% | {r['bear_2022_pct']:+.2f}% | "
                  f"{r['ex_best_year_sharpe']:.3f} | {b['sharpe_p05']:.3f} | {r['dsr_69']:.3f} |")
    REPORT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"\n[DONE] Phase 69 saved -> {OUT_JSON} & {REPORT_MD} ({payload['elapsed_sec']}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
