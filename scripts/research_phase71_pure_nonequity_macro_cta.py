#!/usr/bin/env python3
"""Phase 71 Research: Pure Non-Equity Macro CTA (Commodities, Metals, Energy, Ags, Rates & G10 FX)
100% Real Liquid ETFs (ZERO Equity Exposure!), Strict T+1 Causal Lag, 20 bps Slippage + 75 bps Borrow on Shorts.

STRICTLY OFFLINE RESEARCH ONLY:
  - NEVER modifies frozen live X16_THERM or production CSV ledgers!
  - Tests whether a pure non-equity Macro CTA (zero SPY/QQQ/stock beta!) produces genuine positive OOS Sharpe
    and near-zero/negative correlation to US equities across IS (2017-2021) & Blind Holdout (2022-2026):
      1. P71_M1_COMM_METALS_LO       : Long-Only Vol-Scaled Trend across Precious/Industrial Metals, Energy & Ags (else SHY)
      2. P71_M2_RATES_REAL_CURVE_LO  : Long-Only Bidirectional Rates via TLT / IEF / TIP / TBF (zero short borrow!)
      3. P71_M3_G10_FX_TREND_LO      : Long-Only Vol-Scaled G10 FX Trend (UUP / FXE / FXY / FXF / FXA / FXC, else SHY)
      4. P71_M4_PURE_MACRO_CTA_LO    : 0-Short Pure Non-Equity Macro CTA (Commodities 45% + Rates 30% + G10 FX 25%)
      5. P71_M5_PURE_MACRO_CTA_BIDIR : Bidirectional Multi-Speed (20/60/120/250d) Macro CTA (20 bps + 75 bps borrow)
      6. P71_M6_INFLATION_CARRY_ROT  : Top-3 Momentum Rotation across Hard Assets + Rates + USD (monthly, 0 short)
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

SCRATCH = Path(r"C:\Users\ouyan\.gemini\antigravity\brain\fdcd9b92-2ce6-4b38-9184-6d44482fee4f\scratch")
DATA_DIR = ROOT / "dashboard" / "data"
ETF_CACHE = SCRATCH / "phase71_macro_cta_etfs_cache.csv"
SERIES_CACHE = SCRATCH / "phase71_macro_cta_cache.csv"
OUT_JSON = DATA_DIR / "phase71_pure_nonequity_macro_cta.json"
REPORT_MD = ROOT / "docs" / "PHASE71_PURE_NONEQUITY_MACRO_CTA_REPORT.md"

COMM_ASSETS = ["GLD", "SLV", "CPER", "DBB", "DBA", "PDBC", "USO", "WEAT", "CORN"]
RATE_ASSETS = ["TLT", "IEF", "TIP", "TBF"]
FX_ASSETS = ["UUP", "FXE", "FXY", "FXF", "FXA", "FXC"]
ALL_BIDIR = ["GLD", "SLV", "CPER", "DBB", "DBA", "PDBC", "USO", "TLT", "IEF", "TIP", "UUP", "FXE", "FXY", "FXF"]


def _multispeed_trend_signal(px: pd.DataFrame) -> pd.DataFrame:
    """Man-AHL / Moskowitz-Ooi-Pedersen multi-horizon (20/60/120/250d) trend score in [-1, +1]."""
    r = px.pct_change()
    vol = r.rolling(60, min_periods=30).std() * math.sqrt(252.0)
    vol = vol.clip(lower=0.04)
    sigs = []
    for h in (21, 63, 126, 252):
        mom = px / px.shift(h) - 1.0
        # Volatility-scaled z-signal squashed smoothly via tanh
        z = mom / (vol * math.sqrt(h / 252.0))
        sigs.append(np.tanh(z))
    return sum(sigs) / len(sigs)


def sim_macro_cta(
    px: pd.DataFrame,
    assets: List[str],
    rf_d: pd.Series,
    idx_out: pd.DatetimeIndex,
    bidirectional: bool = False,
    rebal_days: int = 5,
    tc_bps: float = 20.0,
    borrow_ann: float = 0.0075,
) -> pd.Series:
    sub = px[assets].ffill()
    rets = sub.pct_change().fillna(0.0)
    sig = _multispeed_trend_signal(sub)
    vol = rets.rolling(60, min_periods=30).std() * math.sqrt(252.0)
    vol = vol.clip(lower=0.05)

    # Risk-parity raw weights: signal / vol, capped at gross <= 1.0
    raw_w = sig / vol
    if not bidirectional:
        # Long-only: require positive trend > +0.10 to enter (avoids noise whipsaw!)
        raw_w = raw_w.where(sig > 0.10, 0.0)
    else:
        raw_w = raw_w.where(sig.abs() > 0.15, 0.0)

    # Normalize so sum(|w|) <= 1.0 (zero leverage!), idle cash earns ^IRX
    gross = raw_w.abs().sum(axis=1)
    # Also cap single-asset weight at 0.35
    scale = np.minimum(1.0, 1.0 / gross.replace(0.0, np.nan)).fillna(0.0)
    w_daily = raw_w.mul(scale, axis=0).clip(-0.35, 0.35)
    # Re-normalize if clipping left room or exceeded 1.0
    g2 = w_daily.abs().sum(axis=1)
    w_daily = w_daily.mul(np.minimum(1.0, 1.0 / g2.replace(0.0, np.nan)).fillna(0.0), axis=0)

    # Rebalance only every `rebal_days` (reduces turnover!) and apply strict T+1 lag
    mask_reb = np.broadcast_to((np.arange(len(w_daily)) % rebal_days == 0)[:, None], w_daily.shape)
    w_reb = w_daily.where(mask_reb).ffill().fillna(0.0)
    w_lag = w_reb.shift(1).fillna(0.0)

    turn = w_lag.diff().abs().sum(axis=1).fillna(0.0)
    tc = turn * (tc_bps / 10000.0)
    rf_al = rf_d.reindex(sub.index).ffill().fillna(0.03 / 252.0)

    long_g = w_lag.clip(lower=0.0).sum(axis=1)
    short_g = (-w_lag.clip(upper=0.0)).sum(axis=1)
    cash_w = (1.0 - long_g).clip(lower=0.0)
    rebate = short_g * (rf_al - 0.0050 / 252.0).clip(lower=0.0)
    borrow = short_g * (borrow_ann / 252.0)

    pnl = (w_lag * rets).sum(axis=1) + cash_w * rf_al + rebate - borrow - tc
    return pnl.reindex(idx_out).fillna(0.0)


def sim_top3_hard_rotation(px: pd.DataFrame, rf_d: pd.Series, idx_out: pd.DatetimeIndex) -> pd.Series:
    """Monthly 0-short Top-3 Momentum Rotation across Hard Assets + Rates + USD (strict T+1 lag, 20 bps)."""
    pool = ["GLD", "SLV", "CPER", "DBA", "PDBC", "USO", "TLT", "TIP", "TBF", "UUP", "FXF"]
    sub = px[pool].ffill()
    rets = sub.pct_change().fillna(0.0)
    # Composite 3M + 6M risk-adjusted momentum
    vol = (rets.rolling(60, min_periods=30).std() * math.sqrt(252.0)).clip(lower=0.05)
    mom = 0.5 * (sub / sub.shift(63) - 1.0) / (vol * math.sqrt(63 / 252)) + 0.5 * (sub / sub.shift(126) - 1.0) / (vol * math.sqrt(126 / 252))
    sma100 = sub.rolling(100, min_periods=60).mean()

    w_df = pd.DataFrame(0.0, index=sub.index, columns=pool)
    for i in range(130, len(sub), 21):
        row_m = mom.iloc[i]
        above = sub.iloc[i] > sma100.iloc[i]
        ok = row_m[above & (row_m > 0.15)].dropna().sort_values(ascending=False)
        picks = list(ok.index[:3])
        if picks:
            iv = 1.0 / vol.iloc[i][picks]
            iv = iv / iv.sum()
            for p_tk, wt in iv.items():
                w_df.iloc[i, w_df.columns.get_loc(p_tk)] = float(wt)
    # Forward fill between 21-day rebalances
    reb_mask = np.zeros(len(sub), dtype=bool)
    reb_mask[130::21] = True
    w_reb = w_df.where(np.broadcast_to(reb_mask[:, None], w_df.shape)).ffill().fillna(0.0)
    w_lag = w_reb.shift(1).fillna(0.0)
    turn = w_lag.diff().abs().sum(axis=1).fillna(0.0)
    rf_al = rf_d.reindex(sub.index).ffill().fillna(0.03 / 252.0)
    cash_w = (1.0 - w_lag.sum(axis=1)).clip(lower=0.0)
    pnl = (w_lag * rets).sum(axis=1) + cash_w * rf_al - turn * (20.0 / 10000.0)
    return pnl.reindex(idx_out).fillna(0.0)


def main() -> int:
    t0 = time.time()
    print("=" * 116)
    print("PHASE 71: PURE NON-EQUITY MACRO CTA (COMMODITIES / METALS / ENERGY / AGS / RATES / G10 FX · 0% STOCKS!)")
    print("=" * 116)

    _, _, _, etf_close, irx_pct, _, _, _ = load_merged_multiyear_panel()
    px = pd.read_csv(ETF_CACHE, index_col=0, parse_dates=True).sort_index()
    bdf = pd.read_csv(SCRATCH / "phase43_baselines_cache.csv", index_col=0, parse_dates=True)
    p49 = pd.read_csv(SCRATCH / "phase49_engine_series_cache.csv", index_col=0, parse_dates=True)
    idx_out = bdf.index

    rf_d = (irx_pct.reindex(px.index).ffill().fillna(3.0) / 100.0) / 252.0
    rf_s = rf_d.reindex(idx_out).ffill().fillna(0.03 / 252.0)
    is_cut = pd.Timestamp(IS_END)
    is_m, oos_m = idx_out <= is_cut, idx_out > is_cut

    r_m1 = sim_macro_cta(px, COMM_ASSETS, rf_d, idx_out, bidirectional=False, rebal_days=5)
    r_m2 = sim_macro_cta(px, RATE_ASSETS, rf_d, idx_out, bidirectional=False, rebal_days=5)
    r_m3 = sim_macro_cta(px, FX_ASSETS, rf_d, idx_out, bidirectional=False, rebal_days=5)
    r_m4 = 0.45 * r_m1 + 0.30 * r_m2 + 0.25 * r_m3
    r_m5 = sim_macro_cta(px, ALL_BIDIR, rf_d, idx_out, bidirectional=True, rebal_days=5)
    r_m6 = sim_top3_hard_rotation(px, rf_d, idx_out)

    series_map = {
        "REF_E10_HARD_MONEY_P49": p49["E10_HARD_MONEY_SUPERTREND"].reindex(idx_out).fillna(0.0),
        "P71_M1_COMM_METALS_LO": r_m1,
        "P71_M2_RATES_CURVE_LO": r_m2,
        "P71_M3_G10_FX_TREND_LO": r_m3,
        "P71_M4_PURE_MACRO_CTA_LO": r_m4,
        "P71_M5_MACRO_CTA_BIDIR": r_m5,
        "P71_M6_HARD_TOP3_ROT_LO": r_m6,
    }
    pd.DataFrame(series_map).to_csv(SERIES_CACHE)

    x16 = bdf["X16_THERM"].reindex(idx_out).fillna(0.0)
    meta = {
        "REF_E10_HARD_MONEY_P49": ("基准 · Phase 49 硬通货趋势王 (2022 +19.9%)", True),
        "P71_M1_COMM_METALS_LO": ("零股票纯商品 · 贵金属/铜/基本金属/农产品/能源多周期趋势 (0做空)", False),
        "P71_M2_RATES_CURVE_LO": ("零股票纯利率 · TLT/IEF/TIP/TBF 双向美债期限趋势 (0融券)", False),
        "P71_M3_G10_FX_TREND_LO": ("零股票纯外汇 · 美元/欧元/日元/瑞郎/澳元/加元 G10 趋势 (0做空)", False),
        "P71_M4_PURE_MACRO_CTA_LO": ("纯非股宏观CTA (0做空) · 商品45% + 利率30% + G10外汇25%", False),
        "P71_M5_MACRO_CTA_BIDIR": ("纯非股双向宏观CTA · 14大商品/利率/外汇多空趋势 (实扣75bps融券)", False),
        "P71_M6_HARD_TOP3_ROT_LO": ("零做空硬资产轮动 · 商品+美债+美元 Top-3 月频动量轮动", False),
    }

    tracks: List[Dict[str, Any]] = []
    print(f"\n{'Phase 71 Macro CTA ID':<27} {'IS_SR':>6} {'OOS_SR':>6} {'10Y_SR':>6} {'10Y_CAGR':>8} {'OOS_CAGR':>8} {'MDD':>7} {'2022':>7} {'CorrX16':>7} {'DSR71':>6}")
    print("-" * 108)
    for sid, sr in series_map.items():
        si, so, sf = _stats(sr.loc[is_m], rf_s), _stats(sr.loc[oos_m], rf_s), _stats(sr, rf_s)
        qs = quantstats_audit(sr, rf_s)
        b22 = round(float(((1.0 + sr.loc["2022-01-01":"2022-12-31"]).prod() - 1.0) * 100.0), 2)
        corr_x16 = round(float(sr.loc[oos_m].corr(x16.loc[oos_m])), 3)
        dsr71 = deflated_sharpe_ratio(sr, rf_s, n_trials=71)
        nm_zh, is_bm = meta[sid]
        tracks.append({
            "id": sid, "name_zh": nm_zh, "is_benchmark": is_bm,
            "corr_x16_oos": corr_x16,
            "is_2017_2021": si, "oos_2022_2026": so, "full_2017_2026": sf,
            "stress_2022_pct": b22, "sortino": qs.get("sortino", 0.0),
            "cvar95_month_pct": qs.get("cvar95_month_pct", 0.0), "dsr_71": dsr71,
        })
        print(
            f"{sid:<27} {si['sharpe']:>6.3f} {so['sharpe']:>6.3f} {sf['sharpe']:>6.3f} "
            f"{sf['cagr_pct']:>+7.1f}% {so['cagr_pct']:>+7.1f}% {sf['mdd_pct']:>6.1f}% "
            f"{b22:>+6.1f}% {corr_x16:>+7.3f} {dsr71:>6.3f}"
        )

    payload = {
        "schema": "phase71_pure_nonequity_macro_cta.v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "elapsed_sec": round(time.time() - t0, 2),
        "n_etfs": len(px.columns),
        "universe_desc": "22 Pure Non-Equity Real ETFs (Commodities/Metals/Energy/Ags + Rates + G10 FX, 0% stocks)",
        "tracks": tracks,
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    md = [
        "# Phase 71 · 纯非股票宏观趋势 CTA（22 只真实商品/金属/能源/农产品/美债利率/G10 外汇 ETF，0% 股票敞口）",
        "",
        "- **严格实盘口径**：零股票敞口、严格 `T+1` 因果执行、`20 bps` 滑点（双向版实扣 `75 bps/年` 融券费），单资产权重封顶 `35%`，总名义 `<= 1.0x`。",
        "",
        "| 策略 ID | IS / 盲测夏普 | 10Y 夏普 | 10Y / 盲测年化 | 最大回撤 | 2022 熊市 | 与 X16 相关性 | DSR(71) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for t in tracks:
        md.append(
            f"| `{t['id']}` | {t['is_2017_2021']['sharpe']:.3f} / **{t['oos_2022_2026']['sharpe']:.3f}** | "
            f"**{t['full_2017_2026']['sharpe']:.3f}** | {t['full_2017_2026']['cagr_pct']:+.1f}% / {t['oos_2022_2026']['cagr_pct']:+.1f}% | "
            f"{t['full_2017_2026']['mdd_pct']:.1f}% | {t['stress_2022_pct']:+.1f}% | {t['corr_x16_oos']:+.2f} | {t['dsr_71']:.3f} |"
        )
    REPORT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"\n[DONE] Phase 71 saved -> {OUT_JSON} & {REPORT_MD} ({payload['elapsed_sec']}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
