#!/usr/bin/env python3
"""Phase 46 Research: IBKR Institutional Low-Friction (< 5 bps MIDPRICE/TWAP) Alpha Unlock Frontier.

STRICTLY OFFLINE RESEARCH ONLY:
  - NEVER modifies frozen 1.0x X16_THERM or production US-50000-001 ledgers!
  - 100% REAL 10-YEAR OHLC PRICES (2017-01-03 .. 2026-12-24, Yahoo Finance adjusted Open/High/Low/Close).
  - Tests 4 high-turnover institutional short-term alpha engines across the EXACT IBKR Execution Cost Ladder:
      * 2 bps round-trip  : Passive Limit / IBKR MIDPRICE / Maker-Rebate on ultra-liquid ETFs (SPY/QQQ/SPDR)
      * 5 bps round-trip  : IBKR Smart / 10:30 ET TWAP institutional execution
      * 10 bps round-trip : Conservative liquid ETF market/limit blend
      * 20 bps round-trip : Retail market-order open baseline
  - SINGLE-SHOT LOCKED HOLDOUT: IS (2017-2021) vs Blind Holdout (2022-2026).
    All admission gates & fusion weights are locked STRICTLY on IS (2017-2021)!

4 Brand-New Institutional Low-Friction Engines:
  LF1_IBS_LIMIT_ETF      : Passive-Limit IBS (<0.18) + RSI(2) (<15) mean-reversion on 14 ultra-liquid US ETFs (1.0x LO)
  LF2_GAP_FADE_INTRADAY  : Real Open-to-Close Opening Gap Fade (-0.6%..-2.5% overnight dip in uptrend -> buy Open, sell Close!)
  LF3_SECTOR_2D_OU_LS    : 9-Sector SPDR Cross-Sectional 2-Day Market-Neutral Mean-Reversion (Long Bottom-2 / Short Top-2, 1.0x L/S)
  LF4_OVERNIGHT_DRIFT_LO : Lou-Polk-Skouras (2019 JFE) Regime-Gated Overnight-Only Premium (Close_{t-1} -> Open_t in SPY/QQQ/GLD)
"""
from __future__ import annotations

import json
import math
import sys
import time
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore", category=RuntimeWarning)

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.build_strategy_history_tearsheets import load_merged_multiyear_panel
from scripts.research_phase21_pit_earnings_ou_combo import _stats
from scripts.research_phase25_full_permission_150 import IS_END, OOS_START
from scripts.research_phase43_sharpe20_multipod import (
    _rsi2,
    _sim_long_only_cash_rf,
    load_ohlc_panel,
    quantstats_audit,
)

SCRATCH = Path(r"C:\Users\ouyan\.gemini\antigravity\brain\fdcd9b92-2ce6-4b38-9184-6d44482fee4f\scratch")
DATA_DIR = ROOT / "dashboard" / "data"
OUT_JSON = DATA_DIR / "phase46_ibkr_low_friction_alpha.json"
REPORT_MD = ROOT / "docs" / "PHASE46_IBKR_LOW_FRICTION_ALPHA_REPORT.md"


def sim_lf1_ibs_limit(
    ohlc: Dict[str, pd.DataFrame], irx_pct: pd.Series, start_idx: int, rt_bps: float
) -> Tuple[pd.Series, Dict[str, Any]]:
    univ = [t for t in ["SPY", "QQQ", "IWM", "DIA", "XLK", "XLF", "XLE", "XLV", "XLI", "XLY", "XLP", "XLU", "XLB", "GLD"]
            if t in ohlc["Close"].columns]
    C = ohlc["Close"][univ].to_numpy(dtype=float)
    H = ohlc["High"][univ].to_numpy(dtype=float)
    L = ohlc["Low"][univ].to_numpy(dtype=float)
    n_tot, n_a = C.shape
    ibs = (C - L) / np.maximum(H - L, 1e-6)
    rsi2 = _rsi2(C)
    sma200 = pd.DataFrame(C).rolling(200, min_periods=180).mean().to_numpy(dtype=float)
    rv20 = pd.DataFrame(C).pct_change().rolling(20).std().to_numpy(dtype=float) * math.sqrt(252.0)

    held: Dict[int, int] = {}
    w_by_day: Dict[int, Dict[str, float]] = {}
    for t in range(max(205, start_idx - 1), n_tot - 1):
        for j in list(held.keys()):
            held[j] += 1
            if (np.isfinite(C[t, j]) and np.isfinite(H[t - 1, j]) and C[t, j] > H[t - 1, j]) or (ibs[t, j] > 0.70) or (held[j] >= 4):
                del held[j]
        cands = []
        for j in range(n_a):
            if j in held:
                continue
            if np.isfinite(C[t, j]) and np.isfinite(sma200[t, j]) and C[t, j] > sma200[t, j]:
                if np.isfinite(ibs[t, j]) and np.isfinite(rsi2[t, j]) and ibs[t, j] < 0.18 and rsi2[t, j] < 16.0:
                    cands.append((ibs[t, j] + rsi2[t, j] / 100.0, j))
        cands.sort(key=lambda x: x[0])
        for _, j in cands:
            if len(held) < 4:
                held[j] = 0
        if held:
            inv_v = {j: 1.0 / max(0.08, float(rv20[t, j]) if np.isfinite(rv20[t, j]) else 0.18) for j in held}
            tot_iv = sum(inv_v.values())
            w_by_day[t] = {univ[j]: min(0.245, 0.98 * (inv_v[j] / tot_iv)) for j in held}
        else:
            w_by_day[t] = {}
    return _sim_long_only_cash_rf(ohlc["Close"][univ], irx_pct, w_by_day, start_idx, slippage_bps=rt_bps)


def sim_lf2_gap_fade_intraday(
    ohlc: Dict[str, pd.DataFrame], irx_pct: pd.Series, start_idx: int, rt_bps: float
) -> Tuple[pd.Series, Dict[str, Any]]:
    """Pure Intraday Opening Gap Fade: observe Open_t vs Close_{t-1} AT THE OPEN -> buy Open_t, sell Close_t (zero overnight risk!)."""
    univ = ["SPY", "QQQ", "IWM", "DIA"]
    O = ohlc["Open"][univ].to_numpy(dtype=float)
    C = ohlc["Close"][univ].to_numpy(dtype=float)
    vix = ohlc["Close"]["^VIX"].to_numpy(dtype=float)
    dates = ohlc["Close"].index
    sma200 = pd.DataFrame(C).rolling(200, min_periods=180).mean().to_numpy(dtype=float)
    rf_arr = irx_pct.reindex(dates).ffill().fillna(3.0).to_numpy(dtype=float) / 100.0

    rets, sim_d = [], []
    n_trades = 0
    for t in range(start_idx, len(dates)):
        # STRICTLY CAUSAL: SMA200 & VIX from t-1 close; gap observed at t Open; return = Close_t / Open_t - 1!
        vx_prev = float(vix[t - 1]) if np.isfinite(vix[t - 1]) else 18.0
        active = []
        if vx_prev < 28.0:
            for j in range(len(univ)):
                c_prev = C[t - 1, j]
                o_now = O[t, j]
                c_now = C[t, j]
                s200 = sma200[t - 1, j]
                if np.isfinite(c_prev) and np.isfinite(o_now) and np.isfinite(c_now) and np.isfinite(s200) and c_prev > 0 and o_now > 0:
                    gap = o_now / c_prev - 1.0
                    # Fade moderate overnight panic gap (-0.5% to -2.5%) in structural uptrend
                    if c_prev > s200 and -0.025 <= gap <= -0.005:
                        active.append(c_now / o_now - 1.0)
        if active:
            n_trades += 1
            gross_r = float(np.mean(active)) * 0.98
            # Full round-trip cost (enter Open + exit Close = 1 full round-trip!)
            net_r = gross_r - 0.98 * (rt_bps / 10000.0) + 0.02 * (rf_arr[t] / 252.0)
        else:
            net_r = rf_arr[t] / 252.0
        rets.append(net_r)
        sim_d.append(dates[t])
    s = pd.Series(rets, index=pd.DatetimeIndex(sim_d), dtype=float)
    return s, {"trade_days": n_trades, "pct_active_days": round(n_trades / max(1, len(s)) * 100.0, 1)}


def sim_lf3_sector_2d_ou_ls(
    ohlc: Dict[str, pd.DataFrame], irx_pct: pd.Series, start_idx: int, rt_bps: float
) -> Tuple[pd.Series, Dict[str, Any]]:
    """Market-Neutral 9-Sector SPDR Cross-Sectional 2-Day Mean-Reversion (50% Long Bottom-2 / 50% Short Top-2)."""
    secs = ["XLK", "XLF", "XLE", "XLV", "XLI", "XLY", "XLP", "XLU", "XLB"]
    C = ohlc["Close"][secs].to_numpy(dtype=float)
    dates = ohlc["Close"].index
    rf_arr = irx_pct.reindex(dates).ffill().fillna(3.0).to_numpy(dtype=float) / 100.0
    n_tot = len(dates)

    w: Dict[int, float] = {}
    pending: Optional[Dict[int, float]] = None
    rets, sim_d = [], []
    tot_to = 0.0
    for t in range(start_idx - 1, n_tot):
        slip = 0.0
        if pending is not None:
            to = 0.5 * sum(abs(pending.get(k, 0.0) - w.get(k, 0.0)) for k in set(pending) | set(w))
            tot_to += to
            slip = -to * (rt_bps / 10000.0)
            w = pending
            pending = None
        if t >= start_idx:
            g = 0.0
            for j, wt in w.items():
                if np.isfinite(C[t, j]) and np.isfinite(C[t - 1, j]) and C[t - 1, j] > 0:
                    g += wt * (C[t, j] / C[t - 1, j] - 1.0)
            # Market-neutral collateral earns T-bill minus 40 bps ETF borrow + 50 bps rebate spread on 50% short leg
            short_g = sum(-wt for wt in w.values() if wt < 0)
            long_g = sum(wt for wt in w.values() if wt > 0)
            idle = max(0.0, 1.0 - long_g - short_g)
            carry = (idle * rf_arr[t] + short_g * (max(0.0, rf_arr[t] - 0.0050) - 0.0040)) / 252.0
            rets.append(g + carry + slip)
            sim_d.append(dates[t])
        if t < n_tot - 1 and (t - (start_idx - 1)) % 2 == 0 and t >= 5:
            r2 = C[t] / np.maximum(C[t - 2], 1e-6) - 1.0
            if np.isfinite(r2).all():
                order = np.argsort(r2)
                # Long 2 most oversold sectors, short 2 most overbought sectors (exact 1.0x gross, 0.00 net!)
                pending = {int(order[0]): 0.245, int(order[1]): 0.245, int(order[-1]): -0.245, int(order[-2]): -0.245}
    s = pd.Series(rets, index=pd.DatetimeIndex(sim_d), dtype=float)
    return s, {"ann_turnover_pct": round(tot_to / max(1.0, len(s) / 252.0) * 100.0, 1)}


def sim_lf4_overnight_drift(
    ohlc: Dict[str, pd.DataFrame], irx_pct: pd.Series, start_idx: int, rt_bps: float
) -> Tuple[pd.Series, Dict[str, Any]]:
    """Lou-Polk-Skouras (2019 JFE) Regime-Gated Overnight-Only Return (Buy Close_{t-1} -> Sell Open_t)."""
    univ = ["SPY", "QQQ", "GLD"]
    O = ohlc["Open"][univ].to_numpy(dtype=float)
    C = ohlc["Close"][univ].to_numpy(dtype=float)
    vix = ohlc["Close"]["^VIX"].to_numpy(dtype=float)
    vix3m = ohlc["Close"]["^VIX3M"].to_numpy(dtype=float)
    sma50 = pd.DataFrame(C).rolling(50).mean().to_numpy(dtype=float)
    dates = ohlc["Close"].index
    rf_arr = irx_pct.reindex(dates).ffill().fillna(3.0).to_numpy(dtype=float) / 100.0

    rets, sim_d = [], []
    n_on = 0
    for t in range(start_idx, len(dates)):
        vr = (vix[t - 1] / max(vix3m[t - 1], 1e-6)) if (np.isfinite(vix[t - 1]) and np.isfinite(vix3m[t - 1])) else 0.95
        picks = []
        if vr < 0.94:
            for j in range(len(univ)):
                if np.isfinite(C[t - 1, j]) and np.isfinite(O[t, j]) and np.isfinite(sma50[t - 1, j]) and C[t - 1, j] > sma50[t - 1, j]:
                    picks.append(O[t, j] / C[t - 1, j] - 1.0)
        if picks:
            n_on += 1
            # Full round-trip cost (buy Close_{t-1} + sell Open_t)
            net_r = 0.98 * float(np.mean(picks)) - 0.98 * (rt_bps / 10000.0) + 0.02 * (rf_arr[t] / 252.0)
        else:
            net_r = rf_arr[t] / 252.0
        rets.append(net_r)
        sim_d.append(dates[t])
    s = pd.Series(rets, index=pd.DatetimeIndex(sim_d), dtype=float)
    return s, {"active_nights": n_on, "pct_active_nights": round(n_on / max(1, len(s)) * 100.0, 1)}


def main() -> int:
    t0 = time.time()
    print("[Phase 46] Loading 10Y Real OHLC Panel + Cached Baselines...")
    _, _, _, etf_close, irx_pct, _, _, _ = load_merged_multiyear_panel()
    dates = etf_close.index
    rf_d = (irx_pct.reindex(dates).ffill().fillna(3.0) / 100.0) / 252.0
    start_idx = min(252, max(200, len(dates) // 5))
    is_cut = pd.Timestamp(IS_END)
    ohlc = load_ohlc_panel(dates)

    bdf = pd.read_csv(SCRATCH / "phase43_baselines_cache.csv", index_col=0, parse_dates=True)
    idx_all = bdf.index
    x16 = bdf["X16_THERM"]
    ent = bdf["X16_ENTROPY20"]
    cry = bdf["E2_CRYPTO_TREND"]
    f4 = bdf["P34_F4_CONVEX_LS"]
    f11 = bdf["P34_F11_CONVEX_LONG"]
    m12 = 0.5991 * ent + 0.2432 * cry + 0.0904 * f4 + 0.0395 * x16 + 0.0278 * f11

    cost_ladder = [2.0, 5.0, 10.0, 20.0]
    ladder_results: Dict[str, Any] = {}
    engine_defs = [
        ("LF1_IBS_LIMIT_ETF", "被动限价 IBS+RSI2 14-ETF 均值回归", sim_lf1_ibs_limit),
        ("LF2_GAP_FADE_INTRADAY", "开盘恐慌跳空日内回补 (零隔夜风险)", sim_lf2_gap_fade_intraday),
        ("LF3_SECTOR_2D_OU_LS", "9大行业ETF 2日市场中性均值回归", sim_lf3_sector_2d_ou_ls),
        ("LF4_OVERNIGHT_DRIFT_LO", "JFE 隔夜溢价门控引擎 (Close->Open)", sim_lf4_overnight_drift),
    ]

    print("\n=== PHASE 46 IBKR EXECUTION COST LADDER (2 / 5 / 10 / 20 bps ROUND-TRIP) ===")
    for bps in cost_ladder:
        bkey = f"{int(bps)}bps"
        eng_rows = {}
        lf_map = {}
        for eid, nm, fn in engine_defs:
            s, diag = fn(ohlc, irx_pct, start_idx, bps)
            s = s.reindex(idx_all).fillna(0.0)
            lf_map[eid] = s
            si = _stats(s.loc[idx_all <= is_cut], rf_d)
            so = _stats(s.loc[idx_all > is_cut], rf_d)
            sf = _stats(s, rf_d)
            cm12 = round(float(s.loc[idx_all > is_cut].corr(m12.loc[idx_all > is_cut])), 3)
            eng_rows[eid] = {
                "name_zh": nm, "is": si, "oos": so, "full": sf,
                "corr_m12_oos": cm12 if math.isfinite(cm12) else 0.0, "diag": diag,
            }

        # Strict IS-only fusion at this execution cost tier: combine M12 + IS-admitted (IS>=0.40) LF pods!
        admitted_lf = [k for k, v in eng_rows.items() if v["is"]["sharpe"] >= 0.40]
        pool = {"P38_M12_ELITE5_1X": m12}
        for k in admitted_lf:
            pool[k] = lf_map[k]
        if len(pool) >= 2:
            df_p = pd.DataFrame(pool)
            ex_is = df_p.loc[idx_all <= is_cut].to_numpy(dtype=float) - rf_d.reindex(idx_all).ffill().fillna(0.0).loc[idx_all <= is_cut].to_numpy(dtype=float)[:, None]
            cov = 0.85 * np.cov(ex_is, rowvar=False) + 0.15 * np.diag(np.diag(np.cov(ex_is, rowvar=False)))
            mu = ex_is.mean(axis=0)
            rng = np.random.default_rng(46046)
            W = rng.dirichlet(np.ones(df_p.shape[1]), size=40000)
            # Keep >= 40% core M12 and >= 20% low-friction alpha pods
            W = W[(W[:, 0] >= 0.40) & (W[:, 0] <= 0.80)]
            sr_is = (W @ mu) / np.maximum(np.sqrt(np.einsum("ij,jk,ik->i", W, cov, W)), 1e-8) * math.sqrt(252.0) - 0.15 * (W ** 2).sum(axis=1)
            bw = W[int(np.argmax(sr_is))]
            w_map = {k: round(float(w), 4) for k, w in zip(df_p.columns, bw)}
            s_fus = pd.Series(df_p.to_numpy(dtype=float) @ bw, index=idx_all)
        else:
            w_map = {"P38_M12_ELITE5_1X": 1.0}
            s_fus = m12

        fus_res = {
            "admitted_lf_is_ge_040": admitted_lf,
            "is_locked_weights": w_map,
            "is": _stats(s_fus.loc[idx_all <= is_cut], rf_d),
            "oos": _stats(s_fus.loc[idx_all > is_cut], rf_d),
            "full": _stats(s_fus, rf_d),
            "quantstats": quantstats_audit(s_fus, rf_d, n_trials=46),
        }
        ladder_results[bkey] = {"engines": eng_rows, "fusion_1x": fus_res}

        print(f"\n--- Cost Tier: {bkey} round-trip ---")
        for eid, er in eng_rows.items():
            print(f"  {eid:24s} | IS={er['is']['sharpe']:+6.3f} | OOS={er['oos']['sharpe']:+6.3f} | 10Y={er['full']['sharpe']:+6.3f} | MDD={er['full']['mdd_pct']:6.2f}% | CorrM12={er['corr_m12_oos']:+.2f}")
        print(
            f"  >> P46_FUSION_1X ({bkey:5s}) | IS={fus_res['is']['sharpe']:6.3f} | OOS={fus_res['oos']['sharpe']:6.3f} | "
            f"10Y={fus_res['full']['sharpe']:6.3f} | CAGR={fus_res['full']['cagr_pct']:+6.2f}% | MDD={fus_res['full']['mdd_pct']:6.2f}% | Weights={w_map}"
        )

    payload = {
        "schema": "phase46_ibkr_low_friction_alpha.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "elapsed_sec": round(time.time() - t0, 1),
        "is_window": f"{idx_all[0].strftime('%Y-%m-%d')}..{IS_END}",
        "oos_window": f"{OOS_START}..{idx_all[-1].strftime('%Y-%m-%d')}",
        "m12_baseline": {
            "is": _stats(m12.loc[idx_all <= is_cut], rf_d),
            "oos": _stats(m12.loc[idx_all > is_cut], rf_d),
            "full": _stats(m12, rf_d),
        },
        "cost_ladder": ladder_results,
    }
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# Phase 46 · IBKR 低摩擦执行梯度（2 / 5 / 10 / 20 bps）× 短线反转/隔夜/跳空 Alpha 解锁实证报告",
        "",
        f"- **生成时间**：{payload['generated_at']}（耗时 {payload['elapsed_sec']}s）",
        f"- **窗口**：IS `{payload['is_window']}` ｜ **锁死盲测 Holdout `{payload['oos_window']}`**",
        "- **研究目的**：精确量化把执行通道从零售市价单（`20 bps`）升级为 IBKR 限价/中价单（`MIDPRICE` / `10:30 ET TWAP`，`2–5 bps`）后，短线反转、开盘跳空回补、行业均值回归、JFE 隔夜溢价 4 大高频正交引擎的真实收益弹性与盈亏平衡滑点。",
        "",
        "## 一、IBKR 成本梯度 × 4 大引擎与 1.0x 融合组合实证对比",
        "",
        "| 往返滑点档位 | `LF1_IBS` (10Y/OOS) | `LF2_GAP_FADE` (10Y/OOS) | `LF3_SEC_2D_LS` (10Y/OOS) | `LF4_OVERNIGHT` (10Y/OOS) | **P46 融合 IS / OOS / 10Y 夏普** | **10Y 年化 / 回撤** |",
        "| :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for bps in cost_ladder:
        bkey = f"{int(bps)}bps"
        er = ladder_results[bkey]["engines"]
        fu = ladder_results[bkey]["fusion_1x"]
        lines.append(
            f"| **{bkey}** | {er['LF1_IBS_LIMIT_ETF']['full']['sharpe']:+.2f} / {er['LF1_IBS_LIMIT_ETF']['oos']['sharpe']:+.2f} | "
            f"{er['LF2_GAP_FADE_INTRADAY']['full']['sharpe']:+.2f} / {er['LF2_GAP_FADE_INTRADAY']['oos']['sharpe']:+.2f} | "
            f"{er['LF3_SECTOR_2D_OU_LS']['full']['sharpe']:+.2f} / {er['LF3_SECTOR_2D_OU_LS']['oos']['sharpe']:+.2f} | "
            f"{er['LF4_OVERNIGHT_DRIFT_LO']['full']['sharpe']:+.2f} / {er['LF4_OVERNIGHT_DRIFT_LO']['oos']['sharpe']:+.2f} | "
            f"{fu['is']['sharpe']:.3f} / **{fu['oos']['sharpe']:.3f}** / **{fu['full']['sharpe']:.3f}** | "
            f"{fu['full']['cagr_pct']:+.2f}% / {fu['full']['mdd_pct']:.2f}% |"
        )
    REPORT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\n[OK] Saved {OUT_JSON} & {REPORT_MD} in {payload['elapsed_sec']}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
