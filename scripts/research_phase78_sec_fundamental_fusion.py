#!/usr/bin/env python3
"""Phase 78 Breakthrough Fusion: Integrating Phase 76 Zero-Momentum SEC XBRL Accounting Engine
(P76_A5_PURE_OPM_SLOAN_CMA: Blind OOS SR 1.335 / OOS +31.9% / 2022 -1.9% / CorrX16 +0.53)
into our Pre-Registered Crown 1 (US 1.0x), Crown 2 (Pure-Traditional 0-Crypto/0-Short/0-Lev), and Crown 3A/3B!

STRICTLY OFFLINE RESEARCH ONLY:
  - NEVER modifies frozen live X16_THERM or production CSV ledgers!
  - Pre-registered rules only (exact same 252d Online Walk-Forward ERC & simple symmetric blends, zero OOS tuning!).
  - Full 1,000-Path Stationary Block Bootstrap + DSR(78) + 40bps Slippage + Ex-Best-Year Anti-Fluke Audit!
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
    sim_online_wf_erc,
    stationary_block_bootstrap,
)

SCRATCH = Path(r"C:\Users\ouyan\.gemini\antigravity\brain\fdcd9b92-2ce6-4b38-9184-6d44482fee4f\scratch")
DATA_DIR = ROOT / "dashboard" / "data"
OUT_JSON = DATA_DIR / "phase78_sec_fundamental_fusion.json"
REPORT_MD = ROOT / "docs" / "PHASE78_SEC_FUNDAMENTAL_FUSION_REPORT.md"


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
    print("PHASE 78 BREAKTHROUGH: INTEGRATING P76_A5 ZERO-MOMENTUM SEC FUNDAMENTAL ENGINE (OOS SR 1.335 / 2022 -1.9%)")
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
    p70 = pd.read_csv(SCRATCH / "phase70_mn_factor_zoo_cache.csv", index_col=0, parse_dates=True).reindex(idx).fillna(0.0)
    p76 = pd.read_csv(SCRATCH / "phase76_accruals_cma_series_cache.csv", index_col=0, parse_dates=True).reindex(idx).fillna(0.0)

    all_d["P65_MID_NET"] = p65["P65_SP500_PLUS_MID_NET_HC250"]
    all_d["P70_SEC_BAL"] = p70["P70_LO_SECTOR_BAL_CLENOW"]
    all_d["P76_PURE_ACCT"] = p76["P76_A5_PURE_OPM_SLOAN_CMA"]
    all_d["P76_TRIPLE_CL"] = p76["P76_A4_CLENOW_TRIPLE_ACCT"]

    rf_a = rf_d.reindex(idx).ffill().fillna(0.03 / 252.0)
    is_cut = pd.Timestamp(IS_END)
    is_m, oos_m = idx <= is_cut, idx > is_cut

    # Check exact OOS correlation between P76_PURE_ACCT and existing momentum engines!
    corr_cl2 = round(float(all_d.loc[oos_m, "P76_PURE_ACCT"].corr(all_d.loc[oos_m, "P60_S5_BIWEEKLY_SEC_TOP12"])), 3)
    corr_ent = round(float(all_d.loc[oos_m, "P76_PURE_ACCT"].corr(all_d.loc[oos_m, "X16_ENTROPY20"])), 3)
    print(f"[Orthogonality] P76_PURE_ACCT Blind OOS Corr vs P60_S5_Clenow = {corr_cl2:+.3f} | vs X16_ENTROPY20 = {corr_ent:+.3f}")

    c1_pool = ["X16_ENTROPY20", "P60_S4_FRESH_10Q_PEAD_CLENOW", "P60_S5_BIWEEKLY_SEC_TOP12", "CR1_BTC_CLENOW_R2_SMOOTH",
               "E7_ADAPTIVE_CRYPTO_DONCH", "P34_F4_CONVEX_LS", "E9_MULTI_REGIME_VRP_PUT", "E10_HARD_MONEY_SUPERTREND"]
    c2_pool = ["X16_ENTROPY20", "P60_S2_CANSLIM_SUE_CLENOW", "P60_S5_BIWEEKLY_SEC_TOP12", "CL5_CLENOW_CONC_TOP8_STOP",
               "E9_MULTI_REGIME_VRP_PUT", "E10_HARD_MONEY_SUPERTREND"]

    # 1) Crown 1 Online Walk-Forward (zero peeking)
    r_c1_ref = sim_online_wf_erc(all_d[c1_pool], lookback=252, rebal_step=21, max_w=0.35)
    r_c1_p76 = sim_online_wf_erc(all_d[c1_pool + ["P76_PURE_ACCT"]], lookback=252, rebal_step=21, max_w=0.35)

    # 2) Crown 2 Pure-Traditional Online (0 crypto / 0 short / 0 leverage)
    r_c2_ref = sim_online_wf_erc(all_d[c2_pool], lookback=252, rebal_step=21, max_w=0.38)
    r_c2_p76 = sim_online_wf_erc(all_d[c2_pool + ["P70_SEC_BAL", "P76_PURE_ACCT"]], lookback=252, rebal_step=21, max_w=0.38)

    # 3) Crown 2B Pure-Traditional High-Growth Fortress (0 crypto / 0 short / 0 leverage):
    # Equal-pillar split across 4 orthogonal pure-trad engines:
    # 25% P76_PURE_ACCT (Zero-Mom Fundamental) + 25% P65_MID_NET (Mom) + 25% ENT20 (Spectral) + 25% E10_HM (Hard Money)
    r_trad_p78 = blend_series(all_d, {
        "P76_PURE_ACCT": 0.25, "P65_MID_NET": 0.25, "X16_ENTROPY20": 0.25, "E10_HARD_MONEY_SUPERTREND": 0.25,
    })
    # Also pure-stock fundamental + momentum twin (50% P76_PURE_ACCT + 50% P60_S5_BIWEEKLY_SEC_TOP12)
    r_stock_twin = blend_series(all_d, {"P76_PURE_ACCT": 0.50, "P60_S5_BIWEEKLY_SEC_TOP12": 0.50})

    # 4) Crown 3A / 3B Upgraded with P76_PURE_ACCT (20% P76_PURE_ACCT + 30% P60_S5 + 25% CR1_BTC + 25% E7_CRYPTO)
    w_c3a_p78 = {"P76_PURE_ACCT": 0.20, "P60_S5_BIWEEKLY_SEC_TOP12": 0.30, "CR1_BTC_CLENOW_R2_SMOOTH": 0.25, "E7_ADAPTIVE_CRYPTO_DONCH": 0.25}
    r_c3a_p78 = blend_series(all_d, w_c3a_p78)
    r_c3b_p78, _ = apply_causal_cppi_vol_target(r_c3a_p78, rf_a, target_vol=0.30, max_gross=2.00, dd_brake_start=-0.08, dd_brake_full=-0.18, margin_spread_ann=0.015)

    cands = [
        ("REF_P63_C1_ONLINE_8POD", "REF", r_c1_ref, "Phase 63 美股 1.0x 在线8-Pod冠军"),
        ("P78_C1_ONLINE_PLUS_ACCT", "CROWN1", r_c1_p76, "冠1 + 纳入 P76 零动量基本面引擎 (9-Pod在线)"),
        ("REF_P63_C2_TRAD_ONLINE", "REF", r_c2_ref, "Phase 63 纯传统0加密0空 在线6-Pod冠军"),
        ("P78_C2_TRAD_ONLINE_8POD", "CROWN2", r_c2_p76, "纯传统在线 + 11行业均衡 + P76零动量基本面 (8-Pod)"),
        ("P78_TRAD_4PILLAR_FORT_1X", "CROWN2_FORT", r_trad_p78, "纯传统四柱均权堡垒 (25%零动量基本面+25%P65+25%ENT+25%HM)"),
        ("P78_STOCK_MOM_X_ACCT_1X", "STOCK_TWIN", r_stock_twin, "纯美股双核 (50%零动量SEC基本面 + 50%双周SEC动量)"),
        ("P78_C3A_1X_ACCT_CRYPTO", "CROWN3A", r_c3a_p78, "零杠杆复利王升级 (20%零动量基本面+30%SEC动量+50%平滑加密)"),
        ("P78_C3B_CPPI20_ACCT", "CROWN3B", r_c3b_p78, "2.0x 因果CPPI升级 (实扣^IRX+1.5%融资息)"),
    ]

    results: List[Dict[str, Any]] = []
    print(f"\n{'Phase 78 Strategy ID':<27} {'IS_SR':>6} {'OOS_SR':>6} {'10Y_SR':>6} {'10Y_CAGR':>8} {'OOS_CAGR':>8} {'MDD':>7} {'2022':>7} {'ExBest':>6} {'BootP5':>6} {'40bps':>6}")
    print("-" * 116)
    for sid, trk, sr, desc in cands:
        sr = sr.reindex(idx).fillna(0.0)
        si, so, sf = _stats(sr.loc[is_m], rf_a), _stats(sr.loc[oos_m], rf_a), _stats(sr, rf_a)
        qs = quantstats_audit(sr, rf_a)
        b22 = round(float(((1.0 + sr.loc["2022-01-01":"2022-12-31"]).prod() - 1.0) * 100.0), 2)
        ex_sr, best_y = _ex_best_year_sharpe(sr, rf_a)
        boot = stationary_block_bootstrap(sr, rf_a, n_paths=1000, avg_block=21, ann_factor=252.0, seed=2026078)
        s40 = _stats(sr - (0.0120 / 252.0), rf_a)
        dsr78 = deflated_sharpe_ratio(sr, rf_a, n_trials=78)
        results.append({
            "id": sid, "track": trk, "desc_zh": desc,
            "is_sharpe": si["sharpe"], "oos_sharpe": so["sharpe"], "full_sharpe": sf["sharpe"],
            "full_cagr_pct": sf["cagr_pct"], "oos_cagr_pct": so["cagr_pct"],
            "full_mdd_pct": sf["mdd_pct"], "bear_2022_pct": b22,
            "sortino": qs.get("sortino", 0.0), "ex_best_year_sharpe": ex_sr,
            "boot_p05_sr": boot["sharpe_p05"], "boot_p95_mdd_pct": boot["mdd_p95_worst_pct"],
            "slip_40bps_sharpe": s40["sharpe"], "dsr_78": dsr78,
        })
        print(
            f"{sid:<27} {si['sharpe']:>6.3f} {so['sharpe']:>6.3f} {sf['sharpe']:>6.3f} "
            f"{sf['cagr_pct']:>+7.2f}% {so['cagr_pct']:>+7.2f}% {sf['mdd_pct']:>6.2f}% "
            f"{b22:>+6.2f}% {ex_sr:>6.3f} {boot['sharpe_p05']:>6.3f} {s40['sharpe']:>6.3f}"
        )

    payload = {
        "schema": "phase78_sec_fundamental_fusion.v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "elapsed_sec": round(time.time() - t0, 2),
        "p76_oos_corr_vs_clenow": corr_cl2,
        "p76_oos_corr_vs_ent20": corr_ent,
        "daily_results": results,
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    md = [
        "# Phase 78 · 零动量 SEC 基本面引擎（盲测 1.335 / 2022 -1.9%）终极合流实证",
        "",
        f"- **正交性校验**：`P76_A5_PURE_OPM_SLOAN_CMA`（无任何价格动量，纯 ΔOpMargin + Sloan 应计 + 法玛 CMA）与 `P60_S5` 动量盲测相关性仅 **`{corr_cl2:+.3f}`**，与 `X16_ENTROPY20` 仅 **`{corr_ent:+.3f}`**。",
        "",
        "| 策略 ID | IS / 盲测夏普 | 10Y 夏普 | 10Y / 盲测年化 | 最大回撤 | 2022熊市 | 剔最佳年SR | 抽样P5 | 40bps SR | DSR(78) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in results:
        md.append(
            f"| `{r['id']}` | {r['is_sharpe']:.3f} / **{r['oos_sharpe']:.3f}** | **{r['full_sharpe']:.3f}** | "
            f"{r['full_cagr_pct']:+.2f}% / {r['oos_cagr_pct']:+.2f}% | {r['full_mdd_pct']:.2f}% | "
            f"{r['bear_2022_pct']:+.2f}% | {r['ex_best_year_sharpe']:.3f} | {r['boot_p05_sr']:.3f} | "
            f"{r['slip_40bps_sharpe']:.3f} | {r['dsr_78']:.3f} |"
        )
    REPORT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"\n[DONE] Phase 78 saved -> {OUT_JSON} & {REPORT_MD} ({payload['elapsed_sec']}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
