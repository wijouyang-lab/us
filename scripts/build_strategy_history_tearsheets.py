#!/usr/bin/env python3
"""Full Multi-Year Strategy Backtest Tearsheets & Carino Asset Attribution Generator.

Computes strictly causal T+1 (20 bps slippage, daily vol-adaptive stops, 3-day bear purge)
historical yearly & monthly performance (Return %, Excess Sharpe vs ^IRX, Max DD %, Vol, Calmar)
AND exact Carino-linked per-Stock / per-ETF return contribution attribution across ALL 20
strategies in `shadow_race.RACE_STRATEGIES` plus `SPY_BuyHold`.

Merges local `research_price_history_sp500_10y.csv` (2016-09..2026-10) + `quant_factor_price_history.csv`
(2022-01..2026-12) + $0 `yfinance` ETF history back to 2016-09 so Strategy Lab displays a full
10-calendar-year (2017-2026) institutional tearsheet for every single strategy!

Strictly read-only research artifact: NEVER modifies frozen X16_THERM or production ledgers.
Output: `dashboard/data/strategy_history_tearsheets.json`
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import mom_stop12_5 as m
import shadow_race as sr
import x11_apex_engine as x11
import x12_engine as x12
import x14_engine as x14
import x15_engine as x15

DATA_DIR = ROOT / "dashboard" / "data"
OUT_JSON = DATA_DIR / "strategy_history_tearsheets.json"
ETF_10Y_CACHE = ROOT / "research_etf_10y_cache.csv"

ETF_DOWNLOAD_LIST = sorted(list(m.X11_ETF_SET | {"^IRX", "^VIX", "IBIT", "XLK", "XLF", "XLE", "XLV", "XLI", "XLY", "XLP", "XLU", "XLB", "XLRE", "XLC"}))


def _atomic_write(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
            f.write("\n")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def ensure_etf_10y_cache(cache_path: Path = ETF_10Y_CACHE, start: str = "2016-01-01") -> pd.DataFrame:
    """Load or download $0 yfinance 10Y daily closes for core ETFs & macro indices (^IRX, ^VIX)."""
    if cache_path.exists() and cache_path.stat().st_size > 50_000:
        try:
            df = pd.read_csv(cache_path)
            df["Date"] = pd.to_datetime(df["Date"])
            if df["Date"].min() <= pd.Timestamp("2016-10-01") and "SPY" in set(df["Ticker"].unique()):
                return df
        except Exception:
            pass

    try:
        import yfinance as yf

        raw = yf.download(
            ETF_DOWNLOAD_LIST,
            start=start,
            auto_adjust=True,
            progress=False,
            group_by="ticker",
            threads=True,
        )
        rows = []
        for tk in ETF_DOWNLOAD_LIST:
            try:
                sub = raw[tk] if isinstance(raw.columns, pd.MultiIndex) else raw
                if sub is None or sub.empty or "Close" not in sub.columns:
                    continue
                s = sub.dropna(subset=["Close"])
                for dt, r in s.iterrows():
                    rows.append({
                        "Date": pd.Timestamp(dt).strftime("%Y-%m-%d"),
                        "Ticker": tk,
                        "Open": float(r["Open"]) if "Open" in r and math.isfinite(float(r["Open"])) else float(r["Close"]),
                        "Close": float(r["Close"]),
                        "Volume": float(r["Volume"]) if "Volume" in r and math.isfinite(float(r["Volume"])) else 0.0,
                    })
            except Exception:
                continue
        if rows:
            out = pd.DataFrame(rows)
            out.to_csv(cache_path, index=False)
            out["Date"] = pd.to_datetime(out["Date"])
            return out
    except Exception as exc:
        print(f"[WARN] ETF 10Y download skipped ({exc}); using local price history only.", file=sys.stderr)
    return pd.DataFrame(columns=["Date", "Ticker", "Open", "Close", "Volume"])


def load_merged_multiyear_panel() -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.Series, pd.Series, Optional[pd.Series], Dict[str, str]]:
    """Build unified 2016-09..latest panel combining 10Y S&P500 + live quant_factor_price_history + 10Y ETFs."""
    live_df = m.load_prices()
    frames = [live_df[["Date", "Ticker", "Open", "Close", "Volume"]].copy()]

    p10 = ROOT / "research_price_history_sp500_10y.csv"
    if p10.exists():
        df10 = pd.read_csv(p10, usecols=["Date", "Ticker", "Open", "Close", "Volume"], low_memory=False)
        df10["Date"] = pd.to_datetime(df10["Date"])
        # Keep only dates strictly before live_df start per ticker (so live_df latest adjusted prices stay authoritative)
        live_min = live_df["Date"].min()
        # Note: adjust factor alignment at splice boundary using live/10y ratio on overlap date!
        overlap = df10[df10["Date"] >= live_min]
        if not overlap.empty:
            o10 = overlap.groupby("Ticker").first()["Close"]
            olv = live_df[live_df["Date"].isin(overlap["Date"].unique())].groupby("Ticker").first()["Close"]
            ratio = (olv / o10).replace([np.inf, -np.inf], np.nan).dropna()
            pre = df10[df10["Date"] < live_min].copy()
            r_map = pre["Ticker"].map(ratio).fillna(1.0)
            pre["Open"] = pd.to_numeric(pre["Open"], errors="coerce") * r_map
            pre["Close"] = pd.to_numeric(pre["Close"], errors="coerce") * r_map
            frames.insert(0, pre)
        else:
            frames.insert(0, df10)

    etf10 = ensure_etf_10y_cache()
    if not etf10.empty:
        live_min = live_df["Date"].min()
        etf_pre = etf10[etf10["Date"] < live_min].copy()
        etf_ov = etf10[etf10["Date"] >= live_min]
        if not etf_ov.empty and not etf_pre.empty:
            o_e = etf_ov.groupby("Ticker").first()["Close"]
            l_e = live_df[live_df["Date"].isin(etf_ov["Date"].unique())].groupby("Ticker").first()["Close"]
            rat = (l_e / o_e).replace([np.inf, -np.inf], np.nan).dropna()
            rm = etf_pre["Ticker"].map(rat).fillna(1.0)
            etf_pre["Open"] = pd.to_numeric(etf_pre["Open"], errors="coerce") * rm
            etf_pre["Close"] = pd.to_numeric(etf_pre["Close"], errors="coerce") * rm
        frames.insert(0, etf_pre)

    merged = pd.concat(frames, ignore_index=True)
    merged["Date"] = pd.to_datetime(merged["Date"])
    merged["Ticker"] = merged["Ticker"].astype(str).str.upper().str.strip()
    for col in ("Open", "Close", "Volume"):
        merged[col] = pd.to_numeric(merged[col], errors="coerce")
    merged = merged.dropna(subset=["Date", "Ticker", "Close"]).drop_duplicates(subset=["Date", "Ticker"], keep="last")

    sectors = m._sector_map()
    close_all = merged.pivot(index="Date", columns="Ticker", values="Close").sort_index()
    open_all = merged.pivot(index="Date", columns="Ticker", values="Open").sort_index()
    vol_all = merged.pivot(index="Date", columns="Ticker", values="Volume").sort_index()

    valid_dates = close_all.index[close_all["SPY"].notna()]
    close_all = close_all.loc[valid_dates]
    open_all = open_all.reindex(valid_dates).fillna(close_all)
    vol_all = vol_all.reindex(valid_dates).fillna(0.0)

    etf_cols = [c for c in close_all.columns if c in m.X11_ETF_SET]
    etf_close = close_all[etf_cols].copy()
    stk_cols = [c for c in close_all.columns if c in sectors and c not in m.X11_ETF_SET and not str(c).startswith("^")]
    close_stk = close_all[stk_cols].copy()
    open_stk = open_all.reindex(index=close_stk.index, columns=close_stk.columns).fillna(close_stk)
    vol_stk = vol_all.reindex(index=close_stk.index, columns=close_stk.columns).fillna(0.0)
    irx_pct = close_all["^IRX"].dropna().reindex(valid_dates).ffill().bfill() if "^IRX" in close_all.columns else pd.Series(3.0, index=valid_dates)
    vix_series = close_all["^VIX"].dropna().reindex(valid_dates).ffill().bfill() if "^VIX" in close_all.columns else pd.Series(18.0, index=valid_dates)
    ibit_series = close_all["IBIT"].dropna().reindex(valid_dates) if "IBIT" in close_all.columns else None
    # Splice real 2016-2024 BTC-USD onto pre-launch IBIT so 10-year crypto strategies have true 10Y history!
    btc_p = ROOT / "research_phase25_extras_cache.csv"
    if not btc_p.exists():
        btc_p = Path(r"C:\Users\ouyan\.gemini\antigravity\brain\fdcd9b92-2ce6-4b38-9184-6d44482fee4f\scratch\phase44_macro_cache.csv")
    if btc_p.exists():
        try:
            bdf = pd.read_csv(btc_p, index_col=0, parse_dates=True)
            if "BTC-USD" in bdf.columns:
                btc = pd.to_numeric(bdf["BTC-USD"], errors="coerce").dropna().reindex(valid_dates).ffill()
                if ibit_series is not None and ibit_series.notna().sum() > 20:
                    first_ib = ibit_series.first_valid_index()
                    if first_ib is not None and pd.notna(btc.loc[first_ib]) and float(btc.loc[first_ib]) > 0:
                        scale_btc = float(ibit_series.loc[first_ib]) / float(btc.loc[first_ib])
                        ibit_series = ibit_series.combine_first(btc * scale_btc)
                else:
                    ibit_series = btc
        except Exception:
            pass
    return close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, ibit_series, sectors


def _calc_period_stats(rets: np.ndarray, rf_daily: np.ndarray) -> Dict[str, Any]:
    n = len(rets)
    if n == 0:
        return {"return_pct": None, "sharpe": None, "mdd_pct": None, "vol_pct": None, "calmar": None, "sessions": 0}
    nav = np.cumprod(1.0 + rets)
    tot_ret = float(nav[-1] - 1.0)
    peak = np.maximum.accumulate(np.concatenate([[1.0], nav]))[1:]
    mdd = float(np.min(nav / peak - 1.0))
    vol = float(np.std(rets, ddof=1) * math.sqrt(252.0)) if n >= 5 else 0.0
    ex_rets = rets - rf_daily
    ann_ex = float(np.mean(ex_rets) * 252.0)
    sharpe = (ann_ex / vol) if vol > 1e-8 else 0.0
    ann_ret = float((1.0 + tot_ret) ** (252.0 / max(n, 1)) - 1.0) if (1.0 + tot_ret) > 0 else -1.0
    calmar = (ann_ret / abs(mdd)) if abs(mdd) > 1e-6 else None
    return {
        "return_pct": round(tot_ret * 100.0, 2),
        "sharpe": round(sharpe, 2),
        "mdd_pct": round(mdd * 100.0, 2),
        "vol_pct": round(vol * 100.0, 2),
        "calmar": round(calmar, 2) if calmar is not None else None,
        "sessions": int(n),
    }


def simulate_strategy_full_tearsheet(
    close_stk: pd.DataFrame,
    open_stk: pd.DataFrame,
    vol_stk: pd.DataFrame,
    etf_close: pd.DataFrame,
    irx_pct: pd.Series,
    vix_series: pd.Series,
    sector_map: Dict[str, str],
    sid: str,
    mode: str,
    role: str,
    start_idx: int = 260,
    slippage_bps: float = 20.0,
    ibit_series: Optional[pd.Series] = None,
) -> Dict[str, Any]:
    """Run causal T+1 full-history backtest and compute yearly, monthly & exact Carino attribution."""
    dates = etf_close.index
    n_tot = len(dates)

    if mode == "SPY_BUYHOLD":
        spy = etf_close["SPY"].iloc[start_idx - 1 :].ffill()
        d_idx = spy.index[1:]
        rets = (spy.values[1:] / spy.values[:-1] - 1.0)
        rf_d = (irx_pct.reindex(d_idx).ffill().fillna(3.0).values / 100.0) / 252.0
        return _pack_tearsheet(
            sid=sid, mode=mode, role=role, dates=d_idx, rets=rets, rf_daily=rf_d,
            rebalances_by_year={},
            carino_raw={"SPY": float(np.sum(np.log1p(rets)))},
            days_held={"SPY": len(d_idx)},
            weight_sum={"SPY": float(len(d_idx))},
            etf_set={"SPY"}, sector_map=sector_map,
            friction_drag_log=0.0,
        )

    def _mode_uses_ibit(m_name: str) -> bool:
        if m_name in ("X16_THERM_IBIT5", "P38_M12_ELITE5_1X"):
            return True
        sp = sr.SHADOW_COMPOSITE_SPECS.get(m_name)
        if isinstance(sp, dict):
            ws = sp.get("weights") or {}
            return ("ibit" in ws) or ("ibit_smooth" in ws)
        return False

    uses_ibit = _mode_uses_ibit(mode)
    is_cppi = mode in sr.SHADOW_COMPOSITE_SPECS and isinstance(sr.SHADOW_COMPOSITE_SPECS[mode].get("cppi"), dict)
    is_composite_or_ls = (mode in sr.SHADOW_COMPOSITE_SPECS) or (mode in ("P34_F4_CONVEX_LS", "P38_M12_ELITE5_1X"))

    all_close = pd.concat([close_stk, etf_close], axis=1)
    if uses_ibit and ibit_series is not None and len(ibit_series.dropna()):
        all_close["IBIT"] = ibit_series.reindex(dates)
    all_close = all_close.loc[:, ~all_close.columns.duplicated()]

    # Fast numpy lookups for daily MTM loop
    all_cols = list(all_close.columns)
    col_to_i = {c: i for i, c in enumerate(all_cols)}
    close_mat = all_close.to_numpy(dtype=float)

    rebal_set = {start_idx - 1}
    for i in range(start_idx, n_tot - 1):
        if dates[i].month != dates[i + 1].month:
            rebal_set.add(i)

    spy_bull = x11.compute_hysteresis_bull(etf_close["SPY"], band=0.015).to_numpy(dtype=bool)
    etf_set = set(etf_close.columns) | ({"IBIT"} if uses_ibit else set())
    irx_arr = irx_pct.reindex(dates).ffill().fillna(3.0).to_numpy(dtype=float)

    is_x15_margin = mode == "X15_LEV14"
    is_x16_shadow = mode in x15.SHADOW_ONLY_MODES or mode.startswith("X16_")
    is_x16_shield = mode == "X16_SHIELD"
    is_x15 = mode in x15.X15_MODES or is_x15_margin or is_x16_shadow
    is_x14 = mode in x14.X14_MODES
    is_x12 = mode in x12.X12_MODES
    deadband = (
        x15.deadband_for_mode("X15_APEX" if is_x15_margin else ("X16_THERM" if mode.startswith("X16_") else mode))
        if is_x15
        else (x14.deadband_for_mode(mode) if is_x14 else (x12.REBALANCE_DEADBAND if is_x12 else 0.0))
    )

    weights: Dict[str, float] = {}
    pending_tgt: Optional[Dict[str, float]] = None
    port_rets: List[float] = []
    rf_daily_list: List[float] = []
    sim_dates: List[pd.Timestamp] = []
    rebal_by_yr: Dict[int, int] = {}
    bear_streak = 0
    stop_cooldown: Dict[str, int] = {}
    nav_cur = 1.0
    peak_cur = 1.0

    # Exact Carino logarithmic attribution accumulators
    carino_raw: Dict[str, float] = {}
    days_held: Dict[str, int] = {}
    weight_sum: Dict[str, float] = {}
    friction_drag_log = 0.0

    # Pre-cache stock close arrays for fast stop checking
    stk_close_map = {c: close_stk[c].to_numpy(dtype=float) for c in close_stk.columns}

    for t in range(start_idx - 1, n_tot):
        slip_ret = 0.0
        if pending_tgt is not None:
            eff_tgt = dict(pending_tgt)
            if deadband > 0 and weights:
                for k in list(set(weights) | set(eff_tgt)):
                    cw = weights.get(k, 0.0)
                    tw = eff_tgt.get(k, 0.0)
                    if tw > 0 and cw > 0 and abs(tw - cw) < deadband:
                        eff_tgt[k] = cw
            turnover = 0.5 * sum(abs(eff_tgt.get(k, 0.0) - weights.get(k, 0.0)) for k in set(eff_tgt) | set(weights))
            slip_ret = -turnover * (slippage_bps / 10000.0)
            if turnover > 0.02 and t >= start_idx:
                yr = int(dates[t].year)
                rebal_by_yr[yr] = rebal_by_yr.get(yr, 0) + 1
            weights = dict(eff_tgt)
            pending_tgt = None

        if t >= start_idx:
            day_gross = 0.0
            tk_contribs: List[Tuple[str, float]] = []
            for tk, w in weights.items():
                if abs(w) <= 1e-6:
                    continue
                ci = col_to_i.get(tk)
                if ci is not None:
                    c_now = close_mat[t, ci]
                    c_prv = close_mat[t - 1, ci]
                    if math.isfinite(c_now) and math.isfinite(c_prv) and c_prv > 0:
                        r_tk = c_now / c_prv - 1.0
                        contrib = w * r_tk
                        day_gross += contrib
                        tk_contribs.append((tk, contrib))
                days_held[tk] = days_held.get(tk, 0) + 1
                weight_sum[tk] = weight_sum.get(tk, 0.0) + abs(w)

            long_gross = sum(w for w in weights.values() if w > 0)
            short_gross = sum(-w for w in weights.values() if w < 0)
            rf_t = irx_arr[t] / 100.0 if math.isfinite(irx_arr[t]) else 0.03
            margin_drag = -(long_gross - 1.0) * (rf_t + sr.MARGIN_SPREAD_ANN) / 252.0 if long_gross > 1.0 else 0.0
            short_fin = 0.0
            if short_gross > 1e-6:
                idle_cash = max(0.0, 1.0 - long_gross) * (rf_t / 252.0)
                short_reb = short_gross * max(0.0, rf_t - 0.0050) / 252.0
                borrow_fee = -short_gross * (0.0075 / 252.0)
                short_fin = idle_cash + short_reb + borrow_fee

            # Total net daily return including open-execution slippage, margin interest & short borrow/rebate
            day_net = (1.0 + slip_ret) * (1.0 + day_gross + margin_drag + short_fin) - 1.0
            day_net = max(-0.95, day_net)
            port_rets.append(day_net)
            nav_cur *= (1.0 + day_net)
            if nav_cur > peak_cur:
                peak_cur = nav_cur
            rf_t_ann = rf_t
            rf_daily_list.append(rf_t_ann / 252.0)
            sim_dates.append(dates[t])

            # Carino linking factor k_t = ln(1 + R_t) / R_t
            k_t = (math.log1p(day_net) / day_net) if abs(day_net) > 1e-9 else 1.0
            for tk, c_val in tk_contribs:
                carino_raw[tk] = carino_raw.get(tk, 0.0) + k_t * c_val
            friction_drag_log += k_t * (day_net - day_gross)

        is_bull_t = bool(spy_bull[t])
        bear_streak = 0 if is_bull_t else (bear_streak + 1)

        if t in rebal_set and t < n_tot - 1:
            pv20 = float(np.std(port_rets[-20:], ddof=1) * math.sqrt(252.0)) if len(port_rets) >= 20 else None
            held = [k for k in weights if k not in etf_set]
            # Lossless causal trailing window (430 bars covers SMA200, 253d mom & 396d Kritzman AR; X11 ML uses full causal prefix)
            lo = 0 if mode.startswith("X11") else max(0, t - 430)
            tgt, _ = sr._compute_targets(
                close_stk.iloc[lo : t + 1],
                open_stk.iloc[lo : t + 1],
                vol_stk.iloc[lo : t + 1],
                etf_close.iloc[lo : t + 1],
                irx_pct.iloc[lo : t + 1],
                vix_series.iloc[lo : t + 1],
                sector_map,
                held=held,
                mode=mode,
                pv20=pv20,
                ibit_series=(ibit_series.iloc[lo : t + 1] if (uses_ibit and ibit_series is not None) else None),
                cur_dd=(nav_cur / peak_cur - 1.0),
            )
            pending_tgt = tgt
        elif t < n_tot - 1 and weights and (not is_composite_or_ls):
            new_w = dict(weights)
            changed = False
            purge_now = mode.startswith(("X11", "X12", "X14", "X15", "X16")) and (not is_bull_t) and (bear_streak >= 3)
            stopped_now: List[str] = []
            freed_total = 0.0
            for tk in list(weights.keys()):
                if tk in etf_set:
                    continue
                arr = stk_close_map.get(tk)
                if arr is None:
                    continue
                sub = arr[max(0, t - 65) : t + 1]
                sub = sub[np.isfinite(sub)]
                if len(sub) < 20:
                    continue
                v60_slice = sub[-61:]
                v60 = float(np.std(v60_slice[1:] / v60_slice[:-1] - 1.0, ddof=1) * math.sqrt(252.0)) if len(v60_slice) >= 10 else 0.25
                stop_ratio = (
                    x15.vol_adaptive_stop_ratio(v60, is_bull_t)
                    if is_x15
                    else (
                        x14.vol_adaptive_stop_ratio(v60, is_bull_t)
                        if is_x14
                        else (x12.vol_adaptive_stop_ratio(v60, is_bull_t) if is_x12 else x11.vol_adaptive_stop_ratio(v60, is_bull_t))
                    )
                )
                line = float(np.max(sub[-20:])) * stop_ratio
                if float(sub[-1]) < line or purge_now:
                    freed = new_w.pop(tk)
                    stopped_now.append(tk)
                    stop_cooldown[tk] = t + 20
                    freed_total += freed
                    rem_tot = sum(new_w.values())
                    if rem_tot < x15.MAX_TOTAL:
                        new_w[x11.SAFE] = new_w.get(x11.SAFE, 0.0) + min(freed, x15.MAX_TOTAL - rem_tot)
                    changed = True
            if is_x16_shield and changed and is_bull_t and (not purge_now) and freed_total >= 0.01:
                excl = {k for k in new_w if k not in etf_set} | set(stopped_now) | {k for k, u in stop_cooldown.items() if u > t}
                lo_s = max(0, t - 320)
                repl = x15.pick_fresh_leaders(
                    close_stk.iloc[lo_s : t + 1], vol_stk.iloc[lo_s : t + 1], etf_close.iloc[lo_s : t + 1], sector_map, excl, freed_total,
                )
                shy_now = new_w.get(x11.SAFE, 0.0) - min(freed_total, new_w.get(x11.SAFE, 0.0))
                if shy_now > 1e-6:
                    new_w[x11.SAFE] = shy_now
                else:
                    new_w.pop(x11.SAFE, None)
                for rtk, rw in repl.items():
                    new_w[rtk] = new_w.get(rtk, 0.0) + rw
            if changed:
                pending_tgt = new_w

    return _pack_tearsheet(
        sid=sid, mode=mode, role=role,
        dates=pd.DatetimeIndex(sim_dates),
        rets=np.asarray(port_rets, dtype=float),
        rf_daily=np.asarray(rf_daily_list, dtype=float),
        rebalances_by_year=rebal_by_yr,
        carino_raw=carino_raw,
        days_held=days_held,
        weight_sum=weight_sum,
        etf_set=etf_set,
        sector_map=sector_map,
        friction_drag_log=friction_drag_log,
    )


def _pack_tearsheet(
    sid: str,
    mode: str,
    role: str,
    dates: pd.DatetimeIndex,
    rets: np.ndarray,
    rf_daily: np.ndarray,
    rebalances_by_year: Dict[int, int],
    carino_raw: Dict[str, float],
    days_held: Dict[str, int],
    weight_sum: Dict[str, float],
    etf_set: set,
    sector_map: Dict[str, str],
    friction_drag_log: float,
) -> Dict[str, Any]:
    overall = _calc_period_stats(rets, rf_daily)
    tot_ret_dec = (overall["return_pct"] or 0.0) / 100.0
    tot_log = float(np.sum(np.log1p(rets))) if len(rets) else 0.0
    # Carino global scale factor: maps log contributions -> exact compounded cumulative return %!
    scale_pct = ((tot_ret_dec / tot_log) * 100.0) if abs(tot_log) > 1e-9 else 100.0

    # Yearly breakdown + monthly breakdown inside each year
    years = sorted(set(int(d.year) for d in dates))
    yearly_rows: List[Dict[str, Any]] = []
    monthly_matrix: Dict[str, Dict[str, Optional[float]]] = {}
    monthly_detail: List[Dict[str, Any]] = []

    for yr in years:
        ymask = dates.year == yr
        y_st = _calc_period_stats(rets[ymask], rf_daily[ymask])
        m_map: Dict[str, Optional[float]] = {}
        win_m = 0
        tot_m = 0
        for mo in range(1, 13):
            mmask = ymask & (dates.month == mo)
            if not np.any(mmask):
                m_map[str(mo)] = None
                continue
            mst = _calc_period_stats(rets[mmask], rf_daily[mmask])
            m_map[str(mo)] = mst["return_pct"]
            tot_m += 1
            if (mst["return_pct"] or 0.0) > 0:
                win_m += 1
            monthly_detail.append({
                "ym": f"{yr}-{mo:02d}",
                "year": yr,
                "month": mo,
                "return_pct": mst["return_pct"],
                "sharpe": mst["sharpe"],
                "mdd_pct": mst["mdd_pct"],
                "sessions": mst["sessions"],
            })
        monthly_matrix[str(yr)] = m_map
        yearly_rows.append({
            "year": yr,
            **y_st,
            "win_months": f"{win_m}/{tot_m}",
            "rebalances": int(rebalances_by_year.get(yr, 0)),
        })

    # Per-asset Carino attribution (Stocks vs ETFs)
    stock_items = []
    etf_items = []
    stock_total_pct = 0.0
    etf_total_pct = 0.0
    for tk, raw_log in carino_raw.items():
        c_pct = round(raw_log * scale_pct, 2)
        dh = int(days_held.get(tk, 0))
        avg_w = round((weight_sum.get(tk, 0.0) / max(dh, 1)) * 100.0, 1)
        is_etf = tk in etf_set or tk in m.X11_ETF_SET
        entry = {
            "ticker": tk,
            "asset_type": "ETF" if is_etf else "Stock",
            "sector": "ETF / 宏观防御" if is_etf else str(sector_map.get(tk) or "Unknown"),
            "contrib_pct": c_pct,
            "days_held": dh,
            "avg_weight_pct": avg_w,
        }
        if is_etf:
            etf_total_pct += c_pct
            etf_items.append(entry)
        else:
            stock_total_pct += c_pct
            stock_items.append(entry)

    all_items = stock_items + etf_items
    top_stocks = sorted([x for x in stock_items if x["contrib_pct"] > 0], key=lambda x: -x["contrib_pct"])[:12]
    top_etfs = sorted(etf_items, key=lambda x: -x["contrib_pct"])[:10]
    top_detractors = sorted([x for x in all_items if x["contrib_pct"] < 0], key=lambda x: x["contrib_pct"])[:6]

    # Sample monthly end NAV for lightweight long-term equity curve
    nav_arr = 50000.0 * np.cumprod(1.0 + rets)
    curve_pts = []
    for i in range(len(dates)):
        if i == 0 or i == len(dates) - 1 or dates[i].month != dates[i + 1].month:
            curve_pts.append({"date": str(dates[i].date()), "nav": round(float(nav_arr[i]), 2)})

    return {
        "id": sid,
        "mode": mode,
        "role": role,
        "track_category": sr.ELITE30_CATEGORY_MAP.get(sid, "BENCHMARK" if sid == "SPY_BuyHold" else "ZERO_LEVERAGE"),
        "start_date": str(dates[0].date()) if len(dates) else None,
        "end_date": str(dates[-1].date()) if len(dates) else None,
        "overall": {
            **overall,
            "end_nav_50k": round(float(nav_arr[-1]), 2) if len(nav_arr) else 50000.0,
            "cagr_pct": round(((float(nav_arr[-1]) / 50000.0) ** (252.0 / max(len(rets), 1)) - 1.0) * 100.0, 2) if len(nav_arr) else 0.0,
        },
        "yearly": yearly_rows,
        "monthly_matrix": monthly_matrix,
        "monthly_detail": monthly_detail,
        "attribution": {
            "stock_total_contrib_pct": round(stock_total_pct, 2),
            "etf_total_contrib_pct": round(etf_total_pct, 2),
            "friction_and_margin_drag_pct": round(friction_drag_log * scale_pct, 2),
            "unique_stocks_held": len(stock_items),
            "unique_etfs_held": len(etf_items),
            "top_stocks": top_stocks,
            "top_etfs": top_etfs,
            "top_detractors": top_detractors,
        },
        "curve_monthly": curve_pts,
    }


_WORKER_PANEL: Optional[Tuple[Any, ...]] = None


def _init_worker(panel_pkl_path: str) -> None:
    global _WORKER_PANEL
    import pickle
    with open(panel_pkl_path, "rb") as f:
        _WORKER_PANEL = pickle.load(f)


def _run_one_worker(job: Tuple[str, str, str, int]) -> Tuple[str, float, Dict[str, Any]]:
    sid, mode, role, start_idx = job
    assert _WORKER_PANEL is not None
    close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, ibit_series, sectors = _WORKER_PANEL
    ts0 = time.time()
    res = simulate_strategy_full_tearsheet(
        close_stk=close_stk, open_stk=open_stk, vol_stk=vol_stk,
        etf_close=etf_close, irx_pct=irx_pct, vix_series=vix_series,
        sector_map=sectors, sid=sid, mode=mode, role=role,
        start_idx=start_idx, slippage_bps=20.0,
        ibit_series=ibit_series,
    )
    return sid, time.time() - ts0, res


def build_all_strategy_tearsheets(
    out_path: Path = OUT_JSON,
    only_ids: Optional[List[str]] = None,
    workers: int = 8,
) -> Dict[str, Any]:
    import pickle
    t0 = time.time()
    panel = load_merged_multiyear_panel()
    close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, ibit_series, sectors = panel
    dates = etf_close.index
    start_idx = min(252, max(200, len(dates) // 5))
    roster = list(sr.RACE_STRATEGIES) + [("SPY_BuyHold", "SPY_BUYHOLD", "S&P 500 Passive Buy & Hold Benchmark")]
    if only_ids:
        want = set(only_ids)
        roster = [r for r in roster if r[0] in want]

    order_idx = {r[0]: i for i, r in enumerate(roster)}
    results_map: Dict[str, Dict[str, Any]] = {}
    n_workers = max(1, min(workers, len(roster), os.cpu_count() or 4))

    if n_workers == 1 or len(roster) <= 2:
        for sid, mode, role in roster:
            ts0 = time.time()
            res = simulate_strategy_full_tearsheet(
                close_stk=close_stk, open_stk=open_stk, vol_stk=vol_stk,
                etf_close=etf_close, irx_pct=irx_pct, vix_series=vix_series,
                sector_map=sectors, sid=sid, mode=mode, role=role,
                start_idx=start_idx, slippage_bps=20.0,
                ibit_series=ibit_series,
            )
            results_map[sid] = res
            ov = res["overall"]
            print(
                f"  [OK] {sid:<18} ({time.time()-ts0:4.1f}s) | {res['start_date']}..{res['end_date']} | "
                f"Net {ov['return_pct']:+7.1f}% | CAGR {ov['cagr_pct']:+5.1f}% | Sharpe {ov['sharpe']:5.2f} | MDD {ov['mdd_pct']:6.1f}%",
                flush=True,
            )
    else:
        fd, tmp_pkl = tempfile.mkstemp(prefix="tearsheet_panel_", suffix=".pkl")
        os.close(fd)
        try:
            with open(tmp_pkl, "wb") as f:
                pickle.dump(panel, f, protocol=pickle.HIGHEST_PROTOCOL)
            print(f"[INFO] Running {len(roster)} strategies across {n_workers} parallel workers ({dates[start_idx].date()}..{dates[-1].date()})...", flush=True)
            with ProcessPoolExecutor(max_workers=n_workers, initializer=_init_worker, initargs=(tmp_pkl,)) as ex:
                futs = [ex.submit(_run_one_worker, (sid, mode, role, start_idx)) for sid, mode, role in roster]
                for fut in as_completed(futs):
                    sid, dt_s, res = fut.result()
                    results_map[sid] = res
                    ov = res["overall"]
                    print(
                        f"  [OK] {sid:<18} ({dt_s:4.1f}s) | Net {ov['return_pct']:+7.1f}% | CAGR {ov['cagr_pct']:+5.1f}% | "
                        f"Sharpe {ov['sharpe']:5.2f} | MDD {ov['mdd_pct']:6.1f}% | "
                        f"Stk {res['attribution']['stock_total_contrib_pct']:+.1f}% / ETF {res['attribution']['etf_total_contrib_pct']:+.1f}%",
                        flush=True,
                    )
        finally:
            if os.path.exists(tmp_pkl):
                os.unlink(tmp_pkl)

    results = [results_map[sid] for sid in sorted(results_map.keys(), key=lambda k: order_idx[k])]

    # Attach SPY yearly excess alpha onto every strategy's yearly rows
    spy_doc = next((r for r in results if r["id"] == "SPY_BuyHold"), None)
    spy_yr_ret = {y["year"]: y["return_pct"] for y in (spy_doc["yearly"] if spy_doc else [])}
    for r in results:
        for y in r["yearly"]:
            sr_y = spy_yr_ret.get(y["year"])
            y["alpha_vs_spy_pct"] = round((y["return_pct"] - sr_y), 2) if (y["return_pct"] is not None and sr_y is not None) else None

    all_years = sorted(set(y["year"] for r in results for y in r["yearly"]))
    payload = {
        "schema": "strategy_history_tearsheets.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "window_start": results[0]["start_date"] if results else None,
        "window_end": results[0]["end_date"] if results else None,
        "years": all_years,
        "slippage_bps": 20.0,
        "attribution_method": "Exact Carino Logarithmic Linking (Stock + ETF + Friction = Compounded Return)",
        "strategy_count": len(results),
        "strategies": results,
    }
    _atomic_write(out_path, payload)
    print(f"[DONE] Saved {len(results)} strategy tearsheets to {out_path} ({out_path.stat().st_size//1024} KB) in {time.time()-t0:.1f}s")
    return payload


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Build 10-Year Yearly/Monthly & Stock/ETF Attribution Tearsheets for Strategy Lab")
    ap.add_argument("--out", default=str(OUT_JSON))
    ap.add_argument("--only", default="", help="Optional comma-separated strategy IDs for quick testing")
    args = ap.parse_args(argv)
    only_ids = [x.strip() for x in args.only.split(",") if x.strip()] or None
    build_all_strategy_tearsheets(out_path=Path(args.out), only_ids=only_ids)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
