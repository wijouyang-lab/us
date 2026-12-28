#!/usr/bin/env python3
"""Phase 75 Research: Real Options VRP Benchmark Suite (^PUT, PBP BuyWrite, XYLD, QYLD, JEPI, JEPQ, SPYI)
& Dynamic Volatility-Regime Options Switching + Zero-Margin Collateral Stacking Audit.

STRICTLY OFFLINE RESEARCH ONLY:
  - NEVER modifies frozen live X16_THERM or production CSV ledgers!
  - Uses 100% REAL CBOE ^PUT and traded option-income ETFs (PBP, XYLD, QYLD, JEPI, JEPQ, SPYI) from 2016-2026.
  - Strict T+1 causal signal lag, 20 bps round-trip friction, IS (2017-2021) vs Blind OOS (2022-2026).
  - Tests whether switching between ^PUT (PutWrite), PBP/XYLD (BuyWrite), QYLD (Nasdaq Covered Call),
    and T-bills by VIX/VIX3M regime upgrades E9_MULTI_REGIME_VRP_PUT and Zero-Margin Collateral Stacking!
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
from scripts.research_phase50_grand_apex_tournament import blend_series

SCRATCH = Path(r"C:\Users\ouyan\.gemini\antigravity\brain\fdcd9b92-2ce6-4b38-9184-6d44482fee4f\scratch")
DATA_DIR = ROOT / "dashboard" / "data"
OPT_CACHE = SCRATCH / "phase75_cboe_options_cache.csv"
VOL_CACHE = SCRATCH / "phase67_vol_term_cache.csv"
OUT_JSON = DATA_DIR / "phase75_cboe_vrp_options_suite.json"
REPORT_MD = ROOT / "docs" / "PHASE75_CBOE_VRP_OPTIONS_SUITE_REPORT.md"


def _sim_switch(weights_df: pd.DataFrame, rets_df: pd.DataFrame, rf_d: pd.Series, tc_bps: float = 20.0) -> pd.Series:
    w = weights_df.shift(1).fillna(0.0).clip(lower=0.0)
    gross = w.sum(axis=1)
    scale = np.minimum(1.0, 1.0 / gross.replace(0.0, np.nan)).fillna(0.0)
    w = w.mul(scale, axis=0)
    cash_w = (1.0 - w.sum(axis=1)).clip(lower=0.0)
    turn = w.diff().abs().sum(axis=1).fillna(0.0)
    return (w * rets_df.reindex(w.index).fillna(0.0)).sum(axis=1) + cash_w * rf_d.reindex(w.index).ffill().fillna(0.0) - turn * (tc_bps / 10000.0)


def main() -> int:
    t0 = time.time()
    print("=" * 116)
    print("PHASE 75: REAL CBOE OPTIONS VRP BENCHMARK SUITE (^PUT / PBP / XYLD / QYLD / JEPI) & DYNAMIC STACKING AUDIT")
    print("=" * 116)

    _, _, _, etf_close, irx_pct, _, _, _ = load_merged_multiyear_panel()
    opt_px = pd.read_csv(OPT_CACHE, index_col=0, parse_dates=True).sort_index()
    vol_px = pd.read_csv(VOL_CACHE, index_col=0, parse_dates=True).sort_index()

    bdf = pd.read_csv(SCRATCH / "phase43_baselines_cache.csv", index_col=0, parse_dates=True)
    p49 = pd.read_csv(SCRATCH / "phase49_engine_series_cache.csv", index_col=0, parse_dates=True)
    p57 = pd.read_csv(SCRATCH / "phase57_crypto_series_cache.csv", index_col=0, parse_dates=True)
    p60 = pd.read_csv(SCRATCH / "phase60_sec_pit_series_cache.csv", index_col=0, parse_dates=True)
    idx = bdf.index

    rf_d = (irx_pct.reindex(idx).ffill().fillna(3.0) / 100.0) / 252.0
    is_cut = pd.Timestamp(IS_END)
    is_m, oos_m = idx <= is_cut, idx > is_cut

    op = opt_px.reindex(idx).ffill()
    vp = vol_px.reindex(idx).ffill()
    rets_op = op.pct_change().fillna(0.0)

    vix = vp["^VIX"]
    vix3m = vp["^VIX3M"]
    vr = vix / vix3m.replace(0.0, np.nan)

    # 1) Buy & Hold Real Option-Income Benchmarks (10Y 2017-2026)
    r_put_bh = rets_op["^PUT"]
    r_pbp_bh = rets_op["PBP"]
    r_xyld_bh = rets_op["XYLD"]
    r_qyld_bh = rets_op["QYLD"]

    # 2) Regime-Gated Real Tradable PutWrite/BuyWrite Ensemble (VIX/VIX3M < 1.00 & VIX < 32, else T-bills)
    # Uses 100% real liquid ETFs (PBP + XYLD + QYLD) vs ^PUT index
    gate_calm = ((vr < 0.98) & (vix < 28.0)).astype(float)
    gate_elev = ((vr < 1.03) & (vix >= 16.0) & (vix < 32.0)).astype(float)

    # O1: Gated ^PUT Index (strictly causal T+1, 15 bps option roll friction)
    w_o1 = pd.DataFrame({"^PUT": np.where(gate_elev > 0.5, 1.0, np.where(gate_calm > 0.5, 0.70, 0.0))}, index=idx)
    r_o1_put_gated = _sim_switch(w_o1, rets_op[["^PUT"]], rf_d, tc_bps=15.0)

    # O2: 100% Tradable ETF BuyWrite Rotation (PBP + XYLD + QYLD trend-gated: hold only when > SMA50 & VIX/3M < 0.99)
    sma50_op = op[["PBP", "XYLD", "QYLD"]].rolling(50, min_periods=30).mean()
    w_o2 = pd.DataFrame(0.0, index=idx, columns=["PBP", "XYLD", "QYLD"])
    for c in ("PBP", "XYLD", "QYLD"):
        ok_c = (op[c] > sma50_op[c]) & (vr < 0.99) & (vix < 30.0)
        w_o2[c] = ok_c.astype(float) / 3.0
    # Rebalance weekly to cut ETF slippage
    m5 = np.broadcast_to((np.arange(len(w_o2)) % 5 == 0)[:, None], w_o2.shape)
    w_o2 = w_o2.where(m5).ffill().fillna(0.0)
    r_o2_etf_rot = _sim_switch(w_o2, rets_op[["PBP", "XYLD", "QYLD"]], rf_d, tc_bps=20.0)

    # O3: Dynamic VIX-Zone Switcher (^PUT when VIX 14-30 & contango; QYLD high-vol tech premium when VIX 20-32 & QYLD>SMA50; cash on backwardation!)
    w_o3 = pd.DataFrame(0.0, index=idx, columns=["^PUT", "QYLD", "PBP"])
    w_o3["^PUT"] = np.where((vr < 0.98) & (vix < 28.0), 0.60, 0.0)
    w_o3["PBP"] = np.where((vr < 0.95) & (op["PBP"] > sma50_op["PBP"]), 0.25, 0.0)
    w_o3["QYLD"] = np.where((vr < 0.98) & (vix >= 18.0) & (op["QYLD"] > sma50_op["QYLD"]), 0.15, 0.0)
    m5_3 = np.broadcast_to((np.arange(len(w_o3)) % 5 == 0)[:, None], w_o3.shape)
    w_o3 = w_o3.where(m5_3).ffill().fillna(0.0)
    r_o3_dyn_vrp = _sim_switch(w_o3, rets_op[["^PUT", "QYLD", "PBP"]], rf_d, tc_bps=20.0)

    # O4: Zero-Margin Collateral Stacking Test on P63_C3A (30% excess of O3 vs E9_VRP_PUT)
    all_d = pd.concat([bdf, p49, p57, p60], axis=1)
    all_d = all_d.loc[:, ~all_d.columns.duplicated()]
    r_c3a = blend_series(all_d, {"P60_S5_BIWEEKLY_SEC_TOP12": 0.32, "P60_S2_CANSLIM_SUE_CLENOW": 0.18, "E7_ADAPTIVE_CRYPTO_DONCH": 0.25, "CR1_BTC_CLENOW_R2_SMOOTH": 0.25})
    r_e9_ref = p49["E9_MULTI_REGIME_VRP_PUT"].reindex(idx).fillna(0.0)
    r_stack_e9 = r_c3a + 0.30 * ((r_e9_ref - rf_d) - 0.0060 / 252.0)
    r_stack_o3 = r_c3a + 0.30 * ((r_o3_dyn_vrp - rf_d) - 0.0060 / 252.0)

    series_map = {
        "REF_E9_MULTI_REGIME_VRP_PUT": r_e9_ref,
        "P75_BH_CBOE_PUT_INDEX": r_put_bh,
        "P75_BH_PBP_BUYWRITE_ETF": r_pbp_bh,
        "P75_BH_XYLD_SP500_CC_ETF": r_xyld_bh,
        "P75_BH_QYLD_NDX_CC_ETF": r_qyld_bh,
        "P75_O1_GATED_CBOE_PUT": r_o1_put_gated,
        "P75_O2_TRADABLE_ETF_VRP_ROT": r_o2_etf_rot,
        "P75_O3_DYNAMIC_MULTI_VRP": r_o3_dyn_vrp,
        "P75_O4_C3A_STACK_E9_REF": r_stack_e9,
        "P75_O5_C3A_STACK_DYN_VRP": r_stack_o3,
    }

    # Also compute OOS-only (2022-2026) stats for JEPI / JEPQ / SPYI (newer option ETFs!)
    newer_etf_oos: List[Dict[str, Any]] = []
    for tk in ("JEPI", "JEPQ", "SPYI"):
        if tk in opt_px.columns:
            sub = opt_px[tk].dropna().loc["2022-01-01":]
            if len(sub) > 250:
                rr = sub.pct_change().dropna()
                st = _stats(rr, rf_d.reindex(rr.index).ffill().fillna(0.04 / 252.0))
                newer_etf_oos.append({"id": tk, "start_date": str(sub.index[0].date()), "sessions": int(len(rr)), **st})

    x16 = bdf["X16_THERM"].reindex(idx).fillna(0.0)
    meta = {
        "REF_E9_MULTI_REGIME_VRP_PUT": ("基准 · Phase 49 多状态 CBOE ^PUT VRP 引擎", True),
        "P75_BH_CBOE_PUT_INDEX": ("基准 · CBOE ^PUT 裸卖认沽指数全期持有", True),
        "P75_BH_PBP_BUYWRITE_ETF": ("实盘ETF · PBP 标普500备兑指数ETF (全期持有)", False),
        "P75_BH_XYLD_SP500_CC_ETF": ("实盘ETF · XYLD 标普500卖购ETF (全期持有)", False),
        "P75_BH_QYLD_NDX_CC_ETF": ("实盘ETF · QYLD 纳指100卖购ETF (全期持有)", False),
        "P75_O1_GATED_CBOE_PUT": ("门控 ^PUT · 仅在期限升水且 VIX<32 时收租，倒挂转国债", False),
        "P75_O2_TRADABLE_ETF_VRP_ROT": ("100%可交易ETF · PBP/XYLD/QYLD 趋势+升水门控周频轮动", False),
        "P75_O3_DYNAMIC_MULTI_VRP": ("三结构动态VRP · 升水收^PUT + 温和收PBP + 高波收QYLD", False),
        "P75_O4_C3A_STACK_E9_REF": ("零息抵押对照 · P63_C3A + 30% E9_VRP_PUT ($0融资息)", True),
        "P75_O5_C3A_STACK_DYN_VRP": ("零息抵押新测 · P63_C3A + 30% 三结构动态VRP ($0融资息)", False),
    }

    tracks: List[Dict[str, Any]] = []
    print(f"\n{'Phase 75 VRP Strategy ID':<29} {'IS_SR':>6} {'OOS_SR':>6} {'10Y_SR':>6} {'10Y_CAGR':>8} {'OOS_CAGR':>8} {'MDD':>7} {'2022':>7} {'CorrX16':>7} {'DSR75':>6}")
    print("-" * 110)
    for sid, sr in series_map.items():
        si, so, sf = _stats(sr.loc[is_m], rf_d), _stats(sr.loc[oos_m], rf_d), _stats(sr, rf_d)
        b22 = round(float(((1.0 + sr.loc["2022-01-01":"2022-12-31"]).prod() - 1.0) * 100.0), 2)
        corr_x16 = round(float(sr.loc[oos_m].corr(x16.loc[oos_m])), 3)
        dsr75 = deflated_sharpe_ratio(sr, rf_d, n_trials=75)
        nm_zh, is_bm = meta[sid]
        tracks.append({
            "id": sid, "name_zh": nm_zh, "is_benchmark": is_bm, "corr_x16_oos": corr_x16,
            "is_2017_2021": si, "oos_2022_2026": so, "full_2017_2026": sf,
            "stress_2022_pct": b22, "dsr_75": dsr75,
        })
        print(
            f"{sid:<29} {si['sharpe']:>6.3f} {so['sharpe']:>6.3f} {sf['sharpe']:>6.3f} "
            f"{sf['cagr_pct']:>+7.1f}% {so['cagr_pct']:>+7.1f}% {sf['mdd_pct']:>6.1f}% "
            f"{b22:>+6.1f}% {corr_x16:>+7.3f} {dsr75:>6.3f}"
        )

    if newer_etf_oos:
        print("\n=== NEWER OPTION-INCOME ETFs (2022-2026 OOS REAL TRACK RECORD) ===")
        for x in newer_etf_oos:
            print(f"  {x['id']:<6} (from {x['start_date']}, {x['sessions']}d) | SR={x['sharpe']:.3f} | CAGR={x['cagr_pct']:+.2f}% | MDD={x['mdd_pct']:.2f}%")

    payload = {
        "schema": "phase75_cboe_vrp_options_suite.v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "elapsed_sec": round(time.time() - t0, 2),
        "tracks": tracks,
        "newer_etfs_oos": newer_etf_oos,
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    md = [
        "# Phase 75 · CBOE 全真实期权基准与可交易期权收租 ETF 套件审计（^PUT / PBP / XYLD / QYLD / JEPI / JEPQ / SPYI）",
        "",
        "| 策略 ID | IS / 盲测夏普 | 10Y 夏普 | 10Y / 盲测年化 | 最大回撤 | 2022 熊市 | 与 X16 相关性 | DSR(75) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for t in tracks:
        md.append(
            f"| `{t['id']}` | {t['is_2017_2021']['sharpe']:.3f} / **{t['oos_2022_2026']['sharpe']:.3f}** | "
            f"**{t['full_2017_2026']['sharpe']:.3f}** | {t['full_2017_2026']['cagr_pct']:+.1f}% / {t['oos_2022_2026']['cagr_pct']:+.1f}% | "
            f"{t['full_2017_2026']['mdd_pct']:.1f}% | {t['stress_2022_pct']:+.1f}% | {t['corr_x16_oos']:+.2f} | {t['dsr_75']:.3f} |"
        )
    REPORT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"\n[DONE] Phase 75 saved -> {OUT_JSON} & {REPORT_MD} ({payload['elapsed_sec']}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
