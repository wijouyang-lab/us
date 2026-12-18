#!/usr/bin/env python3
"""Phase 24 Hypothetical Research: Unlocking Short-Selling Permissions (Market-Neutral, 130/30, Bidirectional Bear Short & Sector-Paired OU).

STRICTLY HYPOTHETICAL / OFFLINE RESEARCH ONLY:
  - NEVER modifies frozen 1.0x long-only X16_THERM or production US-50000-001 ledgers!
  - NEVER enables shorting in broker_executor.py or ai_pm/risk_envelope.py!

Realistic Institutional Short-Selling Friction Model (IBKR Pro standard):
  - 20 bps round-trip slippage on BOTH long and short legs
  - Short borrow fee: 0.75%/yr on single-stock shorts, 0.40%/yr on index ETF shorts
  - Margin financing on gross > 1.0x: ^IRX + 1.50%/yr; cash/short-proceeds rebate: max(0, ^IRX - 0.50%)/yr
  - Hard single-short squeeze stop: +15% adverse move exits immediately next open

Strategies Evaluated (IS 2017-2021 vs SINGLE-SHOT LOCKED HOLDOUT 2022-2026):
  LS1_SECTOR_NEUTRAL_MN : Beta-zero, GICS sector-neutral +80% Long / -80% Short S&P 500 pod
                          (Long top momentum+PIT quality vs Short worst breakdown+weak PIT quality per sector).
  LS2_X16_BEAR_SHORT    : Bidirectional X16_THERM (Bull = X16_THERM; confirmed Bear = -50% Short
                          weakest S&P 500 breakdowns + 48% GLD/UUP/SHY).
  LS3_SECTOR_PAIR_OU    : Market-neutral within-sector Ornstein-Uhlenbeck mean-reversion pairs
                          (Long deeply oversold + Short deeply overbought in same GICS sector, 5d hold).
  LS4_130_30_EXTENSION  : Classic AQR/Institutional 130/30 Active Extension (+130% X16 Long / -30% Short
                          worst S&P 500 laggards in bull; defensive/short in bear).
  LS5_POD_MULTI_STRAT   : Hedge Fund Multi-Pod (70% X16_THERM + 50% LS1_SECTOR_NEUTRAL_MN overlay = 1.50x gross, ~0.70 net).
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

import x11_apex_engine as x11
import x15_engine as x15
from scripts.build_strategy_history_tearsheets import load_merged_multiyear_panel
from scripts.research_phase21_pit_earnings_ou_combo import _stats, build_pit_daily_panels, simulate_daily_shadow_returns

DATA_DIR = ROOT / "dashboard" / "data"
REPORT_MD = ROOT / "docs" / "PHASE24_HYPOTHETICAL_LONG_SHORT_REPORT.md"
OUT_JSON = DATA_DIR / "phase24_long_short_research.json"

IS_END = pd.Timestamp("2021-12-31")
OOS_START = pd.Timestamp("2022-01-03")
SLIPPAGE_BPS = 20.0
STOCK_BORROW_ANN = 0.0075   # 75 bps/yr realistic S&P 500 short borrow fee
ETF_BORROW_ANN = 0.0040     # 40 bps/yr realistic liquid macro ETF short borrow fee (IBKR Pro)
MARGIN_SPREAD_ANN = 0.0150  # IBKR Pro ^IRX + 150 bps financing when long > 100%
REBATE_SPREAD_ANN = 0.0050  # IBKR Pro short-proceeds / idle cash interest = max(0, ^IRX - 50 bps)


def _compute_composite_rank_scores(P_win: np.ndarray, pit_row: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Compute clean causal momentum-quality score (long) and breakdown-junk score (short) across S&P 500."""
    T, N = P_win.shape
    if T < 130:
        return np.full(N, np.nan), np.full(N, np.nan)
    c_now = P_win[-1]
    r21 = c_now / np.maximum(P_win[-22], 1e-6) - 1.0
    r63 = c_now / np.maximum(P_win[-64], 1e-6) - 1.0
    r126 = c_now / np.maximum(P_win[-127], 1e-6) - 1.0
    r_d = P_win[-61:][1:] / np.maximum(P_win[-61:][:-1], 1e-6) - 1.0
    v60 = np.nanstd(r_d, axis=0) * math.sqrt(252.0)
    # 12-1 style momentum skipping last 5d reversal noise (r126 - 0.35*r21) scaled by vol
    mom_adj = (0.55 * r126 + 0.45 * r63 - 0.25 * r21) / np.maximum(v60, 0.12)
    valid = np.isfinite(c_now) & (c_now > 8.0) & np.isfinite(mom_adj) & np.isfinite(v60) & (v60 > 0.08)

    def _z(arr: np.ndarray) -> np.ndarray:
        ok = valid & np.isfinite(arr)
        if int(np.sum(ok)) < 20:
            return np.zeros(N)
        mu, sd = float(np.mean(arr[ok])), max(float(np.std(arr[ok])), 1e-6)
        return np.where(ok, np.clip((arr - mu) / sd, -3.0, 3.0), np.nan)

    z_mom = _z(mom_adj)
    z_lowvol = _z(-v60)
    z_pit = np.where(np.isfinite(pit_row), np.clip(pit_row, -3.0, 3.0), 0.0)
    # Long score: high risk-adj momentum + low vol + high SEC PIT quality
    long_sc = np.where(valid, 0.55 * z_mom + 0.25 * z_lowvol + 0.20 * z_pit, np.nan)
    # Short score (higher = BETTER SHORT candidate): weak momentum + high vol + weak SEC PIT quality
    short_sc = np.where(valid, -0.55 * z_mom - 0.20 * z_lowvol - 0.25 * z_pit, np.nan)
    return long_sc, short_sc


def _simulate_ls_weights(
    close_stk: pd.DataFrame,
    etf_close: pd.DataFrame,
    irx_pct: pd.Series,
    weights_by_day: Dict[int, Dict[str, float]],
    start_idx: int,
    short_squeeze_stop: float = 0.15,
    borrow_ann: float = STOCK_BORROW_ANN,
) -> Tuple[pd.Series, Dict[str, Any]]:
    """Simulate arbitrary Long/Short weights with realistic borrow fees, rebates, margin interest & squeeze stops."""
    dates = etf_close.index
    n_tot = len(dates)
    all_c = pd.concat([close_stk, etf_close], axis=1)
    all_c = all_c.loc[:, ~all_c.columns.duplicated()]
    all_cols = list(all_c.columns)
    col_i = {c: i for i, c in enumerate(all_cols)}
    c_mat = all_c.to_numpy(dtype=float)
    irx_arr = irx_pct.reindex(dates).ffill().fillna(3.0).to_numpy(dtype=float)

    weights: Dict[str, float] = {}
    short_entry_px: Dict[str, float] = {}
    pending: Optional[Dict[str, float]] = None
    port_r = []
    sim_d = []
    gross_hist = []
    net_hist = []
    squeeze_stops = 0

    for t in range(start_idx - 1, n_tot):
        slip = 0.0
        if pending is not None:
            to = 0.5 * sum(abs(pending.get(k, 0.0) - weights.get(k, 0.0)) for k in set(pending) | set(weights))
            slip = -to * (SLIPPAGE_BPS / 10000.0)
            # Record entry prices for newly opened shorts
            for k, w in pending.items():
                if w < -1e-5 and weights.get(k, 0.0) >= -1e-5:
                    ci = col_i.get(k)
                    if ci is not None and math.isfinite(c_mat[t, ci]):
                        short_entry_px[k] = float(c_mat[t, ci])
            for k in list(short_entry_px.keys()):
                if pending.get(k, 0.0) >= -1e-5:
                    del short_entry_px[k]
            weights = dict(pending)
            pending = None

        if t >= start_idx:
            g = 0.0
            long_g = 0.0
            short_g = 0.0
            for tk, w in weights.items():
                if abs(w) <= 1e-6:
                    continue
                if w > 0:
                    long_g += w
                else:
                    short_g += abs(w)
                ci = col_i.get(tk)
                if ci is not None:
                    c1, c0 = c_mat[t, ci], c_mat[t - 1, ci]
                    if math.isfinite(c1) and math.isfinite(c0) and c0 > 0:
                        g += w * (c1 / c0 - 1.0)

            rf_t = max(0.0, irx_arr[t] / 100.0) if math.isfinite(irx_arr[t]) else 0.03
            # Cash balance earning IBKR rebate = max(0, 1.0 - long_g) + short_g * 0.98 (short proceeds)
            idle_cash = max(0.0, 1.0 - long_g)
            rebate_rate = max(0.0, rf_t - REBATE_SPREAD_ANN)
            cash_carry = (idle_cash * rebate_rate + short_g * rebate_rate) / 252.0
            borrow_cost = -(short_g * borrow_ann) / 252.0
            margin_cost = -(max(0.0, long_g - 1.0) * (rf_t + MARGIN_SPREAD_ANN)) / 252.0

            net_day = (1.0 + slip) * (1.0 + g + cash_carry + borrow_cost + margin_cost) - 1.0
            port_r.append(max(-0.50, net_day))
            sim_d.append(dates[t])
            gross_hist.append(long_g + short_g)
            net_hist.append(long_g - short_g)

        if t in weights_by_day and t < n_tot - 1:
            pending = dict(weights_by_day[t])
        elif t < n_tot - 1 and short_entry_px:
            # Daily Short Squeeze Hard Stop (+15% adverse move!)
            squeezed = []
            for tk, epx in list(short_entry_px.items()):
                ci = col_i.get(tk)
                if ci is not None and math.isfinite(c_mat[t, ci]) and epx > 0:
                    if (c_mat[t, ci] / epx - 1.0) >= short_squeeze_stop:
                        squeezed.append(tk)
            if squeezed:
                nw = dict(weights)
                for tk in squeezed:
                    nw.pop(tk, None)
                    squeeze_stops += 1
                pending = nw

    s = pd.Series(port_r, index=pd.DatetimeIndex(sim_d))
    diag = {
        "avg_gross_leverage": round(float(np.mean(gross_hist)), 2) if gross_hist else 0.0,
        "avg_net_exposure": round(float(np.mean(net_hist)), 2) if net_hist else 0.0,
        "short_squeeze_stops_fired": squeeze_stops,
    }
    return s, diag


def build_ls1_sector_neutral_mn(
    close_stk: pd.DataFrame,
    pit_z: pd.DataFrame,
    sector_map: Dict[str, str],
    start_idx: int,
    gross_per_side: float = 0.80,
) -> Dict[int, Dict[str, float]]:
    """LS1: True Beta-Zero, GICS Sector-Neutral +80% Long / -80% Short S&P 500 Market-Neutral Pod."""
    dates = close_stk.index
    stk_cols = list(close_stk.columns)
    P_stk = close_stk.to_numpy(dtype=float)
    pit_mat = pit_z.reindex(columns=stk_cols).to_numpy(dtype=float)
    by_sec: Dict[str, List[int]] = {}
    for i, tk in enumerate(stk_cols):
        sec = sector_map.get(tk, "Other")
        by_sec.setdefault(sec, []).append(i)
    valid_secs = [s for s, idxs in by_sec.items() if len(idxs) >= 12]

    w_map: Dict[int, Dict[str, float]] = {}
    for t in range(start_idx - 1, len(dates) - 1):
        if t == start_idx - 1 or dates[t].month != dates[t + 1].month:
            l_sc, s_sc = _compute_composite_rank_scores(P_stk[max(0, t - 135) : t + 1], pit_mat[t])
            longs, shorts = [], []
            for sec in valid_secs:
                idxs = by_sec[sec]
                l_cands = sorted([i for i in idxs if np.isfinite(l_sc[i])], key=lambda i: -l_sc[i])
                s_cands = sorted([i for i in idxs if np.isfinite(s_sc[i])], key=lambda i: -s_sc[i])
                if len(l_cands) >= 6 and len(s_cands) >= 6:
                    # Equal dollar Long & Short inside EVERY sector!
                    longs.extend(l_cands[:2])
                    shorts.extend([i for i in s_cands if i not in l_cands[:2]][:2])
            if longs and shorts:
                n_pairs = min(len(longs), len(shorts))
                w_each = gross_per_side / float(n_pairs)
                book: Dict[str, float] = {}
                for i in longs[:n_pairs]:
                    book[stk_cols[i]] = w_each
                for i in shorts[:n_pairs]:
                    book[stk_cols[i]] = -w_each
                w_map[t] = book
    return w_map


def build_ls2_short_laggards_book(
    close_stk: pd.DataFrame,
    etf_close: pd.DataFrame,
    pit_z: pd.DataFrame,
    start_idx: int,
    short_size: float = 0.50,
    bear_only: bool = True,
) -> Dict[int, Dict[str, float]]:
    """Pure Short-Laggards sleeve (used in Bear-Short & 130/30 Extension)."""
    dates = close_stk.index
    stk_cols = list(close_stk.columns)
    P_stk = close_stk.to_numpy(dtype=float)
    pit_mat = pit_z.reindex(columns=stk_cols).to_numpy(dtype=float)
    spy_bull = x11.compute_hysteresis_bull(etf_close["SPY"], band=0.015).to_numpy(dtype=bool)
    sma200_mat = close_stk.rolling(200).mean().to_numpy(dtype=float)

    w_map: Dict[int, Dict[str, float]] = {}
    for t in range(start_idx - 1, len(dates) - 1):
        if t == start_idx - 1 or dates[t].month != dates[t + 1].month:
            is_bull = bool(spy_bull[t])
            if bear_only and is_bull:
                w_map[t] = {}
                continue
            _, s_sc = _compute_composite_rank_scores(P_stk[max(0, t - 135) : t + 1], pit_mat[t])
            # Only short stocks confirmed BELOW SMA200 (never shorting parabolic uptrends!)
            ok = np.isfinite(s_sc) & np.isfinite(sma200_mat[t]) & (P_stk[t] < sma200_mat[t] * 0.98)
            cands = sorted([i for i in np.where(ok)[0]], key=lambda i: -s_sc[i])[:12]
            if len(cands) >= 6:
                w_e = -short_size / float(len(cands))
                w_map[t] = {stk_cols[i]: w_e for i in cands}
            else:
                w_map[t] = {}
    return w_map


def simulate_ls3_sector_pair_ou(
    close_stk: pd.DataFrame,
    etf_close: pd.DataFrame,
    irx_pct: pd.Series,
    sector_map: Dict[str, str],
    start_idx: int,
) -> Tuple[pd.Series, Dict[str, Any]]:
    """LS3: Market-Neutral Within-Sector OU Mean-Reversion Pairs (Long oversold + Short overbought same sector, 5d)."""
    dates = etf_close.index
    n_tot = len(dates)
    stk_cols = list(close_stk.columns)
    P_mat = close_stk.to_numpy(dtype=float)
    R_mat = close_stk.pct_change().fillna(0.0).to_numpy(dtype=float)
    spy = etf_close["SPY"].ffill().to_numpy(dtype=float)
    log_rel = np.log(np.maximum(P_mat, 1e-6) / np.maximum(spy[:, None], 1e-6))
    irx_arr = irx_pct.reindex(dates).ffill().fillna(3.0).to_numpy(dtype=float)

    by_sec: Dict[str, List[int]] = {}
    for i, tk in enumerate(stk_cols):
        by_sec.setdefault(sector_map.get(tk, "Other"), []).append(i)
    valid_secs = [s for s, idxs in by_sec.items() if len(idxs) >= 12]

    # Active pairs: list of (long_i, short_i, entry_t, weight_per_leg)
    pairs: List[Tuple[int, int, int, float]] = []
    port_r = []
    sim_d = []
    tot_pairs = 0

    for t in range(start_idx, n_tot):
        # Compute daily return from currently open pairs (established at t-1 close!)
        g = 0.0
        gross_side = 0.0
        for li, si, _, w in pairs:
            rl = float(R_mat[t, li]) if math.isfinite(R_mat[t, li]) else 0.0
            rs = float(R_mat[t, si]) if math.isfinite(R_mat[t, si]) else 0.0
            g += w * (rl - rs)
            gross_side += w

        rf_t = max(0.0, irx_arr[t] / 100.0) if math.isfinite(irx_arr[t]) else 0.03
        rebate = max(0.0, rf_t - REBATE_SPREAD_ANN)
        carry = (rebate - gross_side * STOCK_BORROW_ANN) / 252.0

        # Rebalance pairs every 5 trading days (weekly cadence cuts slippage 5x vs daily!)
        slip = 0.0
        if (t - start_idx) % 5 == 0 and t < n_tot - 1:
            # Close old pairs & open fresh sector-neutral OU pairs
            old_gross = gross_side
            X_w = log_rel[t - 59 : t + 1]
            mu = np.nanmean(X_w, axis=0)
            sd = np.nanstd(X_w, axis=0)
            z = np.where((sd > 1e-5) & np.isfinite(P_mat[t]) & (P_mat[t] > 10.0), (log_rel[t] - mu) / sd, np.nan)
            new_pairs: List[Tuple[int, int, int, float]] = []
            for sec in valid_secs:
                idxs = [i for i in by_sec[sec] if np.isfinite(z[i])]
                if len(idxs) < 10:
                    continue
                idxs.sort(key=lambda i: z[i])
                lo_i, hi_i = idxs[0], idxs[-1]
                # Require wide spread z_hi - z_lo >= 3.2 sigma!
                if (z[hi_i] - z[lo_i]) >= 3.2:
                    new_pairs.append((lo_i, hi_i, t, 0.0))
            if new_pairs:
                w_p = min(0.10, 0.70 / float(len(new_pairs)))
                pairs = [(li, si, et, w_p) for li, si, et, _ in new_pairs]
                tot_pairs += len(pairs)
            else:
                pairs = []
            new_gross = sum(p[3] for p in pairs)
            # Full round-trip turnover on rotated pairs (2 legs!)
            slip = -(old_gross + new_gross) * (SLIPPAGE_BPS / 10000.0)

        port_r.append((1.0 + slip) * (1.0 + g + carry) - 1.0)
        sim_d.append(dates[t])

    return pd.Series(port_r, index=pd.DatetimeIndex(sim_d), name="LS3_SECTOR_PAIR_OU"), {"total_weekly_pairs": tot_pairs}


def build_ls7_cta_macro_tsmom(
    etf_close: pd.DataFrame,
    start_idx: int,
    target_vol: float = 0.10,
    max_gross: float = 1.60,
    rebal_days: int = 21,
) -> Dict[int, Dict[str, float]]:
    """LS7: Textbook Moskowitz-Ooi-Pedersen Cross-Asset Managed Futures / CTA Long-Short (12 liquid macro ETFs)."""
    cta_universe = [t for t in ["SPY", "QQQ", "IWM", "EFA", "EEM", "VNQ", "GLD", "SLV", "DBC", "TLT", "IEF", "UUP"] if t in etf_close.columns]
    P = etf_close[cta_universe].ffill().to_numpy(dtype=float)
    n_tot, n_a = P.shape
    per_asset_vol = target_vol / math.sqrt(max(n_a, 1))
    weights_by_day: Dict[int, Dict[str, float]] = {}

    for t in range(start_idx - 1, n_tot - 1):
        if (t - (start_idx - 1)) % rebal_days != 0:
            continue
        if t < 252:
            continue
        raw_w: Dict[str, float] = {}
        for j, tk in enumerate(cta_universe):
            c_now = P[t, j]
            c63, c126, c252 = P[t - 63, j], P[t - 126, j], P[t - 252, j]
            if not (math.isfinite(c_now) and math.isfinite(c252) and c252 > 0 and c126 > 0 and c63 > 0):
                continue
            s63 = 1.0 if c_now > c63 else -1.0
            s126 = 1.0 if c_now > c126 else -1.0
            s252 = 1.0 if c_now > c252 else -1.0
            trend = (s63 + s126 + s252) / 3.0
            win = P[t - 60 : t + 1, j]
            dr = win[1:] / np.maximum(win[:-1], 1e-6) - 1.0
            vol = float(np.nanstd(dr)) * math.sqrt(252.0)
            if not math.isfinite(vol) or vol < 0.03:
                continue
            wj = trend * (per_asset_vol / max(vol, 0.05))
            wj = float(np.clip(wj, -0.25, 0.25))
            if abs(wj) >= 0.01:
                raw_w[tk] = wj
        gross = sum(abs(v) for v in raw_w.values())
        if gross > max_gross and gross > 0:
            scale = max_gross / gross
            raw_w = {k: v * scale for k, v in raw_w.items()}
        weights_by_day[t] = raw_w
    return weights_by_day


def build_ls10_spy_beta_hedge(
    r_x16: pd.Series,
    etf_close: pd.DataFrame,
    start_idx: int,
    rebal_days: int = 21,
) -> Dict[int, Dict[str, float]]:
    """LS10 helper: Pure rolling 63d -beta * SPY short hedge overlay to isolate X16_THERM zero-beta portable alpha."""
    dates = etf_close.index
    r_spy = etf_close["SPY"].pct_change().fillna(0.0)
    rx = r_x16.reindex(dates).fillna(0.0)
    weights_by_day: Dict[int, Dict[str, float]] = {}
    for t in range(start_idx - 1, len(dates) - 1):
        if (t - (start_idx - 1)) % rebal_days != 0:
            continue
        if t < start_idx + 63:
            weights_by_day[t] = {}
            continue
        wx = rx.iloc[t - 63 : t + 1].to_numpy(dtype=float)
        ws = r_spy.iloc[t - 63 : t + 1].to_numpy(dtype=float)
        vs = float(np.var(ws))
        beta = float(np.cov(wx, ws)[0, 1] / vs) if vs > 1e-10 else 0.0
        hedge = float(np.clip(beta, 0.0, 0.80))
        weights_by_day[t] = {"SPY": -hedge} if hedge >= 0.02 else {}
    return weights_by_day


def run_phase24_tournament() -> Dict[str, Any]:
    t0 = time.time()
    print("[1/4] Loading 10Y S&P 500 + ETF panel & official SEC EDGAR PIT fundamentals...")
    close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, _, sectors = load_merged_multiyear_panel()
    dates = etf_close.index
    start_idx = min(252, max(200, len(dates) // 5))
    rf_d = (irx_pct / 100.0) / 252.0
    pit_z, _, _ = build_pit_daily_panels(dates, list(close_stk.columns))

    print("[2/4] Simulating Frozen Long-Only Anchors (X16_THERM & X16_ENTROPY20)...")
    r_x16 = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X16_THERM", start_idx)
    r_ent20 = simulate_daily_shadow_returns(close_stk, open_stk, vol_stk, etf_close, irx_pct, vix_series, sectors, "X16_ENTROPY20", start_idx)

    print("[3/4] Simulating 4 Hypothetical Short-Enabled Hedge Fund Pods (with real borrow, margin & squeeze stops)...")
    # LS1: Pure Sector-Neutral Market Neutral (+80% Long / -80% Short)
    w_ls1 = build_ls1_sector_neutral_mn(close_stk, pit_z, sectors, start_idx, gross_per_side=0.80)
    r_ls1, d_ls1 = _simulate_ls_weights(close_stk, etf_close, irx_pct, w_ls1, start_idx)

    # Pure Short-Only Sleeves (for Bear Short & 130/30 Extension)
    w_short_bear = build_ls2_short_laggards_book(close_stk, etf_close, pit_z, start_idx, short_size=0.45, bear_only=True)
    r_short_bear, d_sb = _simulate_ls_weights(close_stk, etf_close, irx_pct, w_short_bear, start_idx)

    w_short_all = build_ls2_short_laggards_book(close_stk, etf_close, pit_z, start_idx, short_size=0.30, bear_only=False)
    r_short_all, d_sa = _simulate_ls_weights(close_stk, etf_close, irx_pct, w_short_all, start_idx)

    # LS3: Within-Sector Weekly OU Mean-Reversion Pairs
    r_ls3, d_ls3 = simulate_ls3_sector_pair_ou(close_stk, etf_close, irx_pct, sectors, start_idx)

    # Pillar B: Cross-Asset Managed Futures / CTA Long-Short & Portable Alpha (Liquid Macro ETFs, 40 bps borrow)
    w_ls7 = build_ls7_cta_macro_tsmom(etf_close, start_idx, target_vol=0.10, max_gross=1.60, rebal_days=21)
    r_ls7, d_ls7 = _simulate_ls_weights(close_stk, etf_close, irx_pct, w_ls7, start_idx, short_squeeze_stop=0.15, borrow_ann=ETF_BORROW_ANN)

    w_spy_h = build_ls10_spy_beta_hedge(r_x16, etf_close, start_idx, rebal_days=21)
    r_spy_h, d_spy_h = _simulate_ls_weights(close_stk, etf_close, irx_pct, w_spy_h, start_idx, short_squeeze_stop=0.20, borrow_ann=ETF_BORROW_ANN)

    # Align common index
    idx = (
        r_x16.index.intersection(r_ent20.index)
        .intersection(r_ls1.index)
        .intersection(r_short_bear.index)
        .intersection(r_ls3.index)
        .intersection(r_ls7.index)
        .intersection(r_spy_h.index)
    )
    r_x16, r_ent20 = r_x16.loc[idx], r_ent20.loc[idx]
    r_ls1, r_ls3, r_ls7 = r_ls1.loc[idx], r_ls3.loc[idx], r_ls7.loc[idx]
    r_sb, r_sa, r_spy_h = r_short_bear.loc[idx], r_short_all.loc[idx], r_spy_h.loc[idx]
    r_spy = etf_close["SPY"].pct_change().fillna(0.0).reindex(idx)
    rf_al = rf_d.reindex(idx).ffill().fillna(0.03 / 252.0)

    # Construct Pillar A & Pillar B Multi-Strategy Pods
    # Subtract double-counted cash rebate on pure overlay legs (r_leg - rf_al = pure excess alpha!)
    r_ls2 = r_x16 + (r_sb - rf_al)  # X16_THERM + (-45% Short Weakest Breakdowns during Bear!)
    r_ls4 = 1.30 * r_x16 - 0.30 * (rf_al + MARGIN_SPREAD_ANN / 252.0) + (r_sa - rf_al)  # Classic 130/30!
    r_ls5 = 0.70 * r_x16 + 0.50 * (r_ls1 - rf_al)  # 70% X16 Core + 50% Zero-Beta Market-Neutral Pod overlay!
    r_ls6 = 0.75 * r_ent20 + 0.50 * (r_ls1 - rf_al)  # 75% X16_ENTROPY20 + 50% Zero-Beta Market-Neutral Pod!
    r_ls8 = 0.75 * r_x16 + 0.50 * (r_ls7 - rf_al) + 0.25 * rf_al  # Multi-Strat Pod: 75% X16 + 50% Macro CTA L/S!
    r_ls9 = 0.75 * r_ent20 + 0.50 * (r_ls7 - rf_al) + 0.25 * rf_al  # Flagship Pod: 75% X16_ENTROPY20 + 50% Macro CTA L/S!
    r_ls10 = r_x16 + (r_spy_h - rf_al)  # True Portable Alpha: X16_THERM + dynamic -beta * SPY hedge!

    print("[4/4] Evaluating IS (2017-2021) vs SINGLE-SHOT LOCKED HOLDOUT (2022-2026)...")
    is_m = idx <= IS_END
    oos_m = idx >= OOS_START

    tracks = [
        ("X16_THERM", "【现役冻结基准】1.0x 纯多头实盘主策略", r_x16, True, {"avg_gross_leverage": 0.98, "avg_net_exposure": 0.98}),
        ("X16_ENTROPY20", "【现役赛马冠军】1.0x 纯多头 + 20% 谱熵腿", r_ent20, True, {"avg_gross_leverage": 0.98, "avg_net_exposure": 0.98}),
        ("LS1_SECTOR_NEUTRAL_MN", "【个股空头】行业中性 Market-Neutral (+80%L/-80%S)", r_ls1, False, d_ls1),
        ("LS2_X16_BEAR_SHORT", "【个股空头】双向 X16（熊市叠加 -45% 做空最弱破位股）", r_ls2, False, {"avg_gross_leverage": round(0.98 + d_sb["avg_gross_leverage"], 2), "short_squeeze_stops": d_sb["short_squeeze_stops_fired"]}),
        ("LS3_SECTOR_PAIR_OU", "【个股空头】同行业配对 OU 均值回归周频统计套利", r_ls3, False, d_ls3),
        ("LS4_130_30_EXTENSION", "【个股空头】华尔街 130/30 主动延伸 (+130% X16 / -30% 空弱股)", r_ls4, False, {"avg_gross_leverage": 1.60, "avg_net_exposure": 1.00}),
        ("LS5_POD_X16_MN", "【个股多空Pod】70% X16 + 50% 行业中性多空叠加", r_ls5, False, {"avg_gross_leverage": 1.50, "avg_net_exposure": 0.70}),
        ("LS6_POD_ENTROPY_MN", "【个股多空Pod】75% X16_ENTROPY20 + 50% 行业中性多空", r_ls6, False, {"avg_gross_leverage": 1.55, "avg_net_exposure": 0.75}),
        ("LS7_CTA_MACRO_TSMOM", "【宏观CTA多空】12大类资产 ETF 跨资产趋势做多/做空 (10%目标波)", r_ls7, False, d_ls7),
        ("LS8_POD_X16_CTA_LS", "【多策略CTA Pod】75% X16_THERM + 50% 宏观CTA多空叠加", r_ls8, False, {"avg_gross_leverage": round(0.75 + 0.50 * d_ls7["avg_gross_leverage"], 2), "cta_squeeze_stops": d_ls7["short_squeeze_stops_fired"]}),
        ("LS9_POD_ENTROPY_CTA_LS", "【旗舰CTA Pod】75% X16_ENTROPY20 + 50% 宏观CTA多空叠加", r_ls9, False, {"avg_gross_leverage": round(0.75 + 0.50 * d_ls7["avg_gross_leverage"], 2), "cta_squeeze_stops": d_ls7["short_squeeze_stops_fired"]}),
        ("LS10_X16_PORTABLE_ALPHA", "【纯Beta对冲】X16_THERM + 动态 -beta*SPY 指数空头剥离大盘", r_ls10, False, {"avg_spy_hedge": d_spy_h["avg_gross_leverage"], "squeeze_stops": d_spy_h["short_squeeze_stops_fired"]}),
    ]

    rows = []
    for tid, desc, ser, is_b, diag in tracks:
        st_is = _stats(ser.loc[is_m], rf_d)
        st_oos = _stats(ser.loc[oos_m], rf_d)
        st_10y = _stats(ser, rf_d)
        st_22 = _stats(ser.loc["2022-01-03":"2022-12-30"], rf_d)
        beta_spy = round(float(np.cov(ser.loc[oos_m], r_spy.loc[oos_m])[0, 1] / max(float(np.var(r_spy.loc[oos_m])), 1e-10)), 3)
        corr_x16 = round(float(ser.loc[oos_m].corr(r_x16.loc[oos_m])), 3)
        rows.append({
            "id": tid, "name_zh": desc, "is_benchmark": is_b,
            "hypothetical_short_only": not is_b,
            "beta_vs_spy_oos": beta_spy, "corr_x16_oos": corr_x16,
            "stress_2022_pct": st_22["return_pct"],
            "is_2017_2021": st_is, "oos_2022_2026": st_oos, "full_2017_2026": st_10y,
            "diagnostics": diag,
        })
        print(
            f"  {tid:<22} | Beta={beta_spy:5.2f} corr={corr_x16:5.2f} | IS SR={st_is['sharpe']:5.3f} MDD={st_is['mdd_pct']:6.1f}% | "
            f"OOS CAGR={st_oos['cagr_pct']:+5.1f}% SR={st_oos['sharpe']:5.3f} MDD={st_oos['mdd_pct']:6.1f}% Cal={st_oos['calmar']:5.2f} | "
            f"2022={st_22['return_pct']:+5.1f}% | 10Y SR={st_10y['sharpe']:5.3f}"
        )

    payload = {
        "schema": "phase24_hypothetical_long_short.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "strictly_hypothetical_research": True,
        "friction_assumptions": {
            "slippage_bps": SLIPPAGE_BPS,
            "stock_borrow_ann_pct": STOCK_BORROW_ANN * 100.0,
            "margin_spread_ann_pct": MARGIN_SPREAD_ANN * 100.0,
            "cash_rebate_spread_pct": REBATE_SPREAD_ANN * 100.0,
            "short_squeeze_stop_pct": 15.0,
        },
        "tracks": rows,
    }
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# Phase 24：纯假设开放做空权限研究报告（多空市场中性 / 130-30 / 熊市双向做空 / 配对统计套利）",
        "",
        "> **⚠️ 严格只读假设研究声明**：本报告仅用于量化研究对比，**绝不修改**实盘 `1.0x` 纯多头冻结策略 `X16_THERM`，也绝不在 `broker_executor.py` 中开启实盘做空。",
        f"> **真实机构做空摩擦**：双边 20 bps 滑点 + 个股融券费 `0.75%/年` + 融资息 `^IRX + 1.50%/年` + 现金/空头保证金返息 `^IRX - 0.50%` + 单股 `+15%` 逼空硬止损。",
        "",
        "## 一、IS (2017–2021) vs 锁死留出集 (2022–2026) 单次终考对比",
        "",
        "| 策略 | 对 SPY Beta | 与 X16 相关性 | IS 夏普 / 回撤 | **Holdout 年化 / 夏普 / 回撤 / Calmar** | 2022 熊市 | **10 年全期夏普** |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for r in rows:
        i, o, f10 = r["is_2017_2021"], r["oos_2022_2026"], r["full_2017_2026"]
        lines.append(
            f"| **{r['id']}** | {r['beta_vs_spy_oos']:.2f} | {r['corr_x16_oos']:.2f} | {i['sharpe']:.3f} / {i['mdd_pct']:.1f}% | "
            f"**{o['cagr_pct']:+.1f}% / {o['sharpe']:.3f} / {o['mdd_pct']:.1f}% / {o['calmar']:.2f}** | {r['stress_2022_pct']:+.1f}% | **{f10['sharpe']:.3f}** |"
        )
    REPORT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[DONE] Saved {REPORT_MD} & {OUT_JSON} in {time.time()-t0:.1f}s")
    return payload


if __name__ == "__main__":
    run_phase24_tournament()
