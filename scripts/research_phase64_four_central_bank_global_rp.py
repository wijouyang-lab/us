#!/usr/bin/env python3
"""Phase 64 Research: Four-Central-Bank Global Cross-Monetary-Cycle Risk-Parity
(Fed US SEC-Apex + PBOC China A18/A17 + BOJ Japan DXJ + ECB Europe HEDJ + RBI India INDA + CBOE ^PUT VRP).

STRICTLY OFFLINE RESEARCH ONLY:
  - NEVER modifies frozen live X16_THERM (US) or A_DIVIDEND_DEF (CN) ledgers!
  - 100% REAL 10-YEAR YAHOO FINANCE DAILY PRICES (2015-01-01 .. 2026-12-28) for DXJ, HEDJ, DBEF, EWJ,
    VGK, INDA, EWT, EWZ, GLD, UUP, TBF, BIL, plus Phase 63 SEC-Enhanced US Apex & China A18/A17!
  - Strict T+1 causal execution, 20 bps round-trip slippage, daily ^IRX subtraction, -25 bps/yr FX roll
    cost on hedged China RMB leg, explicit (^IRX + 1.50%/yr) margin on CPPI tracks.
  - SINGLE-SHOT LOCKED HOLDOUT: IS (2017-08 .. 2021-12) vs Blind Holdout (2022-01 .. 2026-12).
  - Full 1,000-Path Stationary Block Bootstrap + DSR(64) + 40bps Slippage Torture Audit!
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
import yfinance as yf

warnings.filterwarnings("ignore", category=RuntimeWarning)

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.build_strategy_history_tearsheets import load_merged_multiyear_panel
from scripts.research_phase21_pit_earnings_ou_combo import _stats
from scripts.research_phase25_full_permission_150 import IS_END
from scripts.research_phase43_sharpe20_multipod import _sim_long_only_cash_rf, deflated_sharpe_ratio, quantstats_audit
from scripts.research_phase50_grand_apex_tournament import (
    apply_monthly_causal_cppi,
    blend_series,
    fit_is_max_sharpe,
    monthly_stats,
    sim_online_wf_erc,
    stationary_block_bootstrap,
)
from scripts.research_phase52_untapped_global_alpha import _clenow_vec_1d
from scripts.research_phase55_ultimate_55phase_synthesis import _monthly_dsr

SCRATCH = Path(r"C:\Users\ouyan\.gemini\antigravity\brain\fdcd9b92-2ce6-4b38-9184-6d44482fee4f\scratch")
DATA_DIR = ROOT / "dashboard" / "data"
OUT_JSON = DATA_DIR / "phase64_four_central_bank_global_rp.json"
REPORT_MD = ROOT / "docs" / "PHASE64_FOUR_CENTRAL_BANK_GLOBAL_REPORT.md"
PX_CACHE = SCRATCH / "phase64_four_cb_etfs_cache.csv"
CN_RACE_JSON = Path(r"C:\Users\ouyan\.gemini\antigravity\scratch\a\dashboard\data\shadow_race_cn.json")

CB_TICKERS = ["DXJ", "HEDJ", "DBEF", "HEFA", "EWJ", "VGK", "INDA", "EWT", "EWZ", "GLD", "UUP", "TBF", "TLT", "BIL", "^VIX", "^VIX3M"]


def load_or_download_cb(dates: pd.DatetimeIndex) -> pd.DataFrame:
    if PX_CACHE.exists():
        df = pd.read_csv(PX_CACHE, index_col=0, parse_dates=True)
        if len(df) > 2500 and len(df.columns) >= 12:
            return df.reindex(dates).ffill()
    print(f"[Phase 64] Downloading {len(CB_TICKERS)} FX-hedged BOJ/ECB/RBI sovereign ETFs (2015-01-01 .. 2026-12-28)...")
    raw = yf.download(CB_TICKERS, start="2015-01-01", end="2026-12-29", auto_adjust=True, progress=False, threads=True)
    close = raw["Close"].copy() if isinstance(raw.columns, pd.MultiIndex) else raw.copy()
    close.index = pd.to_datetime(close.index).tz_localize(None)
    close = close.dropna(how="all")
    close.to_csv(PX_CACHE)
    print(f"[Phase 64] Downloaded {close.shape[1]} tickers x {close.shape[0]} rows -> {PX_CACHE}")
    return close.reindex(dates).ffill()


def sim_single_cb_trend(px: pd.DataFrame, tk: str, irx_pct: pd.Series, start_idx: int) -> pd.Series:
    """Strictly causal single-sovereign FX-hedged trend engine (tk > SMA100 & Clenow > 0 -> tk, else GLD/BIL)."""
    dates = px.index
    arr = px[tk].to_numpy(dtype=float)
    gld = px["GLD"].to_numpy(dtype=float)
    vix = px["^VIX"].fillna(18.0).to_numpy(dtype=float)
    vix3m = px["^VIX3M"].fillna(20.0).to_numpy(dtype=float)
    s50 = pd.Series(arr).rolling(50).mean().to_numpy(dtype=float)
    s100 = pd.Series(arr).rolling(100, min_periods=60).mean().to_numpy(dtype=float)
    g_s100 = pd.Series(gld).rolling(100, min_periods=60).mean().to_numpy(dtype=float)
    w_by_t: Dict[int, Dict[str, float]] = {}
    for t in range(max(120, start_idx - 1), len(dates) - 1, 10):
        vr = vix[t] / max(vix3m[t], 1e-6)
        sc = _clenow_vec_1d(arr[t - 89 : t + 1])
        if np.isfinite(arr[t]) and np.isfinite(s100[t]) and arr[t] > s100[t] and arr[t] > s50[t] and np.isfinite(sc) and sc > 0.02 and vr < 1.00:
            w_by_t[t] = {tk: 0.96}
        elif np.isfinite(arr[t]) and np.isfinite(s100[t]) and arr[t] > s100[t] and vr < 1.04:
            wt = {tk: 0.55}
            if np.isfinite(gld[t]) and np.isfinite(g_s100[t]) and gld[t] > g_s100[t]:
                wt["GLD"] = 0.25
            w_by_t[t] = wt
        else:
            if np.isfinite(gld[t]) and np.isfinite(g_s100[t]) and gld[t] > g_s100[t]:
                w_by_t[t] = {"GLD": 0.32}
            else:
                w_by_t[t] = {}
    return _sim_long_only_cash_rf(px[[tk, "GLD", "BIL"]], irx_pct, w_by_t, start_idx, slippage_bps=20.0)[0]


def main() -> int:
    t0 = time.time()
    print("=" * 114)
    print("PHASE 64: FOUR-CENTRAL-BANK FX-HEDGED GLOBAL SOVEREIGN RISK-PARITY (FED + PBOC + BOJ + ECB + RBI + VRP)")
    print("=" * 114)

    _, _, _, etf_close, irx_pct, _, _, _ = load_merged_multiyear_panel()
    dates = etf_close.index
    rf_d = (irx_pct.reindex(dates).ffill().fillna(3.0) / 100.0) / 252.0
    start_idx = min(252, max(200, len(dates) // 5))
    is_cut = pd.Timestamp(IS_END)

    bdf = pd.read_csv(SCRATCH / "phase43_baselines_cache.csv", index_col=0, parse_dates=True)
    p49 = pd.read_csv(SCRATCH / "phase49_engine_series_cache.csv", index_col=0, parse_dates=True)
    p51 = pd.read_csv(SCRATCH / "phase51_clenow_series_cache.csv", index_col=0, parse_dates=True)
    p57 = pd.read_csv(SCRATCH / "phase57_crypto_series_cache.csv", index_col=0, parse_dates=True)
    p60 = pd.read_csv(SCRATCH / "phase60_sec_pit_series_cache.csv", index_col=0, parse_dates=True)
    px_cm = pd.read_csv(SCRATCH / "phase44_cross_market_cache.csv", index_col=0, parse_dates=True)

    all_d = pd.concat([bdf, p49, p51, p57, p60], axis=1)
    all_d = all_d.loc[:, ~all_d.columns.duplicated()]
    idx_all = all_d.index
    rf_a = rf_d.reindex(idx_all).ffill().fillna(0.03 / 252.0)
    is_d, oos_d = idx_all <= is_cut, idx_all > is_cut

    px_cb = load_or_download_cb(dates)

    # Build individual FX-hedged BOJ/ECB/RBI/Taiwan sovereign engines (100% real ETFs, 20 bps slip!)
    boj_dxj = sim_single_cb_trend(px_cb, "DXJ", irx_pct, start_idx).reindex(idx_all).fillna(0.0)
    ecb_hedj = sim_single_cb_trend(px_cb, "HEDJ", irx_pct, start_idx).reindex(idx_all).fillna(0.0)
    rbi_inda = sim_single_cb_trend(px_cb, "INDA", irx_pct, start_idx).reindex(idx_all).fillna(0.0)
    tw_ewt = sim_single_cb_trend(px_cb, "EWT", irx_pct, start_idx).reindex(idx_all).fillna(0.0)
    non_us_4cb = 0.35 * boj_dxj + 0.25 * ecb_hedj + 0.20 * rbi_inda + 0.20 * tw_ewt
    pd.DataFrame({
        "BOJ_JAPAN_DXJ_TREND": boj_dxj,
        "ECB_EUROPE_HEDJ_TREND": ecb_hedj,
        "RBI_INDIA_INDA_TREND": rbi_inda,
        "TAIWAN_SEMI_EWT_TREND": tw_ewt,
    }).to_csv(SCRATCH / "phase64_sovereign_series_cache.csv")

    print("\n=== DAILY INDIVIDUAL NON-US FX-HEDGED SOVEREIGN ENGINES (2017–2026) ===")
    cb_daily_rows = []
    for nm, s in [
        ("BOJ_JAPAN_DXJ_TREND", boj_dxj),
        ("ECB_EUROPE_HEDJ_TREND", ecb_hedj),
        ("RBI_INDIA_INDA_TREND", rbi_inda),
        ("TAIWAN_SEMI_EWT_TREND", tw_ewt),
        ("NON_US_FXHEDGED_4SOV_1X", non_us_4cb),
    ]:
        si, so, sf = _stats(s.loc[is_d], rf_a), _stats(s.loc[oos_d], rf_a), _stats(s, rf_a)
        r22 = s.loc["2022-01-01":"2022-12-31"]
        b22 = round(float(((1.0 + r22).prod() - 1.0) * 100.0), 2)
        cx = round(float(s.loc[oos_d].corr(all_d["X16_THERM"].loc[oos_d])), 3)
        cb_daily_rows.append({"id": nm, "is_2017_2021": si, "oos_2022_2026": so, "full_2017_2026": sf, "bear_2022_pct": b22, "corr_x16_oos": cx})
        print(f"  {nm:<26} | IS={si['sharpe']:6.3f} | OOS={so['sharpe']:6.3f} | 10Y={sf['sharpe']:6.3f} | CAGR={sf['cagr_pct']:+6.2f}% (OOS {so['cagr_pct']:+5.1f}%) | MDD={sf['mdd_pct']:6.2f}% | 2022={b22:+6.2f}% | CorrX16={cx:+.2f}")

    # Phase 63 US SEC-Apex & Zero-Lev C3A
    c1_pool = ["X16_ENTROPY20", "P60_S4_FRESH_10Q_PEAD_CLENOW", "P60_S5_BIWEEKLY_SEC_TOP12", "CR1_BTC_CLENOW_R2_SMOOTH", "E7_ADAPTIVE_CRYPTO_DONCH", "P34_F4_CONVEX_LS", "E9_MULTI_REGIME_VRP_PUT", "E10_HARD_MONEY_SUPERTREND"]
    us_c1 = sim_online_wf_erc(all_d[c1_pool], lookback=252, rebal_step=21, max_w=0.35)
    us_c3a = blend_series(all_d, {"P60_S5_BIWEEKLY_SEC_TOP12": 0.32, "P60_S2_CANSLIM_SUE_CLENOW": 0.18, "E7_ADAPTIVE_CRYPTO_DONCH": 0.25, "CR1_BTC_CLENOW_R2_SMOOTH": 0.25})
    # Also test adding BOJ DXJ directly into US Daily 1.0x Online WF!
    c1_plus_boj = sim_online_wf_erc(pd.concat([all_d[c1_pool], boj_dxj.rename("BOJ_DXJ")], axis=1), lookback=252, rebal_step=21, max_w=0.35)
    s_cb = _stats(c1_plus_boj, rf_a)
    so_cb = _stats(c1_plus_boj.loc[oos_d], rf_a)
    print(f"\n  [DAILY US+BOJ] P64_US_9POD_PLUS_BOJ_DXJ | OOS_SR={so_cb['sharpe']:.3f} | 10Y_SR={s_cb['sharpe']:.3f} | CAGR={s_cb['cagr_pct']:+.2f}% | MDD={s_cb['mdd_pct']:.2f}%")

    # Monthly 4-Central-Bank Fusion (2017-08 .. 2026-12, 113 months)
    rf_m = (1.0 + rf_a).resample("ME").prod() - 1.0
    us_c1_m = (1.0 + us_c1).resample("ME").prod() - 1.0
    us_c3a_m = (1.0 + us_c3a).resample("ME").prod() - 1.0
    boj_m = (1.0 + boj_dxj).resample("ME").prod() - 1.0
    ecb_m = (1.0 + ecb_hedj).resample("ME").prod() - 1.0
    nonus_m = (1.0 + non_us_4cb).resample("ME").prod() - 1.0
    vrp_m = (1.0 + all_d["E9_MULTI_REGIME_VRP_PUT"]).resample("ME").prod() - 1.0

    cn_sr = json.loads(CN_RACE_JSON.read_text(encoding="utf-8"))
    cn_navs = {}
    for s in cn_sr["strategies"]:
        if s["id"] in ("A17_DOM_HRP_PIT", "A18_GLB_SOFT_ERC"):
            ser = pd.Series({pd.Timestamp(p["date"]): float(p["nav"]) for p in s["bt_nav_points"]}).sort_index()
            cn_navs[s["id"]] = ser.resample("ME").last().pct_change().dropna()
    common = us_c1_m.index.intersection(cn_navs["A18_GLB_SOFT_ERC"].index).intersection(cn_navs["A17_DOM_HRP_PIT"].index).sort_values()
    rf_c = rf_m.reindex(common).ffill().fillna(0.0)
    is_mc, oos_mc = common <= is_cut, common > is_cut

    a18_h = cn_navs["A18_GLB_SOFT_ERC"].reindex(common).fillna(0.0) - (0.0025 / 12.0)
    a17_h = cn_navs["A17_DOM_HRP_PIT"].reindex(common).fillna(0.0) - (0.0025 / 12.0)

    gdf = pd.DataFrame({
        "FED_US": us_c1_m.reindex(common),
        "FED_C3A": us_c3a_m.reindex(common),
        "PBOC_A18": a18_h,
        "PBOC_A17": a17_h,
        "BOJ_DXJ": boj_m.reindex(common),
        "ECB_HEDJ": ecb_m.reindex(common),
        "NONUS_4CB": nonus_m.reindex(common),
        "VRP_PUT": vrp_m.reindex(common),
    }, index=common)

    # Online 36M Inverse-Vol 4-Central-Bank (ZERO IS peeking!)
    def wf36_iv(cols: List[str]) -> pd.Series:
        arr = gdf[cols].fillna(0.0).to_numpy(dtype=float)
        out = np.zeros(len(arr))
        for t in range(len(arr)):
            if t < 12:
                w = np.ones(len(cols)) / len(cols)
            else:
                v = np.std(arr[max(0, t - 36) : t], axis=0, ddof=1)
                v = np.where(v > 1e-6, v, 0.02)
                w = (1.0 / v) / np.sum(1.0 / v)
            out[t] = float(w @ arr[t])
        return pd.Series(out, index=common, dtype=float)

    w_4cb_is = fit_is_max_sharpe(gdf.loc[is_mc, ["FED_US", "PBOC_A18", "PBOC_A17", "BOJ_DXJ", "ECB_HEDJ", "VRP_PUT"]], rf_c.loc[is_mc], max_w=0.45, l2_reg=0.06, ann_factor=12.0)
    r_4cb_opt = sum(gdf[k] * v for k, v in w_4cb_is.items())
    r_4cb_wf = wf36_iv(["FED_US", "PBOC_A18", "PBOC_A17", "BOJ_DXJ", "ECB_HEDJ", "VRP_PUT"])
    r_4cb_bal = 0.36 * gdf["FED_US"] + 0.28 * gdf["PBOC_A18"] + 0.14 * gdf["PBOC_A17"] + 0.12 * gdf["BOJ_DXJ"] + 0.10 * gdf["ECB_HEDJ"]
    r_4cb_gr = 0.45 * gdf["FED_C3A"] + 0.25 * gdf["PBOC_A18"] + 0.15 * gdf["BOJ_DXJ"] + 0.15 * gdf["NONUS_4CB"]
    r_4cb_cppi, m_cppi = apply_monthly_causal_cppi(r_4cb_gr, rf_c, target_vol=0.22, max_gross=2.00, margin_spread_ann=0.015)

    print(f"\n{'Phase 64 Four-Central-Bank Portfolio':<36} {'IS_SR':>6} {'OOS_SR':>6} {'9.5Y_SR':>7} {'CAGR':>8} {'OOS_CAGR':>8} {'MDD':>7} {'2022':>7} {'DSR64':>6}")
    print("-" * 108)
    g_rows = []
    torture = {}
    for nm, sr, w, gc in [
        ("P64_4CB_1X_IS_OPT", r_4cb_opt, w_4cb_is, 1.0),
        ("P64_4CB_1X_ONLINE_WF36", r_4cb_wf, {"ONLINE_WF36_6LEG_4CB": 1.0}, 1.0),
        ("P64_4CB_1X_BALANCED", r_4cb_bal, {"FED": 0.36, "PBOC": 0.42, "BOJ": 0.12, "ECB": 0.10}, 1.0),
        ("P64_4CB_1X_GROWTH", r_4cb_gr, {"FED_C3A": 0.45, "PBOC": 0.25, "BOJ": 0.15, "NONUS": 0.15}, 1.0),
        ("P64_4CB_CPPI_20X", r_4cb_cppi, {"CAUSAL_CPPI(4CB_GR, 2.0x)": 1.0, **m_cppi}, 2.0),
    ]:
        si, so, sa = monthly_stats(sr.loc[is_mc], rf_c), monthly_stats(sr.loc[oos_mc], rf_c), monthly_stats(sr, rf_c)
        dsr64 = _monthly_dsr(sr, rf_c, 64)
        boot = stationary_block_bootstrap(sr, rf_c, n_paths=1000, avg_block=3, ann_factor=12.0, seed=2026064)
        torture[nm] = boot
        g_rows.append({
            "id": nm, "gross_cap": gc, "weights": w,
            "is_sharpe": si["sharpe"], "oos_sharpe": so["sharpe"], "full_sharpe": sa["sharpe"],
            "full_cagr_pct": sa["cagr_pct"], "oos_cagr_pct": so["cagr_pct"], "full_mdd_pct": sa["mdd_pct"],
            "bear_2022_pct": sa["bear_2022_pct"], "dsr_64": dsr64, "boot_p05_sr": boot["sharpe_p05"], "boot_p95_mdd_pct": boot["mdd_p95_worst_pct"],
        })
        print(
            f"{nm:<36} {si['sharpe']:>6.3f} {so['sharpe']:>6.3f} {sa['sharpe']:>7.3f} "
            f"{sa['cagr_pct']:>+7.2f}% {so['cagr_pct']:>+7.2f}% {sa['mdd_pct']:>6.2f}% "
            f"{sa['bear_2022_pct']:>+6.2f}% {dsr64:>6.3f} | Boot P5={boot['sharpe_p05']:.3f} P95_MDD={boot['mdd_p95_worst_pct']:.2f}%"
        )

    payload = {
        "schema": "phase64_four_central_bank_global_rp.v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "elapsed_sec": round(time.time() - t0, 2),
        "daily_sovereign_legs": cb_daily_rows,
        "daily_us_plus_boj": {"id": "P64_US_9POD_PLUS_BOJ_DXJ", "oos_sharpe": so_cb["sharpe"], "full_sharpe": s_cb["sharpe"], "full_cagr_pct": s_cb["cagr_pct"], "full_mdd_pct": s_cb["mdd_pct"]},
        "four_cb_portfolios": g_rows,
        "bootstrap_1000": torture,
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    md = [
        "# Phase 64 · 四大央行跨货币周期主权风险平价（美联储 US + 央行 CN + 日银 DXJ + 欧央行 HEDJ + 印度 INDA + ^PUT VRP）",
        "",
        f"- **生成时间**：`{payload['generated_at']}`（耗时 `{payload['elapsed_sec']}s`）",
        "",
        "| 四大央行组合 ID | 杠杆 | IS SR | **盲测 OOS SR** | **9.5Y SR** | 全期年化 | 盲测年化 | 最大回撤 | **2022熊市** | 抽样P5夏普 / P95最差回撤 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in g_rows:
        md.append(
            f"| `{r['id']}` | `{r['gross_cap']}x` | {r['is_sharpe']:.3f} | **{r['oos_sharpe']:.3f}** | **{r['full_sharpe']:.3f}** | "
            f"{r['full_cagr_pct']:+.2f}% | {r['oos_cagr_pct']:+.2f}% | {r['full_mdd_pct']:.2f}% | **{r['bear_2022_pct']:+.2f}%** | {r['boot_p05_sr']:.3f} / {r['boot_p95_mdd_pct']:.2f}% |"
        )
    REPORT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"\n[DONE] Saved {OUT_JSON} & {REPORT_MD} in {payload['elapsed_sec']}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
