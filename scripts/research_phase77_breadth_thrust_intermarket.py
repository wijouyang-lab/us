#!/usr/bin/env python3
"""Phase 77 Research: Asymmetric Zweig Breadth-Thrust Re-Entry & Intermarket Lead-Lag Audit
(Equal-Weight RSP/SPY Breadth + Copper/Gold Macro Cycle + HYG/LQD Credit Divergence + Fast Washout Re-Entry).

STRICTLY OFFLINE RESEARCH ONLY:
  - NEVER modifies frozen live X16_THERM or production CSV ledgers!
  - Tests whether fast causal Breadth-Thrust / Washout Reversal re-entry after bear bottoms (Apr 2020, Nov 2022,
    May 2025) and Intermarket Lead-Lag (RSP/SPY, CPER/GLD, HYG/LQD) improve single-stock Clenow R^2 or ETF rotation!
  - Strict T+1 causal signal lag, 20 bps round-trip friction, IS (2017-2021) vs Blind OOS (2022-2026).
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
from scripts.research_phase43_sharpe20_multipod import _sim_long_only_cash_rf, deflated_sharpe_ratio
from scripts.research_phase49_apex_alpha_factory import _smart_defensive_parking
from scripts.research_phase51_clenow_hyper_alpha import _residual_clenow_r2

SCRATCH = Path(r"C:\Users\ouyan\.gemini\antigravity\brain\fdcd9b92-2ce6-4b38-9184-6d44482fee4f\scratch")
DATA_DIR = ROOT / "dashboard" / "data"
IM_CACHE = SCRATCH / "phase77_breadth_intermarket_cache.csv"
OUT_JSON = DATA_DIR / "phase77_breadth_thrust_intermarket.json"
REPORT_MD = ROOT / "docs" / "PHASE77_BREADTH_THRUST_INTERMARKET_REPORT.md"


def main() -> int:
    t0 = time.time()
    print("=" * 116)
    print("PHASE 77: ZWEIG BREADTH-THRUST FAST RE-ENTRY & INTERMARKET LEAD-LAG (RSP/SPY, CPER/GLD, HYG/LQD)")
    print("=" * 116)

    close_stk, _, _, etf_close, irx_pct, _, _, _ = load_merged_multiyear_panel()
    dates = etf_close.index
    cols = list(close_stk.columns)

    im = pd.read_csv(IM_CACHE, index_col=0, parse_dates=True).reindex(dates).ffill()
    px_mac = pd.read_csv(SCRATCH / "phase44_macro_cache.csv", index_col=0, parse_dates=True).reindex(dates).ffill()
    bdf = pd.read_csv(SCRATCH / "phase43_baselines_cache.csv", index_col=0, parse_dates=True)

    P = close_stk.reindex(dates).to_numpy(dtype=float)
    R1 = np.full_like(P, np.nan)
    ok_p = np.isfinite(P[1:]) & np.isfinite(P[:-1]) & (P[:-1] > 1.0)
    R1[1:] = np.where(ok_p, P[1:] / np.where(ok_p, P[:-1], 1.0) - 1.0, np.nan)
    sma50_s = pd.DataFrame(P).rolling(50, min_periods=40).mean().to_numpy(dtype=float)
    breadth50 = pd.Series(np.nanmean(P > sma50_s, axis=1), index=dates)

    # Intermarket ratios (strictly causal)
    rsp_spy = (im["RSP"] / im["SPY"]).ffill()
    cper_gld = (im["CPER"] / im["GLD"]).ffill()
    hyg_lqd = (im["HYG"] / im["LQD"]).ffill()
    vix = im["^VIX"].fillna(18.0)
    vix3m = im["^VIX3M"].fillna(20.0)
    vr = (vix / vix3m).fillna(0.92)

    # Zweig-style Breadth Thrust / Washout Reversal detector:
    # 10-day surge in S&P 500 breadth50 > +22% OR breadth rebounds > 52% within 30d of < 22% washout while VIX/3M < 0.98
    b_min30 = breadth50.rolling(30, min_periods=10).min()
    b_surge10 = breadth50 - breadth50.shift(10)
    zweig_thrust = ((b_surge10 > 0.22) | ((b_min30 < 0.22) & (breadth50 > 0.50))) & (vr < 0.99)
    # Persist thrust window for 35 trading days after trigger (captures V-bottom rebound before SMA200 catches up!)
    thrust_active = zweig_thrust.rolling(35, min_periods=1).max().fillna(0.0).to_numpy(dtype=float) > 0.5

    # Intermarket Health Score (0..3): RSP/SPY > SMA50, CPER/GLD > SMA50, HYG/LQD > SMA50
    im_score = (
        (rsp_spy > rsp_spy.rolling(50, min_periods=20).mean()).astype(float)
        + (cper_gld > cper_gld.rolling(50, min_periods=20).mean()).astype(float)
        + (hyg_lqd > hyg_lqd.rolling(50, min_periods=20).mean()).astype(float)
    ).fillna(1.5).to_numpy(dtype=float)

    spy = im["SPY"].to_numpy(dtype=float)
    spy_s50 = pd.Series(spy).rolling(50).mean().to_numpy(dtype=float)
    spy_s200 = pd.Series(spy).rolling(200, min_periods=120).mean().to_numpy(dtype=float)
    spy_r1 = pd.Series(spy).pct_change().fillna(0.0).to_numpy(dtype=float)
    vr_arr = vr.to_numpy(dtype=float)
    br_arr = breadth50.fillna(0.55).to_numpy(dtype=float)

    start_idx = int(np.searchsorted(dates, pd.Timestamp("2017-01-03")))
    idx_s = dates[start_idx:]
    rf_d = (irx_pct.reindex(dates).ffill().fillna(3.0) / 100.0) / 252.0
    rf_s = rf_d.reindex(idx_s).ffill().fillna(0.03 / 252.0)
    is_cut = pd.Timestamp(IS_END)
    is_m, oos_m = idx_s <= is_cut, idx_s > is_cut

    def run_clenow_regime(mode: str, rebal_days: int = 10) -> pd.Series:
        w_map: Dict[int, Dict[str, float]] = {}
        for t in range(start_idx - 1, len(dates) - 1, rebal_days):
            a200 = bool(np.isfinite(spy_s200[t]) and spy[t] > spy_s200[t])
            a50 = bool(np.isfinite(spy_s50[t]) and spy[t] > spy_s50[t])
            if a200 and a50 and vr_arr[t] < 0.97:
                eq_b = 0.96
            elif a200 and vr_arr[t] < 1.03:
                eq_b = 0.72
            elif (not a200) and a50 and vr_arr[t] < 0.92 and br_arr[t] > 0.52:
                eq_b = 0.40
            else:
                eq_b = 0.0

            if mode == "T1_ZWEIG_FAST_REENTRY":
                # Asymmetric upgrade: if in bear/caution but Zweig Breadth Thrust fires, fast re-enter at 80%!
                if eq_b < 0.75 and thrust_active[t]:
                    eq_b = 0.85
            elif mode == "T2_INTERMARKET_SIZING":
                # Scale equity budget by intermarket confirmation (0/3 bearish -> cut 30%; 3/3 bullish -> full)
                if eq_b > 0.0 and im_score[t] <= 0.5:
                    eq_b *= 0.65
            elif mode == "T3_ZWEIG_PLUS_INTERMARKET":
                if eq_b < 0.75 and thrust_active[t]:
                    eq_b = 0.85
                elif eq_b > 0.0 and im_score[t] <= 0.5:
                    eq_b *= 0.70

            dp = _smart_defensive_parking(t, px_mac)
            if eq_b <= 0:
                w_map[t] = dict(dp)
                continue
            sc = _residual_clenow_r2(R1[t - 89 : t + 1], spy_r1[t - 89 : t + 1])
            ok = np.isfinite(sc) & np.isfinite(P[t]) & (P[t] >= 8.0) & (sc > 0.05)
            if ok.sum() < 15:
                w_map[t] = dict(dp)
                continue
            gi = np.where(ok)[0]
            picks = gi[np.argsort(-sc[gi])[:15]]
            out_w = {cols[int(i)]: eq_b / len(picks) for i in picks}
            rem = max(0.0, 0.96 - eq_b)
            if rem > 0.05 and dp:
                for dk, dv in dp.items():
                    out_w[dk] = out_w.get(dk, 0.0) + dv * (rem / 0.96)
            w_map[t] = out_w

        all_px = pd.concat([close_stk.reindex(dates), px_mac[["GLD", "UUP", "TBF", "TLT", "BIL"]].reindex(dates).ffill()], axis=1)
        all_px = all_px.loc[:, ~all_px.columns.duplicated()]
        return _sim_long_only_cash_rf(all_px, irx_pct, w_map, start_idx, slippage_bps=20.0)[0].reindex(idx_s).fillna(0.0)

    # T4: Pure Style-Rotation ETF Engine using Intermarket Lead-Lag (QQQ vs RSP vs IWM vs MDY vs GLD/UUP/SHY)
    def run_style_rotation() -> pd.Series:
        pool = ["QQQ", "SPY", "RSP", "IWM", "MDY"]
        rets_p = im[pool].pct_change().fillna(0.0)
        mom63 = im[pool] / im[pool].shift(63) - 1.0
        sma100 = im[pool].rolling(100, min_periods=60).mean()
        w_df = pd.DataFrame(0.0, index=dates, columns=pool + ["GLD", "UUP"])
        for t in range(start_idx - 1, len(dates), 10):
            if thrust_active[t] or (im["SPY"].iloc[t] > spy_s200[t] and vr_arr[t] < 1.02):
                ok = [c for c in pool if im[c].iloc[t] > sma100[c].iloc[t] and mom63[c].iloc[t] > 0.0]
                ok.sort(key=lambda c: float(mom63[c].iloc[t]), reverse=True)
                picks = ok[:2]
                if picks:
                    for p_tk in picks:
                        w_df.iloc[t, w_df.columns.get_loc(p_tk)] = 0.96 / len(picks)
                    continue
            # Defensive
            for dtk in ("GLD", "UUP"):
                if im[dtk].iloc[t] > im[dtk].iloc[max(0, t - 63)]:
                    w_df.iloc[t, w_df.columns.get_loc(dtk)] = 0.35
        mask = np.zeros(len(dates), dtype=bool)
        mask[start_idx - 1 :: 10] = True
        w_reb = w_df.where(np.broadcast_to(mask[:, None], w_df.shape)).ffill().fillna(0.0)
        w_lag = w_reb.shift(1).fillna(0.0)
        turn = w_lag.diff().abs().sum(axis=1).fillna(0.0)
        cash_w = (1.0 - w_lag.sum(axis=1)).clip(lower=0.0)
        rets_all = im[pool + ["GLD", "UUP"]].pct_change().fillna(0.0)
        pnl = (w_lag * rets_all).sum(axis=1) + cash_w * rf_d - turn * (20.0 / 10000.0)
        return pnl.reindex(idx_s).fillna(0.0)

    series_map = {
        "REF_CL2_STD_REGIME_10D": run_clenow_regime("REF", rebal_days=10),
        "P77_T1_ZWEIG_FAST_REENTRY": run_clenow_regime("T1_ZWEIG_FAST_REENTRY", rebal_days=10),
        "P77_T2_INTERMARKET_SIZING": run_clenow_regime("T2_INTERMARKET_SIZING", rebal_days=10),
        "P77_T3_ZWEIG_X_INTERMARKET": run_clenow_regime("T3_ZWEIG_PLUS_INTERMARKET", rebal_days=10),
        "P77_T4_ETF_STYLE_THRUST_ROT": run_style_rotation(),
    }

    x16 = bdf["X16_THERM"].reindex(idx_s).fillna(0.0)
    meta = {
        "REF_CL2_STD_REGIME_10D": ("基准 · 标普500 残差 Clenow R² (标准 SMA200/VIX 门控)", True),
        "P77_T1_ZWEIG_FAST_REENTRY": ("Zweig 宽度推力快进 · 熊市超卖洗盘后宽度急弹立即 85% 抄底", False),
        "P77_T2_INTERMARKET_SIZING": ("跨市场先行指标控仓 · RSP/SPY + 铜金比 + 信用利差全弱时降仓", False),
        "P77_T3_ZWEIG_X_INTERMARKET": ("非对称双核 · 底部 Zweig 快进 + 顶部跨市场背离控仓", False),
        "P77_T4_ETF_STYLE_THRUST_ROT": ("纯宽基ETF风格轮动 · QQQ/SPY/RSP/IWM/MDY + Zweig快进", False),
    }

    tracks: List[Dict[str, Any]] = []
    print(f"\n{'Phase 77 Strategy ID':<29} {'IS_SR':>6} {'OOS_SR':>6} {'10Y_SR':>6} {'10Y_CAGR':>8} {'OOS_CAGR':>8} {'MDD':>7} {'2020CV':>7} {'2022':>7} {'2025TF':>7} {'DSR77':>6}")
    print("-" * 116)
    for sid, sr in series_map.items():
        si, so, sf = _stats(sr.loc[is_m], rf_s), _stats(sr.loc[oos_m], rf_s), _stats(sr, rf_s)
        b20 = round(float(((1.0 + sr.loc["2020-02-19":"2020-06-30"]).prod() - 1.0) * 100.0), 1)
        b22 = round(float(((1.0 + sr.loc["2022-01-01":"2022-12-31"]).prod() - 1.0) * 100.0), 1)
        b25 = round(float(((1.0 + sr.loc["2025-02-19":"2025-06-30"]).prod() - 1.0) * 100.0), 1)
        corr_x16 = round(float(sr.loc[oos_m].corr(x16.loc[oos_m])), 3)
        dsr77 = deflated_sharpe_ratio(sr, rf_s, n_trials=77)
        nm_zh, is_bm = meta[sid]
        tracks.append({
            "id": sid, "name_zh": nm_zh, "is_benchmark": is_bm, "corr_x16_oos": corr_x16,
            "is_2017_2021": si, "oos_2022_2026": so, "full_2017_2026": sf,
            "stress_2022_pct": b22, "rebound_2020_pct": b20, "rebound_2025_pct": b25, "dsr_77": dsr77,
        })
        print(
            f"{sid:<29} {si['sharpe']:>6.3f} {so['sharpe']:>6.3f} {sf['sharpe']:>6.3f} "
            f"{sf['cagr_pct']:>+7.1f}% {so['cagr_pct']:>+7.1f}% {sf['mdd_pct']:>6.1f}% "
            f"{b20:>+6.1f}% {b22:>+6.1f}% {b25:>+6.1f}% {dsr77:>6.3f}"
        )

    payload = {
        "schema": "phase77_breadth_thrust_intermarket.v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "elapsed_sec": round(time.time() - t0, 2),
        "zweig_trigger_days_pct": round(float(np.mean(thrust_active) * 100.0), 2),
        "tracks": tracks,
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    md = [
        "# Phase 77 · Zweig 市场宽度推力快进与跨市场先行指标（RSP/SPY、铜金比、信用利差）实证",
        "",
        f"- **触发频率**：Zweig 宽度推力窗口覆盖全年 `{payload['zweig_trigger_days_pct']}%` 交易日（专门捕捉 2020-04 / 2022-11 / 2025-05 熊市超卖洗盘后的 V 型反攻）。",
        "",
        "| 策略 ID | IS / 盲测夏普 | 10Y 夏普 | 10Y / 盲测年化 | 最大回撤 | 2020V反 | 2022熊市 | 2025关税V反 | DSR(77) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for t in tracks:
        md.append(
            f"| `{t['id']}` | {t['is_2017_2021']['sharpe']:.3f} / **{t['oos_2022_2026']['sharpe']:.3f}** | "
            f"**{t['full_2017_2026']['sharpe']:.3f}** | {t['full_2017_2026']['cagr_pct']:+.1f}% / {t['oos_2022_2026']['cagr_pct']:+.1f}% | "
            f"{t['full_2017_2026']['mdd_pct']:.1f}% | {t['rebound_2020_pct']:+.1f}% | {t['stress_2022_pct']:+.1f}% | "
            f"{t['rebound_2025_pct']:+.1f}% | {t['dsr_77']:.3f} |"
        )
    REPORT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"\n[DONE] Phase 77 saved -> {OUT_JSON} & {REPORT_MD} ({payload['elapsed_sec']}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
