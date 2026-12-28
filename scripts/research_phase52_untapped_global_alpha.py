#!/usr/bin/env python3
"""Phase 52 Research: Untapped Global Asset-Class Alpha Factory (Credit, Rates Curve, G7 FX, 15-Country Clenow R2, Deep Commodities, Smart-Beta & Vol Term Structure).

STRICTLY OFFLINE RESEARCH ONLY:
  - NEVER modifies frozen 1.0x X16_THERM or production ledgers!
  - 100% REAL 10-YEAR YAHOO FINANCE DAILY PRICES (2015-01-01 .. 2026-12-28) across 40+ liquid ETFs.
  - Strict T+1 causal execution, 20 bps round-trip slippage, daily ^IRX risk-free subtraction.
  - SINGLE-SHOT LOCKED HOLDOUT: IS (2017-01-03 .. 2021-12-31) vs Blind Holdout (2022-01-03 .. 2026-12-24).
  - Honest Volmageddon-inclusive test on gated SVXY/VIXM!
  - Saves all 8 daily return series to scratch/phase52_global_series_cache.csv for Phase 53 & Phase 55!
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
import yfinance as yf

warnings.filterwarnings("ignore", category=RuntimeWarning)

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.build_strategy_history_tearsheets import load_merged_multiyear_panel
from scripts.research_phase21_pit_earnings_ou_combo import _stats
from scripts.research_phase25_full_permission_150 import IS_END
from scripts.research_phase43_sharpe20_multipod import _sim_long_only_cash_rf, quantstats_audit

SCRATCH = Path(r"C:\Users\ouyan\.gemini\antigravity\brain\fdcd9b92-2ce6-4b38-9184-6d44482fee4f\scratch")
DATA_DIR = ROOT / "dashboard" / "data"
OUT_JSON = DATA_DIR / "phase52_untapped_global_alpha.json"
REPORT_MD = ROOT / "docs" / "PHASE52_UNTAPPED_GLOBAL_ALPHA_REPORT.md"
PX_CACHE = SCRATCH / "phase52_global_assets_cache.csv"
SERIES_CACHE = SCRATCH / "phase52_global_series_cache.csv"

TICKERS_P52 = sorted(
    set(
        [
            # Credit & Spreads
            "HYG", "JNK", "LQD", "EMB", "BKLN", "ANGL", "PFF", "BIZD",
            # Rates & Inflation Breakeven
            "SHY", "IEI", "IEF", "TLT", "TIP", "STIP", "TBF", "BIL",
            # G7 FX
            "UUP", "FXE", "FXY", "FXB", "FXF", "FXA", "FXC",
            # 15 International Country Equities
            "EWJ", "EWG", "EWU", "EWY", "EWT", "INDA", "EWZ", "EWC", "EWA", "MCHI", "EWW", "EWP", "EWL", "EWH", "VGK",
            # Deep Commodities
            "GLD", "SLV", "PPLT", "CPER", "USO", "UNG", "DBA", "CORN", "WEAT", "URA", "DBB", "PDBC",
            # Smart-Beta Factors
            "MTUM", "QUAL", "USMV", "VLUE", "SIZE", "SPHQ", "MOAT", "SCHD",
            # Volatility & Crisis Hedges
            "SVXY", "VIXM", "BTAL", "SPY", "^VIX", "^VIX3M", "^PUT",
        ]
    )
)


def load_or_download_p52(dates: pd.DatetimeIndex) -> pd.DataFrame:
    if PX_CACHE.exists():
        df = pd.read_csv(PX_CACHE, index_col=0, parse_dates=True)
        if len(df) > 2500 and len(df.columns) >= 45:
            return df.reindex(dates).ffill()
    print(f"[Phase 52] Downloading {len(TICKERS_P52)} liquid global asset ETFs (2015-01-01 .. 2026-12-28)...")
    raw = yf.download(
        TICKERS_P52,
        start="2015-01-01",
        end="2026-12-29",
        auto_adjust=True,
        progress=False,
        threads=True,
    )
    if isinstance(raw.columns, pd.MultiIndex):
        close = raw["Close"].copy()
    else:
        close = raw.copy()
    close.index = pd.to_datetime(close.index).tz_localize(None)
    close = close.dropna(how="all")
    close.to_csv(PX_CACHE)
    print(f"[Phase 52] Downloaded {close.shape[1]} tickers x {close.shape[0]} rows -> {PX_CACHE}")
    return close.reindex(dates).ffill()


def _clenow_vec_1d(arr: np.ndarray) -> float:
    """90-day OLS exponential slope * R^2 on a 1D price slice."""
    if len(arr) < 40 or not np.all(np.isfinite(arr)) or np.any(arr <= 0):
        return float("nan")
    y = np.log(arr)
    x = np.arange(len(y), dtype=float)
    xm = x - x.mean()
    ym = y - y.mean()
    xx = float(np.dot(xm, xm))
    slope = float(np.dot(xm, ym)) / max(xx, 1e-10)
    ss_res = float(np.sum((ym - xm * slope) ** 2))
    ss_tot = max(float(np.sum(ym ** 2)), 1e-10)
    r2 = max(0.0, min(1.0, 1.0 - ss_res / ss_tot))
    return (math.exp(max(-3.0, min(3.0, slope * 252.0))) - 1.0) * r2


def _rv20(arr: np.ndarray) -> float:
    if len(arr) < 21 or not np.all(np.isfinite(arr[-21:])) or np.any(arr[-21:] <= 0):
        return 0.15
    dr = arr[-21:][1:] / arr[-21:][:-1] - 1.0
    v = float(np.std(dr, ddof=1)) * math.sqrt(252.0)
    return v if math.isfinite(v) and v > 0.02 else 0.15


def main() -> int:
    t0 = time.time()
    print("=" * 108)
    print("PHASE 52: UNTAPPED GLOBAL ASSET-CLASS ALPHA FACTORY (CREDIT / RATES / FX / 15-COUNTRY / COMMOD / VOL)")
    print("=" * 108)

    _, _, _, etf_close, irx_pct, _, _, _ = load_merged_multiyear_panel()
    dates = etf_close.index
    rf_d = (irx_pct.reindex(dates).ffill().fillna(3.0) / 100.0) / 252.0
    start_idx = min(252, max(200, len(dates) // 5))
    is_cut = pd.Timestamp(IS_END)

    bdf = pd.read_csv(SCRATCH / "phase43_baselines_cache.csv", index_col=0, parse_dates=True)
    idx_all = bdf.index
    x16 = bdf["X16_THERM"]
    m12 = (
        0.5991 * bdf["X16_ENTROPY20"]
        + 0.2432 * bdf["E2_CRYPTO_TREND"]
        + 0.0904 * bdf["P34_F4_CONVEX_LS"]
        + 0.0395 * bdf["X16_THERM"]
        + 0.0278 * bdf["P34_F11_CONVEX_LONG"]
    )

    px = load_or_download_p52(dates)
    avail = set(c for c in px.columns if px[c].notna().sum() > 2000)
    print(f"[Phase 52] Verified {len(avail)} tickers with >2,000 real daily closes.")

    def _arr(tk: str) -> np.ndarray:
        return px[tk].to_numpy(dtype=float) if tk in px.columns else np.full(len(dates), np.nan)

    spy = _arr("SPY")
    vix = np.nan_to_num(_arr("^VIX"), nan=18.0)
    vix3m = np.nan_to_num(_arr("^VIX3M"), nan=20.0)
    spy_s50 = pd.Series(spy).rolling(50).mean().to_numpy(dtype=float)
    spy_s200 = pd.Series(spy).rolling(200, min_periods=120).mean().to_numpy(dtype=float)
    hyg = _arr("HYG")
    ief = _arr("IEF")
    tlt = _arr("TLT")
    tip = _arr("TIP")
    hyg_ief = hyg / np.maximum(ief, 1e-6)
    hyg_ief_s50 = pd.Series(hyg_ief).rolling(50).mean().to_numpy(dtype=float)
    tip_ief = tip / np.maximum(ief, 1e-6)
    tip_ief_s63 = pd.Series(tip_ief).rolling(63).mean().to_numpy(dtype=float)

    # Pre-cache numpy arrays for fast simulation
    A = {tk: _arr(tk) for tk in avail}

    # -------------------------------------------------------------------------
    # G1: Regime-Gated Credit Spread & Fallen-Angel Carry (HYG/ANGL/BKLN/EMB/LQD/PFF/BIZD)
    # -------------------------------------------------------------------------
    cred_u = [t for t in ("ANGL", "BKLN", "HYG", "EMB", "LQD", "PFF", "BIZD") if t in avail]
    w_g1: Dict[int, Dict[str, float]] = {}
    for t in range(max(130, start_idx - 1), len(dates) - 1, 10):
        vr = vix[t] / max(vix3m[t], 1e-6)
        cred_ok = np.isfinite(hyg_ief[t]) and np.isfinite(hyg_ief_s50[t]) and (hyg_ief[t] > hyg_ief_s50[t]) and (vr < 0.97)
        if cred_ok:
            scored = []
            for tk in cred_u:
                sc = _clenow_vec_1d(A[tk][t - 89 : t + 1])
                if np.isfinite(sc) and sc > 0.01 and A[tk][t] > float(np.nanmean(A[tk][t - 49 : t + 1])):
                    scored.append((sc, tk, _rv20(A[tk][t - 25 : t + 1])))
            scored.sort(key=lambda x: -x[0])
            top = scored[:3]
            if top:
                ivs = [1.0 / max(0.04, v) for _, _, v in top]
                w_g1[t] = {tk: 0.96 * iv / sum(ivs) for (_, tk, _), iv in zip(top, ivs)}
                continue
        # Risk-off credit defense: TLT if bond rally else BIL cash
        if "TLT" in avail and np.isfinite(tlt[t]) and tlt[t] > float(np.nanmean(tlt[t - 62 : t + 1])):
            w_g1[t] = {"TLT": 0.45}
        else:
            w_g1[t] = {}

    # -------------------------------------------------------------------------
    # G2: Rates Curve & Inflation Breakeven Rotation (TLT/IEF/TIP/STIP/TBF/BIL)
    # -------------------------------------------------------------------------
    rates_u = [t for t in ("TLT", "IEF", "IEI", "TIP", "STIP", "TBF") if t in avail]
    w_g2: Dict[int, Dict[str, float]] = {}
    for t in range(max(130, start_idx - 1), len(dates) - 1, 10):
        infl_up = np.isfinite(tip_ief[t]) and np.isfinite(tip_ief_s63[t]) and (tip_ief[t] > tip_ief_s63[t])
        scored = []
        for tk in rates_u:
            sc = _clenow_vec_1d(A[tk][t - 89 : t + 1])
            if np.isfinite(sc) and sc > 0.015 and A[tk][t] > float(np.nanmean(A[tk][t - 49 : t + 1])):
                bonus = 1.25 if (infl_up and tk in ("TBF", "TIP", "STIP")) or ((not infl_up) and tk in ("TLT", "IEF")) else 1.0
                scored.append((sc * bonus, tk, _rv20(A[tk][t - 25 : t + 1])))
        scored.sort(key=lambda x: -x[0])
        top = scored[:2]
        if top:
            ivs = [1.0 / max(0.03, v) for _, _, v in top]
            w_g2[t] = {tk: min(0.60, 0.96 * iv / sum(ivs)) for (_, tk, _), iv in zip(top, ivs)}
        else:
            w_g2[t] = {}

    # -------------------------------------------------------------------------
    # G3: G7 Sovereign FX Momentum & Carry (UUP/FXE/FXY/FXB/FXF/FXA/FXC)
    # -------------------------------------------------------------------------
    fx_u = [t for t in ("UUP", "FXE", "FXY", "FXB", "FXF", "FXA", "FXC") if t in avail]
    w_g3: Dict[int, Dict[str, float]] = {}
    for t in range(max(130, start_idx - 1), len(dates) - 1, 10):
        scored = []
        for tk in fx_u:
            sc = _clenow_vec_1d(A[tk][t - 89 : t + 1])
            if np.isfinite(sc) and sc > 0.01 and A[tk][t] > float(np.nanmean(A[tk][t - 62 : t + 1])):
                scored.append((sc, tk, _rv20(A[tk][t - 25 : t + 1])))
        scored.sort(key=lambda x: -x[0])
        top = scored[:2]
        if top:
            ivs = [1.0 / max(0.04, v) for _, _, v in top]
            w_g3[t] = {tk: min(0.55, 0.96 * iv / sum(ivs)) for (_, tk, _), iv in zip(top, ivs)}
        else:
            w_g3[t] = {}

    # -------------------------------------------------------------------------
    # G4: 15-Country International Equity Clenow R^2 Rotation (ZERO US Stocks!)
    # -------------------------------------------------------------------------
    cty_u = [t for t in ("EWJ", "EWG", "EWU", "EWY", "EWT", "INDA", "EWZ", "EWC", "EWA", "MCHI", "EWW", "EWP", "EWL", "EWH", "VGK") if t in avail]
    w_g4: Dict[int, Dict[str, float]] = {}
    for t in range(max(130, start_idx - 1), len(dates) - 1, 15):
        vr = vix[t] / max(vix3m[t], 1e-6)
        scored = []
        if vr < 1.02:
            for tk in cty_u:
                sc = _clenow_vec_1d(A[tk][t - 89 : t + 1])
                s100 = float(np.nanmean(A[tk][t - 99 : t + 1]))
                if np.isfinite(sc) and sc > 0.04 and A[tk][t] > s100:
                    scored.append((sc, tk, _rv20(A[tk][t - 25 : t + 1])))
        scored.sort(key=lambda x: -x[0])
        top = scored[:4]
        if top:
            ivs = [1.0 / max(0.10, v) for _, _, v in top]
            wt = {tk: 0.96 * iv / sum(ivs) for (_, tk, _), iv in zip(top, ivs)}
            w_g4[t] = wt
        else:
            # Park in GLD/UUP if trending else BIL
            dp = {}
            for dtk in ("GLD", "UUP"):
                if dtk in avail and A[dtk][t] > float(np.nanmean(A[dtk][t - 62 : t + 1])):
                    dp[dtk] = 0.30
            w_g4[t] = dp

    # -------------------------------------------------------------------------
    # G5: Deep Multi-Commodity Clenow R^2 (Precious/Industrial/Energy/Agri/Uranium)
    # -------------------------------------------------------------------------
    com_u = [t for t in ("GLD", "SLV", "PPLT", "CPER", "USO", "UNG", "DBA", "CORN", "WEAT", "URA", "DBB", "PDBC") if t in avail]
    w_g5: Dict[int, Dict[str, float]] = {}
    for t in range(max(130, start_idx - 1), len(dates) - 1, 10):
        scored = []
        for tk in com_u:
            sc = _clenow_vec_1d(A[tk][t - 89 : t + 1])
            s50 = float(np.nanmean(A[tk][t - 49 : t + 1]))
            if np.isfinite(sc) and sc > 0.03 and A[tk][t] > s50:
                scored.append((sc, tk, _rv20(A[tk][t - 25 : t + 1])))
        scored.sort(key=lambda x: -x[0])
        top = scored[:3]
        if top:
            ivs = [1.0 / max(0.10, v) for _, _, v in top]
            w_g5[t] = {tk: min(0.38, 0.96 * iv / sum(ivs)) for (_, tk, _), iv in zip(top, ivs)}
        else:
            w_g5[t] = {}

    # -------------------------------------------------------------------------
    # G6: Smart-Beta Institutional Factor ETF Clenow Rotation (MTUM/QUAL/USMV/VLUE/SIZE/SPHQ/MOAT/SCHD)
    # -------------------------------------------------------------------------
    sb_u = [t for t in ("MTUM", "QUAL", "USMV", "VLUE", "SIZE", "SPHQ", "MOAT", "SCHD") if t in avail]
    w_g6: Dict[int, Dict[str, float]] = {}
    for t in range(max(205, start_idx - 1), len(dates) - 1, 15):
        vr = vix[t] / max(vix3m[t], 1e-6)
        if np.isfinite(spy_s200[t]) and spy[t] > spy_s200[t] and vr < 1.00:
            scored = []
            for tk in sb_u:
                sc = _clenow_vec_1d(A[tk][t - 89 : t + 1])
                if np.isfinite(sc) and sc > 0.02:
                    scored.append((sc, tk))
            scored.sort(key=lambda x: -x[0])
            top = scored[:2]
            if top:
                w_g6[t] = {tk: 0.96 / len(top) for _, tk in top}
                continue
        dp = {}
        for dtk in ("GLD", "UUP", "TBF"):
            if dtk in avail and A[dtk][t] > float(np.nanmean(A[dtk][t - 62 : t + 1])):
                dp[dtk] = 0.28
        w_g6[t] = dp

    # -------------------------------------------------------------------------
    # G7: Vol Term-Structure Carry & Crisis Tail-Flip (HONEST Volmageddon-Inclusive Test!)
    # -------------------------------------------------------------------------
    w_g7: Dict[int, Dict[str, float]] = {}
    for t in range(max(205, start_idx - 1), len(dates) - 1, 3):
        vr = vix[t] / max(vix3m[t], 1e-6)
        above50 = np.isfinite(spy_s50[t]) and spy[t] > spy_s50[t]
        above200 = np.isfinite(spy_s200[t]) and spy[t] > spy_s200[t]
        wt: Dict[str, float] = {}
        if vr < 0.87 and vix[t] < 18.0 and above50 and above200:
            if "^PUT" in avail:
                wt["^PUT"] = 0.78
            if "SVXY" in avail:
                wt["SVXY"] = 0.12
        elif vr < 0.96 and above50:
            if "^PUT" in avail:
                wt["^PUT"] = 0.85
        elif vr > 1.03 and (not above50):
            # Crisis backwardation: tail-convexity flip!
            if "VIXM" in avail:
                wt["VIXM"] = 0.30
            if "BTAL" in avail:
                wt["BTAL"] = 0.35
        w_g7[t] = wt

    # -------------------------------------------------------------------------
    # G8: Zero-Equity Multi-Premium Carry & Crisis Shield (Credit + RealRates + FX + Metals + ^PUT)
    # -------------------------------------------------------------------------
    all_px_52 = px[list(avail)].copy()
    series_map: Dict[str, pd.Series] = {}
    for eid, wmap in [
        ("G1_CREDIT_SPREAD_CARRY_1X", w_g1),
        ("G2_RATES_CURVE_BREAKEVEN_1X", w_g2),
        ("G3_G7_FX_TREND_CARRY_1X", w_g3),
        ("G4_INTL_15COUNTRY_CLENOW_R2", w_g4),
        ("G5_DEEP_COMMODITY_CLENOW_R2", w_g5),
        ("G6_SMART_BETA_CLENOW_ROT", w_g6),
        ("G7_VOL_TERM_CARRY_GATED", w_g7),
    ]:
        s, _ = _sim_long_only_cash_rf(all_px_52, irx_pct, wmap, start_idx, slippage_bps=20.0)
        series_map[eid] = s.reindex(idx_all).fillna(0.0)

    # G8: Equal-Risk Zero-Equity Carry/Crisis Composite (0% US stocks, 0% crypto!)
    series_map["G8_ZERO_EQUITY_ALL_PREMIA"] = (
        0.25 * series_map["G1_CREDIT_SPREAD_CARRY_1X"]
        + 0.20 * series_map["G2_RATES_CURVE_BREAKEVEN_1X"]
        + 0.15 * series_map["G3_G7_FX_TREND_CARRY_1X"]
        + 0.20 * series_map["G5_DEEP_COMMODITY_CLENOW_R2"]
        + 0.20 * series_map["G7_VOL_TERM_CARRY_GATED"]
    )

    pd.DataFrame(series_map).to_csv(SERIES_CACHE)

    names = {
        "G1_CREDIT_SPREAD_CARRY_1X": "信用利差与堕落天使债Carry (ANGL/BKLN/HYG/EMB 门控 · 0股票)",
        "G2_RATES_CURVE_BREAKEVEN_1X": "美债收益率曲线×通胀盈亏平衡轮动 (TLT/IEF/TIP/STIP/TBF · 0股票)",
        "G3_G7_FX_TREND_CARRY_1X": "G7 主权外汇动量与Carry (UUP/FXE/FXY/FXB/FXF/FXA/FXC · 0股票)",
        "G4_INTL_15COUNTRY_CLENOW_R2": "全球15国股指 Clenow R² 跨国轮动 (日/印/台/德/巴/欧/中等 · 0美股)",
        "G5_DEEP_COMMODITY_CLENOW_R2": "全谱系大宗商品 Clenow R² (金/银/铂/铜/铀/能源/农产品 · 0股票)",
        "G6_SMART_BETA_CLENOW_ROT": "机构 Smart-Beta 因子ETF Clenow轮动 (MTUM/QUAL/MOAT/USMV/SCHD)",
        "G7_VOL_TERM_CARRY_GATED": "波动率期限结构Carry×危机倒挂反手 (门控SVXY≤12%+^PUT+VIXM/BTAL)",
        "G8_ZERO_EQUITY_ALL_PREMIA": "零美股多风险溢价全天候底仓 (信用+利率+G7外汇+大宗+波动率)",
    }

    tracks = []
    for k, s in series_map.items():
        si = _stats(s.loc[idx_all <= is_cut], rf_d)
        so = _stats(s.loc[idx_all > is_cut], rf_d)
        sf = _stats(s, rf_d)
        qs = quantstats_audit(s, rf_d, n_trials=52)
        cm12 = round(float(s.loc[idx_all > is_cut].corr(m12.loc[idx_all > is_cut])), 3)
        cx16 = round(float(s.loc[idx_all > is_cut].corr(x16.loc[idx_all > is_cut])), 3)
        tracks.append({
            "id": k,
            "name_zh": names[k],
            "is_2017_2021": si,
            "oos_2022_2026": so,
            "full_2017_2026": sf,
            "corr_m12_oos": cm12,
            "corr_x16_oos": cx16,
            "quantstats": qs,
        })
        print(
            f"  {k:29s} | IS={si['sharpe']:6.3f} | OOS={so['sharpe']:6.3f} | 10Y={sf['sharpe']:6.3f} | "
            f"CAGR={sf['cagr_pct']:+6.2f}% (OOS {so['cagr_pct']:+5.1f}%) | MDD={sf['mdd_pct']:6.2f}% | "
            f"2022={qs['bear_2022_ret_pct']:+6.1f}% | CorrM12={cm12:+.2f}"
        )

    payload = {
        "schema": "phase52_untapped_global_alpha.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "elapsed_sec": round(time.time() - t0, 1),
        "tickers_verified": len(avail),
        "tracks": tracks,
    }
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# Phase 52 · 全新未开采全球大类资产 Alpha 工厂（信用 / 利率曲线 / G7 外汇 / 15国股指 / 全谱大宗 / 波动率期限结构）",
        "",
        f"- **生成时间**：{payload['generated_at']}（耗时 {payload['elapsed_sec']}s · 验证 {len(avail)} 只高流动全球 ETF 10 年真价）",
        "- **铁律**：T+1 因果、20 bps 往返滑点、每日实扣 `^IRX`、`SVXY` 完整包含 2018 波动率末日与 2020 熔断。",
        "",
        "| 引擎 ID | IS 夏普 | OOS 盲测夏普 | 10Y 夏普 | 10Y 年化 | OOS 年化 | 最大回撤 | 2022 熊市 | 与M12相关 |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for tr in tracks:
        si, so, sf, q = tr["is_2017_2021"], tr["oos_2022_2026"], tr["full_2017_2026"], tr["quantstats"]
        lines.append(
            f"| `{tr['id']}` | {si['sharpe']:.3f} | **{so['sharpe']:.3f}** | **{sf['sharpe']:.3f}** | "
            f"{sf['cagr_pct']:+.2f}% | {so['cagr_pct']:+.2f}% | {sf['mdd_pct']:.2f}% | "
            f"{q['bear_2022_ret_pct']:+.1f}% | {tr['corr_m12_oos']:+.2f} |"
        )
    REPORT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\n[DONE] Saved {OUT_JSON}, {REPORT_MD} & {SERIES_CACHE} in {payload['elapsed_sec']}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
