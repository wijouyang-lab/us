#!/usr/bin/env python3
"""Phase 42 Research: Micro-Surgical Concentrated Alpha Ablation on X16_ENTROPY20 + Real 60-Min Intraday Microstructure Audit.

STRICTLY OFFLINE RESEARCH ONLY:
  - NEVER modifies frozen 1.0x long-only X16_THERM or production US-50000-001 ledgers!
  - Part 1 (10Y Daily 2017-2026): 5 surgical ablations directly on top of X16_ENTROPY20's native
    high-conviction Barra-SemiCov + PEAD + Entropy stock picks (keeping the exact X16 Thermometer +
    CTA-MinVar + daily vol-stop chassis intact!), plus Asymmetric Crash-Guard BTC & IS-locked Fusion.
  - Part 2 (Real 60-Min Intraday Bars, max 730d): Empirical US market-hour (09:30..15:30 ET)
    execution microstructure audit (Open vs 10:30 TWAP vs VWAP vs Close slippage in bps) +
    60-min intraday vs daily-open breakout execution comparison on SPY/QQQ/GLD/BTC-USD!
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
import yfinance as yf

warnings.filterwarnings("ignore", category=RuntimeWarning)

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import shadow_race as sr
import x11_apex_engine as x11
import x15_engine as x15
from scripts.build_strategy_history_tearsheets import load_merged_multiyear_panel
from scripts.research_phase21_pit_earnings_ou_combo import (
    SLIPPAGE_BPS,
    _stats,
    simulate_daily_shadow_returns,
)
from scripts.research_phase25_full_permission_150 import (
    IS_END,
    OOS_START,
    load_extras_panel,
    simulate_e2_crypto_trend,
)
from scripts.research_phase38_online_meta_allocator import run_walkforward_meta, simulate_p34_pair
from scripts.research_phase39_global_20_sharpe_sprint import _sim_long_only_etf
from scripts.research_phase40_deep_alpha_engines import (
    _is_dirichlet_opt,
    _load_pit_snapshots,
    _pack_track,
    _zscore_vec,
)

DATA_DIR = ROOT / "dashboard" / "data"
OUT_JSON = DATA_DIR / "phase42_micro_surgery_intraday.json"
REPORT_MD = ROOT / "docs" / "PHASE42_MICRO_SURGERY_INTRADAY_REPORT.md"
INTRADAY_CACHE = ROOT / "research_phase42_intraday60m_cache.csv"

INTRADAY_TICKERS = ["SPY", "QQQ", "GLD", "UUP", "IEF", "SHY", "NVDA", "AVGO", "MSFT", "LLY", "VST", "BTC-USD"]


def simulate_x16_micro_surgery(
    close_stk: pd.DataFrame,
    open_stk: pd.DataFrame,
    vol_stk: pd.DataFrame,
    etf_close: pd.DataFrame,
    irx_pct: pd.Series,
    vix_series: pd.Series,
    sector_map: Dict[str, str],
    start_idx: int,
    surgery: str,
    gpa: Optional[np.ndarray] = None,
    cfq: Optional[np.ndarray] = None,
) -> Tuple[pd.Series, Dict[str, Any]]:
    """Surgical ablation directly on top of X16_ENTROPY20's exact monthly target weights!

    Surgeries:
      - 'MS1_CONCENTRATED_TOP8' : Keep ONLY top-8 highest-weight stocks from X16_ENTROPY20, cap 14%/stock
      - 'MS2_CONVEX_TILT_ENT20' : Tilt X16_ENTROPY20's exact stock weights +/-25% by 126d Right-Tail Convexity
      - 'MS3_SEC_JUNK_VETO'     : Veto ONLY bottom-decile SEC PIT quality (GPA+CFQ z < -1.25), reallocate pro-rata
      - 'MS4_DEADBAND_350BPS'   : Exact X16_ENTROPY20 picks with 3.5% rebalance deadband (slashes turnover friction!)
    """
    dates = etf_close.index
    n_tot = len(dates)
    all_c = pd.concat([close_stk, etf_close], axis=1)
    all_c = all_c.loc[:, ~all_c.columns.duplicated()]
    all_cols = list(all_c.columns)
    col_i = {c: i for i, c in enumerate(all_cols)}
    c_mat = all_c.to_numpy(dtype=float)

    stk_cols = list(close_stk.columns)
    stk_idx = {c: i for i, c in enumerate(stk_cols)}
    P = close_stk.to_numpy(dtype=float)
    ret1 = np.zeros_like(P)
    ret1[1:] = np.where(
        np.isfinite(P[1:]) & np.isfinite(P[:-1]) & (P[:-1] > 0),
        np.clip(P[1:] / np.maximum(P[:-1], 1e-6) - 1.0, -0.35, 0.35),
        0.0,
    )
    stk_map = {c: P[:, i] for i, c in enumerate(stk_cols)}

    rebal_set = {start_idx - 1}
    for i in range(start_idx, n_tot - 1):
        if dates[i].month != dates[i + 1].month:
            rebal_set.add(i)

    spy_bull = x11.compute_hysteresis_bull(etf_close["SPY"], band=0.015).to_numpy(dtype=bool)
    etf_set = set(etf_close.columns)
    deadband = 0.035 if surgery == "MS4_DEADBAND_350BPS" else x15.deadband_for_mode("X16_THERM")

    weights: Dict[str, float] = {}
    pending: Optional[Dict[str, float]] = None
    port_r: List[float] = []
    sim_d: List[pd.Timestamp] = []
    bear_streak = 0
    tot_to = 0.0
    veto_count = 0

    for t in range(start_idx - 1, n_tot):
        slip = 0.0
        if pending is not None:
            eff = dict(pending)
            if deadband > 0 and weights:
                for k in list(set(weights) | set(eff)):
                    cw, tw = weights.get(k, 0.0), eff.get(k, 0.0)
                    if tw > 0 and cw > 0 and abs(tw - cw) < deadband:
                        eff[k] = cw
                tot_w = sum(eff.values())
                if tot_w > x15.MAX_TOTAL:
                    sc = x15.MAX_TOTAL / tot_w
                    eff = {k: v * sc for k, v in eff.items()}
            to = 0.5 * sum(abs(eff.get(k, 0.0) - weights.get(k, 0.0)) for k in set(eff) | set(weights))
            tot_to += to
            slip = -to * (SLIPPAGE_BPS / 10000.0)
            weights = dict(eff)
            pending = None

        if t >= start_idx:
            g = 0.0
            for tk, w in weights.items():
                ci = col_i.get(tk)
                if ci is not None:
                    c1, c0 = c_mat[t, ci], c_mat[t - 1, ci]
                    if math.isfinite(c1) and math.isfinite(c0) and c0 > 0:
                        g += w * (c1 / c0 - 1.0)
            port_r.append((1.0 + slip) * (1.0 + g) - 1.0)
            sim_d.append(dates[t])

        is_bull = bool(spy_bull[t])
        bear_streak = 0 if is_bull else (bear_streak + 1)

        if t in rebal_set and t < n_tot - 1:
            pv20 = float(np.std(port_r[-20:], ddof=1) * math.sqrt(252.0)) if len(port_r) >= 20 else None
            held = [k for k in weights if k not in etf_set]
            lo = max(0, t - 430)
            tgt, _ = sr._compute_targets(
                close_stk.iloc[lo : t + 1], open_stk.iloc[lo : t + 1], vol_stk.iloc[lo : t + 1],
                etf_close.iloc[lo : t + 1], irx_pct.iloc[lo : t + 1], vix_series.iloc[lo : t + 1],
                sector_map, held=held, mode="X16_ENTROPY20", pv20=pv20,
            )
            etf_part = {k: v for k, v in tgt.items() if k in etf_set}
            stk_part = {k: v for k, v in tgt.items() if k not in etf_set}
            eq_budget = sum(stk_part.values())

            if stk_part and eq_budget > 0.03 and surgery != "MS4_DEADBAND_350BPS":
                if surgery == "MS1_CONCENTRATED_TOP8":
                    top8 = sorted(stk_part.items(), key=lambda x: -x[1])[:8]
                    s8 = sum(v for _, v in top8)
                    new_stk = {k: min(0.14, eq_budget * v / max(s8, 1e-6)) for k, v in top8}
                    tgt = {**etf_part, **new_stk}
                elif surgery == "MS2_CONVEX_TILT_ENT20" and t >= 130:
                    win = ret1[t - 125 : t + 1]
                    scores: Dict[str, float] = {}
                    for k in stk_part:
                        j = stk_idx.get(k)
                        if j is not None:
                            col_r = win[:, j]
                            q90, q50, q10 = np.nanpercentile(col_r, [90, 50, 10])
                            scores[k] = float((q90 - q50) / max(q50 - q10, 0.005))
                    if len(scores) >= 4:
                        vals = np.array(list(scores.values()), dtype=float)
                        mu, sd = float(np.mean(vals)), max(float(np.std(vals)), 1e-4)
                        raw_tilted = {}
                        for k, w0 in stk_part.items():
                            z = max(-1.5, min(1.5, (scores.get(k, mu) - mu) / sd))
                            raw_tilted[k] = w0 * (1.0 + 0.22 * z)
                        s_t = sum(raw_tilted.values())
                        new_stk = {k: min(0.13, eq_budget * v / max(s_t, 1e-6)) for k, v in raw_tilted.items()}
                        tgt = {**etf_part, **new_stk}
                elif surgery == "MS3_SEC_JUNK_VETO" and gpa is not None and cfq is not None:
                    z_g = _zscore_vec(gpa[t])
                    z_c = _zscore_vec(cfq[t])
                    kept: Dict[str, float] = {}
                    for k, w0 in stk_part.items():
                        j = stk_idx.get(k)
                        q_val = 0.0
                        if j is not None:
                            g_ok, c_ok = math.isfinite(z_g[j]), math.isfinite(z_c[j])
                            if g_ok and c_ok:
                                q_val = 0.5 * (z_g[j] + z_c[j])
                            elif g_ok:
                                q_val = float(z_g[j])
                            elif c_ok:
                                q_val = float(z_c[j])
                        if q_val < -1.25:
                            veto_count += 1
                            continue
                        kept[k] = w0
                    if len(kept) >= 4:
                        sk = sum(kept.values())
                        new_stk = {k: min(0.13, eq_budget * v / max(sk, 1e-6)) for k, v in kept.items()}
                        tgt = {**etf_part, **new_stk}

                # Park any single-name cap residual into SHY so gross exposure matches baseline
                rem = (sum(etf_part.values()) + eq_budget) - sum(tgt.values())
                if rem > 0.002:
                    tgt[x11.SAFE] = tgt.get(x11.SAFE, 0.0) + rem

            pending = tgt
        elif t < n_tot - 1 and weights:
            new_w = dict(weights)
            changed = False
            purge = (not is_bull) and (bear_streak >= 3)
            for tk in list(weights.keys()):
                if tk in etf_set:
                    continue
                arr = stk_map.get(tk)
                if arr is None:
                    continue
                sub = arr[max(0, t - 65) : t + 1]
                sub = sub[np.isfinite(sub)]
                if len(sub) < 20:
                    continue
                v60_s = sub[-61:]
                v60 = float(np.std(v60_s[1:] / v60_s[:-1] - 1.0, ddof=1) * math.sqrt(252.0)) if len(v60_s) >= 10 else 0.25
                line = float(np.max(sub[-20:])) * x15.vol_adaptive_stop_ratio(v60, is_bull)
                if float(sub[-1]) < line or purge:
                    freed = new_w.pop(tk)
                    rem = sum(new_w.values())
                    if rem < x15.MAX_TOTAL:
                        new_w[x11.SAFE] = new_w.get(x11.SAFE, 0.0) + min(freed, x15.MAX_TOTAL - rem)
                    changed = True
            if changed:
                pending = new_w

    s = pd.Series(port_r, index=pd.DatetimeIndex(sim_d), name=surgery)
    return s, {
        "ann_turnover_pct": round((tot_to / max(len(s) / 252.0, 1.0)) * 100.0, 1),
        "sec_junk_vetoes": veto_count,
    }


def sim_ms5_asym_fast_btc(
    extras_close: pd.DataFrame,
    shy_s: pd.Series,
    irx_pct: pd.Series,
    start_idx: int,
) -> Tuple[pd.Series, Dict[str, Any]]:
    """Asymmetric Crash-Guard BTC Trend: fast SMA20/50 entry, rapid exit on SMA20 breach OR 5d crash < -10%."""
    df = pd.DataFrame({"BTC-USD": extras_close["BTC-USD"], "SHY": shy_s.reindex(extras_close.index)}).ffill()
    btc = df["BTC-USD"].to_numpy(dtype=float)
    w_map: Dict[int, Dict[str, float]] = {}
    in_btc = False
    for t in range(max(55, start_idx - 1), len(df) - 1):
        c0 = btc[t]
        c5 = btc[t - 5]
        sma20 = float(np.nanmean(btc[t - 19 : t + 1]))
        sma50 = float(np.nanmean(btc[t - 49 : t + 1]))
        if not (math.isfinite(c0) and math.isfinite(sma50) and math.isfinite(c5) and c5 > 0):
            continue
        r5 = c0 / c5 - 1.0
        if not in_btc:
            if c0 > sma20 and c0 > sma50 and r5 > -0.04:
                in_btc = True
                w_map[t] = {"BTC-USD": 0.98}
        else:
            if c0 < sma20 * 0.985 or r5 < -0.10:
                in_btc = False
                w_map[t] = {"SHY": 0.98}
    return _sim_long_only_etf(df, irx_pct, w_map, start_idx, slippage_bps=35.0)


# =============================================================================
# Part 2: Real 60-Minute Intraday Execution Microstructure Audit (yfinance 60m)
# =============================================================================
def run_60m_intraday_microstructure_audit() -> Dict[str, Any]:
    """Download & cache up to 730 days of REAL 60-minute OHLCV bars and quantify:
    1. Exact US equity market-hour volatility/spread profile (09:30 .. 15:30 ET)
    2. Execution slippage (bps vs session VWAP) for 09:30 Open vs 10:30 TWAP vs 12:30 Midday vs 15:30 Close
    3. 60-min intraday breakout execution vs daily-close/next-open execution on SPY, QQQ, GLD, BTC-USD!
    """
    frames: List[pd.DataFrame] = []
    if INTRADAY_CACHE.exists() and INTRADAY_CACHE.stat().st_size > 200_000:
        all_df = pd.read_csv(INTRADAY_CACHE, parse_dates=["Datetime"])
    else:
        print(f"  [60m Audit] Downloading real 60-minute intraday bars (period=730d) for {len(INTRADAY_TICKERS)} tickers...")
        for tk in INTRADAY_TICKERS:
            try:
                sub = yf.download(tk, period="730d", interval="60m", auto_adjust=True, progress=False, threads=False)
                if sub is None or sub.empty:
                    continue
                if isinstance(sub.columns, pd.MultiIndex):
                    sub.columns = [c[0] for c in sub.columns]
                sub = sub.reset_index()
                dt_col = "Datetime" if "Datetime" in sub.columns else sub.columns[0]
                sub = sub.rename(columns={dt_col: "Datetime"})
                sub["Datetime"] = pd.to_datetime(sub["Datetime"], utc=True)
                sub["Ticker"] = tk
                frames.append(sub[["Datetime", "Ticker", "Open", "High", "Low", "Close", "Volume"]])
            except Exception as exc:
                print(f"    warn: 60m fetch failed for {tk}: {exc}")
        if not frames:
            return {"available": False, "error": "no 60m bars retrieved"}
        all_df = pd.concat(frames, ignore_index=True)
        all_df.to_csv(INTRADAY_CACHE, index=False)

    all_df["Datetime"] = pd.to_datetime(all_df["Datetime"], utc=True)
    all_df["dt_ny"] = all_df["Datetime"].dt.tz_convert("America/New_York")
    all_df["date_ny"] = all_df["dt_ny"].dt.strftime("%Y-%m-%d")
    all_df["hour_label"] = all_df["dt_ny"].dt.strftime("%H:%M")

    # 1. US Equity Market-Hour Microstructure Profile (exclude 24/7 BTC-USD)
    eq_df = all_df[all_df["Ticker"] != "BTC-USD"].copy()
    eq_df["range_bps"] = (eq_df["High"] - eq_df["Low"]) / eq_df["Open"].clip(lower=1e-6) * 10000.0
    eq_df["abs_ret_bps"] = (eq_df["Close"] / eq_df["Open"].clip(lower=1e-6) - 1.0).abs() * 10000.0
    eq_df["typ_px"] = (eq_df["High"] + eq_df["Low"] + eq_df["Close"]) / 3.0
    eq_df["pv"] = eq_df["typ_px"] * eq_df["Volume"].fillna(0.0)

    # Session VWAP per (Ticker, date_ny)
    day_agg = eq_df.groupby(["Ticker", "date_ny"], as_index=False).agg(sum_pv=("pv", "sum"), sum_v=("Volume", "sum"))
    day_agg["vwap"] = np.where(day_agg["sum_v"] > 0, day_agg["sum_pv"] / day_agg["sum_v"], np.nan)
    eq_df = eq_df.merge(day_agg[["Ticker", "date_ny", "vwap"]], on=["Ticker", "date_ny"], how="left")
    eq_df["abs_vs_vwap_bps"] = (eq_df["Open"] / eq_df["vwap"] - 1.0).abs() * 10000.0
    eq_df["signed_vs_vwap_bps"] = (eq_df["Open"] / eq_df["vwap"] - 1.0) * 10000.0

    valid_hours = ["09:30", "10:30", "11:30", "12:30", "13:30", "14:30", "15:30"]
    hourly_profile = []
    for hl in valid_hours:
        sub = eq_df[eq_df["hour_label"] == hl]
        if len(sub) < 50:
            continue
        hourly_profile.append({
            "hour_et": hl,
            "bars": int(len(sub)),
            "median_range_bps": round(float(sub["range_bps"].median()), 1),
            "p90_range_bps": round(float(sub["range_bps"].quantile(0.90)), 1),
            "median_abs_vs_vwap_bps": round(float(sub["abs_vs_vwap_bps"].dropna().median()), 1),
            "volume_share_pct": round(float(sub["Volume"].sum() / max(eq_df["Volume"].sum(), 1.0) * 100.0), 1),
        })

    # Per-asset execution comparison: 09:30 Open vs 10:30 TWAP vs 15:30 Close
    asset_exec_summary = []
    for tk in [t for t in INTRADAY_TICKERS if t != "BTC-USD"]:
        sub = eq_df[eq_df["Ticker"] == tk]
        h0930 = sub[sub["hour_label"] == "09:30"]
        h1030 = sub[sub["hour_label"] == "10:30"]
        h1530 = sub[sub["hour_label"] == "15:30"]
        if len(h0930) < 30 or len(h1030) < 30:
            continue
        r0930 = float(h0930["range_bps"].median())
        r1030 = float(h1030["range_bps"].median())
        v0930 = float(h0930["abs_vs_vwap_bps"].dropna().median())
        v1030 = float(h1030["abs_vs_vwap_bps"].dropna().median())
        v1530 = float(h1530["abs_vs_vwap_bps"].dropna().median()) if len(h1530) >= 30 else np.nan
        asset_exec_summary.append({
            "ticker": tk,
            "sessions": int(h0930["date_ny"].nunique()),
            "open_0930_range_bps": round(r0930, 1),
            "twap_1030_range_bps": round(r1030, 1),
            "range_reduction_pct": round((1.0 - r1030 / max(r0930, 0.1)) * 100.0, 1),
            "open_vs_vwap_bps": round(v0930, 1),
            "twap1030_vs_vwap_bps": round(v1030, 1),
            "close1530_vs_vwap_bps": round(v1530, 1) if math.isfinite(v1530) else None,
            "est_bps_saved_1030_vs_0930": round(v0930 - v1030, 1),
        })

    # 2. Intraday 60m Trend/Breakout Execution vs Daily-Bar Execution (SPY, QQQ, GLD, BTC-USD)
    # Strictly causal: 60m SMA(350 bars ~ 50d for equities, 1200 bars ~ 50d for BTC) vs daily SMA50, real 20/35 bps slip!
    intraday_vs_daily = []
    rf_ann = 0.045
    for tk, is_crypto, slip_bps in [("SPY", False, 20.0), ("QQQ", False, 20.0), ("GLD", False, 20.0), ("BTC-USD", True, 35.0)]:
        sub = all_df[all_df["Ticker"] == tk].sort_values("Datetime").drop_duplicates("Datetime").reset_index(drop=True)
        if len(sub) < 600:
            continue
        bars_per_day = 24 if is_crypto else 7
        win_50d = 50 * bars_per_day
        win_20d = 20 * bars_per_day
        c = sub["Close"].to_numpy(dtype=float)
        o = sub["Open"].to_numpy(dtype=float)
        sma50 = pd.Series(c).rolling(win_50d, min_periods=win_50d // 2).mean().to_numpy(dtype=float)
        sma20 = pd.Series(c).rolling(win_20d, min_periods=win_20d // 2).mean().to_numpy(dtype=float)

        # Hourly 60m causal execution (enter/exit next hour open!)
        pos_h = 0.0
        pending_h = 0.0
        rets_h = []
        trades_h = 0
        start_b = win_50d
        rf_bar = rf_ann / (365.0 * 24.0 if is_crypto else 252.0 * 7.0)
        for i in range(start_b, len(c)):
            slip = 0.0
            if pending_h != pos_h:
                slip = -abs(pending_h - pos_h) * (slip_bps / 10000.0)
                trades_h += 1
                pos_h = pending_h
            bar_r = (c[i] / max(c[i - 1], 1e-6) - 1.0) if pos_h > 0 else rf_bar
            rets_h.append(bar_r + slip)
            if math.isfinite(sma50[i]) and math.isfinite(sma20[i]):
                pending_h = 1.0 if (c[i] > sma50[i] and c[i] > sma20[i]) else 0.0

        # Aggregate hourly strategy to daily returns for clean apples-to-apples comparison
        h_ser = pd.Series(rets_h, index=sub["Datetime"].iloc[start_b:])
        h_daily = (1.0 + h_ser).resample("D").prod() - 1.0
        h_daily = h_daily[h_daily != 0.0] if not is_crypto else h_daily

        # Exact same window daily-bar execution (signal at day close, execute next day!)
        d_px = sub.set_index("Datetime")["Close"].resample("D").last().dropna()
        d_sma50 = d_px.rolling(50, min_periods=25).mean()
        d_sma20 = d_px.rolling(20, min_periods=10).mean()
        d_sig = ((d_px > d_sma50) & (d_px > d_sma20)).astype(float).shift(1).fillna(0.0)
        d_sig = d_sig.loc[h_daily.index.min():]
        d_ret = d_px.pct_change().reindex(d_sig.index).fillna(0.0)
        rf_d = rf_ann / (365.0 if is_crypto else 252.0)
        d_turn = d_sig.diff().abs().fillna(0.0)
        d_strat = d_sig * d_ret + (1.0 - d_sig) * rf_d - d_turn * (slip_bps / 10000.0)
        trades_d = int((d_turn > 0.5).sum())

        ann_f = 365.0 if is_crypto else 252.0
        def _mini_m(r_s: pd.Series) -> Dict[str, float]:
            a = r_s.dropna().to_numpy(dtype=float)
            nv = np.cumprod(1.0 + a)
            tot = float(nv[-1] - 1.0)
            cagr = float((1.0 + tot) ** (ann_f / max(len(a), 1)) - 1.0) * 100.0
            pk = np.maximum.accumulate(np.concatenate([[1.0], nv]))[1:]
            mdd = float(np.min(nv / pk - 1.0)) * 100.0
            sd = float(np.std(a, ddof=1)) * math.sqrt(ann_f)
            sr_v = (float(np.mean(a) * ann_f) - rf_ann) / max(sd, 1e-6)
            return {"tot_pct": round(tot * 100.0, 2), "cagr_pct": round(cagr, 2), "mdd_pct": round(mdd, 2), "sharpe": round(sr_v, 3)}

        mh = _mini_m(h_daily)
        md = _mini_m(d_strat)
        intraday_vs_daily.append({
            "ticker": tk,
            "slippage_bps": slip_bps,
            "bars_evaluated": int(len(rets_h)),
            "hourly_60m": {**mh, "switches": trades_h},
            "daily_bar": {**md, "switches": trades_d},
            "sharpe_delta_60m_vs_daily": round(mh["sharpe"] - md["sharpe"], 3),
            "cagr_delta_60m_vs_daily_pct": round(mh["cagr_pct"] - md["cagr_pct"], 2),
        })

    avg_saved_bps = round(float(np.mean([x["est_bps_saved_1030_vs_0930"] for x in asset_exec_summary])), 1) if asset_exec_summary else 0.0
    avg_range_drop = round(float(np.mean([x["range_reduction_pct"] for x in asset_exec_summary])), 1) if asset_exec_summary else 0.0

    return {
        "available": True,
        "window_start": str(all_df["Datetime"].min().date()),
        "window_end": str(all_df["Datetime"].max().date()),
        "total_60m_bars": int(len(all_df)),
        "tickers_audited": sorted(all_df["Ticker"].unique().tolist()),
        "headline_findings": {
            "avg_bps_saved_1030_twap_vs_0930_open": avg_saved_bps,
            "avg_volatility_range_reduction_1030_vs_0930_pct": avg_range_drop,
            "recommendation_zh": (
                f"实测 {len(asset_exec_summary)} 只美股核心标的 2 年真实 60 分钟 K 线：美东 10:30 时段波动区间较 09:30 开盘骤降 {avg_range_drop:.1f}%，"
                f"相对全日 VWAP 偏差平均节省 {avg_saved_bps:+.1f} bps/笔！实盘 IBKR 调仓建议将 09:30 市价开盘改为 10:00–10:30 TWAP 限价拆分。"
            ),
        },
        "hourly_market_profile_et": hourly_profile,
        "asset_execution_summary": asset_exec_summary,
        "intraday_60m_vs_daily_breakout": intraday_vs_daily,
    }


def main() -> int:
    t0 = time.time()
    print("[Phase 42] Loading 10Y S&P 500 + ETF + SEC PIT Panel...")
    close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, ibit, sectors = load_merged_multiyear_panel()
    dates = etf_close.index
    rf_d = (irx_pct.reindex(dates).ffill().fillna(3.0) / 100.0) / 252.0
    start_idx = min(252, max(200, len(dates) // 5))
    is_cut = pd.Timestamp(IS_END)
    shy_s = etf_close["SHY"]

    print("[1/4] Loading SEC PIT snapshots & running Phase 38 baseline champions...")
    gpa, cfq, _, _ = _load_pit_snapshots(close_stk.index, list(close_stk.columns))
    x16_r = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X16_THERM", start_idx)
    ent_r = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X16_ENTROPY20", start_idx)
    kal_r = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X16_KALMAN20", start_idx)
    hmm_r = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X16_HMM20", start_idx)
    idx_all = x16_r.index
    extras_close, _ = load_extras_panel(dates)
    e2_crypto, _ = simulate_e2_crypto_trend(extras_close, irx_pct, start_idx)
    p34_f4, p34_f11 = simulate_p34_pair(close_stk, open_stk, vol_stk, etf_close, irx_pct, sectors, start_idx)

    x16_s = x16_r.reindex(idx_all).fillna(0.0)
    ent_s = ent_r.reindex(idx_all).fillna(0.0)
    kal_s = kal_r.reindex(idx_all).fillna(0.0)
    hmm_s = hmm_r.reindex(idx_all).fillna(0.0)
    cry_s = e2_crypto.reindex(idx_all).fillna(0.0)
    f4_s = p34_f4.reindex(idx_all).fillna(0.0)
    f11_s = p34_f11.reindex(idx_all).fillna(0.0)

    m12_s = 0.5991 * ent_s + 0.2432 * cry_s + 0.0904 * f4_s + 0.0395 * x16_s + 0.0278 * f11_s
    pl_base_df = pd.DataFrame({"X16_THERM": x16_s, "X16_ENTROPY20": ent_s, "X16_KALMAN20": kal_s, "X16_HMM20": hmm_s, "P34_F11_CONVEX_LONG": f11_s})
    m8_s, _ = run_walkforward_meta(pl_base_df, rf_d, mode="hrp", window=252, max_w=0.45, smooth=0.45)

    print("[2/4] Running 5 Micro-Surgical Ablations on X16_ENTROPY20 + Asymmetric BTC (MS1..MS5)...")
    ms1, d_ms1 = simulate_x16_micro_surgery(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, start_idx, "MS1_CONCENTRATED_TOP8")
    ms2, d_ms2 = simulate_x16_micro_surgery(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, start_idx, "MS2_CONVEX_TILT_ENT20")
    ms3, d_ms3 = simulate_x16_micro_surgery(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, start_idx, "MS3_SEC_JUNK_VETO", gpa=gpa, cfq=cfq)
    ms4, d_ms4 = simulate_x16_micro_surgery(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, start_idx, "MS4_DEADBAND_350BPS")
    ms5, d_ms5 = sim_ms5_asym_fast_btc(extras_close, shy_s, irx_pct, start_idx)

    ms1_s = ms1.reindex(idx_all).fillna(0.0)
    ms2_s = ms2.reindex(idx_all).fillna(0.0)
    ms3_s = ms3.reindex(idx_all).fillna(0.0)
    ms4_s = ms4.reindex(idx_all).fillna(0.0)
    ms5_s = ms5.reindex(idx_all).fillna(0.0)

    print("[3/4] Running STRICT IS>=0.60 Surgical Fusion (zero OOS peeking!)...")
    full_pool = {
        "X16_ENTROPY20": ent_s,
        "X16_THERM": x16_s,
        "MS1_CONCENTRATED_TOP8": ms1_s,
        "MS2_CONVEX_TILT_ENT20": ms2_s,
        "MS3_SEC_JUNK_VETO": ms3_s,
        "MS4_DEADBAND_350BPS": ms4_s,
        "E2_CRYPTO_TREND": cry_s,
        "MS5_ASYM_FAST_BTC": ms5_s,
        "P34_F4_CONVEX_LS": f4_s,
        "P34_F11_CONVEX_LONG": f11_s,
    }
    admitted = [k for k, s in full_pool.items() if _stats(s.loc[idx_all <= is_cut], rf_d)["sharpe"] >= 0.60]
    om_df = pd.DataFrame({k: full_pool[k] for k in admitted})
    ms6_opt, w_ms6 = _is_dirichlet_opt(om_df, rf_d, is_cut, max_single=0.50, max_crypto=0.25, seed=42042, n_draws=60000)
    ms8_hrp, d_ms8 = run_walkforward_meta(om_df, rf_d, mode="hrp", window=252, max_w=0.35, smooth=0.45)

    pl_pool = {
        "X16_THERM": x16_s,
        "X16_ENTROPY20": ent_s,
        "X16_KALMAN20": kal_s,
        "X16_HMM20": hmm_s,
        "P34_F11_CONVEX_LONG": f11_s,
        "MS1_CONCENTRATED_TOP8": ms1_s,
        "MS2_CONVEX_TILT_ENT20": ms2_s,
        "MS3_SEC_JUNK_VETO": ms3_s,
        "MS4_DEADBAND_350BPS": ms4_s,
    }
    pl_df = pd.DataFrame(pl_pool)
    ms7_pl_opt, w_ms7 = _is_dirichlet_opt(pl_df, rf_d, is_cut, max_single=0.45, max_crypto=0.0, seed=42043, n_draws=45000)
    ms9_pl_hrp, d_ms9 = run_walkforward_meta(pl_df, rf_d, mode="hrp", window=252, max_w=0.35, smooth=0.45)

    print("[4/4] Running Real 60-Minute Intraday Execution Microstructure Audit (730d)...")
    intraday_audit = run_60m_intraday_microstructure_audit()

    tracks: List[Dict[str, Any]] = [
        _pack_track("P38_M12_ELITE5_1X", "【原#1 零杠杆纪录】P38 五精锐真Alpha (10Y 1.684 / OOS 1.140 / +19.4%)", m12_s, rf_d, x16_s, m12_s, is_benchmark=True),
        _pack_track("P38_M8_PURE_LONG_HRP", "【原#1 纯多零加密】P38 传统5引擎HRP (10Y 1.230 / OOS 1.003 / +14.1%)", m8_s, rf_d, x16_s, m12_s, is_benchmark=True),
        _pack_track("X16_ENTROPY20", "【微创对照母体】X16_ENTROPY20 1.0x 原生熵权纯多", ent_s, rf_d, x16_s, m12_s, is_benchmark=True),
        _pack_track("X16_THERM", "【现役冻结实盘】X16_THERM 1.0x 纯多头", x16_s, rf_d, x16_s, m12_s, is_benchmark=True),
        _pack_track("MS1_CONCENTRATED_TOP8", "【MS1 浓缩前8高信念】X16_ENTROPY20 仅保留前8权重龙头 (单票<=14%·零加密)", ms1_s, rf_d, x16_s, m12_s, diagnostics={**d_ms1, "pillar": "SURGERY_LO"}),
        _pack_track("MS2_CONVEX_TILT_ENT20", "【MS2 右尾凸性微倾 ±25%】保留 ENT20 原选股，按126日右尾凸性微调权重 (零加密)", ms2_s, rf_d, x16_s, m12_s, diagnostics={**d_ms2, "pillar": "SURGERY_LO"}),
        _pack_track("MS3_SEC_JUNK_VETO", "【MS3 SEC质量尾部一票否决】保留 ENT20 原选股，仅剔除底部10% SEC劣质股 (零加密)", ms3_s, rf_d, x16_s, m12_s, diagnostics={**d_ms3, "pillar": "SURGERY_LO"}),
        _pack_track("MS4_DEADBAND_350BPS", "【MS4 3.5%降换手死区】保留 ENT20 原选股，提升调仓死区至3.5%压缩滑点 (零加密)", ms4_s, rf_d, x16_s, m12_s, diagnostics={**d_ms4, "pillar": "SURGERY_LO"}),
        _pack_track("MS5_ASYM_FAST_BTC", "【MS5 非对称急跌止损BTC】SMA20/50快进 + 破SMA20或5日跌10%秒切SHY (35bps)", ms5_s, rf_d, x16_s, m12_s, diagnostics=d_ms5),
        _pack_track("MS6_SURGICAL_ELITE_1X", "【MS6 微创精锐全融合 1.0x】MS1–MS5 + P38精锐池 (strict IS锁权·零杠杆)", ms6_opt, rf_d, x16_s, m12_s, diagnostics={"pillar": "FUSION", "is_frozen_weights": w_ms6}),
        _pack_track("MS7_SURGICAL_PURE_LONG_OPT", "【MS7 微创纯多零加密 1.0x】MS1–MS4 + X16核心纯多 (strict IS锁权·零加密零做空)", ms7_pl_opt, rf_d, x16_s, m12_s, diagnostics={"pillar": "FUSION", "is_frozen_weights": w_ms7}),
        _pack_track("MS8_SURGICAL_ONLINE_HRP", "【MS8 微创全池 252日在线HRP】零静态权重·严格无前视在线层级风险平价", ms8_hrp, rf_d, x16_s, m12_s, diagnostics={**d_ms8, "pillar": "FUSION"}),
        _pack_track("MS9_SURGICAL_PURE_LONG_HRP", "【MS9 微创纯多 252日在线HRP】零静态权重·零加密零做空在线HRP", ms9_pl_hrp, rf_d, x16_s, m12_s, diagnostics={**d_ms9, "pillar": "FUSION"}),
    ]

    payload = {
        "schema": "phase42_micro_surgery_intraday.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "is_window": f"2017-01-03..{IS_END}",
        "holdout_window": f"{OOS_START}..{str(dates[-1].date())}",
        "ms6_weights": w_ms6,
        "ms7_pure_long_weights": w_ms7,
        "tracks": tracks,
        "intraday_60m_audit": intraday_audit,
    }
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# Phase 42 · X16_ENTROPY20 浓缩微创消融 + 真实 60 分钟小时线执行微结构实证报告",
        "",
        f"- **生成时间**：{payload['generated_at']}",
        f"- **日线微创窗口**：IS `{payload['is_window']}` ｜ 盲测 `{payload['holdout_window']}`",
        f"- **MS6 权重（仅 IS 锁定）**：`{w_ms6}`",
        f"- **MS7 纯多权重（仅 IS 锁定）**：`{w_ms7}`",
        "",
        "## 1. X16_ENTROPY20 浓缩微创消融 10 年实测（1.0x 零杠杆 · 20 bps 滑点）",
        "",
        "| 策略 ID | IS 夏普 | OOS 盲测夏普 | 10Y 夏普 | 10Y 年化 | 10Y 回撤 | Sortino | 月CVaR95 | 2022熊市 |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for t in tracks:
        qs = t["quantstats"]
        lines.append(
            f"| `{t['id']}` | {t['is_2017_2021']['sharpe']:.3f} | **{t['oos_2022_2026']['sharpe']:.3f}** | "
            f"**{t['full_2017_2026']['sharpe']:.3f}** | {t['full_2017_2026']['cagr_pct']:+.2f}% | "
            f"{t['full_2017_2026']['mdd_pct']:.2f}% | {qs['sortino']:.2f} | {qs['cvar_95_monthly_pct']:.2f}% | "
            f"{t['stress_2022_pct']:+.2f}% |"
        )

    lines += [
        "",
        "## 2. 真实 60 分钟小时线微结构实证（730 天真实美股/BTC 小时 K 线）",
        "",
    ]
    if intraday_audit.get("available"):
        hf = intraday_audit["headline_findings"]
        lines.append(f"- **核心结论**：{hf['recommendation_zh']}")
        lines.append(f"- **样本区间**：`{intraday_audit['window_start']}` → `{intraday_audit['window_end']}`（共 `{intraday_audit['total_60m_bars']:,}` 根真实 60m K 线）")
        lines += [
            "",
            "### 美东各交易时段流动性与偏差画像（ET）",
            "| 时段 (ET) | 样本K线数 | 中位小时振幅 (bps) | P90 极端振幅 (bps) | 相对全日 VWAP 偏差 (bps) | 成交量占比 |",
            "| :---: | :---: | :---: | :---: | :---: | :---: |",
        ]
        for h in intraday_audit["hourly_market_profile_et"]:
            lines.append(
                f"| `{h['hour_et']}` | {h['bars']:,} | {h['median_range_bps']} | {h['p90_range_bps']} | {h['median_abs_vs_vwap_bps']} | {h['volume_share_pct']}% |"
            )
        lines += [
            "",
            "### 60 分钟小时线突破执行 vs 日线收盘/次日开盘执行对照",
            "| 标的 | 滑点 | 60m 小时线夏普 / 年化 / 回撤 / 切换次数 | 日线执行夏普 / 年化 / 回撤 / 切换次数 | 60m 夏普增量 |",
            "| :---: | :---: | :---: | :---: | :---: |",
        ]
        for r in intraday_audit["intraday_60m_vs_daily_breakout"]:
            h, d = r["hourly_60m"], r["daily_bar"]
            lines.append(
                f"| `{r['ticker']}` | {r['slippage_bps']}bps | {h['sharpe']:.3f} / {h['cagr_pct']:+.1f}% / {h['mdd_pct']:.1f}% / {h['switches']}次 | "
                f"{d['sharpe']:.3f} / {d['cagr_pct']:+.1f}% / {d['mdd_pct']:.1f}% / {d['switches']}次 | **{r['sharpe_delta_60m_vs_daily']:+.3f}** |"
            )
    REPORT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"\n=== PHASE 42 COMPLETE ({time.time() - t0:.1f}s) ===")
    print("MS6 Surgical Elite Weights:", w_ms6)
    print("MS7 Surgical Pure-Long Weights:", w_ms7)
    for t in tracks:
        print(
            f"  {t['id']:<26} | IS={t['is_2017_2021']['sharpe']:+6.3f} | OOS={t['oos_2022_2026']['sharpe']:+6.3f} | "
            f"10Y={t['full_2017_2026']['sharpe']:+6.3f} | CAGR={t['full_2017_2026']['cagr_pct']:+6.2f}% | "
            f"MDD={t['full_2017_2026']['mdd_pct']:+6.2f}% | 2022={t['stress_2022_pct']:+6.2f}%"
        )
    if intraday_audit.get("available"):
        print("\n=== 60-MIN INTRADAY MICROSTRUCTURE AUDIT ===")
        print(intraday_audit["headline_findings"]["recommendation_zh"])
        for h in intraday_audit["hourly_market_profile_et"]:
            print(f"  ET {h['hour_et']} | med_rng={h['median_range_bps']:5.1f}bps | vs_vwap={h['median_abs_vs_vwap_bps']:5.1f}bps | vol%={h['volume_share_pct']:4.1f}%")
        for r in intraday_audit["intraday_60m_vs_daily_breakout"]:
            print(f"  {r['ticker']:<8} | 60m SR={r['hourly_60m']['sharpe']:+.3f} ({r['hourly_60m']['switches']}sw) vs Daily SR={r['daily_bar']['sharpe']:+.3f} ({r['daily_bar']['switches']}sw) | delta={r['sharpe_delta_60m_vs_daily']:+.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
