#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""$0 Free US GICS 10-Sector ETF Rotation & Relative-Strength Heatmap -> dashboard/data/sector_rotation.json.

Strictly local computation from quant_factor_price_history.csv (zero extra network calls!).
Tracks all 10 SPDR GICS Sector ETFs vs SPY:
  - Cyclical / Offense: XLK (科技), XLY (可选消费), XLF (金融), XLI (工业), XLB (原材料), XLE (能源)
  - Defensive / Rate-Sensitive: XLU (公用事业), XLP (必选消费), XLV (医疗健康), VNQ (房地产 REITs)

Strictly read-only display; NEVER alters X16_THERM trading logic.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parent.parent
PRICE_CSV = REPO / "quant_factor_price_history.csv"
OUT = REPO / "dashboard" / "data" / "sector_rotation.json"

SECTOR_META: List[Tuple[str, str, str]] = [
    ("XLK", "信息技术 (科技)", "cyclical"),
    ("XLF", "金融", "cyclical"),
    ("XLV", "医疗健康", "defensive"),
    ("XLY", "可选消费", "cyclical"),
    ("XLI", "工业", "cyclical"),
    ("XLP", "必选消费", "defensive"),
    ("XLE", "能源", "cyclical"),
    ("XLU", "公用事业", "defensive"),
    ("XLB", "原材料", "cyclical"),
    ("VNQ", "房地产 (REITs)", "defensive"),
]

# 14 Global Cross-Asset ETFs ALREADY present in quant_factor_price_history.csv for Kritzman Absorption Ratio
AR_MULTI_ASSET_ETFS: Tuple[str, ...] = (
    "SPY", "QQQ", "IWM", "EFA", "EEM", "VNQ",
    "GLD", "SLV", "DBC",
    "TLT", "IEF", "TIP", "LQD", "UUP",
)


def compute_kritzman_absorption_ratio(
    piv_all: pd.DataFrame,
    window: int = 126,
    top_k: int = 3,
    max_weeks: int = 52,
) -> Dict[str, object]:
    """Kritzman et al. (2011 FAJ) Cross-Asset Absorption Ratio & Shannon Spectral Entropy (read-only telemetry).

    Pure linear-algebra systemic coupling gauge across 14 global ETFs:
      - AR_t = sum(top_k eigenvalues of 126d correlation matrix) / sum(all eigenvalues)
      - Standardized Shift dAR_t = (AR_15d - AR_252d) / std(AR_252d)
      - Alert threshold: dAR_t > +1.5 sigma (Phase 4 IS & Holdout positive across all 4 regimes!)
    """
    cols = [c for c in AR_MULTI_ASSET_ETFS if c in piv_all.columns]
    if len(cols) < 6 or len(piv_all) < window + 60:
        return {"status": "insufficient_data", "read_only": True, "series": []}

    ret_df = piv_all[cols].ffill().pct_change().fillna(0.0)
    vals = ret_df.values
    T, N = vals.shape
    ar = np.full(T, np.nan, dtype=float)
    ent = np.full(T, np.nan, dtype=float)

    for t in range(window, T):
        w = vals[t - window : t]  # strictly trailing
        std = np.std(w, axis=0, ddof=1)
        valid = std > 1e-8
        if int(valid.sum()) < 6:
            continue
        sub = w[:, valid]
        corr = np.corrcoef(sub, rowvar=False)
        corr = np.nan_to_num(corr, nan=0.0)
        np.fill_diagonal(corr, 1.0)
        ev = np.sort(np.maximum(np.linalg.eigvalsh(corr), 1e-12))[::-1]
        tot = float(ev.sum())
        ar[t] = float(ev[: min(top_k, len(ev))].sum() / tot)
        p = ev / tot
        ent[t] = float(-np.sum(p * np.log(p)) / math.log(len(ev)))

    ar_s = pd.Series(ar, index=ret_df.index).ffill()
    ent_s = pd.Series(ent, index=ret_df.index).ffill()
    ar15 = ar_s.rolling(15, min_periods=5).mean()
    ar252 = ar_s.rolling(252, min_periods=60).mean()
    ar_std = ar_s.rolling(252, min_periods=60).std().clip(lower=0.01)
    ar_shift = ((ar15 - ar252) / ar_std).fillna(0.0)

    valid_idx = ar_s.dropna().index
    if len(valid_idx) == 0:
        return {"status": "insufficient_data", "read_only": True, "series": []}

    last_d = valid_idx[-1]
    cur_ar = round(float(ar_s.loc[last_d]) * 100.0, 2)
    cur_shift = round(float(ar_shift.loc[last_d]), 2)
    cur_ent = round(float(ent_s.loc[last_d]), 3)
    throttle = bool(cur_shift > 1.5)

    # Sample weekly points (every 5 trading days + exact latest day) for crisp SVG rendering
    sample_idx = list(valid_idx[::5])
    if sample_idx[-1] != last_d:
        sample_idx.append(last_d)
    sample_idx = sample_idx[-max_weeks:]
    series = [
        {
            "date": dt.strftime("%Y-%m-%d"),
            "ar_pct": round(float(ar_s.loc[dt]) * 100.0, 2),
            "shift_sigma": round(float(ar_shift.loc[dt]), 2),
            "entropy": round(float(ent_s.loc[dt]), 3),
        }
        for dt in sample_idx
    ]

    if cur_shift > 1.5:
        regime_zh = "🚨 系统性共振预警 (> +1.5σ)"
    elif cur_shift > 0.75:
        regime_zh = "🟠 跨资产耦合升温 (+0.75σ~+1.5σ)"
    else:
        regime_zh = "🟢 跨资产分散度健康 (< +0.75σ)"

    return {
        "status": "ok",
        "asof_date": last_d.strftime("%Y-%m-%d"),
        "assets_count": len(cols),
        "window_days": window,
        "top_k_eigenvectors": top_k,
        "read_only": True,
        "latest": {
            "ar_pct": cur_ar,
            "shift_sigma": cur_shift,
            "spectral_entropy": cur_ent,
            "throttle_active": throttle,
            "regime_zh": regime_zh,
        },
        "series": series,
    }


def _pct_ret(s: pd.Series, lookback: int) -> Optional[float]:
    if len(s) <= lookback:
        return None
    p0 = float(s.iloc[-1 - lookback])
    p1 = float(s.iloc[-1])
    if p0 > 0 and math.isfinite(p0) and math.isfinite(p1):
        return round((p1 / p0 - 1.0) * 100.0, 2)
    return None


def _ytd_ret(s: pd.Series) -> Optional[float]:
    if s.empty:
        return None
    last_yr = s.index[-1].year
    prev_yr = s[s.index.year < last_yr]
    base_px = float(prev_yr.iloc[-1]) if len(prev_yr) else float(s[s.index.year == last_yr].iloc[0])
    cur_px = float(s.iloc[-1])
    if base_px > 0 and math.isfinite(base_px) and math.isfinite(cur_px):
        return round((cur_px / base_px - 1.0) * 100.0, 2)
    return None


def build_sector_rotation(price_csv: Path = PRICE_CSV) -> Dict[str, object]:
    """Compute 10-sector ETF return heatmap, relative strength vs SPY, and defensive-vs-cyclical rotation."""
    if not price_csv.exists():
        return {"schema": 1, "status": "missing_price_csv", "sectors": []}

    df = pd.read_csv(price_csv, usecols=["Date", "Ticker", "Close"])
    want = {tk for tk, _, _ in SECTOR_META} | set(AR_MULTI_ASSET_ETFS) | {"SPY"}
    df["Ticker"] = df["Ticker"].astype(str).str.strip().str.upper()
    df = df[df["Ticker"].isin(want)].copy()
    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    df["Close"] = pd.to_numeric(df["Close"], errors="coerce")
    df = df.dropna(subset=["Date", "Close"])
    df = df[df["Close"] > 0]

    piv = df.pivot_table(index="Date", columns="Ticker", values="Close", aggfunc="last").sort_index()
    if piv.empty or "SPY" not in piv.columns:
        return {"schema": 1, "status": "insufficient_data", "sectors": []}

    spy = piv["SPY"].dropna()
    asof_date = spy.index[-1].strftime("%Y-%m-%d")
    spy_r1 = _pct_ret(spy, 1)
    spy_r5 = _pct_ret(spy, 5)
    spy_r20 = _pct_ret(spy, 20)
    spy_r63 = _pct_ret(spy, 63)
    spy_ytd = _ytd_ret(spy)

    sectors: List[Dict[str, object]] = []
    def_r63_vals: List[float] = []
    cyc_r63_vals: List[float] = []
    above_200_cnt = 0

    for tk, name_zh, grp in SECTOR_META:
        if tk not in piv.columns:
            continue
        s = piv[tk].dropna()
        if len(s) < 5:
            continue
        close = round(float(s.iloc[-1]), 2)
        r1 = _pct_ret(s, 1)
        r5 = _pct_ret(s, 5)
        r20 = _pct_ret(s, 20)
        r63 = _pct_ret(s, 63)
        ytd = _ytd_ret(s)

        rel20 = round(r20 - spy_r20, 2) if (r20 is not None and spy_r20 is not None) else None
        rel63 = round(r63 - spy_r63, 2) if (r63 is not None and spy_r63 is not None) else None

        sma50 = float(s.iloc[-50:].mean()) if len(s) >= 50 else None
        sma200 = float(s.iloc[-200:].mean()) if len(s) >= 200 else None
        vs50 = round((close / sma50 - 1.0) * 100.0, 2) if sma50 and sma50 > 0 else None
        vs200 = round((close / sma200 - 1.0) * 100.0, 2) if sma200 and sma200 > 0 else None
        abv200 = bool(vs200 is not None and vs200 > 0.0)
        if abv200:
            above_200_cnt += 1

        if r63 is not None:
            if tk in ("XLU", "XLP", "XLV"):
                def_r63_vals.append(r63)
            elif tk in ("XLK", "XLY", "XLF", "XLI"):
                cyc_r63_vals.append(r63)

        sectors.append({
            "ticker": tk,
            "name_zh": name_zh,
            "group": grp,
            "close": close,
            "ret_1d_pct": r1,
            "ret_5d_pct": r5,
            "ret_20d_pct": r20,
            "ret_63d_pct": r63,
            "ytd_pct": ytd,
            "rel_spy_20d_pct": rel20,
            "rel_spy_63d_pct": rel63,
            "vs_sma50_pct": vs50,
            "vs_sma200_pct": vs200,
            "above_sma200": abv200,
        })

    # Rank by 63d return descending (momentum leadership)
    sectors.sort(key=lambda x: (x["ret_63d_pct"] if x["ret_63d_pct"] is not None else -999.0), reverse=True)

    def_vs_cyc_63d = (
        round(float(np.mean(def_r63_vals) - np.mean(cyc_r63_vals)), 2)
        if (def_r63_vals and cyc_r63_vals)
        else None
    )
    if def_vs_cyc_63d is not None and def_vs_cyc_63d > 3.0:
        rot_regime = "defensive_rotation"
        rot_label_zh = "🛡️ 防御板块占优（资金避险）"
    elif def_vs_cyc_63d is not None and def_vs_cyc_63d < -3.0:
        rot_regime = "cyclical_offense"
        rot_label_zh = "🚀 周期/科技进攻占优"
    else:
        rot_regime = "balanced"
        rot_label_zh = "⚖️ 行业风格均衡轮动"

    return {
        "schema": 1,
        "status": "ok",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "asof_date": asof_date,
        "read_only": True,
        "spy_benchmark": {
            "close": round(float(spy.iloc[-1]), 2),
            "ret_1d_pct": spy_r1,
            "ret_5d_pct": spy_r5,
            "ret_20d_pct": spy_r20,
            "ret_63d_pct": spy_r63,
            "ytd_pct": spy_ytd,
        },
        "summary": {
            "sectors_count": len(sectors),
            "above_sma200_count": above_200_cnt,
            "def_vs_cyc_63d_pct": def_vs_cyc_63d,
            "rotation_regime": rot_regime,
            "rotation_label_zh": rot_label_zh,
            "top_leader": sectors[0]["ticker"] if sectors else None,
            "top_laggard": sectors[-1]["ticker"] if sectors else None,
        },
        "sectors": sectors,
        "absorption_ratio": compute_kritzman_absorption_ratio(piv),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Build 10-Sector ETF Rotation Heatmap JSON")
    ap.add_argument("--price-csv", default=str(PRICE_CSV))
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args(argv)

    payload = build_sector_rotation(Path(args.price_csv))
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=out_path.name + ".", suffix=".tmp", dir=str(out_path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp, out_path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    sm = payload.get("summary") or {}
    print(
        f"[OK] Sector rotation asof={payload.get('asof_date')} "
        f"above200={sm.get('above_sma200_count')}/{sm.get('sectors_count')} "
        f"def_vs_cyc_63d={sm.get('def_vs_cyc_63d_pct')}% -> {out_path}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
