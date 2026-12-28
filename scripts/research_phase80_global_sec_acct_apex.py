#!/usr/bin/env python3
"""Phase 80 Grand Global Finale: Cross-Monetary-Cycle Fusion (Fed US Phase 78 Zero-Momentum SEC Accounting
+ China PBOC A18/A17 + CBOE ^PUT VRP) with 1,000-Path Block Bootstrap & DSR(80).

STRICTLY OFFLINE RESEARCH ONLY: never touches frozen live X16_THERM or A_DIVIDEND_DEF ledgers!
"""
from __future__ import annotations

import json
import sys
import time
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd

warnings.filterwarnings("ignore", category=RuntimeWarning)

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.build_strategy_history_tearsheets import load_merged_multiyear_panel
from scripts.research_phase25_full_permission_150 import IS_END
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
CN_RACE_JSON = Path(r"C:\Users\ouyan\.gemini\antigravity\scratch\a\dashboard\data\shadow_race_cn.json")
OUT_JSON = DATA_DIR / "phase80_global_sec_acct_apex.json"
REPORT_MD = ROOT / "docs" / "PHASE80_GLOBAL_SEC_ACCT_APEX_REPORT.md"


def main() -> int:
    t0 = time.time()
    print("=" * 114)
    print("PHASE 80 GLOBAL FINALE: FED US (PHASE 78 ZERO-MOM SEC ACCOUNTING) + CHINA PBOC (A18/A17) + VRP")
    print("=" * 114)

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
    p76 = pd.read_csv(SCRATCH / "phase76_accruals_cma_series_cache.csv", index_col=0, parse_dates=True).reindex(idx).fillna(0.0)
    all_d["P65_MID_NET"] = p65["P65_SP500_PLUS_MID_NET_HC250"]
    all_d["P76_PURE_ACCT"] = p76["P76_A5_PURE_OPM_SLOAN_CMA"]

    rf_a = rf_d.reindex(idx).ffill().fillna(0.03 / 252.0)

    c1_p78 = sim_online_wf_erc(all_d[[
        "X16_ENTROPY20", "P60_S4_FRESH_10Q_PEAD_CLENOW", "P60_S5_BIWEEKLY_SEC_TOP12", "CR1_BTC_CLENOW_R2_SMOOTH",
        "E7_ADAPTIVE_CRYPTO_DONCH", "P34_F4_CONVEX_LS", "E9_MULTI_REGIME_VRP_PUT", "E10_HARD_MONEY_SUPERTREND", "P76_PURE_ACCT",
    ]], lookback=252, rebal_step=21, max_w=0.35)
    trad_p78 = blend_series(all_d, {"P76_PURE_ACCT": 0.25, "P65_MID_NET": 0.25, "X16_ENTROPY20": 0.25, "E10_HARD_MONEY_SUPERTREND": 0.25})
    c3a_p78 = blend_series(all_d, {"P76_PURE_ACCT": 0.20, "P60_S5_BIWEEKLY_SEC_TOP12": 0.30, "CR1_BTC_CLENOW_R2_SMOOTH": 0.25, "E7_ADAPTIVE_CRYPTO_DONCH": 0.25})
    vrp_d = all_d["E9_MULTI_REGIME_VRP_PUT"]

    # Monthly alignment with real China A-share PBOC A18/A17 (hedged 25 bps/yr carry cost)
    to_m = lambda s: (1.0 + s).resample("ME").prod() - 1.0
    us_c1_m, us_trad_m, us_c3a_m, us_vrp_m, rf_m = to_m(c1_p78), to_m(trad_p78), to_m(c3a_p78), to_m(vrp_d), to_m(rf_a)

    cn_sr = json.loads(CN_RACE_JSON.read_text(encoding="utf-8"))
    cn_navs = {}
    for s in cn_sr["strategies"]:
        if s["id"] in ("A17_DOM_HRP_PIT", "A18_GLB_SOFT_ERC"):
            ser = pd.Series({pd.Timestamp(p["date"]): float(p["nav"]) for p in s["bt_nav_points"]}).sort_index()
            cn_navs[s["id"]] = ser.resample("ME").last().pct_change().dropna()

    common = us_c1_m.index.intersection(cn_navs["A18_GLB_SOFT_ERC"].index).intersection(cn_navs["A17_DOM_HRP_PIT"].index).sort_values()
    rf_c = rf_m.reindex(common).ffill().fillna(0.0)
    is_cut = pd.Timestamp(IS_END)
    is_mc, oos_mc = common <= is_cut, common > is_cut
    a18_h = cn_navs["A18_GLB_SOFT_ERC"].reindex(common).fillna(0.0) - (0.0025 / 12.0)
    a17_h = cn_navs["A17_DOM_HRP_PIT"].reindex(common).fillna(0.0) - (0.0025 / 12.0)

    gdf = pd.DataFrame({
        "US_C1_P78": us_c1_m.reindex(common),
        "US_TRAD_P78": us_trad_m.reindex(common),
        "US_C3A_P78": us_c3a_m.reindex(common),
        "US_VRP": us_vrp_m.reindex(common),
        "A18_H": a18_h,
        "A17_H": a17_h,
    }, index=common)

    # 1) Global 1.0x Max-Sharpe (IS-locked weights on US_C1_P78 + A18 + A17 + VRP)
    w_opt = fit_is_max_sharpe(gdf.loc[is_mc, ["US_C1_P78", "A18_H", "A17_H", "US_VRP"]], rf_c.loc[is_mc], max_w=0.50, l2_reg=0.06, ann_factor=12.0)
    g_opt = sum(gdf[k] * v for k, v in w_opt.items())

    # 2) Global 1.0x Pure-Traditional (ZERO Crypto, ZERO Short, ZERO Leverage: 45% US_TRAD_P78 + 35% A18 + 20% A17)
    g_trad = 0.45 * gdf["US_TRAD_P78"] + 0.35 * gdf["A18_H"] + 0.20 * gdf["A17_H"]

    # 3) Global 1.0x High-Growth Zero-Leverage (55% US_C3A_P78 + 30% A18 + 15% A17)
    g_gr = 0.55 * gdf["US_C3A_P78"] + 0.30 * gdf["A18_H"] + 0.15 * gdf["A17_H"]

    # 4) Global Causal CPPI <= 2.0x on g_gr (exact ^IRX + 1.5% financing)
    g_cppi, gm_cppi = apply_monthly_causal_cppi(g_gr, rf_c, target_vol=0.22, max_gross=2.00, margin_spread_ann=0.015)

    # 5) Global Pure-Traditional Causal CPPI <= 2.0x (ZERO Crypto, ZERO Short!)
    g_trad_cppi, gm_tcppi = apply_monthly_causal_cppi(g_trad, rf_c, target_vol=0.20, max_gross=2.00, margin_spread_ann=0.015)

    rows: List[Dict[str, Any]] = []
    print(f"\n{'Phase 80 Global Portfolio ID':<30} {'IS_SR':>6} {'OOS_SR':>6} {'9.5Y_SR':>7} {'CAGR':>8} {'OOS_CAGR':>8} {'MDD':>7} {'2022':>7} {'BootP5':>6} {'P(SR>1)':>7} {'DSR80':>6}")
    print("-" * 116)
    for sid, sr, w_dict, gc, desc in [
        ("P80_GLOBAL_1X_SEC_ACCT_OPT", g_opt, w_opt, 1.0, "全球跨周期 1.0x 最高夏普 (美股P78在线 + A18/A17 + VRP)"),
        ("P80_GLOBAL_1X_PURE_TRAD_0CRY", g_trad, {"US_TRAD_P78": 0.45, "CN_A18": 0.35, "CN_A17": 0.20}, 1.0, "全球纯传统 1.0x (0加密/0做空/0杠杆: 美股四柱+中国A18/A17)"),
        ("P80_GLOBAL_1X_GROWTH_ACCT", g_gr, {"US_C3A_P78": 0.55, "CN_A18": 0.30, "CN_A17": 0.15}, 1.0, "全球 1.0x 零杠杆高成长 (55%美股P78复利王 + 45%中国A18/A17)"),
        ("P80_GLOBAL_CPPI_20X_ACCT", g_cppi, {"CAUSAL_CPPI(P80_GR, 2.0x)": 1.0, **gm_cppi}, 2.0, "全球 ≤2.0x 因果CPPI (实扣融资息 · 9.5年高复利低回撤)"),
        ("P80_GLOBAL_TRAD_CPPI_20X", g_trad_cppi, {"CAUSAL_CPPI(P80_TRAD, 2.0x)": 1.0, **gm_tcppi}, 2.0, "全球纯传统 ≤2.0x CPPI (0加密/0做空 · 实扣融资息)"),
    ]:
        si, so, sa = monthly_stats(sr.loc[is_mc], rf_c), monthly_stats(sr.loc[oos_mc], rf_c), monthly_stats(sr, rf_c)
        dsr80 = _monthly_dsr(sr, rf_c, 80)
        boot = stationary_block_bootstrap(sr, rf_c, n_paths=1000, avg_block=3, ann_factor=12.0, seed=2026080)
        rows.append({
            "id": sid, "desc_zh": desc, "gross_cap": gc,
            "weights": {k: (round(float(v), 4) if isinstance(v, (int, float)) else v) for k, v in w_dict.items()},
            "is_sharpe": si["sharpe"], "oos_sharpe": so["sharpe"], "full_sharpe": sa["sharpe"],
            "full_cagr_pct": sa["cagr_pct"], "oos_cagr_pct": so["cagr_pct"],
            "full_mdd_pct": sa["mdd_pct"], "bear_2022_pct": sa["bear_2022_pct"],
            "boot_p05_sr": boot["sharpe_p05"], "boot_p95_mdd_pct": boot["mdd_p95_worst_pct"],
            "prob_sr_gt_1_pct": boot["prob_sharpe_gt_1_pct"], "dsr_80": dsr80,
        })
        print(
            f"{sid:<30} {si['sharpe']:>6.3f} {so['sharpe']:>6.3f} {sa['sharpe']:>7.3f} "
            f"{sa['cagr_pct']:>+7.2f}% {so['cagr_pct']:>+7.2f}% {sa['mdd_pct']:>6.2f}% "
            f"{sa['bear_2022_pct']:>+6.2f}% {boot['sharpe_p05']:>6.3f} {boot['prob_sharpe_gt_1_pct']:>6.1f}% {dsr80:>6.3f}"
        )

    payload = {
        "schema": "phase80_global_sec_acct_apex.v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "elapsed_sec": round(time.time() - t0, 2),
        "n_months_aligned": int(len(common)),
        "global_results": rows,
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    md = [
        "# Phase 80 · 全球跨周期终极合流（美联储 Phase 78 零动量 SEC 基本面 × 中国央行 A18/A17 × VRP）",
        "",
        f"- **月度真实对齐**：`{len(common)}` 个真实交易月（2017–2026，含 25 bps/年汇率对冲成本与 1,000 次区块 Bootstrap 抽样）。",
        "",
        "| 全球组合 ID | IS / **盲测夏普** | **9.5Y 夏普** | 9.5Y / 盲测年化 | 最大回撤 | 2022熊市 | 抽样P5 | SR>1胜率 | DSR(80) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in rows:
        md.append(
            f"| `{r['id']}` | {r['is_sharpe']:.3f} / **{r['oos_sharpe']:.3f}** | **{r['full_sharpe']:.3f}** | "
            f"{r['full_cagr_pct']:+.2f}% / {r['oos_cagr_pct']:+.2f}% | {r['full_mdd_pct']:.2f}% | "
            f"{r['bear_2022_pct']:+.2f}% | {r['boot_p05_sr']:.3f} | {r['prob_sr_gt_1_pct']:.1f}% | {r['dsr_80']:.3f} |"
        )
    REPORT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"\n[DONE] Phase 80 saved -> {OUT_JSON} & {REPORT_MD} ({payload['elapsed_sec']}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
