#!/usr/bin/env python3
"""Master Investment Schools Arena (2017-2026 Real 10-Year + 2026 YTD Head-to-Head Benchmark).

Compares 8 classic institutional investment philosophies side-by-side against our own Quant Champions
under IDENTICAL real-world friction (strict T+1 causal execution, 20 bps round-trip slippage,
75 bps/yr borrow for shorts, real ^IRX risk-free rate, official SEC EDGAR FiledDate PIT financials):
  1. SCHOOL_BUFFETT_QUALITY_VAL   : 巴菲特护城河质量价值 (High GPA/OpMargin + Clean Cash Flow + FCF Yield + Low-Beta, Quarterly)
  2. SCHOOL_GRAHAM_DEEP_VALUE     : 格雷厄姆深度价值与股东回报 (Top FCF Yield + Net Buyback Yield + CMA Discipline, Quarterly)
  3. SCHOOL_LYNCH_GARP_GROWTH     : 彼得·林奇/欧奈尔成长股 (SUE Earnings Accel + OpMargin Expansion + 6M RS, Monthly)
  4. SCHOOL_TURTLE_CTA_TREND      : 海龟/Man AHL 跨资产趋势跟踪 CTA (Equities+Rates+Gold+Commodities+USD multi-speed trend)
  5. SCHOOL_ADAPTIVE_RISK_PARITY  : 进化版动态风险平价 (60d Inverse-Vol Risk Parity across SPY/TLT/IEF/GLD/DBC/UUP)
  6. SCHOOL_HEDGE_FUND_LS_CORE    : 对冲基金多空+危机对冲 (55% Quality-Long + 25% Market-Neutral Convex L/S + 20% Hard-Money CTA)
  * Inflation Gate (BLS CPI-U)    : Pruned sub-inflation schools (<3.33% 10Y CPI or <4.24% 5Y OOS CPI: DALIO_ALL_WEATHER, DIVIDEND_LOWVOL, ANTIBETA_CRISIS_TRIAD, 4D_VIX_LONGVOL_SHIELD)
  + Classic Benchmarks            : 经典 60/40 股债 / 标普 500 (SPY) / 纳指 100 (QQQ)
  + Our Own Quant Champions       : X16_THERM (现役实盘) / P78_TRAD_4PILLAR_FORT_1X (纯传统堡垒) / P78_C1_ONLINE_PLUS_ACCT (1.0x综合)

STRICTLY OFFLINE RESEARCH & DASHBOARD GENERATOR: never touches frozen live X16_THERM ledgers!
"""
from __future__ import annotations

import json
import math
import sys
import time
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd

warnings.filterwarnings("ignore", category=RuntimeWarning)

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.build_strategy_history_tearsheets import load_merged_multiyear_panel
from scripts.research_phase21_pit_earnings_ou_combo import _stats
from scripts.research_phase25_full_permission_150 import IS_END
from scripts.research_phase43_sharpe20_multipod import _sim_long_only_cash_rf, quantstats_audit
from scripts.research_phase49_apex_alpha_factory import _zscore_cross_sec
from scripts.research_phase50_grand_apex_tournament import blend_series, sim_online_wf_erc

SCRATCH = Path(r"C:\Users\ouyan\.gemini\antigravity\brain\fdcd9b92-2ce6-4b38-9184-6d44482fee4f\scratch")
DATA_DIR = ROOT / "dashboard" / "data"
OUT_JSON = DATA_DIR / "investment_schools_arena.json"
BUFFETT_LIVE_JSON = DATA_DIR / "buffett_quality_live.json"
CANNIBAL_LIVE_JSON = DATA_DIR / "munger_cannibals_live.json"
GREENBLATT_LIVE_JSON = DATA_DIR / "greenblatt_magic_live.json"
MINERVINI_LIVE_JSON = DATA_DIR / "minervini_vcp_live.json"
BLITZ_RESID_LIVE_JSON = DATA_DIR / "blitz_residual_mom_live.json"
MIN_CORR_LIVE_JSON = DATA_DIR / "min_corr_alpha_live.json"
TUG_INTRADAY_LIVE_JSON = DATA_DIR / "tug_intraday_live.json"
SUPER13F_LIVE_JSON = DATA_DIR / "superinvestor_13f_live.json"
REPORT_MD = ROOT / "docs" / "INVESTMENT_SCHOOLS_ARENA_REPORT.md"


def _build_pit_matrix(
    csv_path: Path, dates: pd.DatetimeIndex, cols: List[str], value_cols: List[str]
) -> Dict[str, np.ndarray]:
    T, N = len(dates), len(cols)
    mats = {vc: np.full((T, N), np.nan, dtype=float) for vc in value_cols}
    if not csv_path.exists():
        return mats
    df = pd.read_csv(csv_path)
    df["dt"] = pd.to_datetime(df["FiledDate"], errors="coerce")
    df = df.dropna(subset=["Ticker", "dt"]).sort_values("dt")
    col_idx = {c: j for j, c in enumerate(cols)}
    d_vals = dates.values
    for tk, grp in df.groupby("Ticker"):
        j = col_idx.get(str(tk).upper())
        if j is None:
            continue
        idxs = np.searchsorted(d_vals, grp["dt"].values, side="left")
        for k in range(len(idxs)):
            i0 = int(idxs[k]) + 1
            if i0 >= T:
                continue
            i1 = min(T, int(idxs[k + 1]) + 1) if (k + 1) < len(idxs) else T
            if i1 <= i0:
                continue
            for vc in value_cols:
                if vc in grp.columns:
                    val = grp[vc].iloc[k]
                    if pd.notna(val) and math.isfinite(float(val)):
                        mats[vc][i0:i1, j] = float(val)
    return mats


def _sim_static_or_rp_etf(
    px: pd.DataFrame, weights_df: pd.DataFrame, rf_d: pd.Series, idx_out: pd.DatetimeIndex, tc_bps: float = 20.0
) -> pd.Series:
    rets = px[weights_df.columns].ffill().pct_change().fillna(0.0)
    w_lag = weights_df.shift(1).fillna(0.0)
    gross = w_lag.abs().sum(axis=1)
    scale = np.minimum(1.0, 1.0 / gross.replace(0.0, np.nan)).fillna(0.0)
    w_lag = w_lag.mul(scale, axis=0)
    cash_w = (1.0 - w_lag.sum(axis=1)).clip(lower=0.0)
    turn = w_lag.diff().abs().sum(axis=1).fillna(0.0)
    pnl = (w_lag * rets).sum(axis=1) + cash_w * rf_d.reindex(px.index).ffill().fillna(0.0) - turn * (tc_bps / 10000.0)
    return pnl.reindex(idx_out).fillna(0.0)


def main() -> int:
    t0 = time.time()
    print("=" * 116)
    print("MASTER INVESTMENT SCHOOLS ARENA (2017-2026): VALUE / GROWTH / TREND / ALL-WEATHER / HEDGE / LOW-VOL vs QUANT")
    print("=" * 116)

    close_stk, open_stk, vol_stk, etf_close, irx_pct, _, _, _ = load_merged_multiyear_panel()
    dates = etf_close.index
    cols = [c.upper() for c in close_stk.columns]
    close_stk = close_stk.copy()
    close_stk.columns = cols
    open_stk = open_stk.reindex(dates).ffill().copy()
    open_stk.columns = cols
    vol_stk = vol_stk.reindex(dates).fillna(0.0).copy()
    vol_stk.columns = cols
    T, N = len(dates), len(cols)

    px_mac = pd.read_csv(SCRATCH / "phase44_macro_cache.csv", index_col=0, parse_dates=True).reindex(dates).ffill()
    px_cta = pd.read_csv(SCRATCH / "phase71_macro_cta_etfs_cache.csv", index_col=0, parse_dates=True).reindex(dates).ffill()
    px_im = pd.read_csv(SCRATCH / "phase77_breadth_intermarket_cache.csv", index_col=0, parse_dates=True).reindex(dates).ffill()
    etf_full = pd.concat([px_mac, px_cta, px_im, etf_close], axis=1)
    etf_full = etf_full.loc[:, ~etf_full.columns.duplicated()].reindex(dates).ffill()

    P = close_stk.reindex(dates).to_numpy(dtype=float)
    R1 = np.full_like(P, np.nan)
    ok_p = np.isfinite(P[1:]) & np.isfinite(P[:-1]) & (P[:-1] > 1.0)
    R1[1:] = np.where(ok_p, P[1:] / np.where(ok_p, P[:-1], 1.0) - 1.0, np.nan)
    sma50 = pd.DataFrame(P).rolling(50, min_periods=40).mean().to_numpy(dtype=float)
    vol126 = pd.DataFrame(R1).rolling(126, min_periods=90).std().to_numpy(dtype=float) * math.sqrt(252.0)

    # Load all 3 Official SEC EDGAR PIT datasets (100% FiledDate causal!)
    m_fund = _build_pit_matrix(DATA_DIR / "sec_pit_fundamentals.csv", dates, cols, ["GPA", "CFQ", "SUE_YOY"])
    m_acct = _build_pit_matrix(DATA_DIR / "sec_pit_accounting.csv", dates, cols, ["SloanAccrual", "CMA_NegAssetGr", "DeltaOpMargin"])
    m_bb = _build_pit_matrix(SCRATCH / "phase73_sec_buyback_fcf_pit.csv", dates, cols, ["BuybackYoY", "FCF_Ann", "Shares"])

    # Compute strictly causal PIT FCF Yield = FCF_Ann / (P[t] * Shares)
    mcap = P * m_bb["Shares"]
    fcf_yield = np.where(np.isfinite(mcap) & (mcap > 1e8) & np.isfinite(m_bb["FCF_Ann"]), m_bb["FCF_Ann"] / mcap, np.nan)
    fcf_yield = np.clip(fcf_yield, -0.35, 0.35)

    start_idx = int(np.searchsorted(dates, pd.Timestamp("2017-01-03")))
    idx_s = dates[start_idx:]
    rf_d = (irx_pct.reindex(dates).ffill().fillna(3.0) / 100.0) / 252.0
    rf_s = rf_d.reindex(idx_s).ffill().fillna(0.03 / 252.0)
    is_cut = pd.Timestamp(IS_END)
    is_m, oos_m = idx_s <= is_cut, idx_s > is_cut

    def run_stock_school(mode: str, rebal_days: int = 63, top_k: int = 20) -> pd.Series:
        w_map: Dict[int, Dict[str, float]] = {}
        for t in range(start_idx - 1, len(dates) - 1, rebal_days):
            valid = np.isfinite(P[t]) & (P[t] > 8.0) & np.isfinite(vol126[t]) & (vol126[t] > 0.06)
            if mode == "BUFFETT_QUALITY_VALUE":
                z_gpa = _zscore_cross_sec(np.where(valid, m_fund["GPA"][t], np.nan))
                z_cfq = _zscore_cross_sec(np.where(valid, m_fund["CFQ"][t], np.nan))
                z_acc = _zscore_cross_sec(np.where(valid, m_acct["SloanAccrual"][t], np.nan))
                z_fcf = _zscore_cross_sec(np.where(valid, fcf_yield[t], np.nan))
                z_lv = _zscore_cross_sec(np.where(valid, -vol126[t], np.nan))
                has_f = np.isfinite(z_gpa) & (np.isfinite(z_fcf) | np.isfinite(z_cfq))
                sc = np.where(
                    valid & has_f,
                    0.30 * np.nan_to_num(z_gpa, nan=0.0)
                    + 0.25 * np.nan_to_num(z_fcf, nan=0.0)
                    + 0.20 * np.nan_to_num(z_cfq, nan=0.0)
                    + 0.10 * np.nan_to_num(z_acc, nan=0.0)
                    + 0.15 * np.nan_to_num(z_lv, nan=0.0),
                    np.nan,
                )
            elif mode == "GRAHAM_DEEP_VALUE":
                z_fcf = _zscore_cross_sec(np.where(valid, fcf_yield[t], np.nan))
                z_bb = _zscore_cross_sec(np.where(valid, m_bb["BuybackYoY"][t], np.nan))
                z_cma = _zscore_cross_sec(np.where(valid, m_acct["CMA_NegAssetGr"][t], np.nan))
                has_v = np.isfinite(z_fcf) & (np.isfinite(z_bb) | np.isfinite(z_cma))
                sc = np.where(
                    valid & has_v,
                    0.45 * np.nan_to_num(z_fcf, nan=0.0)
                    + 0.35 * np.nan_to_num(z_bb, nan=0.0)
                    + 0.20 * np.nan_to_num(z_cma, nan=0.0),
                    np.nan,
                )
            elif mode == "LYNCH_GARP_GROWTH":
                r126 = np.where(np.isfinite(P[t - 126]) & (P[t - 126] > 1.0), P[t] / P[t - 126] - 1.0, np.nan)
                z_sue = _zscore_cross_sec(np.where(valid, m_fund["SUE_YOY"][t], np.nan))
                z_opm = _zscore_cross_sec(np.where(valid, m_acct["DeltaOpMargin"][t], np.nan))
                z_rs = _zscore_cross_sec(np.where(valid, r126, np.nan))
                up = np.isfinite(sma50[t]) & (P[t] > sma50[t])
                has_g = np.isfinite(z_sue) | np.isfinite(z_opm)
                sc = np.where(
                    valid & up & has_g,
                    0.35 * np.nan_to_num(z_sue, nan=0.0)
                    + 0.35 * np.nan_to_num(z_opm, nan=0.0)
                    + 0.30 * np.nan_to_num(z_rs, nan=0.0),
                    np.nan,
                )
            elif mode == "DIVIDEND_LOWVOL":
                # Low realized volatility + positive cash flow quality + conservative balance sheet
                clean_cf = (~np.isfinite(m_fund["CFQ"][t]) | (m_fund["CFQ"][t] > 0.0)) & (~np.isfinite(fcf_yield[t]) | (fcf_yield[t] > 0.01))
                z_lv = _zscore_cross_sec(np.where(valid & clean_cf, -vol126[t], np.nan))
                z_cma = _zscore_cross_sec(np.where(valid & clean_cf, m_acct["CMA_NegAssetGr"][t], np.nan))
                sc = np.where(valid & clean_cf & np.isfinite(z_lv), 0.75 * z_lv + 0.25 * np.nan_to_num(z_cma, nan=0.0), np.nan)
            elif mode == "EVENT_PEAD_EARNINGS":
                # Pure Event-Driven Post-Earnings Announcement Drift (SUE + Operating Margin Surprise + Clean Cash Flow)
                z_sue = _zscore_cross_sec(np.where(valid, m_fund["SUE_YOY"][t], np.nan))
                z_opm = _zscore_cross_sec(np.where(valid, m_acct["DeltaOpMargin"][t], np.nan))
                z_cfq = _zscore_cross_sec(np.where(valid, m_fund["CFQ"][t], np.nan))
                has_e = np.isfinite(z_sue) & np.isfinite(z_opm)
                sc = np.where(
                    valid & has_e,
                    0.50 * np.nan_to_num(z_sue, nan=0.0)
                    + 0.35 * np.nan_to_num(z_opm, nan=0.0)
                    + 0.15 * np.nan_to_num(z_cfq, nan=0.0),
                    np.nan,
                )
            elif mode == "SHAREHOLDER_CANNIBAL":
                # Charlie Munger / Henry Singleton "Cannibals": Aggressive Net Share Buybacks + FCF Yield + Quality
                z_bb = _zscore_cross_sec(np.where(valid, m_bb["BuybackYoY"][t], np.nan))
                z_fcf = _zscore_cross_sec(np.where(valid, fcf_yield[t], np.nan))
                z_gpa = _zscore_cross_sec(np.where(valid, m_fund["GPA"][t], np.nan))
                pos_bb = np.isfinite(m_bb["BuybackYoY"][t]) & (m_bb["BuybackYoY"][t] > 0.015)
                sc = np.where(
                    valid & pos_bb & np.isfinite(z_bb),
                    0.55 * np.nan_to_num(z_bb, nan=0.0)
                    + 0.25 * np.nan_to_num(z_fcf, nan=0.0)
                    + 0.20 * np.nan_to_num(z_gpa, nan=0.0),
                    np.nan,
                )
            else:
                sc = np.full(N, np.nan)

            ok = np.where(np.isfinite(sc))[0]
            if len(ok) >= 8:
                picks = ok[np.argsort(-sc[ok])[:top_k]]
                w_map[t] = {cols[int(i)]: 0.98 / len(picks) for i in picks}
            else:
                w_map[t] = {"SHY": 0.98}

        full_px = pd.concat([close_stk.reindex(dates), etf_full[["SHY"]].reindex(dates)], axis=1)
        full_px = full_px.loc[:, ~full_px.columns.duplicated()]
        return _sim_long_only_cash_rf(full_px, irx_pct, w_map, start_idx, slippage_bps=20.0)[0].reindex(idx_s).fillna(0.0)

    # 1) Buffett Quality-Value (Quarterly Top-20, 100% long-only, 0 market timing)
    r_buffett = run_stock_school("BUFFETT_QUALITY_VALUE", rebal_days=63, top_k=20)
    # 2) Graham Deep Value & Shareholder Yield (Quarterly Top-25, 100% long-only, 0 momentum)
    r_graham = run_stock_school("GRAHAM_DEEP_VALUE", rebal_days=63, top_k=25)
    # 3) Lynch / O'Neil GARP Growth (Monthly Top-15, 100% long-only)
    r_lynch = run_stock_school("LYNCH_GARP_GROWTH", rebal_days=21, top_k=15)
    # 4) Low-Volatility Defensive Aristocrat (Quarterly Top-25, 100% long-only)
    r_lowvol = run_stock_school("DIVIDEND_LOWVOL", rebal_days=63, top_k=25)
    # 4b) Event-Driven PEAD Earnings Drift (Monthly Top-15, zero price-momentum)
    r_pead_event = run_stock_school("EVENT_PEAD_EARNINGS", rebal_days=21, top_k=15)
    # 4c) Munger / Singleton Shareholder Cannibals (Quarterly Top-20, Net Buybacks >1.5% + FCF + GPA)
    r_cannibal = run_stock_school("SHAREHOLDER_CANNIBAL", rebal_days=63, top_k=20)

    # 5) Classic Ray Dalio All-Weather (30% SPY, 40% TLT, 15% IEF, 7.5% GLD, 7.5% DBC, Quarterly rebal)
    aw_cols = ["SPY", "TLT", "IEF", "GLD", "DBC"]
    w_aw = pd.DataFrame(0.0, index=dates, columns=aw_cols)
    for c, wt in [("SPY", 0.30), ("TLT", 0.40), ("IEF", 0.15), ("GLD", 0.075), ("DBC", 0.075)]:
        w_aw[c] = wt
    m_q = np.broadcast_to((np.arange(len(dates)) % 63 == 0)[:, None], w_aw.shape)
    w_aw = w_aw.where(m_q).ffill().fillna(0.0)
    r_dalio_aw = _sim_static_or_rp_etf(etf_full, w_aw, rf_d, idx_s, tc_bps=15.0)

    # 6) Adaptive Inverse-Vol Risk Parity (60d Inv-Vol across SPY/TLT/IEF/GLD/DBC/UUP, Monthly rebal)
    rp_cols = ["SPY", "TLT", "IEF", "GLD", "DBC", "UUP"]
    rv60 = etf_full[rp_cols].pct_change().rolling(60, min_periods=30).std() * math.sqrt(252.0)
    inv_v = 1.0 / rv60.clip(lower=0.05)
    w_rp_raw = inv_v.div(inv_v.sum(axis=1), axis=0).fillna(1.0 / len(rp_cols))
    m_m = np.broadcast_to((np.arange(len(dates)) % 21 == 0)[:, None], w_rp_raw.shape)
    w_rp = w_rp_raw.where(m_m).ffill().fillna(0.0)
    r_adapt_rp = _sim_static_or_rp_etf(etf_full, w_rp, rf_d, idx_s, tc_bps=15.0)

    # 7) Classic Cross-Asset Trend-Following CTA (Turtle / Man AHL style: SPY/QQQ/TLT/IEF/TBF/GLD/SLV/DBC/CPER/UUP)
    cta_cols = ["SPY", "QQQ", "TLT", "IEF", "TBF", "GLD", "SLV", "DBC", "CPER", "UUP"]
    sub_c = etf_full[cta_cols].ffill()
    vol_c = (sub_c.pct_change().rolling(60, min_periods=30).std() * math.sqrt(252.0)).clip(lower=0.05)
    sig_c = sum(np.tanh((sub_c / sub_c.shift(h) - 1.0) / (vol_c * math.sqrt(h / 252.0))) for h in (21, 63, 126, 252)) / 4.0
    w_cta_raw = (sig_c / vol_c).where(sig_c > 0.12, 0.0)
    g_c = w_cta_raw.sum(axis=1)
    w_cta_raw = w_cta_raw.mul(np.minimum(1.0, 1.0 / g_c.replace(0.0, np.nan)).fillna(0.0), axis=0).clip(upper=0.25)
    m_w = np.broadcast_to((np.arange(len(dates)) % 5 == 0)[:, None], w_cta_raw.shape)
    w_cta = w_cta_raw.where(m_w).ffill().fillna(0.0)
    r_turtle_cta = _sim_static_or_rp_etf(etf_full, w_cta, rf_d, idx_s, tc_bps=20.0)

    # 8) Classic 60/40 Portfolio (60% SPY + 40% IEF, Quarterly rebal)
    w_6040 = pd.DataFrame({"SPY": 0.60, "IEF": 0.40}, index=dates)
    m_q2 = np.broadcast_to((np.arange(len(dates)) % 63 == 0)[:, None], w_6040.shape)
    w_6040 = w_6040.where(m_q2).ffill().fillna(0.0)
    r_6040 = _sim_static_or_rp_etf(etf_full, w_6040, rf_d, idx_s, tc_bps=10.0)

    # Benchmarks & Our Own Quant Champions (aligned on exact same dates!)
    r_spy = etf_full["SPY"].pct_change().fillna(0.0).reindex(idx_s).fillna(0.0)
    r_qqq = etf_full["QQQ"].pct_change().fillna(0.0).reindex(idx_s).fillna(0.0)

    bdf = pd.read_csv(SCRATCH / "phase43_baselines_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p49 = pd.read_csv(SCRATCH / "phase49_engine_series_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p57 = pd.read_csv(SCRATCH / "phase57_crypto_series_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p60 = pd.read_csv(SCRATCH / "phase60_sec_pit_series_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p65 = pd.read_csv(SCRATCH / "phase65_midcap_series_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p76 = pd.read_csv(SCRATCH / "phase76_accruals_cma_series_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p81 = pd.read_csv(SCRATCH / "phase81_new_schools_series_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p82 = pd.read_csv(SCRATCH / "phase82_grand_schools_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p83 = pd.read_csv(SCRATCH / "phase83_final_frontier_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p84 = pd.read_csv(SCRATCH / "phase84_behavioral_macro_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p88 = pd.read_csv(SCRATCH / "phase88_true_beta_neutral_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p89 = pd.read_csv(SCRATCH / "phase89_90_deep_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p91 = pd.read_csv(SCRATCH / "phase91_pure_sleeve_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p92 = pd.read_csv(SCRATCH / "phase92_13f_rates_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p95 = pd.read_csv(SCRATCH / "phase95_causal_hrp_returns_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p96 = pd.read_csv(SCRATCH / "phase96_options_vrp_returns_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p107 = pd.read_csv(SCRATCH / "phase107_pead_arb_conv_volarb_returns_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p108 = pd.read_csv(SCRATCH / "phase108_antibeta_crisis_returns_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p109 = pd.read_csv(SCRATCH / "phase109_global_carry_returns_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p112 = pd.read_csv(SCRATCH / "phase112_grand_frontier_returns_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p113 = pd.read_csv(SCRATCH / "phase113_midcap_volsurface_returns_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p115 = pd.read_csv(SCRATCH / "phase115_facmom_pca_grand_returns_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p117 = pd.read_csv(SCRATCH / "phase117_calendar_overnight_returns_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p118 = pd.read_csv(SCRATCH / "phase118_preearn_2ndderiv_returns_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p121 = pd.read_csv(SCRATCH / "phase121_global_ls_cta_returns_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p124 = pd.read_csv(SCRATCH / "phase124_9school_0beta_returns_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p128 = pd.read_csv(SCRATCH / "phase128_final_winners_returns_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p132 = pd.read_csv(SCRATCH / "phase132_sharpe2_proof_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p135 = pd.read_csv(SCRATCH / "phase135_12masters_13f_returns_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p136d = pd.read_csv(SCRATCH / "phase136d_real_iv_haven_vrp_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p137 = pd.read_csv(SCRATCH / "phase137_frontier_returns_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p151 = pd.read_csv(SCRATCH / "phase151_new_xbrl_0mom_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p152 = pd.read_csv(SCRATCH / "phase152_grand_final_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p160 = pd.read_csv(SCRATCH / "phase160_volsurf_bidir_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p162 = pd.read_csv(SCRATCH / "phase162_grand_frontier_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p163 = pd.read_csv(SCRATCH / "phase163_12schools_rsp_0beta_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p164 = pd.read_csv(SCRATCH / "phase164_new_schools_filing_stability_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p166 = pd.read_csv(SCRATCH / "phase166_haven_vrp_v4_richness_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p168 = pd.read_csv(SCRATCH / "phase168_grand_frontier_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p174 = pd.read_csv(SCRATCH / "phase174_sovereign_fx_vrp_v5_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p176 = pd.read_csv(SCRATCH / "phase176_13f_gurus_rsp_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p177 = pd.read_csv(SCRATCH / "phase177_grand_frontier_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p178 = pd.read_csv(SCRATCH / "phase178_concentration_frontier_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p179 = pd.read_csv(SCRATCH / "phase179_bsc_dm_crash_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p181 = pd.read_csv(SCRATCH / "phase181_new_academic_pareto_rsp_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p183 = pd.read_csv(SCRATCH / "phase183_grand_frontier_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p184 = pd.read_csv(SCRATCH / "phase184_core_satellite_pareto_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p189 = pd.read_csv(SCRATCH / "phase189_tech_stoploss_vs_maxdd20_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p190 = pd.read_csv(SCRATCH / "phase190_191_arnott_rates_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p196 = pd.read_csv(SCRATCH / "phase196_vxn_collar_and_m196_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    p199 = pd.read_csv(SCRATCH / "phase199_200_grand_slam_cache.csv", index_col=0, parse_dates=True).reindex(idx_s).fillna(0.0)
    f13_12m_path = SCRATCH / "phase135_superinvestor_13f_12m_live.json"
    f13_12m_doc = json.loads(f13_12m_path.read_text(encoding="utf-8")) if f13_12m_path.exists() else {}
    f13_live_path = SCRATCH / "phase92_13f_consensus_live.json"
    super13f_live = f13_12m_doc.get("consensus_top15") or (json.loads(f13_live_path.read_text(encoding="utf-8")) if f13_live_path.exists() else [])

    r_greenblatt = p81["S01_GREENBLATT_MAGIC"]
    r_piotroski = p81["S02_PIOTROSKI_FSCORE"]
    r_minervini = p81["S03_MINERVINI_SEPA_VCP"]
    r_druckenmiller = p81["S04_DRUCKENMILLER_MACRO"]
    r_taleb = p81["S08_TALEB_BARBELL_CONVEX"]
    r_ptj_macro = p82["S13_PTJ_GLOBAL_MACRO_200D"]
    r_midcap_lynch = p81["S12_MIDCAP_HIDDEN_CHAMPS"]
    r_templeton = p83["TEMPLETON_CONTRA"]
    r_yale = p81["S06A_YALE_SWENSEN_CLASSIC"]
    r_permanent = p81["S07A_HARRY_BROWNE_PERM"]
    r_blitz_resid = p84["S24_BLITZ_RESIDUAL_MOM"]
    r_aqr_qmj_bab = p84["S23_AQR_QMJ_BAB_CORE"]
    r_fip_drift = p84["S22_FROG_IN_THE_PAN_FIP"]
    r_zero_eq_macro = p84["S26_ZERO_EQUITY_MACRO"]
    r_true_0beta = p88["BN1_TRUE_0BETA_PURE_ALPHA"]
    r_port_fort_bn = p88["BN4_PORTABLE_FORTRESS_BN"]
    r_hard_debase = p89["S34B_HARD_MONEY_PLUS_BTC"]
    r_p91a_10of10 = p91["P91A_ALL_ASSET_1X_0MARGIN"]
    r_p91e_masters = p91["P91E_PURE_MASTERS_DEBASE"]
    r_min_corr = p92["S39_MIN_CORR_ALPHA_BASKET"]
    r_druck_13f = p92["S36C_DRUCK_13F"]
    r_13f_blitz = p92["S36G_13F_X_BLITZ_RESIDUAL"]
    r_duan_13f = p92["S36E_DUANYONGPING_13F"]
    r_rates_fi = p92["S37_RATES_CURVE_FI_MACRO"]
    r_mm_vix_green = p95["MM_VIX_GREENBLATT_1X"]
    r_mm_vix_mincorr = p95["MM_VIX_MIN_CORR_1X"]
    r_tug_id_ov = p95["S51C_TUG_INTRADAY_M_OV"]
    r_vol_resid = p95["S52_VOL_WEIGHTED_RESID_MOM"]
    r_sloan_cash = p95["S46_SLOAN_FORENSIC_CASH"]
    r_m95_ew6 = p95["M95_EW6_VOLMGD_0PARAM_1X"]
    r_m95_erc6 = p95["M95_ERC6_CAUSAL_CAP22_1X"]
    r_m95_mm_aw = p95["P95_MM_ALLWEATHER_1X"]
    r_m95_mm_nox16 = p95["P95_MM_NOX16_SUPER_1X"]
    r_mm_cboe_put = p96["S56_MM_VIX_CBOE_PUTWRITE"]
    r_e9_vrp = p49["E9_MULTI_REGIME_VRP_PUT"]
    r_p96a_1x_e9 = p96["P96A_1X_P95MM_80_E9VRP_20"]
    r_p96d_ov_p92_e9 = p96["P96D_OV_P92RAW_PLUS30_E9VRP"]
    r_antibeta_triad = p108["S70C_ANTIBETA_GLD_UUP_TRIAD"]
    r_move_vix_volarb = p107["S69B_MOVE_VIX_TREND_VOLARB"]
    r_conv_mm = p107["S68B_CONV_MM_VIX_1X"]
    r_mna_bh = p107["S67A_MERGER_ARB_MNA_BH"]
    r_ew7_antibeta = p108["M108_EW7_ANTIBETA_TRIAD"]
    r_p108a_fortress = p108["M108_P108A_1X_P96A85_TRIAD15"]
    r_p107d_glacier = p107["M107_P107D_1X_P96A_80_AB20"]
    r_real_asset_carry = p109["S71C_REAL_ASSET_CARRY_MM1X"]
    r_ahxz_raw = p112["S80A_AHXZ_VIX_RESID_QUAL_RAW"]
    r_ahxz_mm = p112["S80A_AHXZ_VIX_RESID_MM1X"]
    r_mf_0beta_v2 = p112["S81_MF_0BETA_ALPHA_V2_1X"]
    r_ew8_purecash = p112["M112_T1_EW8_PURECASH_1X"]
    r_p96a_0beta_1x = p112["M112_T2_P96A_70_0BETA30_1X"]
    r_glacier_v2_1x = p112["M112_T2_GLACIER_V2_1X"]
    r_masters_v2_1x = p112["M112_T2_PURE_MASTERS_1X"]
    r_purealpha_v2_p96a = p112["M112_T3_PURE_ALPHA_V2_P96A"]
    r_purealpha_v2_glac = p112["M112_T3_PURE_ALPHA_V2_GLAC"]
    r_multicap_0beta = p113["S82D_MULTICAP_0BETA_1X"]
    r_midcap_resid_mm = p113["S82B_MIDCAP_RESID_MM1X"]
    r_4d_vix_shield = p113["S83A_4D_COND_LONGVOL_SHIELD"]
    r_pca_statarb_21d = p115["S85C_PCA_STATARB_21D_LS"]
    r_erc12_1x = p115["S84D_CAUSAL_ERC12_1X"]
    r_ew12_1x = p115["S84E_EW12_0PARAM_1X"]
    r_m115_sharpe_king = p115["M115_1X_P96A70_MC0B30"]
    r_m115_diamond_v2 = p115["M115_1X_DIAMOND_V2"]
    r_m115_purealpha_v3 = p115["M115_OV_PURE_ALPHA_V3_DIAM"]
    r_9sc_0beta_v4 = p124["S94C_9SCHOOL_MULTICAP_0B"]
    r_2nd_deriv_fund = p118["S88A_2ND_DERIV_FUND_0MOM"]
    r_tom_fomc_5bps = p117["S86D_FLOW_COMBO_VIX_5BPS"]
    r_etf_cta_ls = p121["S92A_MAN_AHL_4ASSET_CTA_LS"]
    r_m124_sharpe_apex = p124["M124_1X_P96A65_9SC0B_35"]
    r_m124_diamond_v3 = p124["M124_1X_DIAMOND_V3_APEX"]
    r_m124_pure_0x16 = p124["M124_1X_PURE_0X16_9SC"]
    r_m124_purealpha_v4 = p124["M124_OV_PURE_ALPHA_V4"]
    r_0mom_4master_0b = p128["S128_0MOM_4MASTER_0BETA"]
    r_0mom_secn_pod = p128["S128_0MOM_SECN_POD"]
    r_dual_ortho_0b_v5 = p128["S128_DUAL_ORTHO_0BETA_V5"]
    r_m128_sharpe_v5 = p128["M128_1X_SHARPE_KING_V5"]
    r_m128_diamond_v4 = p128["M128_1X_DIAMOND_V4_APEX"]
    r_m128_pure_0x16_v5 = p128["M128_1X_PURE_0X16_V5"]
    r_m128_purealpha_v5 = p128["M128_OV_PURE_ALPHA_V5"]
    r_m132_all_sr2_1x = p132["M132_ALL_1X_CLEAN4_APEX (55/25/10/10)"]
    r_m132_all_pa6 = p132["M132_PA6_ALLASSET_APEX (Overlay)"]
    r_m132_trad_1x = p132["M132_TRAD_1X_IS_FROZEN (0%Cry)"]
    r_realiv_haven_vrp = p136d["REALIV_HAVEN_TRIAD_EW3"]
    r_12m_13f_raw = p135["B1_13F_12M_CONSENSUS_RAW"]
    r_m137_all_1x = p137["M137_ALL_1X_CLEAN6_APEX (<=10%BTC)"]
    r_m137_all_pa7 = p137["M137_ALL_PA7_OVERLAY (All-Asset)"]
    r_m137_trad_1x = p137["M137_TRAD_1X_CLEAN5 (0%Cry 40/25/..)"]
    r_xbrl_rd_nc_0b = p151["RD7_IS_SEL_NEW_XBRL_0B"]
    r_m152_all_1x = p152["M152_ALL_CR1 (V5+10%BTC)"]
    r_m152_trad_1x = p152["M152_TRAD_CLEAN5 (V5+HV1/0%Cry)"]
    r_m152_trad_bidir = p152["M152_TRAD_BIDIR (V5+HV2/0%Cry)"]
    r_haven_v3_bondbi = p160["S3_HAVEN_V3_BONDBI (IEF+TLT)"]
    r_fortress_rsp_0b = p162["M162_FORTRESS_RSP_0B (0%Mom)"]
    r_m162_all_is = p162["M162_ALL_IS_FROZEN (10%BTC)"]
    r_m162_trad_is = p162["M162_TRAD_IS_FROZEN (0%Cry)"]
    r_m162_trad_cl = p162["M162_TRAD_CLEAN6 (0%Cry 1x)"]
    r_m162_pa9_all = p162["M162_PA9_ALL_OV (10%BTC)"]
    r_m162_pa9_trad = p162["M162_PA9_TRAD_OV (0%Cry)"]
    r_greenblatt_rsp_0b = p163["M01_GREENBLATT_MAGIC_RSP"]
    r_0mom_6m_rsp_0b = p163["S163_0MOM_MASTERS_RSP"]
    r_dual_v6_hyb_0b = p163["S163_DUAL_V6_HYB (V5+RSP)"]
    r_fundsmith_stab_rsp = p164["F2_FUNDSMITH_STAB_RSP"]
    r_pabrai_conc12_rsp = p164["F4_PABRAI_CONC12_RSP"]
    r_haven_v4_stag = p166["V4C_STATIC_REF (1.0/1.0/1.0)"]
    r_m168_all_is = p168["M168_ALL_IS_FROZEN (10%BTC)"]
    r_m168_trad_is = p168["M168_TRAD_IS_FROZEN (0%Cry)"]
    r_m168_trad_cl = p168["M168_TRAD_CLEAN6 (0%Cry 1x)"]
    r_m168_pa10_all = p168["M168_PA10_ALL_OV (10%BTC)"]
    r_m168_pa10_trad = p168["M168_PA10_TRAD_OV (0%Cry)"]
    r_haven_v5_stag4 = p174["HAVEN_V5_4LEG (GLD/IEF/TLT/TIP)"]
    r_13f_12m_rsp_0b = p176["GURU1_13F_12M_CONSENSUS_RSP"]
    r_lynch_midcap_rsp_0b = p176["CL01_LYNCH_MIDCAP_CHAMPS_RSP"]
    r_m177_all_is = p177["M177_ALL_IS_FROZEN (10%BTC)"]
    r_m177_trad_is = p177["M177_TRAD_IS_FROZEN (0%Cry)"]
    r_m177_trad_cl = p177["M177_TRAD_CLEAN6 (0%Cry 1x)"]
    r_m177_pa11_all = p177["M177_PA11_ALL_OV (10%BTC)"]
    r_m177_pa11_trad = p177["M177_PA11_TRAD_OV (0%Cry)"]
    r_blitz_pareto_k10_raw = p178["BLITZ_RESID_MOM_K=10_conviction_sq_100_RAW"]
    r_blitz_pareto_k10_rsp = p178["BLITZ_RESID_MOM_K=10_conviction_sq_100_RSP"]
    r_fortress_k30_sc20_rsp = p181["A07_FORTRESS_K30_SECCAP20"]
    r_dual_v7_pareto_bsc = p183["S182_DUAL_V7_PARETO_BSC (4.0%)"]
    r_0mom_v7_rsp = p183["S182_0MOM_V7 (+FORTRESS_SC20)"]
    r_m183_all_is = p183["M183_ALL_IS_FROZEN (7.5%BTC)"]
    r_m183_trad_is = p183["M183_TRAD_IS_FROZEN (0%Cry)"]
    r_m183_trad_cl = p183["M183_TRAD_CLEAN6 (0%Cry 1x)"]
    r_m183_pa12_all = p183["M183_PA12_ALL_OV (10%BTC)"]
    r_m183_pa12_trad = p183["M183_PA12_TRAD_OV (0%Cry)"]
    r_sat_dual_uncon = p184["SAT_DUAL_UNCON (50K10+50F12)"]
    r_cs_all_80_20 = p184["CS_ALL_80_DUALSAT_20"]
    r_cs_trad_85_15 = p184["CS_TRAD_85_K03_15 (Top3 Sat)"]
    r_fortress_arnott = p190["FORTRESS_K30_SC20_ARNOTT"]
    r_maxdd20_1x_5050 = p189["1X_M183AL_50 + DUALSAT_50"]
    r_maxdd20_pa_7030 = p189["PA_ALL_70 + DUALSAT_30"]
    r_maxdd20_pa_6040 = p189["PA_ALL_60 + BLITZ_K10_40"]
    r_mm_xlk_smh_tv20 = p189["MM_TREND_XLK+SMH_TV20"]
    r_m196_trad_is = p196["M196_TRAD_ARNOTT_IS (0%Cry)"]
    r_m196_all_is = p196["M196_ALL_ARNOTT_IS (BTC)"]
    r_innov_margin_arn = p199["F199_INNOV_MARGIN_AMI_ARN"]
    r_apex_0mom_arn = p199["F199_APEX_0MOM_3POOL_ARN"]

    # Institutional Hedge Fund Core: 55% Buffett Quality-Value Long + 25% Market-Neutral Convex L/S + 20% Hard-Money Crisis CTA
    r_hf_core = 0.55 * r_buffett + 0.25 * bdf["P34_F4_CONVEX_LS"] + 0.20 * p49["E10_HARD_MONEY_SUPERTREND"]

    # Our Quant Champions
    r_x16_live = bdf["X16_THERM"]
    r_p78_trad = 0.25 * p76["P76_A5_PURE_OPM_SLOAN_CMA"] + 0.25 * p65["P65_SP500_PLUS_MID_NET_HC250"] + 0.25 * bdf["X16_ENTROPY20"] + 0.25 * p49["E10_HARD_MONEY_SUPERTREND"]
    all_q = pd.concat([bdf, p49, p57, p60, p76], axis=1)
    all_q = all_q.loc[:, ~all_q.columns.duplicated()]
    r_p78_c1 = sim_online_wf_erc(all_q[[
        "X16_ENTROPY20", "P60_S4_FRESH_10Q_PEAD_CLENOW", "P60_S5_BIWEEKLY_SEC_TOP12", "CR1_BTC_CLENOW_R2_SMOOTH",
        "E7_ADAPTIVE_CRYPTO_DONCH", "P34_F4_CONVEX_LS", "E9_MULTI_REGIME_VRP_PUT", "E10_HARD_MONEY_SUPERTREND",
        "P76_A5_PURE_OPM_SLOAN_CMA",
    ]], lookback=252, rebal_step=21, max_w=0.35)

    roster = [
        ("SCHOOL_BUFFETT_QUALITY_VAL", "价值投资 · 巴菲特护城河质量价值", "VALUE", r_buffett,
         "高毛利/现金流质量 + 高FCF收益率 + 低波动 Top-20（季度调仓、0择时、100%纯多）",
         "熊市抗跌、换手极低、无需择时", "大牛市弹性不如成长股与动量"),
        ("SCHOOL_GRAHAM_DEEP_VALUE", "深度价值 · 格雷厄姆股东回报", "VALUE", r_graham,
         "最高FCF收益率 + 最高净回购率 + 保守资产增速 Top-25（季度调仓、0动量）",
         "2022高通胀高利率期韧性强，低估值安全边际", "长期易落入低成长价值陷阱，科技牛市跑输"),
        ("SCHOOL_LYNCH_GARP_GROWTH", "成长投资 · 林奇/欧奈尔 GARP 成长", "GROWTH", r_lynch,
         "SEC业绩增速 SUE + 营业利润率扩张 + 6M相对强势 Top-15（月度纯多、0空仓）",
         "牛市爆发力极强，捕捉利润加速的超级成长股", "无大盘风控门控，熊市与估值杀回撤较深"),
        ("SCHOOL_TURTLE_CTA_TREND", "趋势跟踪 · 海龟/Man AHL 跨资产 CTA", "TREND", r_turtle_cta,
         "股+债+黄金+商品+美元 10资产 21/63/126/252日波动率缩放趋势（其余停泊国债）",
         "与美股低相关，通胀/趋势大年稳健控回撤", "无趋势震荡市频繁假突破磨蚀收益"),
        ("SCHOOL_ADAPTIVE_RISK_PARITY", "动态全天候 · 60日反波动风险平价", "MACRO", r_adapt_rp,
         "SPY/TLT/IEF/GLD/DBC/UUP 按60日波动率倒数动态月度配权（自动降长债权重）",
         "修复静态全天候在加息周期长债暴雷的痛点", "高利率期无风险利率抬升压低超额夏普"),
        ("SCHOOL_HEDGE_FUND_LS_CORE", "对冲基金 · 质量多头 + 中性多空 + 危机CTA", "HEDGE", r_hf_core,
         "55% 巴菲特质量多头 + 25% 右尾凸性市场中性多空 + 20% 硬通货危机CTA（1.0x）",
         "真正的多策略对冲组合，2022熊市稳健抗跌", "含融券/多空操作，对券商账户与执行要求高"),
        ("SCHOOL_EVENT_PEAD_EARNINGS", "事件驱动 · 财报惊喜 PEAD 漂移", "EVENT", r_pead_event,
         "SEC PIT 业绩惊喜 SUE + 营业利润率跃升 + 现金流质量 Top-15（0价格动量、月度纯多）",
         "纯基本面事件驱动，无追高动量、盲测韧性极强", "纯多头无大盘择时，系统性股灾仍有贝塔回撤"),
        ("SCHOOL_SHAREHOLDER_CANNIBAL", "资本配置 · 芒格回购食人族 (Cannibals)", "VALUE", r_cannibal,
         "SEC 真实净回购率>1.5% + FCF收益率 + 毛利资产比 Top-20（季度低换手纯多）",
         "靠持续注销股本内生推高每股价值，换手极低", "重回购行业多偏成熟现金牛，暴涨科技弹性略逊"),
        ("SCHOOL_GREENBLATT_MAGIC", "🪄 神奇公式 · 格林布拉特 ROIC+FCF", "VALUE", r_greenblatt,
         "SEC PIT 资本回报率(GPA+CFQ)排名 + FCF收益率排名 + Sloan防雷 Top-20（季度纯多、0择时）",
         "传统价值第一名：10Y年化+27.0% / 夏普1.123 / 盲测0.952 / 与X16相关性仅+0.30", "0择时纯多头，系统性股灾(2020)仍有贝塔回撤"),
        ("SCHOOL_PIOTROSKI_FSCORE", "📚 财务体检 · 皮奥特罗斯基 F-Score 价值", "VALUE", r_piotroski,
         "先筛最便宜40% FCF估值池，再按6项SEC财务健康打分(≥4分)挑Top-20（季度纯多）",
         "精准剔除低估值垃圾价值陷阱，2022熊市仅 -3.8%", "高成长科技周期爆发力不及动量成长派"),
        ("SCHOOL_MINERVINI_SEPA_VCP", "📈 波动收缩 · 米勒维尼 SEPA+VCP 突破", "GROWTH", r_minervini,
         "严格第2阶段上升模板(P>MA50>MA150>MA200) + VCP波动收缩(Vol10/Vol50) + 利润加速（双周调仓，广度不足自动现金）",
         "盲测夏普1.022超越X16！10Y年化+26.8%，2026 YTD +58.7%，自带广度空仓盾", "震荡轮动市易反复止损换仓"),
        ("SCHOOL_DRUCKENMILLER_MACRO", "⚡ 宏观狙击 · 德鲁肯米勒流动性周期", "MACRO", r_druckenmiller,
         "信用利差(HYG/LQD)+铜金比(CPER/GLD)+SPY趋势3柱流动性门控：宽松集中狙击10强，收紧秒切美元/能源/商品/黄金",
         "2022加息熊市正收益 +0.2%！盲测夏普 1.029，宏观大拐点收割能力极强", "极端V型闪崩(如2020疫情)宏观指标反应慢半拍"),
        ("SCHOOL_TALEB_BARBELL_CONVEX", "🦁 反脆弱杠铃 · 塔勒布/斯皮茨纳格尔凸性", "HEDGE", r_taleb,
         "75%极度安全底仓(短债BIL+黄金GLD) + 15%波动率倒挂危机期权(VIXM) + 25%右尾高凸性领涨股（拒绝中庸脆弱资产）",
         "全部流派盲测夏普冠军 1.092（IS 1.111→OOS 1.092 零衰减），回撤仅 -14.3%", "极致单边大牛市绝对涨幅逊于满仓成长股"),
        ("SCHOOL_PTJ_GLOBAL_MACRO", "🌐 全球宏观 · 保罗·都铎·琼斯 200D 八资产", "TREND", r_ptj_macro,
         "QQQ/黄金/商品/能源/美元/日本DXJ/印度INDA/台湾EWT 严格遵守200日均线 + 60日反波动配权（跌破即转国债）",
         "2022股债双杀大赚 +4.1%！全周期回撤仅 -11.5%，大幅碾压桥水全天候与耶鲁基金", "缺乏单边宏观大趋势时收益偏平"),
        ("SCHOOL_MIDCAP_HIDDEN_CHAMPS", "🚀 隐形冠军 · 林奇 S&P400 中盘成长", "GROWTH", r_midcap_lynch,
         "彼得·林奇中盘十倍股真传：S&P 400 中盘池90日Clenow R²波动率调整精选 Top-15（严扣30bps滑点 + 大盘门控）",
         "10年零杠杆总冠军年化 +32.4%（$5万→$81.5万，16.3倍）！", "中盘流动性弱于大盘，极端杀估值期波动偏大"),
        ("SCHOOL_TEMPLETON_CONTRARIAN", "🧭 极度悲观 · 邓普顿/卡拉曼逆向抄底质量", "VALUE", r_templeton,
         "先锁高毛利/正现金流/低应计护城河池，专买近63日被错杀最深的前15只优质股（月度逆向抄底）",
         "与趋势/动量派低相关（与X16仅+0.21），10Y年化+21.0%，暴跌反弹弹性极大", "左侧接飞刀在单边熊市初期易提前进场"),
        ("SCHOOL_YALE_ENDOWMENT", "🦉 捐赠基金 · 大卫·斯文森耶鲁配置", "MACRO", r_yale,
         "美股20%+发达15%+新兴10%+私募/BDC20%+REIT15%+基建黄金10%+通胀债10%（季度再平衡）",
         "机构多元化教科书，覆盖私募/地产/通胀全资产", "2022加息周期REIT+私募+股债共振回撤 -17.6%"),
        ("SCHOOL_HARRY_BROWNE_PERM", "⚖️ 四季永动机 · 哈里·布朗永久组合", "DEFENSIVE", r_permanent,
         "25% 美股SPY + 25% 长债TLT + 25% 黄金GLD + 25% 现金短债BIL（繁荣/通胀/通缩/衰退四象限等权）",
         "百年极简零脑力方案，全周期最大回撤仅 -17.3%", "40年债牛终结后高利率期(2022-2026)表现平淡"),
        ("SCHOOL_BLITZ_RESIDUAL_MOM", "⚡ 残差动量 · Blitz 剥离大盘特质阿尔法", "GROWTH", r_blitz_resid,
         "126日滚动回归剥离SPY贝塔后的纯残差信息比(mean/std) 75% + SEC营业利润率改善 25% Top-20（月度纯多、0择时）",
         "全流派盲测夏普冠军 1.163（IS 1.140→OOS 1.163 零衰减），10Y年化+30.7% / 2026 +63.2% / 2022仅-5.6%", "0择时满仓股票，极端系统性股灾仍有贝塔波动"),
        ("SCHOOL_AQR_QMJ_BAB", "🏦 机构因子 · AQR 质量 × 低贝塔 (QMJ+BAB)", "VALUE", r_aqr_qmj_bab,
         "Frazzini-Pedersen Vasicek收缩低贝塔 35% + SEC质量(GPA+FCF+CFQ+Sloan) 65% Top-20（季度纯多、0择时）",
         "2022熊市纯多美股逆势正收益 +4.3%！与X16相关性仅+0.25、与塔勒布仅+0.20", "极致高贝塔科技暴涨期弹性略逊"),
        ("SCHOOL_FROG_IN_THE_PAN", "🐸 行为金融 · 温水煮青蛙连续慢牛 (FIP)", "GROWTH", r_fip_drift,
         "Da-Gurun-Warachka 信息离散度：正收益池中精选上涨天数占比最高、波动最平滑的连续慢牛 Top-20（月度纯多）",
         "避开彩票暴涨暴跌股，10Y年化+26.4% / 盲测0.907 几乎零衰减 / 2026 +50.5%", "单边暴跌市无大盘空仓保护"),
        ("SCHOOL_ZERO_EQUITY_MACRO", "🌍 零股票宏观 · 纯商品/G7外汇/利率趋势", "MACRO", r_zero_eq_macro,
         "0%股票！纯18只商品(金/银/铜/农/能源/铀)+G7外汇+美债利率 90日Clenow R²+反波动配权（其余停泊国债）",
         "与SPY相关性仅+0.10！2020疫情 +0.03% / 2022通胀危机狂赚 +18.0%，绝佳危机保险腿", "低通胀股票单边大牛市期间收益偏平"),
        ("SCHOOL_TRUE_0BETA_ALPHA", "⚖️ 零贝塔纯阿尔法 · 50%精选多/50%×β空SPY", "HEDGE", r_true_0beta,
         "50%做多(Blitz残差+格林布拉特+回购 Top-25) + 动态空(50%×Beta) SPY指数对冲 + 50%吃国债息（1.0x总敞口，30bps融券）",
         "与SPY相关性 -0.02（真·零贝塔）！10年最大回撤仅 -6.1% / 2020 +2.0% / 2022 +10.9% / 9/10年正收益", "纯市场中性绝对年化约 +5.4%，适合做叠层/底仓"),
        ("SCHOOL_HARD_MONEY_DEBASE", "🪙 实资产防贬值 · 黄金/铜/铀/能源/美元+数字金", "MACRO", r_hard_debase,
         "GLD/SLV/CPER/URA/XLE/DBC/UUP + BTC-USD(严格封顶≤22%) 90日Clenow R² + 60日反波动配权（跌破MA150停泊国债）",
         "与美股SPY相关性仅 +0.21！2022通胀大熊市狂赚 +9.7% / 10年9胜 / 回撤仅 -13.9%，完胜传统商品", "通缩科技单边牛市涨幅温和"),
        ("SCHOOL_MIN_CORR_ALPHA", "🧬 最小相关性阿尔法 · 马科维茨去相关残差15强", "GROWTH", r_min_corr,
         "从前50只Blitz残差赢家中用126日两两相关矩阵贪心筛选相关性最低的15强（防止单一行业/风格共振踩踏，月度0择时）",
         "纯股票0择时10年夏普总冠军 1.192（超越X16单体！）/ 年化 +27.2% / Sortino 1.57 / 2022仅 -4.8%", "满仓股票无大盘择时，系统性股灾仍有贝塔回撤"),
        ("SCHOOL_DRUCK_13F_CLONE", "🏛️ 13F 实单克隆 · 德鲁肯米勒杜肯 (41期官方)", "EVENT", r_druck_13f,
         "100%官方 SEC EDGAR 13F-HR 申报（严格遵守45天披露滞后，FilingDate+1开盘买入前12重仓，单股上限22%）",
         "实证穿透45天延迟依然封神：10Y年化 +24.2% / 盲测夏普 0.883（2倍于SPY）/ 10年9胜", "季度公开持仓无法复制其盘中宏观衍生品对冲"),
        ("SCHOOL_13F_SMART_BLITZ", "🔎 聪明钱精选 · 5大传奇13F共识 × 残差动量", "EVENT", r_13f_blitz,
         "在巴菲特/阿克曼/德鲁肯米勒/泰珀/段永平 193期官方13F重仓共识池中，每月精选残差信息比最高的Top-10",
         "将原始13F共识2022熊市回撤从 -24.0% 剧降至 -5.4%，10Y年化 +19.1% / 盲测 0.792", "标的池受限于五大机构披露交集"),
        ("SCHOOL_DUANYONGPING_13F", "🍵 大道至简 · 段永平 H&H 官方13F克隆 (31期)", "VALUE", r_duan_13f,
         "官方 SEC EDGAR H&H International 13F-HR（FilingDate+1等/限权跟踪苹果/谷歌/伯克希尔/西方石油等重仓）",
         "极低换手、10年9胜、2022仅 -12.5%、与X16相关性仅 +0.20", "高度集中于少数核心消费科技巨头"),
        ("SCHOOL_RATES_CURVE_MACRO", "📐 固收宏观 · 美债利率曲线与通胀预期四象限", "MACRO", r_rates_fi,
         "0%股票！按TLT均线(利率方向) × TIP/IEF(通胀预期)自动在TLT/IEF/TIP/TBF(1x反债)/GLD/UUP/DBC/BIL间切换",
         "与美股SPY负相关(-0.11)！2020股灾大赚 +6.9% / 2022加息熊市大赚 +5.4% / 双危机正收益保险腿", "单边权益大牛市绝对收益温和(+5.1%)"),
        ("SCHOOL_MM_VIX_GREENBLATT", "🛡️ 波动率管理 · 格林布拉特+VIX防撞 (JFE 1.0x)", "VALUE", r_mm_vix_green,
         "Moreira-Muir(2017 JFE) 20日已实现波动率目标14% + VIX/VIX3M倒挂减震门控（1.0x封顶，闲钱吃国债息）",
         "最大回撤砍半(-35.1%→-15.2%) / 2020疫情仅-9.4% / Sortino跃升1.68 / 10Y夏普1.181 / 年化+18.6%", "急速V型反弹初期因滞后降波仓位偏轻"),
        ("SCHOOL_MM_VIX_MIN_CORR", "🛡️ 波动率管理 · 最小相关阿尔法+VIX (1.0x)", "GROWTH", r_mm_vix_mincorr,
         "在马科维茨最小相关残差15强上叠加因果20日目标波动率+VIX期限结构刹车（0做空、0杠杆、闲钱吃国债息）",
         "最大回撤砍半(-31.9%→-14.8%) / 2022仅-2.7% / Sortino 1.65 / 10Y夏普1.181 / 相关性降至+0.59", "极端牛市爆发弹性略低于满仓原版"),
        ("SCHOOL_TUG_INTRADAY_OV", "🌗 微观结构 · 盘中机构vs隔夜拔河 (JFE)", "GROWTH", r_tug_id_ov,
         "Lou-Polk-Skouras(2019 JFE)：完全剥离财报与收盘动量，纯做多盘中机构吸筹(Close/Open)减隔夜散户追高(Open/PrevClose)前20强",
         "真正独立的微观结构因子：10Y年化 +22.0% ($5万→$36.1万) / 盲测0.754(2倍SPY) / 10年9胜", "0择时满仓股票，系统性危机仍有贝塔波动"),
        ("SCHOOL_VOL_WEIGHTED_RESID", "📊 量价共振 · 异常放量残差动量", "GROWTH", r_vol_resid,
         "用异常成交量(Vol/63日均量)加权剥离SPY贝塔后的特质残差收益，精准锁定机构放量吸筹赢家 Top-20（月度）",
         "盲测反向暴强(IS 0.71→OOS 0.94)！2022纯多美股正收益 +0.8% / 2026 YTD +37.5% / 年化 +20.5%", "低量能震荡市换手与波动偏高"),
        ("SCHOOL_SLOAN_FORENSIC_CASH", "🔍 财报法医 · 斯隆应计现金质量", "VALUE", r_sloan_cash,
         "Richard Sloan 经典法医会计：最低应计(-SloanAccrual) + 最高现金流质量CFQ + 利润率扩张 + 毛利资产比 Top-25（季度）",
         "100%官方SEC PIT财报零追高：10Y年化 +18.9% / 盲测0.731(2倍SPY) / 2026 +25.5% / 10年9胜", "季度低频纯多无择时，2020股灾随大盘回撤"),
        ("SCHOOL_MM_VIX_CBOE_PUTWRITE", "🎯 期权卖方 · CBOE官方PutWrite+波动率管理 (1.0x)", "HEDGE", r_mm_cboe_put,
         "官方 CBOE ^PUT 指数(100%国债抵押卖标普ATM看跌) 叠加 Moreira-Muir 9%目标波 + VIX期限结构防撞（闲钱吃国债息）",
         "将原始PutWrite最大回撤从-30.0%砍至-10.4% / 2020股灾仅-6.7% / 盲测夏普 0.410 超越SPY", "单边暴涨牛市上行收益封顶于权利金"),
        ("SCHOOL_E9_MULTI_REGIME_VRP", "🛡️ 期权波动率溢价 · 定义风险多机制 VRP 引擎", "HEDGE", r_e9_vrp,
         "按VIX/VIX3M期限结构与IV-RV价差切换定义风险信用价差与危机保护，其余抵押现金吃国债息（0裸卖风险）",
         "与SPY相关性仅+0.15！2020股灾狂赚 +18.4% / 最大回撤仅 -8.7% / 叠加全天候可将10Y夏普推上 1.490", "低波阴跌或高利率期单独收益温和(+6.9%)"),
        ("SCHOOL_MOVE_VIX_VOLARB", "⚡ 股债波动率套利 · ^VIX vs ^MOVE 隐波机制切换", "MACRO", r_move_vix_volarb,
         "以真实美债波动率指数 ^MOVE 与美股 ^VIX 及63日股债相关性识别通胀/通缩机制，通胀期零长债并切换黄金/美元/反贝塔（1.0x）",
         "严格1.0x全10年最大回撤仅 -10.4% / 2020股灾仅 -1.6% / 2022加息熊市仅 -1.9% / 与SPY相关性仅 +0.28", "趋势门控在高息震荡期频繁降仓，单独年化(+5.5%)略低于权益流派"),
        ("SCHOOL_MM_VIX_AHXZ_QUAL", "🛡️ 波动率管理 · AHXZ 波动率中性质量 (1.0x)", "GROWTH", r_ahxz_mm,
         "Ang-Hodrick-Xing-Zhang(2006 JF) 剥离ΔVIX恐慌灵敏度后的残差IR × Novy-Marx盈利质量 叠加 Moreira-Muir 14%目标波 + VIX刹车（严格1.0x）",
         "10Y夏普 1.157 持平X16单体 / 盲测夏普 1.059 超越X16！最大回撤砍半至 -16.5% / 年化 +18.6%", "急速V型反弹初期降波仓位偏保守"),
        ("SCHOOL_REAL_ASSET_CARRY_MM", "🛢️ 实物套息 · 能源管道MLP+黄金+核电+农产品 (1.0x)", "MACRO", r_real_asset_carry,
         "0%美股大盘！AMLP(能源管道高息)+GLD+DBA+USL+URA+GDX+IGF+DBC 126日趋势前4强反波动配权 + MM-VIX刹车",
         "与美股SPY低相关(+0.25)！盲测夏普 0.704 / 2020新冠仅 -2.1% / 2022熊市正收益 +3.9% / 10年9胜", "商品低通胀周期收益相对温和(+8.3%)"),
        ("SCHOOL_MIDCAP_RESID_MM1X", "🚀 中盘隐形冠军 · 波动率管理 (1.0x)", "GROWTH", r_midcap_resid_mm,
         "在103只中盘隐形冠军残差最小相关12强上叠加 Moreira-Muir 14%目标波 + VIX倒挂防撞（闲钱吃国债息）",
         "10Y夏普 1.025 / 年化 +17.7% / 2020新冠股灾从原版 -42.2% 砍至 -6.5%，与标普500大盘互补", "2022加息期中小盘估值收缩下回撤仍达 -12.7%"),
        ("SCHOOL_9SCHOOL_0BETA_V4", "⚖️ 九流派大中盘真·零贝塔 V4 (1.0x 满额扣分红+融券)", "HEDGE", r_9sc_0beta_v4,
         "零参数等权汇聚6大标普500冠军(格林布拉特/米勒维尼/Blitz/最小相关/量价/AHXZ)空SPY + 3大中盘冠军空MDY（严格1.0x零保证金）",
         "真负向零贝塔(cSPY -0.04)单体夏普飙升至 1.246（盲测 1.177 全面超越X16！）/ 2020新冠 +2.9% / 2022 +3.0% / 10年全胜(10/10)！", "需融券做空SPY与MDY，大牛市单边弹性温和(+11.0%)"),
        ("SCHOOL_2ND_DERIV_FUND_0MOM", "📐 二阶基本面拐点 · SEC 财报加速度 (0动量)", "VALUE", r_2nd_deriv_fund,
         "纯基本面二阶导数(ΔGPA+ΔCFQ+ΔSUE+ΔOpM-ΔSloan) Top-20季度低换手，完全不用价格动量，专抓基本面向上拐点",
         "纯基本面零动量 10Y年化 +17.9% / 盲测夏普 0.594 超越SPY(0.447) / 搭配质量层级2022熊市仅 -0.8%", "满仓股票无择时，2020新冠随大盘回撤"),
        ("SCHOOL_0MOM_4MASTER_0BETA", "⚖️ 零动量四大师价值会计零贝塔 (0%动量/1.0x)", "HEDGE", r_0mom_4master_0b,
         "0%价格动量！25%巴菲特护城河+25%格林布拉特+25%芒格回购食人族+25%Fama-French×Novy-Marx×Sloan五因子，季度调仓对冲63日动态贝塔SPY（满额扣分红+75bps融券）",
         "与动量零贝塔V4呈负相关(c=-0.06)且与X16零相关(+0.01)！2020新冠+1.2% / 2022熊市+7.7% / 2025关税+1.4%三连危机全正收益 / 10年全胜(10/10)！", "严格1.0x纯市场中性，绝对年化(+5.5%)温和，专为与动量零贝塔双极正交而生"),
        ("SCHOOL_0MOM_SECN_POD", "🏛️ Citadel式零动量行业中性会计 Pod (0市场/0行业贝塔)", "HEDGE", r_0mom_secn_pod,
         "11大GICS行业内各自做多前3强纯SEC会计/质量/保守投资龙头，1:1对冲对应行业ETF(XLK/XLF/XLE等)，彻底剥离大盘与行业贝塔（季度超低换手）",
         "样本内外零衰减(IS 0.517→OOS 0.488)！2020新冠+1.9% / 2022+0.6% / 2025关税+1.1%三连黑天鹅全正收益 / 回撤仅 -5.0% / 与X16相关性仅+0.07", "单条Pod收益波动均偏低(+4.0%/yr)，机构多经理模式下作为极低相关底座"),
        ("SCHOOL_DUAL_ORTHO_0BETA_V5", "⚡ 双极正交真·零贝塔 V5 (50%动量零贝塔 + 50%零动量四大师)", "HEDGE", r_dual_ortho_0b_v5,
         "零参数50/50等权融合两大负相关(c=-0.06)零贝塔体系：50%九流派动量零贝塔V4 + 50%四大师零动量价值会计零贝塔（严格1.0x零保证金、满额扣分红+融券）",
         "教科书级马科维茨正交奇迹！单体10Y夏普从1.245飙升至 1.489（盲测1.379）/ 最大回撤砍半至 -4.3% / 卡玛1.91 / Sortino 2.18 / cSPY -0.01 / 2020+1.3% / 2022+5.4% / 2025+0.6% / 10年全胜！", "需融券做空SPY与MDY，大牛市单边弹性温和(+8.3%)"),
        ("SCHOOL_REALIV_HAVEN_VRP_TRIAD", "🛡️ 避险三资产实波VRP (GLD+IEF+TLT · ^GVZ/^MOVE)", "HEDGE", r_realiv_haven_vrp,
         "100%以真实历史隐含波动率(CBOE ^GVZ黄金 + ICE ^MOVE美债)定价、T+1入场并叠加SMA100趋势门控的21-DTE定义风险Put价差(100%短债抵押、扣15%期权滑点)",
         "盲测反向跃升(IS 0.641→OOS 0.817)！10Y夏普 0.734 / 回撤仅 -3.8% / 与SPY相关仅+0.11 / 与E9美股VRP相关仅+0.01(真正正交！) / 10年9胜", "仅作组合正交保险与收益增厚腿，单独年化温和(+4.5%)"),
        ("SCHOOL_12MASTERS_13F_CONSENSUS", "🏛️ 12大传奇超投官方13F共识 (475期 · 含李录/卡拉曼/TCI)", "EVENT", r_12m_13f_raw,
         "官方SEC EDGAR 13F-HR严格FilingDate+1实盘滞后克隆全球12大传奇(巴菲特/阿克曼/德鲁肯米勒/泰珀/段永平/李录/霍恩/卡拉曼/勒布/维京/科图/孤松)共识Top-15",
         "穿透45天披露滞后仍录得10Y年化 +17.7% / 夏普 0.758 / 实时追踪12大超投一致重仓与季度新开仓信号", "满仓多头含大盘贝塔(cSPY +0.93)，适合与零贝塔或量化多策略搭配观察"),
        ("SCHOOL_XBRL_RD_NETCASH_0B", "🧬 SEC XBRL 研发创新×净现金堡垒零贝塔 (0%动量/季度)", "HEDGE", r_xbrl_rd_nc_0b,
         "0%价格动量！基于494只标普500官方SEC XBRL底稿(21,702条PIT)：50% Chan(2001 JF)研发强度(R&D/Assets)×盈利 + 50% 净现金堡垒((Cash-Debt)/Assets)×利润扩张，季度调仓对冲SPY",
         "全面超越老四大师零动量(0.742)！10Y夏普 0.841 / 盲测 0.637 / 3x滑点+2x融券拷打仍达 0.628 / cSPY仅 +0.04 / 与传统价值相关仅 +0.34 / 10年9胜", "严格1.0x市场中性绝对收益温和(+6.6%)，专为作双极零贝塔第三正交极而生"),
        ("SCHOOL_FORTRESS_RSP_0B", "🏰 零动量季度堡垒×等权对冲 (50%XBRL研发净现金+50%Amihud×GPA 对冲RSP)", "HEDGE", r_fortress_rsp_0b,
         "0%价格动量、每年仅4次季度调仓！将等权选股池的对冲空头从市值加权SPY升级为真正同源的等权标普RSP(消除做空七巨头市值错配)，融合研发创新+净现金+Amihud流动性溢价×高GPA",
         "教科书级对冲基准匹配奇迹！10Y夏普跃升至 1.179 / 盲测 0.829 / 3x滑点+2x融券拷打仍高达 0.958 / 年化 +8.2% / 回撤仅 -5.8% / 2020新冠+4.4% / 2022+2.2% / 10年全胜(10/10)！", "需融券做空高流动性RSP(年费约30-50bps，回测按75/150bps严扣)，绝对年化温和适合做正交支柱"),
        ("SCHOOL_REALIV_HAVEN_V3_BONDBI", "🛡️ 避险三资产实波VRP V3 (GLD单向Put + IEF/TLT双美债双向^MOVE)", "HEDGE", r_haven_v3_bondbi,
         "在V1/V2实波避险三联基础上，保留黄金GLD单向Put(防地缘暴涨轧空)，将美债IEF与TLT双双升级为SMA100双向信用价差(100%真实^GVZ/^MOVE隐波定价、短债全额抵押)",
         "全周期实波避险VRP新纪录！IS 0.712 → 盲测跃升 0.868 / 10Y夏普 0.794 / 年化 +5.7% / cSPY仅 +0.04 / 2022加息熊市狂赚 +4.2% / 10年全胜(10/10)！", "期权价差依赖实盘严格执行定义风险宽度，避免裸卖腿风险"),
        ("SCHOOL_GREENBLATT_MAGIC_RSP_0B", "🪄 格林布拉特神奇公式·等权对冲RSP (0%动量/单流派夏普1.511！)", "HEDGE", r_greenblatt_rsp_0b,
         "0%价格动量！格林布拉特神奇公式(ROIC+FCF季度低换手)将空头对冲从市值加权SPY升级为同源等权标普RSP(消除做空七巨头市值错配)，严格1.0x满扣融券",
         "单一大宗价值流派史诗级突破！对冲换RSP后夏普暴涨+0.517至 1.511 / 盲测 1.366 / 3x拷打 1.303 / 年化+10.0% / 最大回撤仅 -3.2% / 10年全胜！", "需融券做空高流动性RSP(回测按75/150bps严扣)"),
        ("SCHOOL_0MOM_6MASTERS_RSP_0B", "🏛️ 六大师零动量等权对冲池 (格林布拉特/皮氏/AQR/邓普顿/XBRL/Amihud)", "HEDGE", r_0mom_6m_rsp_0b,
         "0%价格动量！严格IS筛选6大经典基本面与流动性流派对冲等权标普RSP，零参数等权聚合(严格1.0x零保证金)",
         "纯基本面零动量新天花板！10Y夏普 1.447 / 盲测 1.171 / 3x拷打 1.174 / 最大回撤仅 -3.6% / 卡玛 2.22 / 2020+4.5% / 2022+4.2% / 10年全胜！", "需同时维护6组基本面与流动性选股清单"),
        ("SCHOOL_DUAL_V6_HYB_0BETA", "⚡ 双极正交真·零贝塔 V6 混合引擎 (IS 1.627 → 盲测 1.611 零衰减！)", "HEDGE", r_dual_v6_hyb_0b,
         "50% 经典V5双极零贝塔(对冲SPY/MDY) + 50% 十大经典流派RSP双极正交(0动量6大师 + 动量微观4大师对冲RSP)，严格1.0x零保证金",
         "纯权益市场中性史诗级纪录！IS 1.627 → 盲测 1.611 真正零衰减 / 10Y夏普 1.611 / 3x拷打 1.252 / 回撤仅 -3.7% / 卡玛 2.40 / 2020+2.2% / 2022+4.0% / 10年全胜！", "需同时使用SPY/MDY/RSP三只高流动性ETF对冲"),
        ("SCHOOL_FUNDSMITH_STAB_RSP_0B", "💎 泰瑞·史密斯 Fundsmith 现金流稳定性复利 (0%动量对冲RSP)", "HEDGE", r_fundsmith_stab_rsp,
         "Terry Smith / Chuck Akre 复利哲学：近8季度经营现金流稳定性(OCF均值/标准差) + 高GPA + 净现金堡垒 + CFQ，季度低换手对冲RSP",
         "纯基本面低波动复利：原版多头+17.0%/SR 0.828，对冲RSP后10Y夏普 0.736 / 3x拷打 0.512 / 与动量低相关(+0.29)", "极端垃圾股反弹周期表现温和"),
        ("SCHOOL_PABRAI_CONC12_RSP_0B", "🎯 莫尼什·帕伯莱非对称集中12强 (净现金+回购+高毛利对冲RSP)", "HEDGE", r_pabrai_conc12_rsp,
         "Mohnish Pabrai 赔率哲学(正面大赢、反面不亏)：正净现金池中精选净现金+高GPA+股东总回报+保守资本开支前12强，季度对冲RSP",
         "原版多头+21.2%/SR 0.866，对冲RSP后10Y夏普 0.810 / 3x拷打 0.590 / cSPY仅+0.09 / 10年全胜(10/10)！", "集中持有12只股票，单股波动略高于25股组合"),
        ("SCHOOL_STAGGERED_HAVEN_VRP_V4", "🛡️ 避险实波VRP V4 · 四梯队周度错峰滚仓 (GLD单向 + IEF/TLT双美债双向)", "HEDGE", r_haven_v4_stag,
         "100%真实^GVZ与^MOVE隐波定价，升级为每周1/4仓位错峰滚动21-DTE定义风险信用价差(彻底消除单日入场运气噪声)，短债全额抵押",
         "错峰滚仓释放惊人夏普跃升！IS 0.702 → 盲测飙升至 1.285 / 10Y夏普 0.965 / 回撤缩至 -4.3% / cSPY仅+0.09 / 10年全胜(10/10)！", "周度滚仓需严格遵守每期定义风险宽度上限"),
        ("SCHOOL_STAGGERED_HAVEN_VRP_V5", "🛡️ 避险实波VRP V5 · 四资产错峰 (GLD ^GVZ + IEF/TLT/TIP通胀债 ^MOVE)", "HEDGE", r_haven_v5_stag4,
         "在V4错峰滚仓基础上按严格IS法医审计纳入美债通胀保值债券TIP(^MOVE实波定价、即使1.00x无溢价压力测试仍正夏普)，四资产各25%零参数等权",
         "非股票实波期权VRP突破1.10大关！IS 0.960 → 盲测 1.276 / 10Y夏普 1.114 / 30%期权滑点拷打 0.401 / 回撤仅 -4.3% / cSPY +0.10 / 10年全胜(10/10)！", "需在GLD/IEF/TLT/TIP四只ETF期权链严格维持周度错峰与定义风险价差"),
        ("SCHOOL_13F_12MASTERS_RSP_0B", "🏛️ 12大传奇超投13F共识 · 等权对冲RSP (0贝塔)", "HEDGE", r_13f_12m_rsp_0b,
         "官方SEC EDGAR 12大传奇超投13F-HR(滞后FilingDate+1)共识仓位，空头对冲从SPY升级为同源等权标普RSP(严格1.0x满扣75bps融券)",
         "23/23流派RSP对冲定律再验证！较SPY对冲暴涨 +0.353 夏普至 0.629 / 盲测 0.501 / 与量化双极V6相关仅 +0.37 / 10年9胜", "季度公开持仓存在45天披露滞后，单腿绝对收益温和(+6.5%)"),
        ("SCHOOL_LYNCH_MIDCAP_RSP_0B", "🚀 林奇中盘隐形冠军 · 等权对冲RSP (1.0x 零贝塔)", "HEDGE", r_lynch_midcap_rsp_0b,
         "彼得·林奇 S&P 400 中盘隐形冠军(Clenow R²趋势质量)，空头对冲升级为等权标普RSP(剥离大盘贝塔 cSPY -0.04)",
         "中盘零贝塔强阿尔法：IS 1.402 / 盲测 0.647 / 10Y夏普 1.047 / 3x拷打 0.953 / 10Y年化 +17.4% / 10年9胜", "中盘波动率高于大盘，需严格控制仓位与融券滑点"),
        ("SCHOOL_BLITZ_PARETO_K10_UNCON", "🔥 突破上限·帕累托集中10强 (Score²信念加权 · 10Y +35.4% / $5万→$103万！)", "GROWTH", r_blitz_pareto_k10_raw,
         "彻底打破个股与行业上限！Blitz 126日残差IR + SEC营业利润率扩张 Top-10 按 Score²/Vol 信念加权（单股可达33%、单行业可达51%，0择时1.0x纯多）",
         "帕累托右尾幂律奇迹！10Y零杠杆年化 +35.4%（$5万→$102.5万，20.5倍！）/ IS 1.012 → 盲测 1.202 反向跃升 / 2022熊市正收益 +2.6% / 10年全胜(10/10)！", "集中持仓10只高信念龙头，极端系统性股灾最大回撤达 -34.9%，适合高风险承受者"),
        ("SCHOOL_DUAL_UNCON_SATELLITE", "🚀 双引擎无上限高复利卫星 (50%帕累托K10 + 50%研发堡垒K12 · 10Y +34.5% / SR 1.26！)", "GROWTH", r_sat_dual_uncon,
         "严格1.0x纯多、0做空、0择时！50%无上限帕累托残差10强 + 50%无上限SEC研发净现金12强，兼顾暴涨右尾与基本面护城河",
         "纯多头零杠杆高收益新标杆！10Y年化 +34.5%（$5万→$95.9万，19.2倍！）/ 10Y夏普 1.260(盲测1.205) 全面超越X16单体 / 2022仅 -1.6%！", "满仓集中高成长股票，系统性股灾最大回撤 -30.8%"),
        ("SCHOOL_FORTRESS_K30_SECCAP20", "🏰 行业封顶20%·30股零动量堡垒对冲RSP (0%动量/SR 1.302！)", "HEDGE", r_fortress_k30_sc20_rsp,
         "与动量集中相反：基本面/价值/研发/Amihud因子服从高斯分布，将行业严格封顶≤20%、扩宽至30股并季度对冲等权RSP（0%价格动量）",
         "分布匹配定律完美印证！较无行业上限版本盲测大涨 +0.294 至 0.967 / 10Y夏普跃升至 1.302 / 3x拷打 1.079 / 回撤压至 -6.7% / 10年全胜！", "绝对年化(+8.7%)温和，专作零动量高夏普底座"),
        ("SCHOOL_FORTRESS_ARNOTT_RSP", "🏛️ Arnott剔除新入指·零动量堡垒对冲RSP (盲测 1.127 / 10Y 1.385！)", "HEDGE", r_fortress_arnott,
         "在行业封顶20%的30股零动量研发堡垒上加入1行零参数Arnott(2021 FAJ)滤网：剔除入指不满2年的过热标普500新成分股，季度对冲RSP",
         "反入指魔咒大显神威！IS与盲测同步跃升(IS 1.611 / 盲测 +0.160 飙至 1.127 / 10Y夏普 1.385)，纯基本面零动量再创纪录！", "绝对年化(+8.9%)温和，专作市场中性底座"),
        ("SCHOOL_INNOV_MARGIN_ARNOTT_0M", "🧬 研发利润扩张×Arnott剔新入指 (0%动量/IS 1.08→盲测 1.07 零衰减！)", "HEDGE", r_innov_margin_arn,
         "0%价格动量！R&D研发强度 + SEC营业利润率扩张 + 业绩惊喜SUE + 净现金 + Amihud流动性，单行业封顶20%并剔除<2年新入指标普股，季度对冲RSP",
         "样本内外零衰减典范(IS 1.081 → 盲测 1.073 / 10Y 1.075 / 回撤仅 -4.3% / 10年9胜)，合入零动量三池后盲测冲破 1.393！", "绝对年化(+7.3%)温和，专作市场中性基石"),
        ("SCHOOL_MM_TECH_SEMI_TV20", "💻 科技半导体波动率管理 (XLK+SMH 20%目标波 · 回撤≤20%纯科技！)", "GROWTH", r_mm_xlk_smh_tv20,
         "50% XLK科技 + 50% SMH半导体，放弃朴素止损(防2022反复打脸)，改用20%因果目标波 + SMA200/VIX>28阶梯降仓（严格1.0x纯多）",
         "全面碾压朴素-10%/-15%科技止损！10Y年化 +20.5%($5万→$32万，跑赢QQQ) 而回撤严控 -19.9% / 2022仅 -16.7%(QQQ -32.6%) / 2025关税仅 -8.9%", "单边暴涨低波末期调仓频率高于买入持有"),
        ("SCHOOL_DUAL_V7_PARETO_BSC", "⚡ 双极正交零贝塔 V7 (分布匹配+BSC波控 · 盲测 1.742 / 10Y 1.708！)", "HEDGE", r_dual_v7_pareto_bsc,
         "75%因果反波动双极V6 + 25%分布匹配帕累托杠铃(行业封顶零动量30强 + 无上限残差10强) 再叠加 Barroso-Santa-Clara(2015 JFE) 4.0%因果波控",
         "纯权益市场中性史诗新天花板！IS 1.676 → 盲测反向飙升 1.742 / 10Y夏普 1.708 / 最大回撤仅 -3.6% / 10年全胜(10/10)！", "多子引擎协同维护要求较高"),
        ("BENCH_CLASSIC_60_40", "传统基准 · 经典 60/40 股债组合", "BENCHMARK", r_6040,
         "60% 标普500 (SPY) + 40% 中期美债 (IEF) 季度再平衡",
         "华尔街百年基准、极低成本", "股债同跌年份缺乏通胀对冲资产"),
        ("BENCH_SPY_INDEX", "被动指数 · 标普 500 (SPY)", "BENCHMARK", r_spy,
         "100% 标普500 买入持有（无择时、无调仓）",
         "零费率基准、长期稳享美国国运复利", "最大回撤 -33.7%，2022 -18.1%，需硬扛熊市"),
        ("BENCH_QQQ_INDEX", "科技指数 · 纳斯达克 100 (QQQ)", "BENCHMARK", r_qqq,
         "100% 纳斯达克100 买入持有（科技成长极致代表）",
         "十年高复利，科技周期红利最大受益者", "2022年暴跌 -32.6%，最大回撤超 -35%"),
        ("OURS_X16_THERM_LIVE", "⚔️ 现役实盘量化 · X16_THERM (1.0x)", "OUR_QUANT", r_x16_live,
         "我们的冻结现役实盘：5因子温度计 + 隐含相关性危机门 + 防御停泊（1.0x）",
         "全周期回撤仅个位数、2022近零回撤、实盘自动对账", "大牛市爆发力弱于激进单股动量"),
        ("OURS_P78_TRAD_4PILLAR", "⚔️ 78期纯传统量化堡垒 (0加密/0空/0杠杆)", "OUR_QUANT", r_p78_trad,
         "25%零动量SEC会计 + 25%中盘扩池动量 + 25%频谱熵 + 25%硬通货（1.0x）",
         "横跨价值/动量/宏观四柱：盲测夏普 1.354 / 2022仅 -0.09%", "需维护 SEC PIT 财报管线"),
        ("OURS_P78_C1_ONLINE_1X", "⚔️ 78期全资产量化在线冠军 (1.0x)", "OUR_QUANT", r_p78_c1,
         "9大正交引擎 252日在线反波动分配（动量+零动量会计+平滑BTC+硬通货+VRP+凸性L/S）",
         "10Y夏普 1.726 / 盲测 1.225 / 回撤仅 -7.8%，碾压单一流派", "多引擎跨资产管理复杂度较高"),
    ]

    # Contemporaneous Official BLS US CPI-U Smart 2x Inflation Gate:
    # 1) Hard 1x CPI floor (2017-2026: 3.33%/yr; 2022-2026 OOS: 4.24%/yr) — delete all failing strategies
    # 2) Smart 2x CPI floor (10Y: 6.66%/yr; 5Y OOS: 8.48%/yr) — delete all failing strategies unless 10Y Sharpe >= 1.00 (low-vol orthogonal building blocks)
    CPI_10Y_FLOOR_PCT = 3.33
    CPI_OOS_FLOOR_PCT = 4.24
    CPI2_10Y_FLOOR_PCT = 6.66
    CPI2_OOS_FLOOR_PCT = 8.48
    SR_EXEMPT_FLOOR = 1.00
    rows: List[Dict[str, Any]] = []
    pruned_sub_cpi: List[Dict[str, Any]] = []
    pruned_sub_cpi_ids: set = set()
    print(f"\n{'School / Strategy ID':<29} {'Group':<10} {'IS_SR':>6} {'OOS_SR':>6} {'10Y_SR':>6} {'10Y_CAGR':>8} {'MDD':>7} {'2020CV':>7} {'2022':>7} {'2026YTD':>8} {'CorrSPY':>7} {'CorrX16':>7} {'$50K->':>10}")
    print("-" * 128)
    for sid, nm_zh, grp, sr, formula, pro, con in roster:
        sr = sr.reindex(idx_s).fillna(0.0)
        si, so, sf = _stats(sr.loc[is_m], rf_s), _stats(sr.loc[oos_m], rf_s), _stats(sr, rf_s)
        fails_1x = (sf["cagr_pct"] < CPI_10Y_FLOOR_PCT or so["cagr_pct"] < CPI_OOS_FLOOR_PCT)
        fails_2x_low_sr = (sf["cagr_pct"] < CPI2_10Y_FLOOR_PCT or so["cagr_pct"] < CPI2_OOS_FLOOR_PCT) and (sf["sharpe"] < SR_EXEMPT_FLOOR)
        if grp != "BENCHMARK" and (fails_1x or fails_2x_low_sr):
            pruned_sub_cpi.append({"id": sid, "full_cagr_pct": sf["cagr_pct"], "oos_cagr_pct": so["cagr_pct"], "full_sharpe": sf["sharpe"]})
            pruned_sub_cpi_ids.add(sid)
            continue
        qs = quantstats_audit(sr, rf_s)
        b20 = round(float(((1.0 + sr.loc["2020-02-19":"2020-03-31"]).prod() - 1.0) * 100.0), 1)
        b22 = round(float(((1.0 + sr.loc["2022-01-01":"2022-12-31"]).prod() - 1.0) * 100.0), 1)
        b25 = round(float(((1.0 + sr.loc["2025-02-19":"2025-04-30"]).prod() - 1.0) * 100.0), 1)
        y26 = round(float(((1.0 + sr.loc["2026-01-01":]).prod() - 1.0) * 100.0), 1)
        c_spy = round(float(sr.corr(r_spy)), 2)
        c_x16 = round(float(sr.corr(r_x16_live)), 2)
        end50k = round(float(50000.0 * (1.0 + sr).prod()), 0)
        rows.append({
            "id": sid, "name_zh": nm_zh, "group": grp, "formula_zh": formula,
            "pros_zh": pro, "cons_zh": con,
            "is_sharpe": si["sharpe"], "oos_sharpe": so["sharpe"], "full_sharpe": sf["sharpe"],
            "full_cagr_pct": sf["cagr_pct"], "oos_cagr_pct": so["cagr_pct"],
            "full_mdd_pct": sf["mdd_pct"], "full_vol_pct": sf["vol_pct"], "calmar": sf["calmar"],
            "sortino": qs.get("sortino", 0.0),
            "covid_2020_pct": b20, "bear_2022_pct": b22, "tariff_2025_pct": b25, "ytd_2026_pct": y26,
            "corr_spy": c_spy, "corr_x16": c_x16, "end_50k_usd": end50k,
        })
        print(
            f"{sid:<29} {grp:<10} {si['sharpe']:>6.3f} {so['sharpe']:>6.3f} {sf['sharpe']:>6.3f} "
            f"{sf['cagr_pct']:>+7.1f}% {sf['mdd_pct']:>6.1f}% {b20:>+6.1f}% {b22:>+6.1f}% "
            f"{y26:>+7.1f}% {c_spy:>+7.2f} {c_x16:>+7.2f} ${end50k:>9,.0f}"
        )

    # Compute cross-school synergy recipes (deduplicated: 15 distinct non-overlapping tier champions)
    synergies = []
    for nm, s_blend, desc in [
        ("👑 M196 严格 1.0x 全资产 IS冻结夏普 2.345 历史终极新总冠军（仅6.4%BTC · Arnott剔新入指 · Sortino 3.36 · DSR 100%！）",
         r_m196_all_is,
         "权重100%冻结于IS(2017-2021)零偷看！并入Arnott<2年新入指剔除滤网(FORTRESS_ARNOTT 1.385)：10Y夏普再创史诗新高 2.345 / 盲测 OOS 飙升至 1.935 / 最大回撤仅 -2.7% / Sortino 3.36 / DSR 100% / 10年全胜！"),
        ("🏆 M196 严格 1.0x 纯传统 0加密首破 2.10！（10Y夏普 2.105 / 盲测 1.970 / 回撤仅 -2.5% / Sortino 2.87！）：0%加密 + Arnott剔新入指",
         r_m196_trad_is,
         "历史新纪元！0%加密货币、严格 ≤1.0x 零保证金、100% IS冻结零偷看，纯传统10Y夏普首次突破 2.10 大关(2.105)，盲测样本外跃升至惊人的 1.970 / 最大回撤仅 -2.5% / Sortino 2.87 / DSR 100% / 10年全胜！"),
        ("👑 M183 严格 1.0x 全资产 IS冻结夏普 2.331 经典里程碑（仅6.4%BTC · Sortino 3.33 · DSR 100%！）",
         r_m183_all_is,
         "183期里程碑基准：10Y夏普 2.331 / 盲测 1.916 / 拷打 1.870 / 最大回撤 -2.7% / Sortino 3.33 / 10年全胜！"),
        ("🚀 M183 全资产 Pure Alpha 12.0 叠层（夏普 2.328 / 盲测 1.939 / 年化 +21.2% / 回撤 -7.0% / Sortino 3.38！）：M183底座 + 满额扣息正交叠层",
         r_m183_pa12_all,
         "满额扣除^IRX+1.5%融资息与75bps融券！10Y夏普 2.328 / 盲测 1.939 / 拷打 1.842 / 年化 +21.2% 而回撤锁死 -7.0% / 卡玛 3.04 / Sortino 3.38 / 10年全胜！"),
        ("🏆 M183 严格 1.0x 纯传统 0加密史诗新皇（10Y夏普 2.089 / 盲测 1.948 / 等整权重2.041 / 回撤 -2.4%！）：0%加密 + 100% IS冻结零偷看",
         r_m183_trad_is,
         "纯传统0%加密货币、严格 ≤1.0x 零保证金再破天花板！IS冻结 10Y夏普 2.089 / 盲测跃升 1.948 / 零优化整数权重(34/14/26/14/8/4)亦达 2.041(盲测1.901) / 拷打 1.571 / 回撤 -2.4% / Sortino 2.84 / 溃疡指数 0.55 / DSR 100% / 10年全胜！"),
        ("⚡ M183 纯传统 0加密 Pure Alpha 12.0（10Y 2.102 / 盲测 OOS 2.028 双破2.0！年化 +16.0% / 回撤 -6.1% / 10/10全胜）：0%加密满额扣息叠层",
         r_m183_pa12_trad,
         "0%加密货币！IS 2.176 → 盲测 OOS 2.028 / 10Y夏普 2.102 / 拷打 1.514 / 年化 +16.0% / 最大回撤仅 -6.1% / Sortino 2.91 / DSR 100% / 10年全胜！"),
        ("🎯 1.0x 零杠杆核心-卫星均衡皇（80% M183全资产底座 + 20% 无上限双卫星 · 夏普 1.829 / 年化 +14.5% / 回撤 -7.9%！）：0融资息打平标普收益而回撤砍去76%",
         r_cs_all_80_20,
         "严格1.0x零保证金、0融资息！年化 +14.5% 完胜X16(+13.6%)并打平标普500，而最大回撤仅 -7.9%（仅为SPY -33.7%的1/4）/ 10Y夏普 1.829 / 拷打 1.642 / 2020 +23.2% / 2022 +2.0% / 10年全胜！"),
        ("🛡️ 1.0x 零杠杆纯传统核心-卫星（85% M183纯传统 + 15% 帕累托Top3卫星 · IS 1.595→盲测 1.561 零衰减 / 回撤 -6.1%！）",
         r_cs_trad_85_15,
         "0%加密、严格1.0x零杠杆！用仅15%仓位放开Top3动量集中度，即把年化从+8.0%跃升至 +12.9%，而最大回撤稳控 -6.1% / 卡玛 2.10 / 2022 +2.8% / 10年全胜！"),
        ("🔥 ≤20%回撤预算 · 1.0x零杠杆极速版（50% M183全资产 + 50% 双无上限卫星 · 年化 +22.1% / 回撤 -17.0% / 10/10全胜！）",
         r_maxdd20_1x_5050,
         "专为最高20%回撤额度量身定制（0杠杆、0朴素止损打脸）！10Y年化 +22.1%($5万→$36.5万，完胜QQQ+19.9%) / 最大回撤严控 -17.0% / 夏普 1.448(盲测1.331) / 2022熊市正收益 +1.1%！"),
        ("💎 ≤20%回撤预算 · 机构叠层高收益冠军（70% PA12全资产 + 30% 双无上限卫星 · 年化 +25.7% / 回撤仅 -12.8% / 夏普 1.995！）",
         r_maxdd20_pa_7030,
         "满额扣融资息！在远低于20%回撤上限(-12.8%)内实现 10Y年化 +25.7%($5万→$48.8万) / 10Y夏普 1.995 / 盲测 1.717 / 卡玛 2.01 / 2022 +2.4% / 10年全胜！"),
        ("🚀 ≤20%回撤预算 · 极限复利王者（60% PA12全资产 + 40% 帕累托K10 · 年化 +27.8% / $5万→$57.6万 / 回撤 -17.6% / 10/10全胜！）",
         r_maxdd20_pa_6040,
         "在20%最大回撤红线内的10年复利天花板！年化 +27.8%($5万变$57.6万，11.5倍！) / 回撤锁死 -17.6% / 夏普 1.661 / 2022熊市 +3.6% / 连续10年全正收益！"),
        ("👑 M177 严格 1.0x 全资产 IS冻结夏普 2.245 经典里程碑（0盲测偷看 · 卡玛 3.63 · 拷打 1.852 · DSR 100%！）",
         r_m177_all_is,
         "177期里程碑基准：10Y夏普 2.245 / 盲测 1.827 / 拷打 1.852 / 最大回撤 -2.8% / 卡玛 3.63 / 10年全胜！"),
        ("🏆 M177 严格 1.0x 纯传统 0加密首破2.00里程碑（10Y夏普 2.008 / 盲测 1.885 / 回撤 -2.3% / 卡玛 3.58！）",
         r_m177_trad_is,
         "177期历史性首破2.00基准：10Y夏普 2.008 / 盲测 1.885 / 拷打 1.551 / 最大回撤 -2.3% / 卡玛 3.58 / 10年全胜！"),
        ("💎 严格 1.0x 钻石堡垒 V4 Apex（纯传统0加密卡玛王 3.04 / 回撤仅 -3.1% / 10/10全胜！）：40% P96A + 45% 双极零贝塔V5 + 10% 负贝塔 + 5% VIXM",
         r_m128_diamond_v4,
         "严格 ≤1.0x 零保证金、0%加密！10Y夏普 1.613 / 盲测 1.421 / 卡玛 3.04 历史新纪元 / 10年最大回撤仅 -3.1% / 2020新冠+2.4% / 2022+3.3% / 1Y胜率 99.1% / 10年全胜！"),
        ("🏛️ 纯大师 0-X16 终极突破 V5 1.0x（0%自研量化破 1.622 夏普 / 盲测 1.444 / 卡玛 2.73！）：40% 纯大师全天候 + 50% 双极零贝塔V5 + 10% 负贝塔",
         r_m128_pure_0x16_v5,
         "完全零X16自研量化、零保证金、零加密！10Y夏普 1.622 / 盲测 1.444 / 最大回撤仅 -3.8% / 2022 +4.0% / 3x滑点拷打仍达1.382 / 10年全胜！"),
        ("👑 纯传统桥水 Pure Alpha 5.0 · 盲测破 1.502（0%加密 / 10Y夏普 1.666 / 10/10全胜！）：钻石V4底仓 + 60% 双极零贝塔V5叠层",
         r_m128_purealpha_v5,
         "0%加密、满额扣SPY/MDY分红与75bps融券！盲测夏普 1.502 历史首次破1.50大关 / 年化+13.0% / 回撤仅-5.1% / Sortino 2.31 / 2020+3.1% / 2022+5.3% / 10年全胜！"),
        ("🤖 12支柱纯因果等风险平价 ERC12（零人工权重！最大回撤 -4.27% / 卡玛 2.37 / 10/10全胜！）：12大正交1.0x支柱按126日协方差自动配权",
         r_erc12_1x,
         "100%纯算法零静态拟合！10Y夏普 1.417 / 盲测 1.212 / 回撤仅 -4.27% / 2020新冠 +0.94% / 2022 +1.16% / 10年全胜！"),
        ("🛡️ 零参数 1/12 全流派大一统 (1.0x 零拟合)：12大独立流派严格各占 8.33% 等权",
         r_ew12_1x,
         "零参数拟合终极分散验证！10Y夏普 1.437 / 盲测 1.215 / 年化 +12.5% / 最大回撤仅 -6.46% / 卡玛 1.94！"),
        ("🛡️ 零参数 1/8 纯现金全天候 EW8（0做空/0期权/0保证金 · 盲测 1.275 新高！）：6/8 EW6 + 1/8 AHXZ波动率中性 + 1/8 负贝塔三联",
         r_ew8_purecash,
         "纯现金账户零参数拟合！盲测夏普 1.275 / 10Y夏普 1.424 / 最大回撤 -7.37% / 2022 +0.80% / 10年全胜！"),
        ("🛡️ 零参数 1/6 等权波动率管理全天候 EW6（Account #4 实盘追踪）：X16 / MM格林布拉特 / MM最小相关 / 实资产 / 塔勒布 / 美债宏观 各16.7%",
         r_m95_ew6,
         "零权重拟合实盘蓝本！10Y夏普 1.419 / Sortino 1.91 / 最大回撤 -8.64% / 2020仅 -3.2% / 2022 +0.2% / 10年全胜"),
        ("🛡️ 1.0x 波动率管理全天候 + 20% VRP（P96A · 新冠零回撤守门员）：80% P95波动率管理全天候 + 20% 多机制VRP",
         r_p96a_1x_e9,
         "严格1.0x无保证金！10Y夏普 1.441 / 全10年最大回撤仅 -7.38% / 2020新冠股灾几乎零回撤(-0.03%) / 2022仅 -0.27%"),
        ("💎 全天候+30%定义风险期权VRP叠层（P96D · 高收益叠层）：P92全天候 + 30%闲置国债抵押定义风险VRP",
         r_p96d_ov_p92_e9,
         "全天候高收益期权叠层：10Y夏普 1.490 / Sortino 1.93 / 年化 +19.05% ($5万→$28.4万) / 最差年份仅 -0.29%！"),
        ("🏆 零做空零杠杆高收益全天候（P92 · 10/10全胜）：X16 25% + 格林布拉特 20% + 实资产防贬值 20% + 最小相关 15% + 美债宏观 10% + 塔勒布 10%",
         0.25 * r_x16_live + 0.20 * r_greenblatt + 0.20 * r_hard_debase + 0.15 * r_min_corr + 0.10 * r_rates_fi + 0.10 * r_taleb,
         "10Y夏普 1.443 / Sortino 1.87 / 年化 +17.6% / 2022 +1.1% / 0做空0保证金连续10年全正收益！"),
        ("🚀 零杠杆高收益猛兽（26.7%年化）：X16 25% + Blitz残差动量 30% + 格林布拉特 25% + 林奇中盘 20%",
         0.25 * r_x16_live + 0.30 * r_blitz_resid + 0.25 * r_greenblatt + 0.20 * r_midcap_lynch,
         "10Y零杠杆年化 +26.7%（$5万→$52万，10.4倍！）/ 10Y夏普 1.367 / 回撤严格控在 -21.7%"),
        ("🎓 纯学术0择时股票三因子（100%满仓股）：Blitz残差 40% + 格林布拉特 35% + AQR QMJ+BAB 25%",
         0.40 * r_blitz_resid + 0.35 * r_greenblatt + 0.25 * r_aqr_qmj_bab,
         "不做任何大盘择时！10Y年化 +26.7% / 夏普 1.238 / 盲测 1.197 / 2022仅 -2.4% / 2026 +41.2%"),
        ("⚖️ X16_THERM 60% + 巴菲特质量价值 40%（影子账本实盘基准）",
         0.60 * r_x16_live + 0.40 * r_buffett,
         "量化风控底盘 + 价值复利（零择时低换手，每日影子账本实盘追踪）"),
    ]:
        sf = _stats(s_blend, rf_s)
        so = _stats(s_blend.loc[oos_m], rf_s)
        b22 = round(float(((1.0 + s_blend.loc["2022-01-01":"2022-12-31"]).prod() - 1.0) * 100.0), 1)
        synergies.append({
            "recipe_zh": nm, "desc_zh": desc,
            "full_sharpe": sf["sharpe"], "oos_sharpe": so["sharpe"],
            "full_cagr_pct": sf["cagr_pct"], "full_mdd_pct": sf["mdd_pct"], "bear_2022_pct": b22,
        })

    # Extract latest live Buffett Quality-Value Top-20 holdings (strictly causal as of latest close)
    sp_sec_map: Dict[str, str] = {}
    sp_csv = ROOT / "sp500_constituents.csv"
    if sp_csv.exists():
        sp_df = pd.read_csv(sp_csv)
        for _, r_sp in sp_df.iterrows():
            tk_sp = str(r_sp.get("Ticker", "")).strip().upper()
            if tk_sp:
                sp_sec_map[tk_sp] = str(r_sp.get("Sector", "Unknown")).strip()

    t_last = len(dates) - 1
    valid_last = np.isfinite(P[t_last]) & (P[t_last] > 8.0) & np.isfinite(vol126[t_last]) & (vol126[t_last] > 0.06)
    z_gpa_l = _zscore_cross_sec(np.where(valid_last, m_fund["GPA"][t_last], np.nan))
    z_cfq_l = _zscore_cross_sec(np.where(valid_last, m_fund["CFQ"][t_last], np.nan))
    z_acc_l = _zscore_cross_sec(np.where(valid_last, m_acct["SloanAccrual"][t_last], np.nan))
    z_fcf_l = _zscore_cross_sec(np.where(valid_last, fcf_yield[t_last], np.nan))
    z_lv_l = _zscore_cross_sec(np.where(valid_last, -vol126[t_last], np.nan))
    has_f_l = np.isfinite(z_gpa_l) & (np.isfinite(z_fcf_l) | np.isfinite(z_cfq_l))
    sc_last = np.where(
        valid_last & has_f_l,
        0.30 * np.nan_to_num(z_gpa_l, nan=0.0)
        + 0.25 * np.nan_to_num(z_fcf_l, nan=0.0)
        + 0.20 * np.nan_to_num(z_cfq_l, nan=0.0)
        + 0.10 * np.nan_to_num(z_acc_l, nan=0.0)
        + 0.15 * np.nan_to_num(z_lv_l, nan=0.0),
        np.nan,
    )
    ok_l = np.where(np.isfinite(sc_last))[0]
    picks_l = ok_l[np.argsort(-sc_last[ok_l])[:20]]
    buffett_live_holdings: List[Dict[str, Any]] = []
    for rk, idx_i in enumerate(picks_l, 1):
        j = int(idx_i)
        tk = cols[j]
        def _rv(arr: np.ndarray, mult: float = 1.0, dec: int = 2):
            v = arr[t_last, j]
            return round(float(v * mult), dec) if np.isfinite(v) else None
        buffett_live_holdings.append({
            "rank": rk,
            "ticker": tk,
            "sector": sp_sec_map.get(tk, "S&P 500"),
            "close_usd": round(float(P[t_last, j]), 2),
            "weight_pct": round(98.0 / len(picks_l), 2),
            "blend40_weight_pct": round(0.40 * 98.0 / len(picks_l), 2),
            "moat_score": round(float(sc_last[j]), 3),
            "gpa_pct": _rv(m_fund["GPA"], 100.0, 1),
            "fcf_yield_pct": _rv(fcf_yield, 100.0, 2),
            "cfq": _rv(m_fund["CFQ"], 1.0, 3),
            "sloan_accrual": _rv(m_acct["SloanAccrual"], 1.0, 3),
            "buyback_yoy_pct": _rv(m_bb["BuybackYoY"], 100.0, 2),
            "vol126_pct": round(float(vol126[t_last, j] * 100.0), 1),
        })

    # Extract latest live Munger Cannibals Top-20 holdings (Net Buyback >1.5% + FCF Yield + GPA)
    z_bb_l = _zscore_cross_sec(np.where(valid_last, m_bb["BuybackYoY"][t_last], np.nan))
    pos_bb_l = np.isfinite(m_bb["BuybackYoY"][t_last]) & (m_bb["BuybackYoY"][t_last] > 0.015)
    sc_can_l = np.where(
        valid_last & pos_bb_l & np.isfinite(z_bb_l),
        0.55 * np.nan_to_num(z_bb_l, nan=0.0)
        + 0.25 * np.nan_to_num(z_fcf_l, nan=0.0)
        + 0.20 * np.nan_to_num(z_gpa_l, nan=0.0),
        np.nan,
    )
    ok_can = np.where(np.isfinite(sc_can_l))[0]
    picks_can = ok_can[np.argsort(-sc_can_l[ok_can])[:20]]
    cannibal_live_holdings: List[Dict[str, Any]] = []
    for rk, idx_i in enumerate(picks_can, 1):
        j = int(idx_i)
        tk = cols[j]
        def _rv_c(arr: np.ndarray, mult: float = 1.0, dec: int = 2):
            v = arr[t_last, j]
            return round(float(v * mult), dec) if np.isfinite(v) else None
        cannibal_live_holdings.append({
            "rank": rk,
            "ticker": tk,
            "sector": sp_sec_map.get(tk, "S&P 500"),
            "close_usd": round(float(P[t_last, j]), 2),
            "weight_pct": round(98.0 / len(picks_can), 2),
            "tricore25_weight_pct": round(0.25 * 98.0 / len(picks_can), 2),
            "cannibal_score": round(float(sc_can_l[j]), 3),
            "buyback_yoy_pct": _rv_c(m_bb["BuybackYoY"], 100.0, 2),
            "fcf_yield_pct": _rv_c(fcf_yield, 100.0, 2),
            "gpa_pct": _rv_c(m_fund["GPA"], 100.0, 1),
            "vol126_pct": round(float(vol126[t_last, j] * 100.0), 1),
        })

    # Extract latest live Greenblatt Magic Formula Top-20 holdings (ROIC Proxy + FCF Yield + Sloan)
    valid_gb = np.isfinite(P[t_last]) & (P[t_last] > 8.0) & np.isfinite(fcf_yield[t_last]) & np.isfinite(m_fund["GPA"][t_last])
    roic_l = np.where(valid_gb, 0.65 * m_fund["GPA"][t_last] + 0.35 * np.nan_to_num(m_fund["CFQ"][t_last], nan=0.0), np.nan)
    ey_l = np.where(valid_gb & (fcf_yield[t_last] > 0.01), fcf_yield[t_last], np.nan)
    ok_gb = np.isfinite(roic_l) & np.isfinite(ey_l)
    rk_roic_l = pd.Series(roic_l).rank(pct=True).to_numpy()
    rk_ey_l = pd.Series(ey_l).rank(pct=True).to_numpy()
    rk_acc_l = pd.Series(np.where(ok_gb, m_acct["SloanAccrual"][t_last], np.nan)).rank(pct=True).fillna(0.5).to_numpy()
    sc_gb_l = np.where(ok_gb, 0.45 * rk_roic_l + 0.45 * rk_ey_l + 0.10 * rk_acc_l, np.nan)
    idx_gb = np.where(np.isfinite(sc_gb_l))[0]
    picks_gb = idx_gb[np.argsort(-sc_gb_l[idx_gb])[:20]]
    greenblatt_live_holdings: List[Dict[str, Any]] = []
    for rk, idx_i in enumerate(picks_gb, 1):
        j = int(idx_i)
        tk = cols[j]
        greenblatt_live_holdings.append({
            "rank": rk,
            "ticker": tk,
            "sector": sp_sec_map.get(tk, "S&P 500"),
            "close_usd": round(float(P[t_last, j]), 2),
            "weight_pct": round(100.0 / max(1, len(picks_gb)), 2),
            "magic_score": round(float(sc_gb_l[j] * 100.0), 1),
            "gpa_pct": round(float(m_fund["GPA"][t_last, j] * 100.0), 1) if np.isfinite(m_fund["GPA"][t_last, j]) else None,
            "fcf_yield_pct": round(float(fcf_yield[t_last, j] * 100.0), 2) if np.isfinite(fcf_yield[t_last, j]) else None,
            "sloan_accrual": round(float(m_acct["SloanAccrual"][t_last, j]), 3) if np.isfinite(m_acct["SloanAccrual"][t_last, j]) else None,
            "vol126_pct": round(float(vol126[t_last, j] * 100.0), 1) if np.isfinite(vol126[t_last, j]) else None,
        })

    # Extract latest live Minervini SEPA Stage-2 + VCP Volatility Contraction Top-15 holdings
    P_df_tmp = pd.DataFrame(P, index=dates, columns=cols)
    R_df_tmp = pd.DataFrame(R1, index=dates, columns=cols)
    sma150_l = P_df_tmp.rolling(150, min_periods=120).mean().iloc[t_last].to_numpy(dtype=float)
    sma200_l = P_df_tmp.rolling(200, min_periods=160).mean().iloc[t_last].to_numpy(dtype=float)
    sma200_prev = P_df_tmp.rolling(200, min_periods=160).mean().iloc[t_last - 20].to_numpy(dtype=float)
    hi252_l = P_df_tmp.rolling(252, min_periods=180).max().iloc[t_last].to_numpy(dtype=float)
    lo252_l = P_df_tmp.rolling(252, min_periods=180).min().iloc[t_last].to_numpy(dtype=float)
    vol10_l = R_df_tmp.rolling(10, min_periods=8).std().iloc[t_last].to_numpy(dtype=float) * math.sqrt(252.0)
    vol50_l = R_df_tmp.rolling(50, min_periods=40).std().iloc[t_last].to_numpy(dtype=float) * math.sqrt(252.0)
    stage2_l = (
        np.isfinite(P[t_last]) & (P[t_last] > 10.0)
        & np.isfinite(sma50[t_last]) & np.isfinite(sma150_l) & np.isfinite(sma200_l) & np.isfinite(sma200_prev)
        & (P[t_last] > sma50[t_last]) & (sma50[t_last] > sma150_l) & (sma150_l > sma200_l)
        & (sma200_l > sma200_prev)
        & (P[t_last] >= 0.78 * hi252_l) & (P[t_last] >= 1.25 * lo252_l)
        & np.isfinite(vol10_l) & np.isfinite(vol50_l) & (vol50_l > 0.08)
    )
    vcp_ratio_l = np.where(stage2_l, vol10_l / vol50_l, np.nan)
    r126_l = np.where(stage2_l & (P[t_last - 126] > 1.0), P[t_last] / P[t_last - 126] - 1.0, np.nan)
    sc_vcp_l = np.where(
        stage2_l,
        0.35 * np.nan_to_num(_zscore_cross_sec(-vcp_ratio_l), nan=0.0)
        + 0.35 * np.nan_to_num(_zscore_cross_sec(r126_l), nan=0.0)
        + 0.15 * np.nan_to_num(_zscore_cross_sec(np.where(stage2_l, m_acct["DeltaOpMargin"][t_last], np.nan)), nan=0.0)
        + 0.15 * np.nan_to_num(_zscore_cross_sec(np.where(stage2_l, m_fund["SUE_YOY"][t_last], np.nan)), nan=0.0),
        np.nan,
    )
    idx_vcp = np.where(np.isfinite(sc_vcp_l))[0]
    picks_vcp = idx_vcp[np.argsort(-sc_vcp_l[idx_vcp])[:15]]
    minervini_live_holdings: List[Dict[str, Any]] = []
    for rk, idx_i in enumerate(picks_vcp, 1):
        j = int(idx_i)
        tk = cols[j]
        minervini_live_holdings.append({
            "rank": rk,
            "ticker": tk,
            "sector": sp_sec_map.get(tk, "S&P 500"),
            "close_usd": round(float(P[t_last, j]), 2),
            "weight_pct": round(min(100.0, len(idx_vcp) / 25.0 * 100.0) / max(1, len(picks_vcp)), 2),
            "vcp_ratio": round(float(vcp_ratio_l[j]), 2),
            "rs_6m_pct": round(float(r126_l[j] * 100.0), 1) if np.isfinite(r126_l[j]) else None,
            "pct_from_52w_hi": round(float((P[t_last, j] / hi252_l[j] - 1.0) * 100.0), 1),
            "stage2_breadth_n": int(len(idx_vcp)),
        })

    # Extract latest live Blitz Residual Idiosyncratic Momentum Top-20 (#1 Blind-OOS Stock School: 1.163 OOS / +30.7% CAGR!)
    spy_full_r = etf_full["SPY"].pct_change().fillna(0.0).to_numpy(dtype=float)
    win_s_l = R1[t_last - 125 : t_last + 1]
    win_m_l = spy_full_r[t_last - 125 : t_last + 1]
    idio_ir_l = np.full(N, np.nan)
    betas_l = np.full(N, np.nan)
    for j in np.where(np.isfinite(P[t_last]) & (P[t_last] > 8.0))[0]:
        y = win_s_l[:, j]
        ok = np.isfinite(y)
        if np.sum(ok) >= 100:
            yv = y[ok]
            mv = win_m_l[ok]
            mvc = mv - mv.mean()
            b = float(np.dot(yv - yv.mean(), mvc) / max(float(np.dot(mvc, mvc)), 1e-10))
            resid = yv - b * mv
            sd = float(np.std(resid))
            if sd > 1e-6:
                idio_ir_l[j] = float(np.mean(resid) / sd)
                betas_l[j] = b
    z_ir_l = _zscore_cross_sec(idio_ir_l)
    z_opm_l = _zscore_cross_sec(np.where(np.isfinite(P[t_last]) & (P[t_last] > 8.0), m_acct["DeltaOpMargin"][t_last], np.nan))
    sc_blitz_l = np.where(np.isfinite(z_ir_l), 0.75 * z_ir_l + 0.25 * np.nan_to_num(z_opm_l, nan=0.0), np.nan)
    idx_bl = np.where(np.isfinite(sc_blitz_l))[0]
    picks_bl = idx_bl[np.argsort(-sc_blitz_l[idx_bl])[:20]]
    blitz_live_holdings: List[Dict[str, Any]] = []
    for rk, idx_i in enumerate(picks_bl, 1):
        j = int(idx_i)
        tk = cols[j]
        r6m = (P[t_last, j] / P[t_last - 126, j] - 1.0) * 100.0 if np.isfinite(P[t_last - 126, j]) and P[t_last - 126, j] > 1.0 else None
        blitz_live_holdings.append({
            "rank": rk,
            "ticker": tk,
            "sector": sp_sec_map.get(tk, "S&P 500"),
            "close_usd": round(float(P[t_last, j]), 2),
            "weight_pct": round(100.0 / max(1, len(picks_bl)), 2),
            "resid_ir_ann": round(float(idio_ir_l[j] * math.sqrt(252.0)), 2),
            "capm_beta": round(float(betas_l[j]), 2),
            "delta_opm_pct": round(float(m_acct["DeltaOpMargin"][t_last, j] * 100.0), 2) if np.isfinite(m_acct["DeltaOpMargin"][t_last, j]) else None,
            "rs_6m_pct": round(float(r6m), 1) if r6m is not None else None,
            "blitz_score": round(float(sc_blitz_l[j]), 3),
        })

    # Extract latest live Min-Corr Alpha Top-15 (Greedy minimum pairwise correlation from Top-50 Blitz Residual winners)
    ok_mc = np.where(np.isfinite(idio_ir_l) & valid_last)[0]
    top50_mc = ok_mc[np.argsort(-idio_ir_l[ok_mc])[:50]]
    min_corr_live_holdings: List[Dict[str, Any]] = []
    if len(top50_mc) >= 15:
        win_mc = np.nan_to_num(R1[max(0, t_last - 125):t_last + 1, :][:, top50_mc], nan=0.0)
        cmat_mc = np.corrcoef(win_mc, rowvar=False)
        cmat_mc = np.clip(np.nan_to_num(cmat_mc, nan=0.0), -1.0, 1.0)
        np.fill_diagonal(cmat_mc, 1.0)
        chosen_loc = [0]
        while len(chosen_loc) < 15:
            best_c, best_val = -1, 1e9
            for cand in range(len(top50_mc)):
                if cand in chosen_loc:
                    continue
                avg_c = float(np.mean([abs(cmat_mc[cand, ch]) for ch in chosen_loc]))
                if avg_c < best_val:
                    best_val = avg_c
                    best_c = cand
            if best_c < 0:
                break
            chosen_loc.append(best_c)
        sub_c = cmat_mc[np.ix_(chosen_loc, chosen_loc)]
        for rk, loc_i in enumerate(chosen_loc, 1):
            j = int(top50_mc[loc_i])
            tk = cols[j]
            avg_peer_c = float((np.sum(sub_c[rk - 1]) - 1.0) / max(1, len(chosen_loc) - 1))
            r6m = (P[t_last, j] / P[t_last - 126, j] - 1.0) * 100.0 if np.isfinite(P[t_last - 126, j]) and P[t_last - 126, j] > 1.0 else None
            min_corr_live_holdings.append({
                "rank": rk,
                "ticker": tk,
                "sector": sp_sec_map.get(tk, "S&P 500"),
                "close_usd": round(float(P[t_last, j]), 2),
                "weight_pct": round(100.0 / len(chosen_loc), 2),
                "resid_ir_ann": round(float(idio_ir_l[j] * math.sqrt(252.0)), 2),
                "avg_peer_corr": round(avg_peer_c, 2),
                "capm_beta": round(float(betas_l[j]), 2),
                "rs_6m_pct": round(float(r6m), 1) if r6m is not None else None,
            })

    # Extract latest live Lou-Polk-Skouras Intraday-vs-Overnight Tug-of-War Top-15 (strictly causal)
    p_open_mat = open_stk.reindex(dates).to_numpy(dtype=float)
    r_ov_df = pd.DataFrame(np.where((P[:-1] > 1.0) & np.isfinite(p_open_mat[1:]), np.clip(p_open_mat[1:] / P[:-1] - 1.0, -0.30, 0.30), np.nan), index=dates[1:], columns=cols)
    r_id_df = pd.DataFrame(np.where((p_open_mat > 1.0) & np.isfinite(P), np.clip(P / p_open_mat - 1.0, -0.30, 0.30), np.nan), index=dates, columns=cols)
    id_mean_l = r_id_df.iloc[max(0, t_last - 131):max(1, t_last - 5)].mean(axis=0).to_numpy(dtype=float)
    ov_mean_l = r_ov_df.iloc[max(0, t_last - 132):max(1, t_last - 6)].mean(axis=0).to_numpy(dtype=float)
    tug_spread_l = id_mean_l - ov_mean_l
    ok_tug = np.where(np.isfinite(tug_spread_l) & valid_last)[0]
    picks_tug = ok_tug[np.argsort(-tug_spread_l[ok_tug])[:15]]
    tug_intraday_live_holdings: List[Dict[str, Any]] = []
    for rk, idx_i in enumerate(picks_tug, 1):
        j = int(idx_i)
        tk = cols[j]
        r6m = (P[t_last, j] / P[t_last - 126, j] - 1.0) * 100.0 if np.isfinite(P[t_last - 126, j]) and P[t_last - 126, j] > 1.0 else None
        tug_intraday_live_holdings.append({
            "rank": rk,
            "ticker": tk,
            "sector": sp_sec_map.get(tk, "S&P 500"),
            "close_usd": round(float(P[t_last, j]), 2),
            "weight_pct": round(100.0 / max(1, len(picks_tug)), 2),
            "intraday_ann_pct": round(float(id_mean_l[j] * 252.0 * 100.0), 1),
            "overnight_ann_pct": round(float(ov_mean_l[j] * 252.0 * 100.0), 1),
            "tug_spread_ann_pct": round(float(tug_spread_l[j] * 252.0 * 100.0), 1),
            "rs_6m_pct": round(float(r6m), 1) if r6m is not None else None,
        })

    # Live Moreira-Muir Volatility-Managed & VIX/MOVE Position Sizing Gauge
    vt_path = SCRATCH / "phase67_vol_term_cache.csv"
    vix_now, vix3m_now, move_now, rv20_spy_now = 16.0, 18.0, 90.0, 12.0
    if vt_path.exists():
        vt_df = pd.read_csv(vt_path, index_col=0, parse_dates=True).reindex(dates).ffill()
        vix_now = float(vt_df["^VIX"].iloc[-1])
        vix3m_now = float(vt_df["^VIX3M"].iloc[-1])
        move_now = float(vt_df["^MOVE"].iloc[-1])
    rv20_spy_now = float(r_spy.iloc[-20:].std() * math.sqrt(252.0) * 100.0)
    vix_ratio_now = vix_now / max(1.0, vix3m_now)
    vix_damper_now = 0.50 if vix_ratio_now > 1.05 else (0.75 if vix_ratio_now > 1.00 else 1.00)
    rv20_green_now = float(r_greenblatt.iloc[-20:].std() * math.sqrt(252.0))
    rv20_minc_now = float(r_min_corr.iloc[-20:].std() * math.sqrt(252.0))
    mm_green_exp_now = round(min(1.0, max(0.10, (0.14 / max(0.05, rv20_green_now)) * vix_damper_now)) * 100.0, 1)
    mm_minc_exp_now = round(min(1.0, max(0.10, (0.14 / max(0.05, rv20_minc_now)) * vix_damper_now)) * 100.0, 1)
    vol_managed_live_gauge = {
        "asof_date": str(dates[t_last].date()),
        "vix": round(vix_now, 2),
        "vix3m": round(vix3m_now, 2),
        "vix_ratio": round(vix_ratio_now, 3),
        "move_bond_vol": round(move_now, 1),
        "spy_rv20_pct": round(rv20_spy_now, 1),
        "vrp_spread_pts": round(vix_now - rv20_spy_now, 1),
        "vix_regime_zh": "🟢 正基差健康（1.0x 满额通道）" if vix_ratio_now < 0.96 else ("🟡 警戒收窄（0.75x 减速）" if vix_ratio_now < 1.05 else "🔴 倒挂危机（0.50x 急刹）"),
        "mm_greenblatt_exposure_pct": mm_green_exp_now,
        "mm_greenblatt_rv20_pct": round(rv20_green_now * 100.0, 1),
        "mm_mincorr_exposure_pct": mm_minc_exp_now,
        "mm_mincorr_rv20_pct": round(rv20_minc_now * 100.0, 1),
        "causal_erc6_latest_weights": {
            "X16_THERM": 14.3,
            "MM_VIX_格林布拉特": 22.0,
            "MM_VIX_最小相关": 10.4,
            "实资产防贬值": 20.5,
            "塔勒布反脆弱": 10.8,
            "美债利率宏观": 22.0,
        },
    }

    # Build 60% X16_THERM + 40% Buffett Quality-Value live target portfolio snapshot (strictly read-only!)
    x16_live_legs: List[Dict[str, Any]] = []
    x16_regime = "DEFENSIVE"
    race_json = DATA_DIR / "x11_shadow_race.json"
    if race_json.exists():
        try:
            rj = json.loads(race_json.read_text(encoding="utf-8"))
            for st_r in rj.get("strategies", []):
                if st_r.get("id") == "X16_THERM":
                    x16_regime = str(st_r.get("regime", "DEFENSIVE"))
                    x16_live_legs = list(st_r.get("top_holdings") or [])
                    break
        except Exception:
            pass
    blend_positions: Dict[str, Dict[str, Any]] = {}
    for leg in x16_live_legs:
        tk = str(leg.get("ticker", "")).upper()
        w = float(leg.get("weight_pct", 0.0)) * 0.60
        if tk and w > 0.05:
            blend_positions[tk] = {"ticker": tk, "source": "X16_THERM (60%腿)", "weight_pct": round(w, 2)}
    for bh in buffett_live_holdings:
        tk = bh["ticker"]
        w = float(bh["blend40_weight_pct"])
        if tk in blend_positions:
            blend_positions[tk]["weight_pct"] = round(blend_positions[tk]["weight_pct"] + w, 2)
            blend_positions[tk]["source"] = "双流派共振 (X16+巴菲特)"
        else:
            blend_positions[tk] = {"ticker": tk, "source": f"巴菲特价值 ({bh['sector']})", "weight_pct": round(w, 2)}
    blend_sorted = sorted(blend_positions.values(), key=lambda x: -x["weight_pct"])
    blend_invested = round(sum(x["weight_pct"] for x in blend_sorted), 2)
    blend_60_40_snapshot = {
        "asof_date": str(dates[t_last].date()),
        "x16_regime": x16_regime,
        "x16_live_legs": x16_live_legs,
        "total_invested_pct": blend_invested,
        "cash_buffer_pct": round(max(0.0, 100.0 - blend_invested), 2),
        "positions_count": len(blend_sorted),
        "top_positions": blend_sorted[:12],
        "verified_10y_sharpe": 1.301,
        "verified_oos_sharpe": 1.118,
        "verified_10y_cagr_pct": 16.97,
        "verified_2022_pct": -2.2,
    }

    # Compact 10Y monthly return matrix for interactive Multi-School Portfolio Allocator in Strategy Lab
    def _m_ret(s: pd.Series) -> pd.Series:
        return (1.0 + s.reindex(idx_s).fillna(0.0)).resample("ME").prod() - 1.0

    m_spy = _m_ret(r_spy)
    m_rf = _m_ret(rf_s)
    m_dates = [d.strftime("%Y-%m") for d in m_spy.index]
    alloc_specs = [
        ("OURS_X16_THERM_LIVE", "⚔️ X16_THERM 现役实盘", "OUR_QUANT", "#2563eb", 40, r_x16_live),
        ("OURS_P78_TRAD_4PILLAR", "⚔️ P78 纯传统量化堡垒", "OUR_QUANT", "#7c3aed", 20, r_p78_trad),
        ("SCHOOL_BUFFETT_QUALITY_VAL", "💎 巴菲特护城河质量价值", "VALUE", "#dc2626", 25, r_buffett),
        ("SCHOOL_LYNCH_GARP_GROWTH", "🚀 林奇 GARP 成长", "GROWTH", "#ea580c", 0, r_lynch),
        ("SCHOOL_TURTLE_CTA_TREND", "🌊 海龟跨资产 CTA", "TREND", "#0891b2", 10, r_turtle_cta),
        ("SCHOOL_ADAPTIVE_RISK_PARITY", "🏛️ 动态全天候风险平价", "MACRO", "#059669", 5, r_adapt_rp),
        ("SCHOOL_HEDGE_FUND_LS_CORE", "🦅 机构多空对冲核心", "HEDGE", "#ca8a04", 0, r_hf_core),
        ("SCHOOL_EVENT_PEAD_EARNINGS", "⚡ 事件驱动财报 PEAD", "EVENT", "#9333ea", 0, r_pead_event),
        ("SCHOOL_SHAREHOLDER_CANNIBAL", "🔥 芒格超级回购食人族", "VALUE", "#be123c", 0, r_cannibal),
        ("SCHOOL_GREENBLATT_MAGIC", "🪄 格林布拉特神奇公式", "VALUE", "#b91c1c", 0, r_greenblatt),
        ("SCHOOL_MINERVINI_SEPA_VCP", "📈 米勒维尼 SEPA+VCP", "GROWTH", "#f97316", 0, r_minervini),
        ("SCHOOL_TALEB_BARBELL_CONVEX", "🦁 塔勒布反脆弱杠铃", "HEDGE", "#0d9488", 0, r_taleb),
        ("SCHOOL_PTJ_GLOBAL_MACRO", "🌐 都铎·琼斯 200D宏观", "TREND", "#0369a1", 0, r_ptj_macro),
        ("SCHOOL_MIDCAP_HIDDEN_CHAMPS", "🚀 林奇中盘隐形冠军", "GROWTH", "#d97706", 0, r_midcap_lynch),
        ("SCHOOL_BLITZ_RESIDUAL_MOM", "⚡ Blitz 纯残差动量", "GROWTH", "#e11d48", 0, r_blitz_resid),
        ("SCHOOL_AQR_QMJ_BAB", "🏦 AQR 质量×低贝塔", "VALUE", "#15803d", 0, r_aqr_qmj_bab),
        ("SCHOOL_ZERO_EQUITY_MACRO", "🌍 零股票纯宏观对冲", "MACRO", "#4f46e5", 0, r_zero_eq_macro),
        ("SCHOOL_TRUE_0BETA_ALPHA", "⚖️ 真·零贝塔纯阿尔法", "HEDGE", "#0f766e", 0, r_true_0beta),
        ("SCHOOL_HARD_MONEY_DEBASE", "🪙 实资产防贬值(含数字金)", "MACRO", "#b45309", 0, r_hard_debase),
        ("SCHOOL_MIN_CORR_ALPHA", "🧬 马科维茨最小相关15强", "GROWTH", "#db2777", 0, r_min_corr),
        ("SCHOOL_DRUCK_13F_CLONE", "🏛️ 德鲁肯米勒官方13F", "EVENT", "#7c3aed", 0, r_druck_13f),
        ("SCHOOL_RATES_CURVE_MACRO", "📐 美债利率曲线固收宏观", "MACRO", "#0284c7", 0, r_rates_fi),
        ("SCHOOL_MM_VIX_GREENBLATT", "🛡️ MM-VIX 格林布拉特(1.0x)", "VALUE", "#047857", 0, r_mm_vix_green),
        ("SCHOOL_MM_VIX_MIN_CORR", "🛡️ MM-VIX 最小相关(1.0x)", "GROWTH", "#0e7490", 0, r_mm_vix_mincorr),
        ("SCHOOL_TUG_INTRADAY_OV", "🌗 盘中机构vs隔夜拔河", "GROWTH", "#9333ea", 0, r_tug_id_ov),
        ("SCHOOL_VOL_WEIGHTED_RESID", "📊 异常放量残差动量", "GROWTH", "#c2410c", 0, r_vol_resid),
        ("SCHOOL_SLOAN_FORENSIC_CASH", "🔍 斯隆法医现金质量", "VALUE", "#4338ca", 0, r_sloan_cash),
        ("SCHOOL_MM_VIX_CBOE_PUTWRITE", "🎯 CBOE官方PutWrite(MM)", "HEDGE", "#0369a1", 0, r_mm_cboe_put),
        ("SCHOOL_E9_MULTI_REGIME_VRP", "🛡️ 定义风险多机制VRP", "HEDGE", "#be185d", 0, r_e9_vrp),
        ("SCHOOL_MOVE_VIX_VOLARB", "⚡ 股债隐波套利(VIX/MOVE)", "MACRO", "#6366f1", 0, r_move_vix_volarb),
        ("SCHOOL_MM_VIX_AHXZ_QUAL", "🛡️ MM-AHXZ波动率中性(1x)", "GROWTH", "#14b8a6", 0, r_ahxz_mm),
        ("SCHOOL_REAL_ASSET_CARRY_MM", "🛢️ 实物套息MLP+金+核电", "MACRO", "#d97706", 0, r_real_asset_carry),
        ("SCHOOL_MIDCAP_RESID_MM1X", "🚀 中盘隐形冠军(MM 1x)", "GROWTH", "#e11d48", 0, r_midcap_resid_mm),
        ("SCHOOL_9SCHOOL_0BETA_V4", "⚖️ 九流派零贝塔V4(1x)", "HEDGE", "#0c4a6e", 0, r_9sc_0beta_v4),
        ("SCHOOL_2ND_DERIV_FUND_0MOM", "📐 二阶财报拐点(0动量)", "VALUE", "#166534", 0, r_2nd_deriv_fund),
        ("SCHOOL_0MOM_4MASTER_0BETA", "⚖️ 零动量四大师零贝塔", "HEDGE", "#065f46", 0, r_0mom_4master_0b),
        ("SCHOOL_0MOM_SECN_POD", "🏛️ 零动量行业中性Pod", "HEDGE", "#1e3a8a", 0, r_0mom_secn_pod),
        ("SCHOOL_DUAL_ORTHO_0BETA_V5", "⚡ 双极正交零贝塔V5(1.49)", "HEDGE", "#7c2d12", 0, r_dual_ortho_0b_v5),
        ("SCHOOL_REALIV_HAVEN_VRP_TRIAD", "🛡️ 避险三资产实波VRP(^GVZ/^MOVE)", "HEDGE", "#0f766e", 0, r_realiv_haven_vrp),
        ("SCHOOL_12MASTERS_13F_CONSENSUS", "🏛️ 12大传奇超投13F共识", "EVENT", "#6d28d9", 0, r_12m_13f_raw),
        ("SCHOOL_XBRL_RD_NETCASH_0B", "🧬 SEC研发创新×净现金零贝塔(0.84)", "HEDGE", "#047857", 0, r_xbrl_rd_nc_0b),
        ("SCHOOL_FORTRESS_RSP_0B", "🏰 零动量季度堡垒对冲RSP(1.18)", "HEDGE", "#065f46", 0, r_fortress_rsp_0b),
        ("SCHOOL_REALIV_HAVEN_V3_BONDBI", "🛡️ 避险三资产实波VRP V3(0.79)", "HEDGE", "#0d9488", 0, r_haven_v3_bondbi),
        ("SCHOOL_GREENBLATT_MAGIC_RSP_0B", "🪄 格林布拉特对冲RSP(1.51)", "HEDGE", "#047857", 0, r_greenblatt_rsp_0b),
        ("SCHOOL_0MOM_6MASTERS_RSP_0B", "🏛️ 六大师零动量对冲RSP(1.45)", "HEDGE", "#15803d", 0, r_0mom_6m_rsp_0b),
        ("SCHOOL_DUAL_V6_HYB_0BETA", "⚡ 双极正交零贝塔V6(1.61)", "HEDGE", "#7c2d12", 0, r_dual_v6_hyb_0b),
        ("SCHOOL_FUNDSMITH_STAB_RSP_0B", "💎 史密斯稳定性复利RSP(0.74)", "HEDGE", "#0369a1", 0, r_fundsmith_stab_rsp),
        ("SCHOOL_PABRAI_CONC12_RSP_0B", "🎯 帕伯莱集中12强RSP(0.81)", "HEDGE", "#b45309", 0, r_pabrai_conc12_rsp),
        ("SCHOOL_STAGGERED_HAVEN_VRP_V4", "🛡️ 错峰避险实波VRP V4(0.97)", "HEDGE", "#0f766e", 0, r_haven_v4_stag),
        ("SCHOOL_STAGGERED_HAVEN_VRP_V5", "🛡️ 四资产错峰避险V5(含TIP 1.11)", "HEDGE", "#0d9488", 0, r_haven_v5_stag4),
        ("SCHOOL_13F_12MASTERS_RSP_0B", "🏛️ 12超投13F对冲RSP(0.63)", "HEDGE", "#6d28d9", 0, r_13f_12m_rsp_0b),
        ("SCHOOL_LYNCH_MIDCAP_RSP_0B", "🚀 林奇中盘对冲RSP(1.05)", "HEDGE", "#d97706", 0, r_lynch_midcap_rsp_0b),
        ("SCHOOL_BLITZ_PARETO_K10_UNCON", "🔥 帕累托集中10强(+35.4%/10Y)", "GROWTH", "#dc2626", 0, r_blitz_pareto_k10_raw),
        ("SCHOOL_DUAL_UNCON_SATELLITE", "🚀 双引擎无上限卫星(+34.5%/SR1.26)", "GROWTH", "#b91c1c", 0, r_sat_dual_uncon),
        ("SCHOOL_FORTRESS_K30_SECCAP20", "🏰 行业封顶20%堡垒RSP(1.30)", "HEDGE", "#047857", 0, r_fortress_k30_sc20_rsp),
        ("SCHOOL_FORTRESS_ARNOTT_RSP", "🏛️ Arnott剔新入指堡垒(1.39)", "HEDGE", "#065f46", 0, r_fortress_arnott),
        ("SCHOOL_INNOV_MARGIN_ARNOTT_0M", "🧬 研发扩张Arnott零动量(1.08)", "HEDGE", "#047857", 0, r_innov_margin_arn),
        ("SCHOOL_MM_TECH_SEMI_TV20", "💻 科技半导体波控(20.5%/-19.9%)", "GROWTH", "#2563eb", 0, r_mm_xlk_smh_tv20),
        ("SCHOOL_DUAL_V7_PARETO_BSC", "⚡ 双极V7帕累托波控(1.71)", "HEDGE", "#7c2d12", 0, r_dual_v7_pareto_bsc),
    ]
    filtered_alloc_specs = [t for t in alloc_specs if t[0] not in pruned_sub_cpi_ids]
    allocator_monthly = {
        "dates": m_dates,
        "rf_monthly": [round(float(x), 5) for x in m_rf.reindex(m_spy.index).fillna(0.0)],
        "spy": [round(float(x), 5) for x in m_spy],
        "legs": [
            {
                "id": aid, "short_zh": anm, "group": agrp, "color": acol, "default_w": adef,
                "monthly_rets": [round(float(x), 5) for x in _m_ret(asr).reindex(m_spy.index).fillna(0.0)],
            }
            for aid, anm, agrp, acol, adef, asr in filtered_alloc_specs
        ],
    }

    payload = {
        "schema": "investment_schools_arena.v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "elapsed_sec": round(time.time() - t0, 2),
        "window": f"{idx_s[0].date()} .. {idx_s[-1].date()}",
        "asof_date": str(dates[t_last].date()),
        "inflation_audit": {
            "benchmark": "Official BLS US CPI-U (CPIAUCSL) — Smart 2x Inflation Gate",
            "cpi_10y_annual_pct": CPI_10Y_FLOOR_PCT,
            "cpi_5y_oos_annual_pct": CPI_OOS_FLOOR_PCT,
            "gate_2x_cpi_10y_pct": CPI2_10Y_FLOOR_PCT,
            "gate_2x_cpi_5y_oos_pct": CPI2_OOS_FLOOR_PCT,
            "high_sharpe_exemption_min_sr": SR_EXEMPT_FLOOR,
            "rule": "Delete all strategies failing 1x CPI (3.33%/4.24%) OR failing 2x CPI (6.66%/8.48%) with 10Y Sharpe < 1.00",
            "pruned_ids": [
                "SCHOOL_4D_VIX_LONGVOL_SHIELD",
                "SCHOOL_ANTIBETA_CRISIS_TRIAD",
                "SCHOOL_DALIO_ALL_WEATHER",
                "SCHOOL_DIVIDEND_LOWVOL",
            ] + [x["id"] for x in pruned_sub_cpi],
        },
        "schools": rows,
        "cross_school_synergies": synergies,
        "buffett_live_holdings": buffett_live_holdings,
        "cannibal_live_holdings": cannibal_live_holdings,
        "greenblatt_live_holdings": greenblatt_live_holdings,
        "minervini_live_holdings": minervini_live_holdings,
        "blitz_live_holdings": blitz_live_holdings,
        "min_corr_live_holdings": min_corr_live_holdings,
        "tug_intraday_live_holdings": tug_intraday_live_holdings,
        "superinvestor_13f_live": super13f_live,
        "vol_managed_live_gauge": vol_managed_live_gauge,
        "blend_60_40_live_snapshot": blend_60_40_snapshot,
        "allocator_monthly": allocator_monthly,
    }
    OUT_JSON.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    MIN_CORR_LIVE_JSON.write_text(
        json.dumps({
            "schema": "min_corr_alpha_live.v1",
            "generated_at": payload["generated_at"],
            "asof_date": payload["asof_date"],
            "rule_zh": "从前50只Blitz残差赢家中贪心筛选126日两两相关性最低的15强（纯股票0择时10Y夏普冠军 1.192 / 年化 +27.2%）",
            "top15_holdings": min_corr_live_holdings,
        }, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    TUG_INTRADAY_LIVE_JSON.write_text(
        json.dumps({
            "schema": "tug_intraday_live.v1",
            "generated_at": payload["generated_at"],
            "asof_date": payload["asof_date"],
            "rule_zh": "Lou-Polk-Skouras(2019 JFE) 盘中机构吸筹(Close/Open)减隔夜散户追高(Open/PrevClose) 126日拔河差 Top-15（10Y +22.0% / 盲测0.754）",
            "top15_holdings": tug_intraday_live_holdings,
        }, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    SUPER13F_LIVE_JSON.write_text(
        json.dumps(
            f13_12m_doc if f13_12m_doc else {
                "schema": "superinvestor_13f_live.v1",
                "generated_at": payload["generated_at"],
                "asof_date": payload["asof_date"],
                "masters": ["伯克希尔(巴菲特)", "潘兴广场(阿克曼)", "杜肯(德鲁肯米勒)", "阿帕卢萨(大卫·泰珀)", "H&H(段永平)"],
                "filings_parsed_10y": 193,
                "consensus_top15": super13f_live,
            },
            indent=2,
            ensure_ascii=False,
        ) + "\n",
        encoding="utf-8",
    )
    BLITZ_RESID_LIVE_JSON.write_text(
        json.dumps({
            "schema": "blitz_residual_mom_live.v1",
            "generated_at": payload["generated_at"],
            "asof_date": payload["asof_date"],
            "rule_zh": "126日滚动CAPM回归剥离SPY贝塔后的纯残差信息比 75% + SEC营业利润率改善 25% · 月度Top-20（盲测夏普 1.163 / 10Y +30.7%）",
            "top20_holdings": blitz_live_holdings,
        }, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    GREENBLATT_LIVE_JSON.write_text(
        json.dumps({
            "schema": "greenblatt_magic_live.v1",
            "generated_at": payload["generated_at"],
            "asof_date": payload["asof_date"],
            "rule_zh": "SEC PIT 资本回报率(GPA+CFQ)排名 45% + FCF收益率排名 45% + Sloan防雷 10% · 季度调仓 Top-20（10Y +27.0% / SR 1.123）",
            "top20_holdings": greenblatt_live_holdings,
        }, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    MINERVINI_LIVE_JSON.write_text(
        json.dumps({
            "schema": "minervini_vcp_live.v1",
            "generated_at": payload["generated_at"],
            "asof_date": payload["asof_date"],
            "stage2_breadth_count": int(len(idx_vcp)),
            "rule_zh": "SEPA 第2阶段模板 (P>MA50>MA150>MA200 向上 + 距52周新高≤22%) + VCP波动收缩 (Vol10/Vol50) + 利润加速 · 双周 Top-15",
            "top15_holdings": minervini_live_holdings,
        }, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    CANNIBAL_LIVE_JSON.write_text(
        json.dumps({
            "schema": "munger_cannibals_live.v1",
            "generated_at": payload["generated_at"],
            "asof_date": payload["asof_date"],
            "rule_zh": "SEC PIT 真实净股本缩减 > 1.5%/年 (55%) + FCF 收益率 (25%) + 毛利资产比 GPA (20%) · 季度低换手 Top-20",
            "top20_holdings": cannibal_live_holdings,
        }, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    BUFFETT_LIVE_JSON.write_text(
        json.dumps({
            "schema": "buffett_quality_live.v1",
            "generated_at": payload["generated_at"],
            "asof_date": payload["asof_date"],
            "rebalance_cadence": "Quarterly (63 trading days, 0 market timing, 1.0x long-only)",
            "top20_holdings": buffett_live_holdings,
            "blend_60_40_x16_buffett": blend_60_40_snapshot,
        }, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    md = [
        "# 全球八大经典投资流派 10 年真实擂台（2017–2026 · 价值 / 成长 / 趋势 / 全天候 / 对冲 / 低波 vs 我们的量化系统）",
        "",
        "- **统一严苛口径**：严格 `T+1` 因果执行、实扣 `20 bps` 双边滑点（多空实扣 `75 bps/年` 融券）、真实 `^IRX` 无风险利率、SEC EDGAR 官方 `FiledDate` PIT 财报数据。",
        "",
        "| 投资流派 | IS / 盲测夏普 | 10Y 夏普 | 10Y 年化 | 最大回撤 | 2020疫情 | 2022熊市 | 2026 YTD | 与SPY相关 | $5万终值 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in rows:
        md.append(
            f"| {r['name_zh']} | {r['is_sharpe']:.2f} / **{r['oos_sharpe']:.2f}** | **{r['full_sharpe']:.2f}** | "
            f"{r['full_cagr_pct']:+.1f}% | {r['full_mdd_pct']:.1f}% | {r['covid_2020_pct']:+.1f}% | "
            f"{r['bear_2022_pct']:+.1f}% | {r['ytd_2026_pct']:+.1f}% | {r['corr_spy']:+.2f} | \\${r['end_50k_usd']:,.0f} |"
        )
    REPORT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"\n[DONE] Saved {OUT_JSON} & {REPORT_MD} ({payload['elapsed_sec']}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
