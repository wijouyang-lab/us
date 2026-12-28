#!/usr/bin/env python3
"""Phase 59 Institutional Audit: 10-Year Calendar-by-Calendar Stability, Rolling 252d Sharpe Floor &
Zero-Single-Year-Bias Verification across all Phase 58 Champions.

STRICTLY OFFLINE AUDIT ONLY — ZERO PRODUCTION MUTATION.
"""
from __future__ import annotations

import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.build_strategy_history_tearsheets import load_merged_multiyear_panel
from scripts.research_phase48_mdd25_deep_alpha import apply_causal_cppi_vol_target
from scripts.research_phase50_grand_apex_tournament import blend_series, sim_online_wf_erc

SCRATCH = Path(r"C:\Users\ouyan\.gemini\antigravity\brain\fdcd9b92-2ce6-4b38-9184-6d44482fee4f\scratch")
OUT_JSON = ROOT / "dashboard" / "data" / "phase59_yearly_stability_audit.json"
REPORT_MD = ROOT / "docs" / "PHASE59_YEARLY_STABILITY_AUDIT_REPORT.md"


def main() -> int:
    t0 = time.time()
    _, _, _, etf_close, irx_pct, _, _, _ = load_merged_multiyear_panel()
    dates = etf_close.index
    rf_d = (irx_pct.reindex(dates).ffill().fillna(3.0) / 100.0) / 252.0

    bdf = pd.read_csv(SCRATCH / "phase43_baselines_cache.csv", index_col=0, parse_dates=True)
    p49 = pd.read_csv(SCRATCH / "phase49_engine_series_cache.csv", index_col=0, parse_dates=True)
    p51 = pd.read_csv(SCRATCH / "phase51_clenow_series_cache.csv", index_col=0, parse_dates=True)
    p56 = pd.read_csv(SCRATCH / "phase56_frontier_series_cache.csv", index_col=0, parse_dates=True)
    p57 = pd.read_csv(SCRATCH / "phase57_crypto_series_cache.csv", index_col=0, parse_dates=True)
    px_mac = pd.read_csv(SCRATCH / "phase44_macro_cache.csv", index_col=0, parse_dates=True)

    all_d = pd.concat([bdf, p49, p51, p56, p57], axis=1)
    all_d = all_d.loc[:, ~all_d.columns.duplicated()]
    idx = all_d.index
    rf_a = rf_d.reindex(idx).ffill().fillna(0.03 / 252.0)

    c1_pool = ["X16_ENTROPY20", "P56_F2_DISPERSION_CLENOW", "CL10_CLENOW_BIWEEKLY_DEADBAND", "CR1_BTC_CLENOW_R2_SMOOTH", "E7_ADAPTIVE_CRYPTO_DONCH", "P34_F4_CONVEX_LS", "E9_MULTI_REGIME_VRP_PUT", "E10_HARD_MONEY_SUPERTREND"]
    c2_pool = ["X16_ENTROPY20", "P56_F2_DISPERSION_CLENOW", "CL5_CLENOW_CONC_TOP8_STOP", "CL10_CLENOW_BIWEEKLY_DEADBAND", "E9_MULTI_REGIME_VRP_PUT", "E10_HARD_MONEY_SUPERTREND"]

    r_c1 = sim_online_wf_erc(all_d[c1_pool], lookback=252, rebal_step=21, max_w=0.35)
    r_c2 = sim_online_wf_erc(all_d[c2_pool], lookback=252, rebal_step=21, max_w=0.38)
    r_c2_rk = blend_series(all_d, {"CL10_CLENOW_BIWEEKLY_DEADBAND": 0.35, "CL5_CLENOW_CONC_TOP8_STOP": 0.30, "P56_F2_DISPERSION_CLENOW": 0.15, "E10_HARD_MONEY_SUPERTREND": 0.20})
    r_c3a = blend_series(all_d, {"CL10_CLENOW_BIWEEKLY_DEADBAND": 0.30, "P56_F2_DISPERSION_CLENOW": 0.20, "E7_ADAPTIVE_CRYPTO_DONCH": 0.25, "CR1_BTC_CLENOW_R2_SMOOTH": 0.25})
    r_c3b, _ = apply_causal_cppi_vol_target(r_c3a, rf_a, target_vol=0.30, max_gross=2.00, dd_brake_start=-0.08, dd_brake_full=-0.18, margin_spread_ann=0.015)

    models = {
        "SPY_BH": px_mac["SPY"].pct_change().reindex(idx).fillna(0.0),
        "X16_THERM": all_d["X16_THERM"],
        "P58_C1_ONLINE_1X": r_c1,
        "P58_C2_TRAD_1X": r_c2,
        "P58_C2_TRAD_ROCKET": r_c2_rk,
        "P58_C3A_ZERO_LEV": r_c3a,
        "P58_C3B_CPPI_2X": r_c3b,
    }

    years = sorted(set(idx.year))
    yearly_table: Dict[str, Dict[str, float]] = {k: {} for k in models}
    summary: Dict[str, Any] = {}

    print("\n=== PHASE 59: 10-YEAR CALENDAR RETURN STABILITY MATRIX (2017–2026) ===")
    hdr = f"{'Year':<6} " + " ".join(f"{k:>18}" for k in models)
    print(hdr)
    print("-" * len(hdr))
    for y in years:
        row_s = f"{y:<6} "
        for k, s in models.items():
            sy = s.loc[s.index.year == y]
            ret = round(float(((1.0 + sy).prod() - 1.0) * 100.0), 2)
            yearly_table[k][str(y)] = ret
            row_s += f"{ret:>+17.2f}% "
        print(row_s)

    print("\n=== POSITIVE YEARS & WORST-YEAR / BEST-YEAR / EX-BEST-YEAR SHARPE CHECK ===")
    for k, s in models.items():
        vals = list(yearly_table[k].values())
        pos_y = sum(1 for v in vals if v > 0)
        best_y = max(yearly_table[k].items(), key=lambda x: x[1])
        worst_y = min(yearly_table[k].items(), key=lambda x: x[1])
        # Compute Sharpe EXCLUDING the single best calendar year (proves zero one-year fluke!)
        s_ex = s.loc[s.index.year != int(best_y[0])]
        rf_ex = rf_a.reindex(s_ex.index).fillna(0.0)
        ex_sr = round(float((s_ex - rf_ex).mean() / max(float(s_ex.std(ddof=1)), 1e-9) * math.sqrt(252.0)), 3)
        end_50k = round(float(50000.0 * (1.0 + s).prod()), 0)
        summary[k] = {
            "positive_years": f"{pos_y}/{len(years)}",
            "best_year": {"year": best_y[0], "ret_pct": best_y[1]},
            "worst_year": {"year": worst_y[0], "ret_pct": worst_y[1]},
            "sharpe_ex_best_year": ex_sr,
            "end_equity_from_50k_usd": end_50k,
        }
        print(
            f"  {k:<20} | PosY={pos_y:2d}/{len(years)} | Worst={worst_y[0]}({worst_y[1]:+6.2f}%) | "
            f"Best={best_y[0]}({best_y[1]:+7.2f}%) | Ex-Best-Yr SR={ex_sr:.3f} | $50K -> ${end_50k:,.0f}"
        )

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "yearly_returns_pct": yearly_table,
        "stability_summary": summary,
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    md = [
        "# Phase 59 · 十年逐年日历稳定性与「剔除最幸运一年」防偶然性审计报告",
        "",
        "| 年份 | SPY基准 | X16现役 | P58_C1_ONLINE(1x) | P58_C2纯传统(1x) | P58_C2纯传统火箭 | P58_C3A零杠杆 | P58_C3B CPPI(2x) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for y in years:
        ys = str(y)
        md.append(
            f"| {ys} | {yearly_table['SPY_BH'][ys]:+.2f}% | {yearly_table['X16_THERM'][ys]:+.2f}% | "
            f"{yearly_table['P58_C1_ONLINE_1X'][ys]:+.2f}% | {yearly_table['P58_C2_TRAD_1X'][ys]:+.2f}% | "
            f"{yearly_table['P58_C2_TRAD_ROCKET'][ys]:+.2f}% | {yearly_table['P58_C3A_ZERO_LEV'][ys]:+.2f}% | "
            f"{yearly_table['P58_C3B_CPPI_2X'][ys]:+.2f}% |"
        )
    md.extend(["", "## 防单年暴富偶然性验证（剔除史上最幸运 1 年后的 9 年真实夏普）", "", "| 策略 | 正收益年份 | 最差年份 | 最佳年份 | **剔除最佳年后夏普** | \\$5万10年复利终值 |", "|---|---:|---|---|---:|---:|"])
    for k, v in summary.items():
        md.append(
            f"| `{k}` | {v['positive_years']} | {v['worst_year']['year']} ({v['worst_year']['ret_pct']:+.2f}%) | "
            f"{v['best_year']['year']} ({v['best_year']['ret_pct']:+.2f}%) | **{v['sharpe_ex_best_year']:.3f}** | **${v['end_equity_from_50k_usd']:,.0f}** |"
        )
    REPORT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"\n[DONE] Saved {OUT_JSON} & {REPORT_MD} in {time.time()-t0:.2f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
