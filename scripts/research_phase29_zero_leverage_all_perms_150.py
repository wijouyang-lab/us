#!/usr/bin/env python3
"""Phase 29 Research: Zero-Leverage (sum(|w|) <= 1.00x) Full-Permission Multi-Engine Sprint (Sharpe >= 1.50).

STRICTLY OFFLINE RESEARCH ONLY:
  - NEVER modifies frozen 1.0x long-only X16_THERM or production US-50000-001 ledgers!
  - NEVER enables shorting/options/crypto in broker_executor.py or ai_pm/risk_envelope.py!
  - STRICT 1.00x ZERO LEVERAGE everywhere: gross = sum(|w_i|) <= 1.00 (no borrowing!).
  - Realistic IBKR Pro friction: 20 bps round-trip slippage (35 bps crypto), 40 bps/yr ETF borrow,
    75 bps/yr single-stock borrow, +15% hard short-squeeze stop, idle cash/short-proceeds rebate
    = max(0, ^IRX - 50 bps), Excess Sharpe strictly subtracting daily ^IRX.
  - SINGLE-SHOT LOCKED HOLDOUT: IS (2017-2021) vs Holdout (2022-2026) — weights selected ONLY on IS!

New Orthogonal 1.0x Zero-Leverage Engines (100% Real Market Prices):
  N1_MACRO_CTA_LS       : Global 12-ETF Bidirectional TSMOM CTA (Long/Short TLT/IEF/TIP/LQD/GLD/SLV/DBC/UUP/SPY/QQQ/EFA/EEM)
  N2_SEC_PEAD_LS        : Official SEC EDGAR PIT SUE Bidirectional Market-Neutral L/S (Long SUE>=+10% / Short SUE<=-10%)
  N3_SECTOR_STATARB_REV : S&P 500 Within-Sector 5d Residual Mean-Reversion Stat-Arb (Market-Neutral 1.0x L/S)
  N4_CRISIS_ALPHA_CTA   : Pure 5-Asset Crisis-Alpha Bidirectional Breakout (TLT/GLD/UUP/DBC/SPY, 8% Vol Target)
"""
from __future__ import annotations

import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.build_strategy_history_tearsheets import load_merged_multiyear_panel
from scripts.research_phase21_pit_earnings_ou_combo import _stats, simulate_daily_shadow_returns
from scripts.research_phase25_full_permission_150 import (
    IS_END,
    OOS_START,
    SEC_PIT_CSV,
    load_extras_panel,
    simulate_e1a_vrp_bs_putwrite,
    simulate_e2_crypto_trend,
    simulate_e3_sec_pead_event,
)

DATA_DIR = ROOT / "dashboard" / "data"
OUT_JSON = DATA_DIR / "phase29_zero_leverage_150_research.json"
REPORT_MD = ROOT / "docs" / "PHASE29_ZERO_LEVERAGE_150_REPORT.md"

SLIPPAGE_BPS = 20.0
ETF_BORROW_ANN = 0.0040
STOCK_BORROW_ANN = 0.0075
REBATE_SPREAD_ANN = 0.0050


def _simulate_gross1_ls_engine(
    price_df: pd.DataFrame,
    irx_pct: pd.Series,
    weights_by_day: Dict[int, Dict[str, float]],
    start_idx: int,
    borrow_ann: float,
    slippage_bps: float = SLIPPAGE_BPS,
    squeeze_stop: float = 0.15,
) -> Tuple[pd.Series, Dict[str, Any]]:
    """Strict 1.00x zero-leverage Long/Short simulator (sum(|w|) <= 1.00) with realistic borrow & rebates."""
    dates = price_df.index
    cols = list(price_df.columns)
    col_i = {c: i for i, c in enumerate(cols)}
    P = price_df.to_numpy(dtype=float)
    rf_arr = (irx_pct.reindex(dates).ffill().fillna(3.0).to_numpy(dtype=float) / 100.0)

    w: Dict[str, float] = {}
    short_entry: Dict[str, float] = {}
    pending: Optional[Dict[str, float]] = None
    rets: List[float] = []
    sim_d: List[pd.Timestamp] = []
    gross_list: List[float] = []
    net_list: List[float] = []
    sq_stops = 0

    for t in range(start_idx - 1, len(dates)):
        slip = 0.0
        if pending is not None:
            # Physically clamp gross = sum(|w|) <= 0.98 (strict 1.0x zero leverage!)
            tgt = {k: float(v) for k, v in pending.items() if abs(float(v)) > 1e-5 and k in col_i}
            gross_t = sum(abs(v) for v in tgt.values())
            if gross_t > 0.98:
                sc = 0.98 / gross_t
                tgt = {k: v * sc for k, v in tgt.items()}
            to = 0.5 * sum(abs(tgt.get(k, 0.0) - w.get(k, 0.0)) for k in set(tgt) | set(w))
            slip = -to * (slippage_bps / 10000.0)
            for k, v in tgt.items():
                if v < 0 and w.get(k, 0.0) >= 0:
                    px = P[t, col_i[k]]
                    if math.isfinite(px) and px > 0:
                        short_entry[k] = px
            for k in list(short_entry.keys()):
                if tgt.get(k, 0.0) >= 0:
                    short_entry.pop(k, None)
            w = tgt
            pending = None

        if t >= start_idx:
            g = 0.0
            long_g = 0.0
            short_g = 0.0
            for k, wk in w.items():
                j = col_i[k]
                c_now, c_prv = P[t, j], P[t - 1, j]
                if math.isfinite(c_now) and math.isfinite(c_prv) and c_prv > 0:
                    g += wk * (c_now / c_prv - 1.0)
                if wk > 0:
                    long_g += wk
                elif wk < 0:
                    short_g += abs(wk)
            rf_t = max(0.0, rf_arr[t])
            # Idle cash (1 - long_g) earns T-bill; short proceeds earn rebate minus borrow fee
            # Under strict 1.0x zero-leverage, total cash collateral = 1.0 - long_g >= short_g >= 0
            idle_unencumbered = max(0.0, 1.0 - long_g - short_g)
            short_rebate = max(0.0, rf_t - REBATE_SPREAD_ANN)
            carry = (
                idle_unencumbered * rf_t
                + short_g * (short_rebate - borrow_ann)
            ) / 252.0
            rets.append(max(-0.45, (1.0 + slip) * (1.0 + g + carry) - 1.0))
            sim_d.append(dates[t])
            gross_list.append(long_g + short_g)
            net_list.append(long_g - short_g)

        if t < len(dates) - 1:
            if t in weights_by_day:
                pending = dict(weights_by_day[t])
            elif short_entry:
                # Hard +15% short squeeze protection
                hit = []
                for k, ep in list(short_entry.items()):
                    px = P[t, col_i[k]]
                    if math.isfinite(px) and ep > 0 and (px / ep - 1.0) >= squeeze_stop:
                        hit.append(k)
                if hit:
                    nw = dict(w)
                    for k in hit:
                        nw.pop(k, None)
                        short_entry.pop(k, None)
                        sq_stops += 1
                    pending = nw

    return pd.Series(rets, index=pd.DatetimeIndex(sim_d)), {
        "avg_gross_pct": round(100.0 * float(np.mean(gross_list)), 1) if gross_list else 0.0,
        "max_gross_pct": round(100.0 * float(np.max(gross_list)), 1) if gross_list else 0.0,
        "avg_net_pct": round(100.0 * float(np.mean(net_list)), 1) if net_list else 0.0,
        "squeeze_stops": sq_stops,
    }


def simulate_n1_macro_cta_ls(etf_close: pd.DataFrame, irx_pct: pd.Series, start_idx: int) -> Tuple[pd.Series, Dict[str, Any]]:
    """N1: Global 12-ETF Bidirectional Time-Series CTA (TSMOM Long/Short, 1.0x zero leverage)."""
    universe = [c for c in ("TLT", "IEF", "TIP", "LQD", "GLD", "SLV", "DBC", "UUP", "SPY", "QQQ", "EFA", "EEM") if c in etf_close.columns]
    df = etf_close[universe].ffill()
    P = df.to_numpy(dtype=float)
    n_tot, n_a = P.shape
    w_by_day: Dict[int, Dict[str, float]] = {}

    for t in range(max(135, start_idx - 1), n_tot - 1):
        # Weekly rebalance every 5 trading days
        if (t - (start_idx - 1)) % 5 != 0:
            continue
        raw_w: Dict[str, float] = {}
        for j, tk in enumerate(universe):
            win = P[t - 130 : t + 1, j]
            if not np.all(np.isfinite(win)) or win[-1] <= 0:
                continue
            r21 = win[-1] / win[-22] - 1.0
            r63 = win[-1] / win[-64] - 1.0
            r126 = win[-1] / win[-127] - 1.0
            dr = win[-61:][1:] / win[-61:][:-1] - 1.0
            vol60 = float(np.std(dr)) * math.sqrt(252.0)
            if vol60 < 0.02:
                continue
            # Continuous multi-horizon TSMOM signal in [-1, +1]
            sig = 0.35 * math.tanh(r21 / (vol60 * 0.28)) + 0.35 * math.tanh(r63 / (vol60 * 0.50)) + 0.30 * math.tanh(r126 / (vol60 * 0.72))
            if abs(sig) < 0.15:
                continue
            # Inverse-vol sizing, capped per asset at 18%
            wj = max(-0.18, min(0.18, sig * (0.09 / max(vol60, 0.05)) / math.sqrt(n_a / 4.0)))
            raw_w[tk] = wj
        gross = sum(abs(v) for v in raw_w.values())
        if gross > 0.96:
            sc = 0.96 / gross
            raw_w = {k: v * sc for k, v in raw_w.items()}
        w_by_day[t] = raw_w

    ser, diag = _simulate_gross1_ls_engine(df, irx_pct, w_by_day, start_idx, borrow_ann=ETF_BORROW_ANN)
    diag["pricing_mode"] = f"100% Real {len(universe)} Global Macro ETFs Bidirectional TSMOM (20bps slip, 40bps borrow)"
    return ser, diag


def simulate_n2_sec_pead_ls(close_stk: pd.DataFrame, irx_pct: pd.Series, start_idx: int, hold_days: int = 15) -> Tuple[pd.Series, Dict[str, Any]]:
    """N2: Official SEC EDGAR PIT Earnings Surprise Market-Neutral L/S (Long SUE>=+10% / Short SUE<=-10%, 1.0x gross)."""
    dates = close_stk.index
    pit_df = pd.read_csv(SEC_PIT_CSV)
    pit_df["FiledDate"] = pd.to_datetime(pit_df["FiledDate"], errors="coerce")
    pit_df["SUE_YOY"] = pd.to_numeric(pit_df["SUE_YOY"], errors="coerce")
    pit_df = pit_df.dropna(subset=["FiledDate", "Ticker", "SUE_YOY"]).copy()
    pit_df["Ticker"] = pit_df["Ticker"].astype(str).str.upper().str.strip()
    pit_df = pit_df[pit_df["Ticker"].isin(close_stk.columns)]

    events_by_idx: Dict[int, List[Tuple[str, float]]] = {}
    d_arr = dates.to_numpy()
    for row in pit_df.itertuples(index=False):
        sue = float(row.SUE_YOY)
        if abs(sue) < 0.10:
            continue
        idx = int(np.searchsorted(d_arr, np.datetime64(row.FiledDate), side="left"))
        if idx < max(start_idx - 1, 25) or idx >= len(dates) - 2:
            continue
        events_by_idx.setdefault(idx, []).append((str(row.Ticker), sue))

    P = close_stk.to_numpy(dtype=float)
    cols = list(close_stk.columns)
    col_i = {c: i for i, c in enumerate(cols)}
    active_long: Dict[str, int] = {}
    active_short: Dict[str, int] = {}
    w_by_day: Dict[int, Dict[str, float]] = {}
    n_long_ev = 0
    n_short_ev = 0

    for t in range(start_idx - 1, len(dates) - 1):
        changed = False
        for k in [k for k, exp in active_long.items() if t >= exp]:
            active_long.pop(k, None)
            changed = True
        for k in [k for k, exp in active_short.items() if t >= exp]:
            active_short.pop(k, None)
            changed = True
        for tk, sue in events_by_idx.get(t, []):
            j = col_i[tk]
            c_now, c_5 = P[t, j], P[t - 5, j]
            if not (math.isfinite(c_now) and math.isfinite(c_5) and c_5 > 0 and c_now > 8.0):
                continue
            r5 = c_now / c_5 - 1.0
            if sue >= 0.10 and r5 > 0.015:
                active_long[tk] = t + hold_days
                active_short.pop(tk, None)
                n_long_ev += 1
                changed = True
            elif sue <= -0.10 and r5 < -0.015:
                active_short[tk] = t + hold_days
                active_long.pop(tk, None)
                n_short_ev += 1
                changed = True
        if changed:
            tgt: Dict[str, float] = {}
            nl, ns = len(active_long), len(active_short)
            if nl > 0:
                wl = min(0.06, 0.48 / nl)
                for k in active_long:
                    tgt[k] = wl
            if ns > 0:
                ws = min(0.06, 0.48 / ns)
                for k in active_short:
                    tgt[k] = -ws
            w_by_day[t] = tgt

    ser, diag = _simulate_gross1_ls_engine(close_stk, irx_pct, w_by_day, start_idx, borrow_ann=STOCK_BORROW_ANN)
    diag["pricing_mode"] = "100% Official SEC PIT FiledDate SUE L/S (Long>=+10% / Short<=-10%, 15d hold)"
    diag["long_entries"] = n_long_ev
    diag["short_entries"] = n_short_ev
    return ser, diag


def simulate_n3_sector_statarb_rev(
    close_stk: pd.DataFrame,
    irx_pct: pd.Series,
    sectors: Dict[str, str],
    start_idx: int,
) -> Tuple[pd.Series, Dict[str, Any]]:
    """N3: S&P 500 Within-Sector 5d Residual Mean-Reversion Stat-Arb (Market-Neutral 1.0x L/S, 3d rebalance)."""
    cols = list(close_stk.columns)
    P = close_stk.to_numpy(dtype=float)
    n_tot, n_stk = P.shape
    sec_groups: Dict[str, List[int]] = {}
    for j, tk in enumerate(cols):
        sec = sectors.get(tk)
        if sec:
            sec_groups.setdefault(sec, []).append(j)
    valid_secs = {s: idxs for s, idxs in sec_groups.items() if len(idxs) >= 12}

    w_by_day: Dict[int, Dict[str, float]] = {}
    for t in range(max(70, start_idx - 1), n_tot - 1):
        if (t - (start_idx - 1)) % 3 != 0:
            continue
        c_now = P[t]
        r5 = c_now / np.maximum(P[t - 5], 1e-6) - 1.0
        r63 = c_now / np.maximum(P[t - 63], 1e-6) - 1.0
        dr = P[t - 60 : t + 1][1:] / np.maximum(P[t - 60 : t + 1][:-1], 1e-6) - 1.0
        vol60 = np.nanstd(dr, axis=0) * math.sqrt(252.0)

        longs: List[str] = []
        shorts: List[str] = []
        for sec, idxs in valid_secs.items():
            idx_arr = np.array(idxs, dtype=int)
            ok = (
                np.isfinite(c_now[idx_arr]) & (c_now[idx_arr] > 10.0)
                & np.isfinite(r5[idx_arr]) & np.isfinite(r63[idx_arr])
                & np.isfinite(vol60[idx_arr]) & (vol60[idx_arr] > 0.12) & (vol60[idx_arr] < 0.70)
            )
            good = idx_arr[ok]
            if len(good) < 10:
                continue
            med5 = float(np.median(r5[good]))
            # Vol-normalized sector-residual 5d return
            z_res = (r5[good] - med5) / np.maximum(vol60[good] * math.sqrt(5.0 / 252.0), 0.015)
            # Only buy oversold stocks with non-collapsing 63d trend, short overbought stocks
            order = np.argsort(z_res)
            # Bottom 2 (most oversold) -> Long; Top 2 (most overbought) -> Short
            pick_l = [cols[good[k]] for k in order[:2] if z_res[order[k]] < -1.2 and r63[good[k]] > -0.25]
            pick_s = [cols[good[k]] for k in order[-2:] if z_res[order[k]] > 1.2 and r63[good[k]] < 0.45]
            m_pair = min(len(pick_l), len(pick_s))
            if m_pair > 0:
                longs.extend(pick_l[:m_pair])
                shorts.extend(pick_s[:m_pair])

        tgt: Dict[str, float] = {}
        if longs and shorts:
            wl = min(0.04, 0.46 / len(longs))
            ws = min(0.04, 0.46 / len(shorts))
            for k in longs:
                tgt[k] = wl
            for k in shorts:
                tgt[k] = -ws
        w_by_day[t] = tgt

    ser, diag = _simulate_gross1_ls_engine(close_stk, irx_pct, w_by_day, start_idx, borrow_ann=STOCK_BORROW_ANN)
    diag["pricing_mode"] = "100% Real S&P 500 Within-Sector 5d Residual Mean-Reversion L/S (3d rebal, 20bps slip)"
    return ser, diag


def simulate_n4_crisis_alpha_cta(etf_close: pd.DataFrame, irx_pct: pd.Series, start_idx: int) -> Tuple[pd.Series, Dict[str, Any]]:
    """N4: Pure 5-Asset Crisis-Alpha Bidirectional Breakout (TLT/GLD/UUP/DBC/SPY, 1.0x zero leverage)."""
    universe = [c for c in ("TLT", "GLD", "UUP", "DBC", "SPY") if c in etf_close.columns]
    df = etf_close[universe].ffill()
    P = df.to_numpy(dtype=float)
    n_tot, n_a = P.shape
    w_by_day: Dict[int, Dict[str, float]] = {}

    for t in range(max(135, start_idx - 1), n_tot - 1):
        if (t - (start_idx - 1)) % 5 != 0:
            continue
        raw_w: Dict[str, float] = {}
        for j, tk in enumerate(universe):
            win = P[t - 126 : t + 1, j]
            if not np.all(np.isfinite(win)) or win[-1] <= 0:
                continue
            hi55 = float(np.max(win[-56:-1]))
            lo55 = float(np.min(win[-56:-1]))
            mid55 = 0.5 * (hi55 + lo55)
            rng55 = max(hi55 - lo55, 1e-6)
            # Donchian channel breakout position in [-1, +1] blended with 63d/126d trend
            donch = max(-1.0, min(1.0, (win[-1] - mid55) / (0.5 * rng55)))
            tr63 = 1.0 if win[-1] > win[-64] else -1.0
            tr126 = 1.0 if win[-1] > win[-127] else -1.0
            sig = 0.50 * donch + 0.25 * tr63 + 0.25 * tr126
            dr = win[-61:][1:] / win[-61:][:-1] - 1.0
            vol60 = float(np.std(dr)) * math.sqrt(252.0)
            if vol60 < 0.02 or abs(sig) < 0.25:
                continue
            raw_w[tk] = max(-0.28, min(0.28, sig * (0.08 / max(vol60, 0.05)) * 0.55))
        gross = sum(abs(v) for v in raw_w.values())
        if gross > 0.96:
            sc = 0.96 / gross
            raw_w = {k: v * sc for k, v in raw_w.items()}
        w_by_day[t] = raw_w

    ser, diag = _simulate_gross1_ls_engine(df, irx_pct, w_by_day, start_idx, borrow_ann=ETF_BORROW_ANN)
    diag["pricing_mode"] = "100% Real 5-Asset Crisis-Alpha Donchian/Trend L/S (TLT/GLD/UUP/DBC/SPY)"
    return ser, diag


def _optimize_is_weights_simplex(
    engines: Dict[str, pd.Series],
    irx_pct: pd.Series,
    is_end: pd.Timestamp,
    max_single_w: float = 0.55,
) -> Dict[str, float]:
    """Find max-Excess-Sharpe non-negative simplex weights strictly on IS (<= is_end) ONLY!"""
    names = list(engines.keys())
    df = pd.DataFrame(engines).dropna()
    df_is = df.loc[df.index <= is_end]
    rf_is = (irx_pct.reindex(df_is.index).ffill().fillna(1.5) / 100.0) / 252.0
    ex = df_is.sub(rf_is, axis=0).to_numpy(dtype=float)
    mu = np.mean(ex, axis=0)
    cov = np.cov(ex, rowvar=False) + np.eye(len(names)) * 1e-7

    # Deterministic Dirichlet-grid + coordinate ascent on IS ONLY (strictly sum(w)=1, 0<=w<=max_single_w)
    rng = np.random.default_rng(20260429)
    n = len(names)
    best_sr = -1e9
    best_w = np.full(n, 1.0 / n)

    cands = [np.full(n, 1.0 / n)]
    for _ in range(12000):
        w = rng.dirichlet(np.ones(n) * 0.8)
        if np.max(w) <= max_single_w + 1e-9:
            cands.append(w)
    for w in cands:
        vol = math.sqrt(max(float(w @ cov @ w), 1e-12))
        sr = float(w @ mu) / vol
        if sr > best_sr:
            best_sr = sr
            best_w = w
    return {names[i]: round(float(best_w[i]), 4) for i in range(n) if best_w[i] >= 0.01}


def _pack_track(
    tid: str,
    name_zh: str,
    ret_s: pd.Series,
    rf_d: pd.Series,
    spy_ret: pd.Series,
    x16_ret: pd.Series,
    all_real: bool,
    is_benchmark: bool = False,
    diagnostics: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    s = ret_s.dropna()
    s_is = s.loc[s.index <= IS_END]
    s_oos = s.loc[s.index >= OOS_START]
    s_2022 = s.loc[(s.index >= "2022-01-01") & (s.index <= "2022-12-31")]
    st_2022 = round((float(np.prod(1.0 + s_2022.to_numpy())) - 1.0) * 100.0, 2) if len(s_2022) else None

    al = pd.concat([s_oos.rename("p"), spy_ret.rename("spy"), x16_ret.rename("x16")], axis=1).dropna()
    beta_spy = round(float(al["p"].cov(al["spy"]) / max(al["spy"].var(), 1e-12)), 3) if len(al) > 20 else None
    corr_x16 = round(float(al["p"].corr(al["x16"])), 3) if len(al) > 20 else None

    return {
        "id": tid,
        "name_zh": name_zh,
        "is_benchmark": is_benchmark,
        "all_real_market_prices": all_real,
        "beta_vs_spy_oos": beta_spy,
        "corr_x16_oos": corr_x16,
        "stress_2022_pct": st_2022,
        "is_2017_2021": _stats(s_is, rf_d.reindex(s_is.index).ffill().fillna(0.0)),
        "oos_2022_2026": _stats(s_oos, rf_d.reindex(s_oos.index).ffill().fillna(0.0)),
        "full_2017_2026": _stats(s, rf_d.reindex(s.index).ffill().fillna(0.0)),
        "diagnostics": diagnostics or {},
    }


def main() -> int:
    t0 = time.time()
    print("[Phase 29] Loading 10Y panel + extras + official SEC PIT...")
    close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, _, sectors = load_merged_multiyear_panel()
    dates = etf_close.index
    start_idx = min(252, max(200, len(dates) // 5))
    rf_d = (irx_pct / 100.0) / 252.0
    extras_close, _ = load_extras_panel(dates)
    spy_ret = etf_close["SPY"].pct_change().dropna()

    print("[1/7] Running benchmarks (X16_THERM & X16_ENTROPY20)...")
    r_x16 = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X16_THERM", start_idx)
    r_ent20 = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X16_ENTROPY20", start_idx)

    print("[2/7] Running Phase 25 proven satellites (E2 Crypto, E3 PEAD, E1A BS PutWrite)...")
    r_crypto, d_crypto = simulate_e2_crypto_trend(extras_close, irx_pct, start_idx)
    r_pead_long, d_pead_long = simulate_e3_sec_pead_event(close_stk, irx_pct, start_idx)
    r_vrp_bs, d_vrp_bs = simulate_e1a_vrp_bs_putwrite(etf_close, vix_series, extras_close["^VIX3M"], irx_pct, start_idx)

    print("[3/7] Running NEW N1 Global 12-ETF Bidirectional CTA (1.0x zero leverage)...")
    r_n1, d_n1 = simulate_n1_macro_cta_ls(etf_close, irx_pct, start_idx)

    print("[4/7] Running NEW N2 Official SEC PIT SUE Bidirectional L/S (1.0x zero leverage)...")
    r_n2, d_n2 = simulate_n2_sec_pead_ls(close_stk, irx_pct, start_idx)

    print("[5/7] Running NEW N3 S&P 500 Within-Sector 5d Residual Stat-Arb L/S (1.0x zero leverage)...")
    r_n3, d_n3 = simulate_n3_sector_statarb_rev(close_stk, irx_pct, sectors, start_idx)

    print("[6/7] Running NEW N4 5-Asset Crisis-Alpha Bidirectional Breakout CTA (1.0x zero leverage)...")
    r_n4, d_n4 = simulate_n4_crisis_alpha_cta(etf_close, irx_pct, start_idx)

    # Align all daily series on common trading dates
    all_engines = {
        "X16_THERM": r_x16,
        "X16_ENTROPY20": r_ent20,
        "E2_CRYPTO": r_crypto,
        "E3_PEAD_L": r_pead_long,
        "E1A_VRP_BS": r_vrp_bs,
        "N1_MACRO_CTA_LS": r_n1,
        "N2_SEC_PEAD_LS": r_n2,
        "N3_STATARB_REV": r_n3,
        "N4_CRISIS_CTA": r_n4,
    }
    panel = pd.DataFrame(all_engines).dropna()

    def _blend(w_map: Dict[str, float]) -> pd.Series:
        tot = sum(w_map.values())
        assert tot <= 1.0001, f"LEVERAGE VIOLATION: {tot}"
        s = pd.Series(0.0, index=panel.index)
        for k, v in w_map.items():
            s = s + v * panel[k]
        return s

    print("[7/7] Assembling locked 1.0x zero-leverage multi-engine portfolios (IS-only optimization -> blind OOS)...")
    # Pre-registered fixed 100% Real-Price assemblies (ZERO optimization!)
    w_real_4e = {"X16_ENTROPY20": 0.45, "N1_MACRO_CTA_LS": 0.25, "E2_CRYPTO": 0.15, "N2_SEC_PEAD_LS": 0.15}
    w_real_5e = {"X16_ENTROPY20": 0.40, "N1_MACRO_CTA_LS": 0.22, "E2_CRYPTO": 0.13, "N2_SEC_PEAD_LS": 0.13, "N3_STATARB_REV": 0.12}

    # Strictly IS-only (2017-2021) simplex max-Sharpe optimization -> frozen & evaluated BLINDLY on Holdout 2022-2026!
    real_pool = {k: panel[k] for k in ("X16_ENTROPY20", "E2_CRYPTO", "N1_MACRO_CTA_LS", "N2_SEC_PEAD_LS", "N3_STATARB_REV", "N4_CRISIS_CTA")}
    w_real_is_opt = _optimize_is_weights_simplex(real_pool, irx_pct, IS_END, max_single_w=0.50)

    full_pool = {**real_pool, "E1A_VRP_BS": panel["E1A_VRP_BS"]}
    w_all_is_opt = _optimize_is_weights_simplex(full_pool, irx_pct, IS_END, max_single_w=0.50)

    tracks = [
        _pack_track("X16_THERM", "【现役冻结基准】1.0x 纯多头主策略", panel["X16_THERM"], rf_d, spy_ret, panel["X16_THERM"], True, True, {"gross": "1.00x"}),
        _pack_track("X16_ENTROPY20", "【现役赛马冠军】1.0x 纯多头 + 20% 谱熵腿", panel["X16_ENTROPY20"], rf_d, spy_ret, panel["X16_THERM"], True, True, {"gross": "1.00x"}),
        _pack_track("N1_MACRO_CTA_LS", "【新引擎1·100%真价】全球12大资产双向多空CTA (1.0x)", panel["N1_MACRO_CTA_LS"], rf_d, spy_ret, panel["X16_THERM"], True, False, d_n1),
        _pack_track("N2_SEC_PEAD_LS", "【新引擎2·100%真价】官方SEC PIT财报SUE双向中性多空 (1.0x)", panel["N2_SEC_PEAD_LS"], rf_d, spy_ret, panel["X16_THERM"], True, False, d_n2),
        _pack_track("N3_STATARB_REV", "【新引擎3·100%真价】标普行业内5日残差统计套利反转 (1.0x)", panel["N3_STATARB_REV"], rf_d, spy_ret, panel["X16_THERM"], True, False, d_n3),
        _pack_track("N4_CRISIS_CTA", "【新引擎4·100%真价】5大资产危机Alpha双向突破CTA (1.0x)", panel["N4_CRISIS_CTA"], rf_d, spy_ret, panel["X16_THERM"], True, False, d_n4),
        _pack_track("E2_CRYPTO_TREND", "【已验证·100%真价】BTC+ETH 趋势轻仓 (35bps)", panel["E2_CRYPTO"], rf_d, spy_ret, panel["X16_THERM"], True, False, d_crypto),
        _pack_track("E1A_VRP_BS", "【已验证·期权模型】现金担保 5% OTM SPY 卖Put", panel["E1A_VRP_BS"], rf_d, spy_ret, panel["X16_THERM"], False, False, d_vrp_bs),
        _pack_track("P29_REAL_4E_FIXED", "【1.0x纯真价合体A】45% ENT20 + 25% 全球多空CTA + 15% 加密 + 15% 财报多空", _blend(w_real_4e), rf_d, spy_ret, panel["X16_THERM"], True, False, {"weights": w_real_4e, "gross": "<=1.00x"}),
        _pack_track("P29_REAL_5E_FIXED", "【1.0x纯真价合体B】40% ENT20 + 22% 多空CTA + 13% 加密 + 13% 财报多空 + 12% 统计套利", _blend(w_real_5e), rf_d, spy_ret, panel["X16_THERM"], True, False, {"weights": w_real_5e, "gross": "<=1.00x"}),
        _pack_track("P29_REAL_IS_OPT", "【1.0x纯真价IS定权盲考】仅用2017-2021定权 -> 盲考2022-2026", _blend(w_real_is_opt), rf_d, spy_ret, panel["X16_THERM"], True, False, {"is_frozen_weights": w_real_is_opt, "gross": "<=1.00x"}),
        _pack_track("P29_ALL_IS_OPT_WITH_OPT", "【1.0x全权限含期权IS定权盲考】全真价引擎 + BS卖Put (1.0x)", _blend(w_all_is_opt), rf_d, spy_ret, panel["X16_THERM"], False, False, {"is_frozen_weights": w_all_is_opt, "gross": "<=1.00x"}),
    ]

    oos_corr = panel.loc[panel.index >= OOS_START].corr().round(3).to_dict()

    payload = {
        "schema": "phase29_zero_leverage_150.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "strictly_offline_research": True,
        "zero_leverage_enforced": True,
        "runtime_sec": round(time.time() - t0, 1),
        "oos_engine_correlation_matrix": oos_corr,
        "tracks": tracks,
    }
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # Markdown Report
    md = [
        "# Phase 29 研究报告：1.0x 零杠杆全权限（含双向做空 + 统计套利 + 跨资产）夏普 1.50+ 冲刺盲考",
        "",
        f"> 生成时间：`{payload['generated_at']}` · 严格离线研究（现役冻结 `X16_THERM` 100% 未动）· 总敞口 `∑|w| ≤ 1.00x`（真零杠杆）",
        "> 真实机构成本：双边 20 bps 滑点（加密 35 bps）+ ETF 借券 40 bps/年 + 个股借券 75 bps/年 + `+15%` 空头强平止损 + 真实每日 `^IRX` 无风险利率。",
        "",
        "| 策略 / 引擎 | 真价格 | IS夏普(17-21) | **盲考夏普(22-26)** | **10年夏普** | 10年年化 | 10年回撤 | 2022熊市 | 对X16相关 |",
        "|---|:---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for t in tracks:
        a, b, f = t["is_2017_2021"], t["oos_2022_2026"], t["full_2017_2026"]
        md.append(
            f"| **{t['id']}** {t['name_zh']} | {'✅' if t['all_real_market_prices'] else '📐模型'} | "
            f"{a['sharpe']:.3f} | **{b['sharpe']:.3f}** | **{f['sharpe']:.3f}** | "
            f"{f['cagr_pct']:+.2f}% | {f['mdd_pct']:.2f}% | {t['stress_2022_pct']:+.2f}% | {t['corr_x16_oos']} |"
        )
    md.append("")
    md.append(f"- `P29_REAL_IS_OPT`（仅 IS 2017–2021 锁定权重）：`{json.dumps(w_real_is_opt, ensure_ascii=False)}`")
    md.append(f"- `P29_ALL_IS_OPT_WITH_OPT`（仅 IS 2017–2021 锁定权重）：`{json.dumps(w_all_is_opt, ensure_ascii=False)}`")
    REPORT_MD.write_text("\n".join(md) + "\n", encoding="utf-8")

    print(f"\n=== PHASE 29 COMPLETE ({payload['runtime_sec']}s) ===")
    for t in tracks:
        a, b, f = t["is_2017_2021"], t["oos_2022_2026"], t["full_2017_2026"]
        print(
            f"{t['id']:24s} | real={str(t['all_real_market_prices']):5s} | "
            f"IS={a['sharpe']:6.3f} | OOS={b['sharpe']:6.3f} | FULL={f['sharpe']:6.3f} | "
            f"CAGR={f['cagr_pct']:6.2f}% | MDD={f['mdd_pct']:6.2f}% | 2022={t['stress_2022_pct']:+6.2f}% | corr={t['corr_x16_oos']}"
        )
    print("IS-frozen weights (REAL):", w_real_is_opt)
    print("IS-frozen weights (ALL):", w_all_is_opt)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
