#!/usr/bin/env python3
"""Phase 101: Black-Swan Monte Carlo Block-Bootstrap (10,000 Paths) & Triple-Crisis Stress-Splice Laboratory.

Evaluates our Flagship Institutional Mother Portfolios vs Classic 60/40 & SPY across:
  1. 10,000 Stationary Block-Bootstrap Monte Carlo paths (21-day contiguous blocks preserving volatility clustering & crash autocorrelation)
     over 1-Year (252d), 3-Year (756d), and 5-Year (1,260d) horizons ($50,000 initial capital).
  2. Nightmare Triple-Crisis Synthetic Stress-Splice: stitches 2020 COVID Crash (Feb-Mar 2020) +
     Full 2022 Rate-Shock Bear Market (Jan-Dec 2022) + 2025 Tariff Shock (Feb-Apr 2025) back-to-back
     into one uninterrupted 16-month institutional survival torture test!

STRICTLY OFFLINE RESEARCH & DASHBOARD GENERATOR: never touches frozen live X16_THERM ledgers!
Outputs: dashboard/data/blackswan_stress_lab.json
"""
from __future__ import annotations

import json
import sys
import time
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.build_strategy_history_tearsheets import load_merged_multiyear_panel
from scripts.research_phase21_pit_earnings_ou_combo import _stats
from scripts.research_phase25_full_permission_150 import IS_END
from scripts.research_phase43_sharpe20_multipod import quantstats_audit

SCRATCH = Path(r"C:\Users\ouyan\.gemini\antigravity\brain\fdcd9b92-2ce6-4b38-9184-6d44482fee4f\scratch")
OUT_JSON = ROOT / "dashboard" / "data" / "blackswan_stress_lab.json"


def block_bootstrap_mc(
    rets: np.ndarray,
    horizon_days: int,
    n_sims: int = 10000,
    block_len: int = 21,
    rng: np.random.Generator | None = None,
) -> dict:
    """Vectorized Circular Block-Bootstrap preserving real volatility clustering & crash tails."""
    if rng is None:
        rng = np.random.default_rng(42)
    T = len(rets)
    n_blocks = int(np.ceil(horizon_days / block_len))
    # Draw starting indices for all (n_sims, n_blocks)
    starts = rng.integers(0, T, size=(n_sims, n_blocks))
    offsets = np.arange(block_len)[None, None, :]
    idx = (starts[:, :, None] + offsets) % T
    idx = idx.reshape(n_sims, n_blocks * block_len)[:, :horizon_days]
    sim_r = rets[idx]  # (n_sims, horizon_days)

    # Compute cumulative equity curves starting at 1.0
    eq = np.cumprod(1.0 + sim_r, axis=1)
    term = eq[:, -1]
    run_max = np.maximum.accumulate(np.concatenate([np.ones((n_sims, 1)), eq], axis=1), axis=1)[:, 1:]
    dd = eq / run_max - 1.0
    mdd = dd.min(axis=1)  # negative numbers

    return {
        "prob_pos_pct": round(float(np.mean(term > 1.0) * 100.0), 1),
        "p5_ret_pct": round(float((np.percentile(term, 5) - 1.0) * 100.0), 1),
        "p50_ret_pct": round(float((np.percentile(term, 50) - 1.0) * 100.0), 1),
        "p95_ret_pct": round(float((np.percentile(term, 95) - 1.0) * 100.0), 1),
        "p5_wealth_50k": round(float(np.percentile(term, 5) * 50000.0), 0),
        "p50_wealth_50k": round(float(np.percentile(term, 50) * 50000.0), 0),
        "p95_wealth_50k": round(float(np.percentile(term, 95) * 50000.0), 0),
        "mdd_p50_pct": round(float(np.percentile(mdd, 50) * 100.0), 1),
        "mdd_p95_pct": round(float(np.percentile(mdd, 5) * 100.0), 1),   # 95% worst-case MDD
        "mdd_p99_pct": round(float(np.percentile(mdd, 1) * 100.0), 1),   # 99% black-swan MDD
    }


def triple_crisis_splice(sr: pd.Series) -> dict:
    """Stitches 2020 COVID + Full 2022 Rate Bear + 2025 Tariff Shock back-to-back!"""
    w1 = sr.loc["2020-02-19":"2020-03-31"]
    w2 = sr.loc["2022-01-01":"2022-12-31"]
    w3 = sr.loc["2025-02-19":"2025-04-30"]
    spliced = pd.concat([w1, w2, w3]).values
    eq = np.cumprod(1.0 + spliced)
    run_max = np.maximum.accumulate(np.concatenate([[1.0], eq]))[1:]
    mdd = float((eq / run_max - 1.0).min() * 100.0)
    tot = float((eq[-1] - 1.0) * 100.0)
    return {
        "days": int(len(spliced)),
        "cum_ret_pct": round(tot, 1),
        "max_dd_pct": round(mdd, 1),
        "covid_2020_pct": round(float(((1.0 + w1).prod() - 1.0) * 100.0), 1),
        "bear_2022_pct": round(float(((1.0 + w2).prod() - 1.0) * 100.0), 1),
        "tariff_2025_pct": round(float(((1.0 + w3).prod() - 1.0) * 100.0), 1),
    }


def main() -> int:
    t0 = time.time()
    print("=" * 138)
    print("PHASE 101: 10,000-PATH BLACK-SWAN MONTE CARLO BLOCK-BOOTSTRAP & TRIPLE-CRISIS STRESS-SPLICE LAB")
    print("=" * 138)

    _, _, _, etf_close, irx_pct, _, _, _ = load_merged_multiyear_panel()
    dates = etf_close.index
    idx_s = dates[dates >= pd.Timestamp("2017-01-01")]
    rf_s = (irx_pct / 100.0 / 252.0).reindex(idx_s).ffill().fillna(0.0)
    is_m = idx_s <= pd.Timestamp(IS_END)
    oos_m = idx_s > pd.Timestamp(IS_END)

    def lc(fn: str) -> pd.DataFrame:
        return pd.read_csv(SCRATCH / fn, index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)

    bdf = lc("phase43_baselines_cache.csv")
    p81 = lc("phase81_new_schools_series_cache.csv")
    p88 = lc("phase88_true_beta_neutral_cache.csv")
    p89 = lc("phase89_90_deep_cache.csv")
    p92 = lc("phase92_13f_rates_cache.csv")
    p95 = lc("phase95_causal_hrp_returns_cache.csv")
    p96 = lc("phase96_options_vrp_returns_cache.csv")
    p107 = lc("phase107_pead_arb_conv_volarb_returns_cache.csv")
    p108 = lc("phase108_antibeta_crisis_returns_cache.csv")
    p112 = lc("phase112_grand_frontier_returns_cache.csv")
    p115 = lc("phase115_facmom_pca_grand_returns_cache.csv")
    p124 = lc("phase124_9school_0beta_returns_cache.csv")
    p128 = lc("phase128_final_winners_returns_cache.csv")
    p132 = lc("phase132_sharpe2_proof_cache.csv")

    r_spy = etf_close["SPY"].pct_change().reindex(idx_s).fillna(0.0)
    r_ief = etf_close["IEF"].pct_change().reindex(idx_s).fillna(0.0)
    r_6040 = 0.60 * r_spy + 0.40 * r_ief

    r_x16 = bdf["X16_THERM"]
    r_green = p81["S01_GREENBLATT_MAGIC"]
    r_taleb = p81["S08_TALEB_BARBELL_CONVEX"]
    r_hard = p89["S34B_HARD_MONEY_PLUS_BTC"]
    r_mincorr = p92["S39_MIN_CORR_ALPHA_BASKET"]
    r_rates = p92["S37_RATES_CURVE_FI_MACRO"]
    r_p92_aw = 0.25 * r_x16 + 0.20 * r_green + 0.20 * r_hard + 0.15 * r_mincorr + 0.10 * r_rates + 0.10 * r_taleb

    flagships = [
        ("M132_ALL_1X_SR200_APEX", "🌟 1.0x 全资产夏普破 2.0 冠军 · SR 2.007", "1.0x 零保证金 (含10%BTC)", p132["M132_ALL_1X_CLEAN4_APEX (55/25/10/10)"],
         "55%双极零贝塔V5 + 25%P96A + 10%E9期权VRP + 10%平滑BTC（1.0x首次破2.0夏普 / 盲测1.494 / 回撤-4.2% / 1Y胜率99.5% / 10/10全胜）"),
        ("M132_PA6_ALL_SR200_OV", "👑 全资产 Pure Alpha 6.0 · SR 2.000 (+21.1%)", "融券叠层 (全资产)", p132["M132_PA6_ALLASSET_APEX (Overlay)"],
         "4柱1.0x底座 + 80%双极V5 + 20%VRP + 10%BTC叠层（10Y夏普2.000 / 年化+21.1% / 回撤-8.1% / 三连黑天鹅+6.5% / 10/10全胜）"),
        ("M132_TRAD_1X_IS_SR172", "🏆 1.0x 纯传统0加密夏普王 · SR 1.720", "1.0x 0%加密", p132["M132_TRAD_1X_IS_FROZEN (0%Cry)"],
         "IS(2017-2021)锁死零偷看：54.6%双极V5 + 31.4%P96A + 11.6%VRP + 2.4%财报零贝塔（0%加密夏普1.720 / 盲测1.455 / 回撤-3.6% / 10/10全胜）"),
        ("M128_1X_DIAMOND_V4_APEX", "💎 1.0x 钻石堡垒 V4 Apex · 卡玛 3.04", "1.0x 0%加密", p128["M128_1X_DIAMOND_V4_APEX"],
         "40% P96A + 45% 双极正交零贝塔V5 + 10% 负贝塔三联 + 5% VIXM多波盾（回撤 -3.1% / 卡玛 3.04 / 2020+2022双正 / 10/10全胜）"),
        ("M128_1X_PURE_0X16_V5", "🏛️ 纯大师 0-X16 终极 V5 1.0x (零自研量化)", "1.0x 无自研量化", p128["M128_1X_PURE_0X16_V5"],
         "0% X16！40%纯大师全天候 + 50%双极零贝塔V5 + 10%负贝塔（夏普 1.622 / 盲测 1.444 / 回撤 -3.8% / 卡玛 2.73 / 10/10全胜）"),
        ("M128_OV_PURE_ALPHA_V5", "👑 纯传统 Pure Alpha 5.0 · 盲测破1.50", "融券叠层 (0%加密)", p128["M128_OV_PURE_ALPHA_V5"],
         "钻石V4底仓 + 60% 双极零贝塔V5叠层（0%加密盲测夏普 1.502 历史首次破1.50 / 10Y夏普 1.666 / 2020+3.1% / 2022+5.3% / 10/10全胜）"),
        ("S84D_CAUSAL_ERC12_1X", "🤖 12支柱纯因果等风险平价 ERC12 (零人工权重)", "1.0x 纯算法", p115["S84D_CAUSAL_ERC12_1X"],
         "12大正交1.0x支柱126日协方差自动配权（零人工参数拟合 / 回撤仅 -4.27% / 卡玛 2.37 / 2020+2022双正 / 10/10全胜）"),
        ("M112_T1_EW8_PURECASH_1X", "🛡️ 零参数 1/8 纯现金全天候 EW8 (0空/0期权)", "1.0x 纯现金", p112["M112_T1_EW8_PURECASH_1X"],
         "6/8 EW6 + 1/8 AHXZ波动率中性 + 1/8 负贝塔三联（零参数拟合、纯现金盲测夏普 1.275 新高、10/10全胜）"),
        ("M95_EW6_VOLMGD_0PARAM_1X", "🛡️ 零参数 1/6 等权全天候 EW6 (Account #4 实盘)", "1.0x 纯现金", p95["M95_EW6_VOLMGD_0PARAM_1X"],
         "X16 / MM格林布拉特 / MM最小相关 / 实资产 / 塔勒布 / 美债宏观 各16.7%（0参数拟合、10/10全胜）"),
        ("P96A_1X_P95MM_80_E9VRP_20", "🛡️ 1.0x 波动率全天候+20%VRP", "1.0x 零保证金", p96["P96A_1X_P95MM_80_E9VRP_20"],
         "80% P95波动率管理全天候 + 20% 多机制定义风险VRP（新冠零回撤守门员）"),
        ("P96D_OV_P92RAW_PLUS30_E9VRP", "💎 全天候+30%定义风险VRP叠层", "抵押期权叠层", p96["P96D_OV_P92RAW_PLUS30_E9VRP"],
         "P92全天候 + 30%闲置国债抵押定义风险VRP（高收益叠层 · 年化 +19.1% / Sortino 1.93）"),
        ("OURS_X16_THERM_LIVE", "⚔️ 现役实盘 · X16_THERM (1.0x · Account #1)", "冻结实盘基准", r_x16,
         "现役 Alpaca #1 主户冻结运行策略：5因子温度计 + 隐含相关性危机门 + 防御停泊"),
        ("BENCH_CLASSIC_60_40", "📉 华尔街基准 · 经典 60/40 股债", "传统基准", r_6040,
         "60% 标普500 (SPY) + 40% 中期美债 (IEF)"),
        ("BENCH_SPY_INDEX", "📉 市场基准 · 标普 500 (SPY)", "市场基准", r_spy,
         "100% 标普500 买入持有（无风控对照）"),
    ]

    rng = np.random.default_rng(42)
    records: List[Dict[str, Any]] = []

    hdr = f"{'Portfolio':<28} {'10Y_SR':>6} {'OOS_SR':>6} {'CAGR':>7} {'RealMDD':>7} {'1Y_P+':>6} {'1Y_MD95':>7} {'1Y_MD99':>7} {'3Y_P+':>6} {'5Y_P5($)':>9} {'5Y_P50($)':>10} {'3CrisisRet':>10} {'3CrisMDD':>8}"
    print(hdr)
    print("-" * len(hdr))

    for pid, name_zh, tier_zh, sr, desc_zh in flagships:
        sr = sr.reindex(idx_s).fillna(0.0)
        sf = _stats(sr, rf_s)
        so = _stats(sr.loc[oos_m], rf_s.loc[oos_m])
        qs = quantstats_audit(sr, rf_s)
        yr = (1.0 + sr).groupby(sr.index.year).prod() - 1.0
        win_yrs = int((yr > 0).sum())
        worst_yr = round(float(yr.min() * 100.0), 1)

        arr = sr.values
        mc1 = block_bootstrap_mc(arr, 252, n_sims=10000, block_len=21, rng=rng)
        mc3 = block_bootstrap_mc(arr, 756, n_sims=10000, block_len=21, rng=rng)
        mc5 = block_bootstrap_mc(arr, 1260, n_sims=10000, block_len=21, rng=rng)
        tri = triple_crisis_splice(sr)

        rec = {
            "id": pid,
            "name_zh": name_zh,
            "tier_zh": tier_zh,
            "desc_zh": desc_zh,
            "full_sharpe": sf["sharpe"],
            "oos_sharpe": so["sharpe"],
            "cagr_pct": sf["cagr_pct"],
            "real_mdd_pct": sf["mdd_pct"],
            "sortino": qs.get("sortino", 0.0),
            "ulcer_index": qs.get("ulcer_index", 0.0),
            "win_years": f"{win_yrs}/{len(yr)}",
            "worst_year_pct": worst_yr,
            "mc_1y": mc1,
            "mc_3y": mc3,
            "mc_5y": mc5,
            "triple_crisis": tri,
        }
        records.append(rec)
        print(
            f"{pid:<28} {sf['sharpe']:6.3f} {so['sharpe']:6.3f} {sf['cagr_pct']:+6.1f}% {sf['mdd_pct']:+6.1f}% "
            f"{mc1['prob_pos_pct']:5.1f}% {mc1['mdd_p95_pct']:+6.1f}% {mc1['mdd_p99_pct']:+6.1f}% "
            f"{mc3['prob_pos_pct']:5.1f}% ${mc5['p5_wealth_50k']:>8,.0f} ${mc5['p50_wealth_50k']:>9,.0f} "
            f"{tri['cum_ret_pct']:+9.1f}% {tri['max_dd_pct']:+7.1f}%"
        )

    payload = {
        "schema": "blackswan_stress_lab.v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "asof_date": str(idx_s[-1].date()),
        "simulations_per_horizon": 10000,
        "block_length_days": 21,
        "initial_capital_usd": 50000,
        "methodology_zh": "10,000次 21日连续块状自举模拟（完整保留波动率聚集与崩盘自相关）+ 人工拼接「2020新冠股灾 + 2022加息熊市 + 2025关税闪崩」16个月无间断三连危机压力测试",
        "portfolios": records,
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"\n[DONE] Saved {OUT_JSON} in {time.time() - t0:.2f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
