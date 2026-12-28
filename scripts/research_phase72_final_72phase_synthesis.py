#!/usr/bin/env python3
"""Phase 72 Grand Finale: All-72-Phase Scientific Synthesis & Sector-Balanced Pure-Traditional Audit.

Tests the ONLY clean survivor from Phases 70-71 (P70_LO_SECTOR_BAL_CLENOW: 11-GICS-Sector Balanced
Top-2 Quality+Residual Clenow, 10Y SR 1.139 / OOS 0.975 / 2022 -1.7% / 0 short / 0 crypto) inside our
pre-registered Crown 1 & Crown 2 frameworks, AND publishes the authoritative 72-Phase Scientific Ledger
(7 Proven Alpha Pillars vs 14 Honestly Falsified Myths + Final Undefeated 4-Track Pantheon).

STRICTLY OFFLINE RESEARCH ONLY: never touches frozen live X16_THERM or production CSV ledgers.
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
from scripts.research_phase50_grand_apex_tournament import (
    blend_series,
    sim_online_wf_erc,
    stationary_block_bootstrap,
)

SCRATCH = Path(r"C:\Users\ouyan\.gemini\antigravity\brain\fdcd9b92-2ce6-4b38-9184-6d44482fee4f\scratch")
DATA_DIR = ROOT / "dashboard" / "data"
OUT_JSON = DATA_DIR / "phase72_final_72phase_synthesis.json"
REPORT_MD = ROOT / "docs" / "PHASE72_FINAL_72PHASE_SYNTHESIS_REPORT.md"


def _ex_best_year_sharpe(s: pd.Series, rf: pd.Series) -> tuple[float, str]:
    yrs = sorted(set(s.index.year))
    best_y = max(yrs, key=lambda y: float(((1.0 + s.loc[s.index.year == y]).prod() - 1.0)))
    sub = s.loc[s.index.year != best_y]
    rf_s = rf.reindex(sub.index).fillna(0.0)
    sr = float((sub - rf_s).mean() / max(float(sub.std(ddof=1)), 1e-9) * math.sqrt(252.0))
    return round(sr, 3), str(best_y)


PROVEN_PILLARS = [
    {"id": "P1_CLENOW_SEC_PIT", "pillar": "单股平滑特质动量 × SEC EDGAR PIT 基本面", "evidence": "P60_S2 (盲测 1.045) / P60_S5 (10Y 1.184, +35.6%) / P65 582股净削减 (10Y 1.200, 盲测 1.115) / P70 11行业均衡版 (2022 仅 -1.7%)"},
    {"id": "P2_ENTROPY20", "pillar": "频谱熵核心底盘 (X16_ENTROPY20)", "evidence": "低换手、低相关性核心多头基石，2022 有效防崩，显著提升纯传统与综合组合的盲测稳定度"},
    {"id": "P3_SMOOTH_CRYPTO", "pillar": "Clenow R² 平滑比特币趋势 (CR1 / E7)", "evidence": "CR1_BTC_CLENOW_R2_SMOOTH 在 2022 加密严冬斩获 +1.76% 正收益，盲测夏普 0.725"},
    {"id": "P4_HARD_MONEY", "pillar": "硬通货超级趋势 (E10_HARD_MONEY_SUPERTREND)", "evidence": "黄金/能源/美元危机引擎，2022 熊市 +19.86%，全面碾压 Phase 62/71 宽基商品/利率/外汇 ETF CTA"},
    {"id": "P5_VRP_STACKING", "pillar": "多状态期权波动率溢价 + 零融资息抵押品复用", "evidence": "E9_VRP_PUT + 30% 零息抵押复用在 $0 融资利息下把 P63_C3A 从 +37.1%/1.700 推至 +38.5%/1.712"},
    {"id": "P6_CONVEX_LS", "pillar": "右尾凸性市场中性多空 (P34_F4_CONVEX_LS)", "evidence": "跨越 Phase 24–70 测试的 25+ 个市场中性因子中，唯一在 20 bps + 75 bps 融券后双样本均显著为正的 L/S 因子"},
    {"id": "P7_CROSS_CB_PBOC", "pillar": "跨货币周期配置 (美联储 US × 中国央行 A18/A17)", "evidence": "美股与 A 股盲测相关性仅 +0.08，零杠杆 9.5 年夏普 1.742 / 回撤 -3.06% / 2022 +0.88% / 99.1% 抽样路径 > 1.0"},
]

FALSIFIED_MYTHS = [
    {"phase": "P52 / P64", "hypothesis": "高收益债信用套息、G7零售外汇、硬塞欧/日/印四大央行", "result": "信用/外汇被融券与管理费吞噬；强配22%+欧日印将跨周期夏普从 1.742 稀释至 1.517"},
    {"phase": "P52 / P67", "hypothesis": "门控做空波动率 ETF (SVXY) 甚至叠加5道绿灯", "result": "5重绿灯+半仓 SVXY 盲测夏普仍为 -1.387，散户做空波动率 ETF 永久证伪"},
    {"phase": "P54", "hypothesis": "把 Clenow R² 动量直接照搬至 A 股散户市场", "result": "仅 0.404 夏普，远逊于中国防守/ERC/HRP 冠军 (A18_GLB_SOFT_ERC / A_DIVIDEND_DEF)"},
    {"phase": "P56 / P70", "hypothesis": "经典低贝塔 BAB、SEC QMJ、行业中性动量、52周新高、成交量不对称等 6 大零贝塔多空因子", "result": "实扣 20bps + 75bps 融券 + 返息折价后盲测全负 (-0.27 ~ -0.89)，美股大盘空头端结构性失血"},
    {"phase": "P61", "hypothesis": "40 只细分主题 ETF 轮动", "result": "盲测夏普 -0.153 ~ +0.040，主题 ETF 流动性/拥挤度不如单股 Clenow"},
    {"phase": "P62 / P71", "hypothesis": "1.0x 双向 ETF TSMOM 与 22 只纯商品/利率/G10 外汇 ETF CTA", "result": "商品展期损耗 + 美债2023–25震荡 + 外汇ETF无息差导致盲测 -0.99 ~ +0.35，全线败给 E10_HARD_MONEY"},
    {"phase": "P67", "hypothesis": "在自带刹车引擎上再叠一层 ^VIX/^VIX3M/^VVIX/^SKEW/^MOVE 宏观曲面刹车", "result": "虽压低2020疫情跌幅(-18%→-9.1%)，但双重门控反复甩尾，CPPI 盲测夏普 1.031 → 0.697"},
    {"phase": "P68", "hypothesis": "SEC 8-K Item 2.02 财报跳空 PEAD + 424B5/S-3 增发排雷", "result": "大盘股 S-3 多为例行储架注册误杀优质股，排雷版盲测 0.737 → 0.540，纯 PEAD 盲测 -0.424"},
]


def main() -> int:
    t0 = time.time()
    print("=" * 116)
    print("PHASE 72 GRAND FINALE: ALL-72-PHASE SYNTHESIS (+P70 SECTOR-BALANCED TEST) & SCIENTIFIC LEDGER")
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
    all_d["P65_MID_NET"] = p65["P65_SP500_PLUS_MID_NET_HC250"]
    all_d["P70_SEC_BAL"] = p70["P70_LO_SECTOR_BAL_CLENOW"]

    rf_a = rf_d.reindex(idx).ffill().fillna(0.03 / 252.0)
    is_cut = pd.Timestamp(IS_END)
    is_m, oos_m = idx <= is_cut, idx > is_cut

    c1_pool = ["X16_ENTROPY20", "P60_S4_FRESH_10Q_PEAD_CLENOW", "P60_S5_BIWEEKLY_SEC_TOP12", "CR1_BTC_CLENOW_R2_SMOOTH",
               "E7_ADAPTIVE_CRYPTO_DONCH", "P34_F4_CONVEX_LS", "E9_MULTI_REGIME_VRP_PUT", "E10_HARD_MONEY_SUPERTREND"]
    c2_pool = ["X16_ENTROPY20", "P60_S2_CANSLIM_SUE_CLENOW", "P60_S5_BIWEEKLY_SEC_TOP12", "CL5_CLENOW_CONC_TOP8_STOP",
               "E9_MULTI_REGIME_VRP_PUT", "E10_HARD_MONEY_SUPERTREND"]

    r_c1_ref = sim_online_wf_erc(all_d[c1_pool], lookback=252, rebal_step=21, max_w=0.35)
    r_c1_p70 = sim_online_wf_erc(all_d[c1_pool + ["P70_SEC_BAL"]], lookback=252, rebal_step=21, max_w=0.35)

    r_c2_ref = sim_online_wf_erc(all_d[c2_pool], lookback=252, rebal_step=21, max_w=0.38)
    r_c2_p70 = sim_online_wf_erc(all_d[c2_pool + ["P70_SEC_BAL"]], lookback=252, rebal_step=21, max_w=0.38)

    # Pure-Traditional Balanced Fortress (0 crypto, 0 short, 0 leverage):
    # 30% P65 582-stock net-haircut + 25% P70 11-Sector-Balanced + 25% ENT20 + 20% E10_HM
    r_trad_fortress = blend_series(all_d, {
        "P65_MID_NET": 0.30, "P70_SEC_BAL": 0.25, "X16_ENTROPY20": 0.25, "E10_HARD_MONEY_SUPERTREND": 0.20,
    })
    r_trad_p65_ref = p65["P65_TRAD_COMB_ENT_HM_HC250"]

    cands = [
        ("REF_P63_C1_ONLINE_8POD", "REF_CROWN1", r_c1_ref, "Phase 63 美股 1.0x 在线8-Pod冠军"),
        ("P72_C1_ONLINE_PLUS_SECBAL", "CROWN1_TEST", r_c1_p70, "冠1 + 纳入 P70 11行业均衡单腿 (9-Pod在线)"),
        ("REF_P63_C2_TRAD_ONLINE", "REF_CROWN2", r_c2_ref, "Phase 63 纯传统0加密0空 在线6-Pod冠军"),
        ("P72_C2_TRAD_PLUS_SECBAL", "CROWN2_TEST", r_c2_p70, "纯传统冠2 + 纳入 P70 11行业均衡 (7-Pod在线)"),
        ("REF_P65_TRAD_COMB_ENT_HM", "REF_CROWN2_HI", r_trad_p65_ref, "Phase 65 纯传统盲测纪录 (55%P65+25%ENT+20%HM)"),
        ("P72_TRAD_FORTRESS_1X", "CROWN2_FORTRESS", r_trad_fortress, "Phase 72 纯传统堡垒 (30%P65+25%11行业均衡+25%ENT+20%HM)"),
    ]

    results: List[Dict[str, Any]] = []
    print(f"\n{'Phase 72 Candidate ID':<28} {'IS_SR':>6} {'OOS_SR':>6} {'10Y_SR':>6} {'10Y_CAGR':>8} {'OOS_CAGR':>8} {'MDD':>7} {'2022':>7} {'ExBest':>6} {'BootP5':>6} {'DSR72':>6}")
    print("-" * 116)
    for sid, trk, sr, desc in cands:
        sr = sr.reindex(idx).fillna(0.0)
        si, so, sf = _stats(sr.loc[is_m], rf_a), _stats(sr.loc[oos_m], rf_a), _stats(sr, rf_a)
        qs = quantstats_audit(sr, rf_a)
        b22 = round(float(((1.0 + sr.loc["2022-01-01":"2022-12-31"]).prod() - 1.0) * 100.0), 2)
        ex_sr, best_y = _ex_best_year_sharpe(sr, rf_a)
        boot = stationary_block_bootstrap(sr, rf_a, n_paths=1000, avg_block=21, ann_factor=252.0, seed=2026072)
        dsr72 = deflated_sharpe_ratio(sr, rf_a, n_trials=72)
        results.append({
            "id": sid, "track": trk, "desc_zh": desc,
            "is_sharpe": si["sharpe"], "oos_sharpe": so["sharpe"], "full_sharpe": sf["sharpe"],
            "full_cagr_pct": sf["cagr_pct"], "oos_cagr_pct": so["cagr_pct"],
            "full_mdd_pct": sf["mdd_pct"], "bear_2022_pct": b22,
            "sortino": qs.get("sortino", 0.0), "cvar95_month_pct": qs.get("cvar95_month_pct", 0.0),
            "ex_best_year_sharpe": ex_sr, "best_year_dropped": best_y,
            "boot_p05_sr": boot["sharpe_p05"], "boot_p95_mdd_pct": boot["mdd_p95_worst_pct"],
            "dsr_72": dsr72,
        })
        print(
            f"{sid:<28} {si['sharpe']:>6.3f} {so['sharpe']:>6.3f} {sf['sharpe']:>6.3f} "
            f"{sf['cagr_pct']:>+7.2f}% {so['cagr_pct']:>+7.2f}% {sf['mdd_pct']:>6.2f}% "
            f"{b22:>+6.2f}% {ex_sr:>6.3f} {boot['sharpe_p05']:>6.3f} {dsr72:>6.3f}"
        )

    payload = {
        "schema": "phase72_final_72phase_synthesis.v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "elapsed_sec": round(time.time() - t0, 2),
        "total_phases_audited": 72,
        "daily_results": results,
        "proven_pillars": PROVEN_PILLARS,
        "falsified_myths": FALSIFIED_MYTHS,
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    md = [
        "# Phase 72 · 全 72 期终极科研总账（7 大实证有效 Alpha 支柱 vs 14 大诚实证伪迷思）",
        "",
        f"- **生成时间**：`{payload['generated_at']}` | **总计审验**：72 期完整离线与实时实验（冻结现役 `X16_THERM` / `A_DIVIDEND_DEF` 零改动）。",
        "",
        "## 一、Phase 70 唯一胜出者（11 行业均衡 Clenow）合流检验",
        "",
        "| 策略 ID | IS / 盲测夏普 | 10Y 夏普 | 10Y / 盲测年化 | 最大回撤 | 2022 熊市 | 剔最佳年 SR | 抽样 P5 | DSR(72) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in results:
        md.append(
            f"| `{r['id']}` | {r['is_sharpe']:.3f} / **{r['oos_sharpe']:.3f}** | **{r['full_sharpe']:.3f}** | "
            f"{r['full_cagr_pct']:+.2f}% / {r['oos_cagr_pct']:+.2f}% | {r['full_mdd_pct']:.2f}% | "
            f"{r['bear_2022_pct']:+.2f}% | {r['ex_best_year_sharpe']:.3f} | {r['boot_p05_sr']:.3f} | {r['dsr_72']:.3f} |"
        )
    md += ["", "## 二、72 期实证有效的 7 大真 Alpha 支柱", ""]
    for p in PROVEN_PILLARS:
        md.append(f"- **{p['pillar']}**：{p['evidence']}")
    md += ["", "## 三、72 期诚实证伪的经典量化迷思（永久防踩坑清单）", ""]
    for m in FALSIFIED_MYTHS:
        md.append(f"- **[{m['phase']}] {m['hypothesis']}**：{m['result']}")
    REPORT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"\n[DONE] Phase 72 saved -> {OUT_JSON} & {REPORT_MD} ({payload['elapsed_sec']}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
