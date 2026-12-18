#!/usr/bin/env python3
"""$0 Free Live Options Structure, IV Skew, Call/Put Wall & Max Pain Radar.

Fetches real live US equity & ETF options chains via free `yfinance` (zero paid APIs)
for broad benchmarks (SPY, QQQ), all 11 GICS sector ETFs, open holdings, and top
S&P 500 leaders, computing institutional positioning telemetry:
  - ATM Implied Volatility (`atm_iv_pct`) & 1-sigma Implied Move (`implied_move_pct`)
  - Put/Call Volume Ratio (`pcr_volume`) & Put/Call Open Interest Ratio (`pcr_oi`)
  - 5%-OTM Put-Call Volatility Skew (`iv_skew_pct` = OTM Put IV - OTM Call IV)
  - Dealer Open-Interest `call_wall` (upside resistance), `put_wall` (downside support), & exact `max_pain`
  - Monthly OpEx (3rd Friday) proximity flag

Strictly read-only intelligence: NEVER trades options or modifies frozen X16_THERM.
Output: `dashboard/data/options_intel.json`
"""
from __future__ import annotations

import argparse
import calendar
import json
import math
import os
import sys
import tempfile
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DATA_DIR = ROOT / "dashboard" / "data"
OUT_JSON = DATA_DIR / "options_intel.json"

BENCHMARK_ETFS: Tuple[str, ...] = ("SPY", "QQQ")
SECTOR_ETFS: Tuple[str, ...] = ("XLK", "XLC", "XLF", "XLE", "XLV", "XLI", "XLY", "XLP", "XLU", "XLB", "XLRE")


def _atomic_write(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def _third_friday(year: int, month: int) -> date:
    c = calendar.Calendar(firstweekday=calendar.MONDAY)
    fridays = [d for d in c.itermonthdates(year, month) if d.month == month and d.weekday() == 4]
    return fridays[2]


def compute_opex_info(today: Optional[date] = None) -> Dict[str, Any]:
    ref = today or datetime.now(timezone.utc).date()
    opex = _third_friday(ref.year, ref.month)
    if opex < ref:
        ny, nm = (ref.year + 1, 1) if ref.month == 12 else (ref.year, ref.month + 1)
        opex = _third_friday(ny, nm)
    days_left = (opex - ref).days
    is_opex_week = 0 <= days_left <= 5
    return {
        "next_monthly_opex": opex.isoformat(),
        "days_to_monthly_opex": days_left,
        "is_opex_week": is_opex_week,
        "opex_note_zh": (
            f"⚠️ 处于月度期权交割周（{opex.isoformat()}，T-{days_left}天）：Gamma Pin 与 Call/Put Wall 牵引效应放大"
            if is_opex_week
            else f"距离下次月度期权交割日（{opex.isoformat()}）还有 {days_left} 天"
        ),
    }


def _safe_float(v: Any) -> Optional[float]:
    try:
        x = float(v)
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def _pick_expiry(expiries: Iterable[str], today: date) -> Optional[Tuple[str, int]]:
    parsed: List[Tuple[str, int]] = []
    for s in expiries or []:
        try:
            d = date.fromisoformat(str(s)[:10])
            dte = (d - today).days
            if dte >= 1:
                parsed.append((d.isoformat(), dte))
        except Exception:
            continue
    if not parsed:
        return None
    parsed.sort(key=lambda x: x[1])
    # Prefer nearest liquid expiry in 10..40 DTE (closest to ~21-30 DTE)
    window = [p for p in parsed if 10 <= p[1] <= 45]
    if window:
        return min(window, key=lambda x: abs(x[1] - 25))
    return parsed[0]


def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _bs_price(opt_type: str, S: float, K: float, T: float, r: float, sigma: float) -> float:
    if T <= 0 or sigma <= 0 or S <= 0 or K <= 0:
        return max(0.0, S - K) if opt_type == "call" else max(0.0, K - S)
    sq = sigma * math.sqrt(T)
    d1 = (math.log(S / K) + (r + 0.5 * sigma * sigma) * T) / sq
    d2 = d1 - sq
    disc = math.exp(-r * T)
    if opt_type == "call":
        return S * _norm_cdf(d1) - K * disc * _norm_cdf(d2)
    return K * disc * _norm_cdf(-d2) - S * _norm_cdf(-d1)


def _solve_bs_iv(opt_type: str, S: float, K: float, T: float, price: float, r: float = 0.042) -> Optional[float]:
    """Solve Black-Scholes implied volatility (decimal, e.g. 0.18 = 18%) from real market/closing price."""
    if not (math.isfinite(price) and price > 0.01 and S > 0 and K > 0 and T > 0):
        return None
    intrinsic = max(0.0, S - K * math.exp(-r * T)) if opt_type == "call" else max(0.0, K * math.exp(-r * T) - S)
    if price <= intrinsic + 1e-4:
        return None
    lo, hi = 0.02, 3.0
    if _bs_price(opt_type, S, K, T, r, hi) < price:
        return None
    for _ in range(32):
        mid = 0.5 * (lo + hi)
        if _bs_price(opt_type, S, K, T, r, mid) < price:
            lo = mid
        else:
            hi = mid
    iv = 0.5 * (lo + hi)
    return iv if 0.03 <= iv <= 2.5 else None


def compute_chain_metrics(
    ticker: str,
    spot: float,
    expiry: str,
    dte: int,
    calls_df: pd.DataFrame,
    puts_df: pd.DataFrame,
) -> Optional[Dict[str, Any]]:
    """Pure deterministic options-structure calculator from calls & puts chain DataFrames."""
    if not math.isfinite(spot) or spot <= 0:
        return None
    c = calls_df.copy() if isinstance(calls_df, pd.DataFrame) else pd.DataFrame()
    p = puts_df.copy() if isinstance(puts_df, pd.DataFrame) else pd.DataFrame()
    if c.empty or p.empty:
        return None

    for df in (c, p):
        for col in ("strike", "openInterest", "volume", "impliedVolatility", "lastPrice", "bid", "ask"):
            if col not in df.columns:
                df[col] = np.nan
            df[col] = pd.to_numeric(df[col], errors="coerce")

    # Focus on reasonable strike band around spot (0.65x .. 1.35x) to avoid illiquid deep-OTM noise
    c_band = c[(c["strike"] >= spot * 0.65) & (c["strike"] <= spot * 1.35)].copy()
    p_band = p[(p["strike"] >= spot * 0.65) & (p["strike"] <= spot * 1.35)].copy()
    if c_band.empty or p_band.empty:
        c_band, p_band = c, p

    call_oi = float(c_band["openInterest"].fillna(0).sum())
    put_oi = float(p_band["openInterest"].fillna(0).sum())
    call_vol = float(c_band["volume"].fillna(0).sum())
    put_vol = float(p_band["volume"].fillna(0).sum())

    pcr_oi = round(put_oi / call_oi, 2) if call_oi >= 10 else None
    pcr_vol = round(put_vol / call_vol, 2) if call_vol >= 10 else None

    T_yr = max(dte, 1) / 365.0

    def _row_iv_pct(row: pd.Series, opt_type: str) -> Optional[float]:
        # Prefer live bid-ask mid -> exact Black-Scholes IV; after hours (bid=0), solve from real closing lastPrice!
        bid = _safe_float(row.get("bid"))
        ask = _safe_float(row.get("ask"))
        lp = _safe_float(row.get("lastPrice"))
        k = _safe_float(row.get("strike"))
        raw_iv = _safe_float(row.get("impliedVolatility"))
        if bid and ask and bid > 0 and ask >= bid and k:
            bs = _solve_bs_iv(opt_type, spot, k, T_yr, 0.5 * (bid + ask))
            if bs is not None:
                return bs * 100.0
        if lp and lp > 0.02 and k:
            bs = _solve_bs_iv(opt_type, spot, k, T_yr, lp)
            if bs is not None:
                return bs * 100.0
        # Fallback to feed impliedVolatility only when realistic (>= 4%)
        if raw_iv is not None and 0.04 <= raw_iv <= 3.0:
            return raw_iv * 100.0
        return None

    def _iv_near(df: pd.DataFrame, target_strike: float, opt_type: str) -> Optional[float]:
        sub = df.dropna(subset=["strike"]).copy()
        if sub.empty:
            return None
        sub["_dist"] = (sub["strike"] - target_strike).abs()
        top = sub.sort_values("_dist").head(5)
        # Prefer freshly traded strikes (volume > 0) so after-hours lastPrice isn't stale from days ago!
        vol_top = top[top["volume"].fillna(0) > 0]
        oi_top = top[top["openInterest"].fillna(0) > 0]
        ordered = pd.concat([vol_top, oi_top, top]).drop_duplicates(subset=["strike"])
        for _, r in ordered.iterrows():
            ivp = _row_iv_pct(r, opt_type)
            if ivp is not None:
                return ivp
        return None

    atm_c_iv = _iv_near(c_band, spot, "call")
    atm_p_iv = _iv_near(p_band, spot, "put")
    iv_vals = [x for x in (atm_c_iv, atm_p_iv) if x is not None]
    atm_iv_pct = round(sum(iv_vals) / len(iv_vals), 2) if iv_vals else None
    implied_move_pct = (
        round(atm_iv_pct * math.sqrt(T_yr), 2)
        if atm_iv_pct is not None else None
    )

    # 5% OTM Put IV minus 5% OTM Call IV (institutional crash-skew gauge; discard extreme stale-quote outliers >25pp)
    otm_p_iv = _iv_near(p_band, spot * 0.95, "put")
    otm_c_iv = _iv_near(c_band, spot * 1.05, "call")
    raw_skew = (
        round(otm_p_iv - otm_c_iv, 2)
        if (otm_p_iv is not None and otm_c_iv is not None) else None
    )
    iv_skew_pct = raw_skew if (raw_skew is not None and abs(raw_skew) <= 25.0) else None

    # Call Wall (highest Call OI at or above ~spot) & Put Wall (highest Put OI at or below ~spot)
    c_up = c_band[(c_band["strike"] >= spot * 0.99) & (c_band["openInterest"].fillna(0) > 0)]
    p_dn = p_band[(p_band["strike"] <= spot * 1.01) & (p_band["openInterest"].fillna(0) > 0)]
    call_wall = round(float(c_up.loc[c_up["openInterest"].idxmax(), "strike"]), 2) if not c_up.empty else None
    put_wall = round(float(p_dn.loc[p_dn["openInterest"].idxmax(), "strike"]), 2) if not p_dn.empty else None

    # Exact Max Pain strike (minimizes total option intrinsic value at expiry)
    strikes = sorted(set(c_band["strike"].dropna().tolist()) | set(p_band["strike"].dropna().tolist()))
    max_pain = None
    if strikes and (call_oi + put_oi) > 0:
        c_k = c_band["strike"].to_numpy(dtype=float)
        c_oi_arr = c_band["openInterest"].fillna(0).to_numpy(dtype=float)
        p_k = p_band["strike"].to_numpy(dtype=float)
        p_oi_arr = p_band["openInterest"].fillna(0).to_numpy(dtype=float)
        best_k = None
        best_pain = float("inf")
        for k_cand in strikes:
            pain = float(np.sum(np.maximum(0.0, k_cand - c_k) * c_oi_arr) + np.sum(np.maximum(0.0, p_k - k_cand) * p_oi_arr))
            if pain < best_pain:
                best_pain = pain
                best_k = k_cand
        if best_k is not None:
            max_pain = round(float(best_k), 2)

    # Classify institutional options structure regime
    if iv_skew_pct is not None and iv_skew_pct >= 5.0:
        regime = "ELEVATED_SKEW_WARN"
        regime_zh = f"看跌偏斜陡峭 (+{iv_skew_pct:.1f}%) · 机构抢购尾部保险"
    elif pcr_oi is not None and pcr_oi >= 1.25:
        regime = "INSTITUTIONAL_HEDGING"
        regime_zh = f"看跌未平仓偏高 (PCR {pcr_oi:.2f}) · 机构偏防御对冲"
    elif pcr_oi is not None and pcr_oi <= 0.65 and (iv_skew_pct is None or iv_skew_pct < 3.5):
        regime = "CALL_SQUEEZE_BULLISH"
        regime_zh = f"看涨期权主导 (PCR {pcr_oi:.2f}) · 多头动能/Gamma助推"
    elif atm_iv_pct is not None and atm_iv_pct >= 45.0:
        regime = "HIGH_IV_EVENT"
        regime_zh = f"隐含波动率高企 (IV {atm_iv_pct:.1f}%) · 警惕事件大幅跳空"
    else:
        regime = "NEUTRAL_PINNED"
        regime_zh = "期权结构均衡 · 关注 Call/Put Wall 区间牵引"

    wall_parts = []
    if put_wall is not None:
        wall_parts.append(f"Put Wall 支撑 ${put_wall:g}")
    if max_pain is not None:
        wall_parts.append(f"Max Pain ${max_pain:g}")
    if call_wall is not None:
        wall_parts.append(f"Call Wall 阻力 ${call_wall:g}")

    return {
        "ticker": ticker.upper(),
        "spot": round(spot, 2),
        "expiry": expiry,
        "dte": int(dte),
        "atm_iv_pct": atm_iv_pct,
        "implied_move_pct": implied_move_pct,
        "pcr_volume": pcr_vol,
        "pcr_oi": pcr_oi,
        "call_oi": int(call_oi),
        "put_oi": int(put_oi),
        "iv_skew_pct": iv_skew_pct,
        "call_wall": call_wall,
        "put_wall": put_wall,
        "max_pain": max_pain,
        "options_regime": regime,
        "signal_zh": f"{regime_zh}" + (f" · {' / '.join(wall_parts)}" if wall_parts else ""),
    }


def _collect_target_tickers(data_dir: Path, max_stocks: int = 12) -> List[str]:
    ordered: List[str] = []

    def _add(tk: str) -> None:
        t = str(tk or "").upper().strip()
        if t and t not in ordered and t.isalpha():
            ordered.append(t)

    for t in BENCHMARK_ETFS:
        _add(t)
    for t in SECTOR_ETFS:
        _add(t)

    # Open broker/ledger holdings
    for fname in ("broker_paper.json", "mom_stop12_5.json"):
        p = data_dir / fname
        if p.exists():
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                for pos in (d.get("positions") or []):
                    if isinstance(pos, dict):
                        _add(pos.get("symbol") or pos.get("ticker") or "")
            except Exception:
                pass

    # Top S&P 500 leaders
    ldr_p = data_dir / "sp500_leaders.json"
    added_stocks = 0
    if ldr_p.exists():
        try:
            ld = json.loads(ldr_p.read_text(encoding="utf-8"))
            pool = (ld.get("bear_resilient") or [])[:8] + (ld.get("x16_candidates") or [])[:8]
            for it in pool:
                if added_stocks >= max_stocks:
                    break
                tk = str((it or {}).get("ticker") or "").upper().strip()
                if tk and tk not in ordered:
                    _add(tk)
                    added_stocks += 1
        except Exception:
            pass

    return ordered


def _load_local_spots(repo: Path) -> Dict[str, float]:
    spots: Dict[str, float] = {}
    px_p = repo / "quant_factor_price.csv"
    if px_p.exists():
        try:
            df = pd.read_csv(px_p, usecols=["Date", "Ticker", "Close"])
            df["Ticker"] = df["Ticker"].astype(str).str.upper().str.strip()
            df["Close"] = pd.to_numeric(df["Close"], errors="coerce")
            spots.update(df.dropna().sort_values("Date").groupby("Ticker")["Close"].last().to_dict())
        except Exception:
            pass
    for fname in ("sector_rotation.json", "sp500_leaders.json"):
        p = repo / "dashboard" / "data" / fname
        if p.exists():
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                for lst_key in ("sectors", "bear_resilient", "x16_candidates"):
                    for it in (d.get(lst_key) or []):
                        if isinstance(it, dict) and it.get("ticker") and _safe_float(it.get("close")):
                            spots[str(it["ticker"]).upper()] = float(it["close"])
            except Exception:
                pass
    return spots


def _fetch_yf_chain(ticker: str, local_spot: Optional[float], today: date) -> Optional[Dict[str, Any]]:
    import yfinance as yf

    t = yf.Ticker(ticker)
    expiries = list(getattr(t, "options", None) or [])
    picked = _pick_expiry(expiries, today)
    if not picked:
        return None
    expiry, dte = picked

    spot = local_spot
    if spot is None or spot <= 0:
        try:
            fi = t.fast_info
            spot = _safe_float(fi.get("lastPrice") if isinstance(fi, dict) else getattr(fi, "last_price", None))
        except Exception:
            spot = None
    if spot is None or spot <= 0:
        try:
            h = t.history(period="5d")
            if h is not None and not h.empty:
                spot = _safe_float(h["Close"].iloc[-1])
        except Exception:
            spot = None
    if spot is None or spot <= 0:
        return None

    ch = t.option_chain(expiry)
    return compute_chain_metrics(ticker, float(spot), expiry, dte, ch.calls, ch.puts)


def build_options_intel(
    data_dir: Path = DATA_DIR,
    out_path: Optional[Path] = OUT_JSON,
    tickers: Optional[List[str]] = None,
    chain_fetcher: Optional[Callable[[str, Optional[float], date], Optional[Dict[str, Any]]]] = None,
    sleep_sec: float = 0.15,
    today: Optional[date] = None,
) -> Dict[str, Any]:
    """Fetch live options chains across benchmarks, 11 sectors & top leaders and save JSON."""
    ref_day = today or datetime.now(timezone.utc).date()
    tks = list(tickers) if tickers is not None else _collect_target_tickers(data_dir)
    spots = _load_local_spots(data_dir.parent.parent if data_dir.name == "data" else ROOT)
    fetcher = chain_fetcher or _fetch_yf_chain

    # Load previous snapshot to gracefully retain any ticker whose Yahoo request briefly timed out
    prev_map: Dict[str, Dict[str, Any]] = {}
    if out_path and out_path.exists():
        try:
            prev = json.loads(out_path.read_text(encoding="utf-8"))
            if isinstance(prev.get("tickers"), dict):
                prev_map = prev["tickers"]
        except Exception:
            prev_map = {}

    results: Dict[str, Dict[str, Any]] = {}
    live_ok = 0
    errors: List[str] = []

    for tk in tks:
        try:
            m = fetcher(tk, spots.get(tk), ref_day)
            if m:
                m["stale_cached"] = False
                results[tk] = m
                live_ok += 1
            elif tk in prev_map:
                cached = dict(prev_map[tk])
                cached["stale_cached"] = True
                results[tk] = cached
        except Exception as exc:
            errors.append(f"{tk}: {type(exc).__name__}")
            if tk in prev_map:
                cached = dict(prev_map[tk])
                cached["stale_cached"] = True
                results[tk] = cached
        if sleep_sec > 0 and chain_fetcher is None:
            time.sleep(sleep_sec)

    # Compute high-level market options pulse (SPY / QQQ + sector alerts)
    spy_m = results.get("SPY") or {}
    qqq_m = results.get("QQQ") or {}
    skew_alerts = [
        {"ticker": tk, "iv_skew_pct": v["iv_skew_pct"], "pcr_oi": v["pcr_oi"], "signal_zh": v["signal_zh"]}
        for tk, v in results.items()
        if v.get("options_regime") in ("ELEVATED_SKEW_WARN", "INSTITUTIONAL_HEDGING")
    ]
    skew_alerts.sort(key=lambda x: -(x.get("iv_skew_pct") or 0.0))

    call_leaders = [
        {"ticker": tk, "pcr_oi": v["pcr_oi"], "atm_iv_pct": v["atm_iv_pct"], "call_wall": v["call_wall"]}
        for tk, v in results.items()
        if v.get("options_regime") == "CALL_SQUEEZE_BULLISH"
    ]
    call_leaders.sort(key=lambda x: (x.get("pcr_oi") or 9.9))

    payload = {
        "schema": "options_intel.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "asof_date": ref_day.isoformat(),
        "read_only_signal": True,
        "opex": compute_opex_info(ref_day),
        "summary": {
            "tickers_requested": len(tks),
            "tickers_available": len(results),
            "live_fetched": live_ok,
            "spy_atm_iv_pct": spy_m.get("atm_iv_pct"),
            "spy_pcr_oi": spy_m.get("pcr_oi"),
            "spy_iv_skew_pct": spy_m.get("iv_skew_pct"),
            "spy_put_wall": spy_m.get("put_wall"),
            "spy_call_wall": spy_m.get("call_wall"),
            "spy_max_pain": spy_m.get("max_pain"),
            "qqq_atm_iv_pct": qqq_m.get("atm_iv_pct"),
            "qqq_pcr_oi": qqq_m.get("pcr_oi"),
            "hedging_warning_count": len(skew_alerts),
            "top_hedging_alerts": skew_alerts[:5],
            "top_call_squeeze": call_leaders[:5],
        },
        "tickers": results,
        "errors": errors[:10],
    }

    if out_path is not None and (live_ok > 0 or not out_path.exists()):
        _atomic_write(out_path, payload)
    return payload


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="$0 Live Options Structure & Positioning Radar")
    ap.add_argument("--max-stocks", type=int, default=12)
    ap.add_argument("--out", default=str(OUT_JSON))
    args = ap.parse_args(argv)
    tks = _collect_target_tickers(DATA_DIR, max_stocks=args.max_stocks)
    res = build_options_intel(data_dir=DATA_DIR, out_path=Path(args.out), tickers=tks)
    sm = res["summary"]
    print(
        f"[OK] options_intel.json: {sm['tickers_available']}/{sm['tickers_requested']} tickers "
        f"(live={sm['live_fetched']}) | SPY IV={sm['spy_atm_iv_pct']}% PCR={sm['spy_pcr_oi']} "
        f"Skew={sm['spy_iv_skew_pct']}% Walls={sm['spy_put_wall']}/{sm['spy_call_wall']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
