#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""$0 Free S&P 500 Momentum Leaders & Bear-Resilient Strong Stocks Radar -> dashboard/data/sp500_leaders.json.

Strictly local, read-only computation from quant_factor_price_history.csv & sp500_constituents.csv
(zero extra network requests, NEVER modifies X16_THERM or production CSV ledgers).

Produces two read-only watchlists for the dashboard:
  1. `x16_candidates`: Top 20 S&P 500 stocks ranked by X16_THERM's exact COMP_PEAD composite score
     (showing whether each stock passes `base_ok` & `no_dist_veto` filters).
  2. `bear_resilient`: Top 15 S&P 500 stocks currently trading ABOVE their 200-day SMA with positive
     63-day return (ranked by 63d relative strength vs SPY — e.g. counter-trend leaders like MU).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

import mom_stop12_5 as m
import x14_engine as x14

PRICE_CSV = REPO / "quant_factor_price_history.csv"
CONST_CSV = REPO / "sp500_constituents.csv"
OUT = REPO / "dashboard" / "data" / "sp500_leaders.json"


def _safe_pct(a: float, b: float) -> Optional[float]:
    if math.isfinite(a) and math.isfinite(b) and b > 0:
        return round((a / b - 1.0) * 100.0, 2)
    return None


def build_sp500_leaders(
    price_csv: Path = PRICE_CSV,
    const_csv: Path = CONST_CSV,
    top_candidates: int = 20,
    top_resilient: int = 15,
) -> Dict[str, object]:
    """Compute read-only Top 20 X16_THERM candidates and Top 15 bear-resilient S&P 500 leaders."""
    if not price_csv.exists():
        return {"schema": 1, "status": "missing_price_csv", "x16_candidates": [], "bear_resilient": []}

    df = pd.read_csv(price_csv, usecols=["Date", "Ticker", "Close", "Volume"])
    df["Ticker"] = df["Ticker"].astype(str).str.strip().str.upper()
    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    df["Close"] = pd.to_numeric(df["Close"], errors="coerce")
    df["Volume"] = pd.to_numeric(df["Volume"], errors="coerce").fillna(0.0)
    df = df.dropna(subset=["Date", "Close"])
    df = df[df["Close"] > 0]

    # Sector map from sp500_constituents.csv
    sector_map: Dict[str, str] = {}
    if const_csv.exists():
        cdf = pd.read_csv(const_csv)
        t_col = next((c for c in cdf.columns if c.lower() in ("ticker", "symbol")), cdf.columns[0])
        s_col = next((c for c in cdf.columns if "sector" in c.lower()), None)
        for _, r in cdf.iterrows():
            tk = str(r.get(t_col, "")).strip().upper().replace(".", "-")
            if tk:
                sector_map[tk] = str(r.get(s_col, "Unknown") or "Unknown").strip() if s_col else "Unknown"

    piv_c = df.pivot_table(index="Date", columns="Ticker", values="Close", aggfunc="last").sort_index().ffill()
    piv_v = df.pivot_table(index="Date", columns="Ticker", values="Volume", aggfunc="last").sort_index().fillna(0.0)
    if piv_c.empty or "SPY" not in piv_c.columns:
        return {"schema": 1, "status": "insufficient_data", "x16_candidates": [], "bear_resilient": []}

    etf_cols = [c for c in piv_c.columns if c in m.X11_ETF_SET or c in ("^VIX", "^IRX", "IBIT")]
    stk_cols = [c for c in piv_c.columns if c not in set(etf_cols) and not c.startswith("^")]
    close_stk = piv_c[stk_cols].copy()
    vol_stk = piv_v[stk_cols].reindex(index=close_stk.index).fillna(0.0)
    etf_close = piv_c[[c for c in etf_cols if c in piv_c.columns]].copy()
    irx_s = piv_c["^IRX"].dropna() if "^IRX" in piv_c.columns else pd.Series(dtype=float)

    # Exact X16_THERM feature extraction (read-only!)
    f = x14.X14Features(close_stk, vol_stk, etf_close, sector_map)
    spy = etf_close["SPY"].dropna()
    asof_date = spy.index[-1].strftime("%Y-%m-%d")
    spy_r63 = _safe_pct(float(spy.iloc[-1]), float(spy.iloc[-64])) if len(spy) >= 64 else 0.0
    spy_r20 = _safe_pct(float(spy.iloc[-1]), float(spy.iloc[-21])) if len(spy) >= 21 else 0.0

    rows: List[Dict[str, object]] = []
    n_above_200 = 0
    n_pass_x16 = 0
    n_valid = 0

    for j, tk in enumerate(f.stk_cols):
        s = close_stk[tk].dropna()
        if len(s) < 200:
            continue
        n_valid += 1
        px = float(s.iloc[-1])
        r5 = _safe_pct(px, float(s.iloc[-6])) if len(s) >= 6 else None
        r20 = _safe_pct(px, float(s.iloc[-21])) if len(s) >= 21 else None
        r63 = _safe_pct(px, float(s.iloc[-64])) if len(s) >= 64 else None
        r126 = _safe_pct(px, float(s.iloc[-127])) if len(s) >= 127 else None
        sma200 = float(s.iloc[-200:].mean())
        vs200 = _safe_pct(px, sma200)
        abv200 = bool(vs200 is not None and vs200 > 0)
        if abv200:
            n_above_200 += 1

        sc = float(f.comp_pead[j]) if np.isfinite(f.comp_pead[j]) else None
        v60 = round(float(f.base.vol60[j]) * 100.0, 1) if np.isfinite(f.base.vol60[j]) else None
        ok_x16 = bool(
            f.base.base_ok[j]
            and f.no_dist_veto[j]
            and sc is not None
            and (v60 is not None and v60 > 8.0)
        )
        if ok_x16:
            n_pass_x16 += 1

        rel63 = round(r63 - (spy_r63 or 0.0), 2) if r63 is not None else None
        rows.append({
            "ticker": tk,
            "sector": sector_map.get(tk, "Unknown"),
            "close": round(px, 2),
            "ret_5d_pct": r5,
            "ret_20d_pct": r20,
            "ret_63d_pct": r63,
            "ret_126d_pct": r126,
            "rel_spy_63d_pct": rel63,
            "vs_sma200_pct": vs200,
            "above_sma200": abv200,
            "vol60_pct": v60,
            "x16_score": round(sc, 3) if sc is not None else None,
            "passes_x16_filter": ok_x16,
        })

    # 1. X16_THERM Bull Candidates Top N (prioritize stocks passing exact X16 filter, then by x16_score desc)
    passing = [r for r in rows if r["passes_x16_filter"] and r["x16_score"] is not None]
    passing.sort(key=lambda r: float(r["x16_score"]), reverse=True)
    x16_top = passing[:top_candidates]
    if len(x16_top) < top_candidates:
        # Fill remaining preview slots from non-passing scored stocks (clearly marked passes_x16_filter=False)
        have = {r["ticker"] for r in x16_top}
        rest = [r for r in rows if r["ticker"] not in have and r["x16_score"] is not None]
        rest.sort(key=lambda r: float(r["x16_score"]), reverse=True)
        x16_top.extend(rest[: top_candidates - len(x16_top)])

    # 2. Bear-Resilient Strong Stocks (above SMA200 & positive 63d return, ranked by 63d relative strength vs SPY)
    resilient = [
        r for r in rows
        if r["above_sma200"] and r["ret_63d_pct"] is not None and float(r["ret_63d_pct"]) > 0.0
    ]
    resilient.sort(key=lambda r: float(r["rel_spy_63d_pct"] if r["rel_spy_63d_pct"] is not None else -999.0), reverse=True)
    resilient_top = resilient[:top_resilient]

    # Enrich only displayed shortlist (~30 stocks) with 30d price series, 20d high, theoretical adaptive stop & 14d earnings minefield
    earnings_map: Dict[str, Dict[str, object]] = {}
    cat_path = REPO / "dashboard" / "data" / "catalyst_timeline.json"
    if cat_path.exists():
        try:
            cat_d = json.loads(cat_path.read_text(encoding="utf-8"))
            for ev in (cat_d.get("events") or []):
                if str(ev.get("category") or "") == "earnings" and ev.get("ticker"):
                    tk_e = str(ev["ticker"]).strip().upper()
                    du = ev.get("days_until")
                    if tk_e and (tk_e not in earnings_map):
                        earnings_map[tk_e] = {
                            "earnings_date": ev.get("date"),
                            "earnings_days_until": du,
                            "earnings_minefield_14d": bool(du is not None and 0 <= int(du) <= 14),
                        }
        except Exception:
            pass

    def _enrich_item(item: Dict[str, object]) -> None:
        tk = str(item.get("ticker") or "")
        if tk in close_stk.columns:
            s = close_stk[tk].dropna()
            if len(s) >= 20:
                hi20 = float(s.tail(20).max())
                v60_dec = (float(item["vol60_pct"]) / 100.0) if item.get("vol60_pct") is not None else 0.24
                stop_dist = min(0.26, max(0.12, 0.85 * v60_dec))
                t_stop = round(hi20 * (1.0 - stop_dist), 2)
                px_cur = float(item.get("close") or s.iloc[-1])
                item["high_20d"] = round(hi20, 2)
                item["theoretical_stop_price"] = t_stop
                item["stop_cushion_pct"] = round(((px_cur - t_stop) / px_cur) * 100.0, 2) if px_cur > 0 else None
            tail30 = s.tail(30)
            item["spark_30d"] = [[dt.strftime("%Y-%m-%d"), round(float(v), 2)] for dt, v in tail30.items()]
        einfo = earnings_map.get(tk)
        if einfo:
            item.update(einfo)
        else:
            item["earnings_date"] = None
            item["earnings_days_until"] = None
            item["earnings_minefield_14d"] = False

    for lst in (x16_top, resilient_top):
        for it in lst:
            _enrich_item(it)

    return {
        "schema": 1,
        "status": "ok",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "asof_date": asof_date,
        "read_only": True,
        "spy_ret_20d_pct": spy_r20,
        "spy_ret_63d_pct": spy_r63,
        "summary": {
            "universe_evaluated": n_valid,
            "above_sma200_count": n_above_200,
            "above_sma200_pct": round(100.0 * n_above_200 / max(n_valid, 1), 1),
            "passing_x16_filter_count": n_pass_x16,
        },
        "x16_candidates": x16_top,
        "bear_resilient": resilient_top,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Build read-only S&P 500 Leaders & Bear-Resilient Radar JSON")
    ap.add_argument("--price-csv", default=str(PRICE_CSV))
    ap.add_argument("--const-csv", default=str(CONST_CSV))
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args(argv)

    payload = build_sp500_leaders(Path(args.price_csv), Path(args.const_csv))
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
        f"[OK] S&P500 leaders asof={payload.get('asof_date')} "
        f"above200={sm.get('above_sma200_count')}/{sm.get('universe_evaluated')} ({sm.get('above_sma200_pct')}%) "
        f"x16_pass={sm.get('passing_x16_filter_count')} -> {out_path}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
