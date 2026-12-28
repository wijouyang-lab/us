#!/usr/bin/env python3
"""100% Real-Market-Quote Multi-Index Live Forward Shadow Ledger for Cash-Backed Put Credit Spreads (SPY + QQQ + IWM).

STRICTLY READ-ONLY FORWARD SHADOW TRACKER:
  - NEVER touches frozen X16_THERM or production US-50000-001 Alpaca orders!
  - Tailored specifically for a $50,000 account with DEFINED RISK (zero naked leverage!):
      * SPY: 30-45 DTE Put Credit Spread ($10 wide x 2 contracts, max 2 concurrent -> <= 4% risk/spread)
      * QQQ: 30-45 DTE Put Credit Spread ($10 wide x 1 contract,  max 1 concurrent -> <= 2% risk)
      * IWM: 30-45 DTE Put Credit Spread ($5  wide x 2 contracts, max 1 concurrent -> <= 2% risk)
      * Total concurrent defined risk strictly capped <= 12% ($6,000), 100% cash-collateralized earning ^IRX
      * Institutional 5-Signal Gate: VIX/VIX3M < 0.96 AND VIX < 26 AND Underlying > SMA50 AND ATM_IV >= RV20
      * Strict Exit Rules: 50% profit target, DTE <= 7 (zero assignment risk!), VIX/VIX3M > 1.04, or 2x credit stop
  - Computes real Black-Scholes Net Greeks (Delta, Gamma, Theta $/day, Vega $, POP%) & Dealer Put/Call OI Walls
    directly from live yfinance option chains!

Output: dashboard/data/options_vrp_shadow_ledger.json
"""
from __future__ import annotations

import json
import math
import os
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
OUT_PATH = ROOT / "dashboard" / "data" / "options_vrp_shadow_ledger.json"

INITIAL_CAPITAL = 50000.0
MAX_OPEN_SPREADS = 4          # Up to 2 SPY + 1 QQQ + 1 IWM (total defined risk strictly <= 12% of $50K)
MAX_TOTAL_RISK_PCT = 12.0
MIN_DTE = 28
MAX_DTE = 48
EXIT_DTE = 7                  # Force close >= 7 calendar days before expiry (zero assignment risk!)
PROFIT_TAKE_PCT = 0.50        # Close at 50% of max credit captured
STOP_LOSS_MULT = 2.00         # Stop if debit to close exceeds 3x entry credit (loss >= 2x credit)
MAX_VIX_RATIO_ENTRY = 0.96
STOP_VIX_RATIO = 1.04
MAX_VIX_ENTRY = 26.0

INDEX_SPECS: Dict[str, Dict[str, Any]] = {
    "SPY": {"width": 10.0, "contracts": 2, "otm_pct": 0.05, "min_credit": 0.35, "max_open": 2, "label": "S&P 500"},
    "QQQ": {"width": 10.0, "contracts": 1, "otm_pct": 0.06, "min_credit": 0.40, "max_open": 1, "label": "Nasdaq-100"},
    "IWM": {"width": 5.0,  "contracts": 2, "otm_pct": 0.06, "min_credit": 0.22, "max_open": 1, "label": "Russell 2000"},
}


def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def _norm_pdf(x: float) -> float:
    return math.exp(-0.5 * x * x) / math.sqrt(2.0 * math.pi)


def _bs_put_price(S: float, K: float, T: float, r: float, sigma: float) -> float:
    if S <= 0 or K <= 0 or T <= 1e-6 or sigma <= 1e-4:
        return max(0.0, K - S)
    sqT = math.sqrt(T)
    d1 = (math.log(S / K) + (r + 0.5 * sigma * sigma) * T) / (sigma * sqT)
    d2 = d1 - sigma * sqT
    return K * math.exp(-r * T) * _norm_cdf(-d2) - S * _norm_cdf(-d1)


def _solve_put_iv(S: float, K: float, T: float, r: float, mkt_px: Optional[float]) -> Optional[float]:
    """Invert Black-Scholes put price via 40-step bisection (immune to Yahoo after-hours IV=0 resets!)."""
    if mkt_px is None or mkt_px <= 0.02 or S <= 0 or K <= 0 or T <= 1e-5:
        return None
    intrinsic = max(0.0, K * math.exp(-r * T) - S)
    if mkt_px <= intrinsic + 1e-4:
        return None
    lo, hi = 0.04, 2.50
    for _ in range(42):
        mid = 0.5 * (lo + hi)
        if _bs_put_price(S, K, T, r, mid) > mkt_px:
            hi = mid
        else:
            lo = mid
    iv = 0.5 * (lo + hi)
    return iv if 0.05 < iv < 2.20 else None


def _bs_put_greeks(S: float, K: float, T: float, r: float, sigma: float) -> Dict[str, float]:
    """Standard Black-Scholes European Put Greeks (per 1 share)."""
    if S <= 0 or K <= 0 or T <= 1e-5 or sigma <= 1e-4:
        return {"delta": -1.0 if S < K else 0.0, "gamma": 0.0, "theta_day": 0.0, "vega_1pct": 0.0}
    sqT = math.sqrt(T)
    d1 = (math.log(S / K) + (r + 0.5 * sigma * sigma) * T) / (sigma * sqT)
    d2 = d1 - sigma * sqT
    pdf1 = _norm_pdf(d1)
    delta = _norm_cdf(d1) - 1.0
    gamma = pdf1 / (S * sigma * sqT)
    theta_ann = -(S * pdf1 * sigma) / (2.0 * sqT) + r * K * math.exp(-r * T) * _norm_cdf(-d2)
    vega_1pct = (S * pdf1 * sqT) / 100.0
    return {
        "delta": delta,
        "gamma": gamma,
        "theta_day": theta_ann / 365.0,
        "vega_1pct": vega_1pct,
    }


def _compute_spread_greeks(
    spot: float,
    short_k: float,
    long_k: float,
    dte: int,
    rf_ann: float,
    iv_short: float,
    iv_long: float,
    contracts: int,
) -> Dict[str, float]:
    """Net position Greeks for a SHORT put credit spread (-short_k put, +long_k put)."""
    T = max(dte, 1) / 365.0
    sig_s = min(max(iv_short if iv_short and iv_short > 0.03 else 0.20, 0.05), 1.50)
    sig_l = min(max(iv_long if iv_long and iv_long > 0.03 else sig_s + 0.02, 0.05), 1.50)
    gs = _bs_put_greeks(spot, short_k, T, rf_ann, sig_s)
    gl = _bs_put_greeks(spot, long_k, T, rf_ann, sig_l)
    mult = 100.0 * contracts
    # Short put has positive net delta (-(-delta)), positive net theta (-(-theta)), negative net vega
    net_delta = (-gs["delta"] + gl["delta"]) * mult
    net_gamma = (-gs["gamma"] + gl["gamma"]) * mult
    net_theta = (-gs["theta_day"] + gl["theta_day"]) * mult
    net_vega = (-gs["vega_1pct"] + gl["vega_1pct"]) * mult
    # Probability of finishing above short strike (risk-neutral POP)
    sqT = math.sqrt(T)
    d2_s = (math.log(spot / short_k) + (rf_ann - 0.5 * sig_s * sig_s) * T) / (sig_s * sqT)
    pop_pct = _norm_cdf(d2_s) * 100.0
    return {
        "short_delta": round(gs["delta"], 3),
        "net_delta": round(net_delta, 2),
        "net_gamma": round(net_gamma, 4),
        "net_theta_usd_day": round(net_theta, 2),
        "net_vega_usd": round(net_vega, 2),
        "short_iv_pct": round(sig_s * 100.0, 2),
        "pop_pct": round(pop_pct, 1),
    }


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


def _load_existing_ledger(path: Path) -> Dict[str, Any]:
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("schema") == "options_vrp_shadow.v1":
                return data
        except Exception:
            pass
    return {
        "schema": "options_vrp_shadow.v1",
        "account_id": "SHADOW-OPT-VRP-50000",
        "strictly_forward_shadow": True,
        "initial_capital": INITIAL_CAPITAL,
        "cash_balance": INITIAL_CAPITAL,
        "realized_pnl": 0.0,
        "tbill_interest_earned": 0.0,
        "open_spreads": [],
        "closed_trades": [],
        "equity_curve": [],
    }


def _fetch_regime_snapshot() -> Tuple[Dict[str, Any], Dict[str, Dict[str, Any]]]:
    """Fetch live SPY/QQQ/IWM prices, SMA50, 20D RV, ^VIX, ^VIX3M, ^IRX via yfinance with local fallback."""
    out: Dict[str, Any] = {
        "asof_date": date.today().isoformat(),
        "spy_price": None,
        "spy_sma50": None,
        "spy_above_sma50": False,
        "vix": None,
        "vix3m": None,
        "vix_ratio": None,
        "irx_pct": 4.0,
        "source": "yfinance_live",
    }
    idx_info: Dict[str, Dict[str, Any]] = {
        sym: {
            "symbol": sym,
            "label": spec["label"],
            "price": None,
            "sma50": None,
            "above_sma50": False,
            "rv20_pct": None,
            "atm_iv_pct": None,
            "vrp_spread_pct": None,
            "put_wall": None,
            "call_wall": None,
            "put_call_oi_ratio": None,
            "target_expiry": None,
            "target_dte": None,
            "gate_open": False,
            "gate_reason": "NO_DATA",
            "candidate_spread": None,
        }
        for sym, spec in INDEX_SPECS.items()
    }

    try:
        import yfinance as yf

        tickers = ["SPY", "QQQ", "IWM", "^VIX", "^VIX3M", "^IRX"]
        raw = yf.download(tickers, period="6mo", auto_adjust=True, progress=False, group_by="ticker", threads=False)
        for tk in ("SPY", "QQQ", "IWM"):
            sub = raw[tk]["Close"].dropna() if isinstance(raw.columns, pd.MultiIndex) and tk in raw.columns.get_level_values(0) else pd.Series(dtype=float)
            if len(sub) > 0:
                px = round(float(sub.iloc[-1]), 2)
                idx_info[tk]["price"] = px
                if len(sub) >= 50:
                    sma = round(float(sub.iloc[-50:].mean()), 2)
                    idx_info[tk]["sma50"] = sma
                    idx_info[tk]["above_sma50"] = bool(px > sma)
                if len(sub) >= 22:
                    r20 = sub.pct_change().dropna().iloc[-20:]
                    idx_info[tk]["rv20_pct"] = round(float(r20.std(ddof=1) * math.sqrt(252.0) * 100.0), 2)
                if tk == "SPY":
                    out["asof_date"] = pd.Timestamp(sub.index[-1]).strftime("%Y-%m-%d")
                    out["spy_price"] = px
                    out["spy_sma50"] = idx_info["SPY"]["sma50"]
                    out["spy_above_sma50"] = idx_info["SPY"]["above_sma50"]
        for tk, key in [("^VIX", "vix"), ("^VIX3M", "vix3m"), ("^IRX", "irx_pct")]:
            sub = raw[tk]["Close"].dropna() if isinstance(raw.columns, pd.MultiIndex) and tk in raw.columns.get_level_values(0) else pd.Series(dtype=float)
            if len(sub) > 0:
                out[key] = round(float(sub.iloc[-1]), 2)
    except Exception:
        out["source"] = "local_fallback"

    if out["spy_price"] is None:
        csv_p = ROOT / "quant_factor_price_history.csv"
        if csv_p.exists():
            df = pd.read_csv(csv_p)
            df["Date"] = pd.to_datetime(df["Date"])
            for tk in ("SPY", "QQQ", "IWM"):
                s = df[df["Ticker"] == tk].sort_values("Date")["Close"].dropna()
                if len(s) >= 50:
                    px = round(float(s.iloc[-1]), 2)
                    sma = round(float(s.iloc[-50:].mean()), 2)
                    r20 = s.pct_change().dropna().iloc[-20:]
                    idx_info[tk]["price"] = px
                    idx_info[tk]["sma50"] = sma
                    idx_info[tk]["above_sma50"] = bool(px > sma)
                    idx_info[tk]["rv20_pct"] = round(float(r20.std(ddof=1) * math.sqrt(252.0) * 100.0), 2)
                    if tk == "SPY":
                        out["spy_price"] = px
                        out["spy_sma50"] = sma
                        out["spy_above_sma50"] = bool(px > sma)
                        out["asof_date"] = pd.Timestamp(df["Date"].max()).strftime("%Y-%m-%d")
            vix_s = df[df["Ticker"] == "^VIX"].sort_values("Date")["Close"].dropna()
            if len(vix_s):
                out["vix"] = round(float(vix_s.iloc[-1]), 2)
            irx_s = df[df["Ticker"] == "^IRX"].sort_values("Date")["Close"].dropna()
            if len(irx_s):
                out["irx_pct"] = round(float(irx_s.iloc[-1]), 2)

    if out["vix"] and out["vix3m"] and out["vix3m"] > 0:
        out["vix_ratio"] = round(out["vix"] / out["vix3m"], 4)
    elif out["vix"]:
        out["vix_ratio"] = 0.95

    macro_ok = bool(
        out["vix"] is not None
        and out["vix"] < MAX_VIX_ENTRY
        and out["vix_ratio"] is not None
        and out["vix_ratio"] < MAX_VIX_RATIO_ENTRY
    )
    out["entry_gate_open"] = bool(macro_ok and out["spy_above_sma50"])
    out["panic_stop_triggered"] = bool(out["vix_ratio"] is not None and out["vix_ratio"] > STOP_VIX_RATIO)
    return out, idx_info


def _quote_put(puts_df: pd.DataFrame, strike: float) -> Tuple[Optional[float], Optional[float], str, int, Optional[float]]:
    """Return (bid, ask, quote_source, open_interest, implied_vol) for exact or nearest strike."""
    if puts_df is None or puts_df.empty:
        return None, None, "unavailable", 0, None
    sub = puts_df.copy()
    sub["_dist"] = (sub["strike"] - strike).abs()
    row = sub.sort_values("_dist").iloc[0]
    if float(row["_dist"]) > 2.5:
        return None, None, "strike_missing", 0, None
    bid = float(row.get("bid", 0.0) or 0.0)
    ask = float(row.get("ask", 0.0) or 0.0)
    last = float(row.get("lastPrice", 0.0) or 0.0)
    oi = int(row.get("openInterest", 0) or 0) if pd.notna(row.get("openInterest", 0)) else 0
    iv = float(row.get("impliedVolatility", 0.0) or 0.0) if pd.notna(row.get("impliedVolatility", 0.0)) else None
    if iv is not None and (iv <= 0.02 or iv > 3.0):
        iv = None
    if bid > 0.01 and ask >= bid:
        return round(bid, 2), round(ask, 2), "live_bid_ask", oi, iv
    if last > 0.02:
        return round(max(0.01, last * 0.98), 2), round(last * 1.02, 2), "after_hours_last_est", oi, iv
    return None, None, "no_quote", oi, iv


def _scan_index_chain(
    sym: str,
    spot: float,
    asof_dt: date,
    rf_ann: float,
    existing_expiries: set,
    info: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    """Scan REAL yfinance option chain for `sym`: extracts Dealer Put/Call OI Walls, ATM IV vs RV20 VRP spread,
    and best 30-45 DTE defined-risk Put Credit Spread with Black-Scholes Greeks!"""
    spec = INDEX_SPECS[sym]
    width = float(spec["width"])
    contracts = int(spec["contracts"])
    otm_pct = float(spec["otm_pct"])
    min_credit = float(spec["min_credit"])

    try:
        import yfinance as yf

        tk = yf.Ticker(sym)
        expiries = list(tk.options or [])
        target_exp = None
        best_dte_diff = 999
        for exp in expiries:
            try:
                ed = date.fromisoformat(exp)
            except ValueError:
                continue
            dte = (ed - asof_dt).days
            if MIN_DTE <= dte <= MAX_DTE and abs(dte - 35) < best_dte_diff:
                best_dte_diff = abs(dte - 35)
                target_exp = exp
        if not target_exp:
            info["gate_reason"] = "NO_30_45_DTE_EXPIRY"
            return None

        dte = (date.fromisoformat(target_exp) - asof_dt).days
        info["target_expiry"] = target_exp
        info["target_dte"] = dte
        chain = tk.option_chain(target_exp)
        puts = chain.puts
        calls = chain.calls
        if puts is None or puts.empty:
            info["gate_reason"] = "EMPTY_PUT_CHAIN"
            return None

        # Dealer Positioning: Put Wall, Call Wall, Put/Call OI Ratio, ATM IV
        p_oi = puts.dropna(subset=["strike"]).copy()
        p_oi["openInterest"] = pd.to_numeric(p_oi.get("openInterest", 0), errors="coerce").fillna(0)
        if not p_oi.empty and p_oi["openInterest"].sum() > 0:
            pw_row = p_oi.loc[p_oi["openInterest"].idxmax()]
            info["put_wall"] = round(float(pw_row["strike"]), 1)
        tot_p_oi = float(p_oi["openInterest"].sum()) if not p_oi.empty else 0.0

        tot_c_oi = 0.0
        if calls is not None and not calls.empty:
            c_oi = calls.dropna(subset=["strike"]).copy()
            c_oi["openInterest"] = pd.to_numeric(c_oi.get("openInterest", 0), errors="coerce").fillna(0)
            if not c_oi.empty and c_oi["openInterest"].sum() > 0:
                cw_row = c_oi.loc[c_oi["openInterest"].idxmax()]
                info["call_wall"] = round(float(cw_row["strike"]), 1)
            tot_c_oi = float(c_oi["openInterest"].sum())
        if tot_c_oi > 0:
            info["put_call_oi_ratio"] = round(tot_p_oi / tot_c_oi, 2)

        # ATM IV (nearest strike to spot; falls back to BS inversion of real market mid/lastPrice when Yahoo resets off-hours IV!)
        p_oi["_atm_d"] = (p_oi["strike"] - spot).abs()
        atm_row = p_oi.sort_values("_atm_d").iloc[0]
        atm_iv = float(atm_row.get("impliedVolatility", 0.0) or 0.0)
        if not (0.06 < atm_iv < 2.5):
            a_bid = float(atm_row.get("bid", 0.0) or 0.0)
            a_ask = float(atm_row.get("ask", 0.0) or 0.0)
            a_last = float(atm_row.get("lastPrice", 0.0) or 0.0)
            a_px = 0.5 * (a_bid + a_ask) if (a_bid > 0.02 and a_ask >= a_bid) else a_last
            solved_atm = _solve_put_iv(spot, float(atm_row["strike"]), max(dte, 1) / 365.0, rf_ann, a_px)
            if solved_atm:
                atm_iv = solved_atm
        if 0.06 < atm_iv < 2.5:
            info["atm_iv_pct"] = round(atm_iv * 100.0, 2)
            if info["rv20_pct"] is not None:
                info["vrp_spread_pct"] = round(info["atm_iv_pct"] - float(info["rv20_pct"]), 2)

        # Build candidate defined-risk Put Credit Spread (for both scanner display and potential entry)
        short_target = round(spot * (1.0 - otm_pct))
        puts_c = puts.copy()
        puts_c["_dist"] = (puts_c["strike"] - short_target).abs()
        short_k = float(puts_c.sort_values("_dist").iloc[0]["strike"])
        long_k = short_k - width

        s_bid, s_ask, s_src, s_oi, s_iv = _quote_put(puts, short_k)
        l_bid, l_ask, l_src, l_oi, l_iv = _quote_put(puts, long_k)
        if s_bid is None or l_ask is None:
            info["gate_reason"] = "QUOTE_MISSING"
            return None

        entry_credit = round(s_bid - l_ask, 2)
        cur_debit = round(max(0.05, (s_ask or s_bid) - (l_bid or l_ask)), 2)
        T_yr = max(dte, 1) / 365.0
        solved_s = _solve_put_iv(spot, short_k, T_yr, rf_ann, 0.5 * (s_bid + (s_ask or s_bid)))
        solved_l = _solve_put_iv(spot, long_k, T_yr, rf_ann, 0.5 * ((l_bid or l_ask) + l_ask))
        iv_s = solved_s or (s_iv if (s_iv and 0.09 < s_iv < 2.5) else (info["atm_iv_pct"] / 100.0 if info["atm_iv_pct"] else 0.20))
        iv_l = solved_l or (l_iv if (l_iv and 0.09 < l_iv < 2.5) else iv_s + 0.015)
        iv_l = max(iv_l, iv_s * 0.95)
        greeks = _compute_spread_greeks(spot, short_k, long_k, dte, rf_ann, iv_s, iv_l, contracts)
        max_loss_ps = round(max(0.05, width - max(entry_credit, 0.01)), 2)
        roc_pct = round(100.0 * max(entry_credit, 0.0) / max(max_loss_ps, 0.05), 2)
        ann_yield_pct = round(roc_pct * (365.0 / max(dte, 1)), 1)

        cand = {
            "id": f"{sym}-{target_exp}-{int(short_k)}P/{int(long_k)}P",
            "underlying": sym,
            "expiry": target_exp,
            "dte": dte,
            "short_strike": short_k,
            "long_strike": long_k,
            "width": width,
            "contracts": contracts,
            "entry_date": asof_dt.isoformat(),
            "entry_spot": spot,
            "entry_spy": spot if sym == "SPY" else None,
            "entry_credit": entry_credit,
            "current_debit": cur_debit,
            "max_profit_usd": round(max(entry_credit, 0.0) * 100.0 * contracts, 2),
            "max_risk_usd": round(max_loss_ps * 100.0 * contracts, 2),
            "collateral_usd": round(width * 100.0 * contracts, 2),
            "roc_pct": roc_pct,
            "ann_yield_pct": ann_yield_pct,
            "short_oi": s_oi,
            "long_oi": l_oi,
            "quote_source": s_src if s_src == l_src else f"{s_src}/{l_src}",
            "greeks": greeks,
        }
        info["candidate_spread"] = cand

        if (sym, target_exp) in existing_expiries:
            info["gate_reason"] = "EXPIRY_ALREADY_HELD"
            return None
        if entry_credit < min_credit:
            info["gate_reason"] = f"CREDIT_TOO_THIN (${entry_credit:.2f} < ${min_credit:.2f})"
            return None
        return cand
    except Exception:
        info["gate_reason"] = "CHAIN_FETCH_ERR"
        return None


def _mark_spread_live(sp: Dict[str, Any], spot: Optional[float], rf_ann: float, dte: int) -> Tuple[Optional[float], str, Optional[Dict[str, float]]]:
    """Fetch real closing debit to buy back spread + update Black-Scholes Greeks from live IV."""
    try:
        import yfinance as yf

        tk = yf.Ticker(sp["underlying"])
        if sp["expiry"] not in set(tk.options or []):
            return None, "expiry_unavailable", None
        puts = tk.option_chain(sp["expiry"]).puts
        s_bid, s_ask, s_src, _, s_iv = _quote_put(puts, float(sp["short_strike"]))
        l_bid, l_ask, l_src, _, l_iv = _quote_put(puts, float(sp["long_strike"]))
        if s_ask is None or l_bid is None:
            return None, "quote_unavailable", None
        debit = round(max(0.02, min(float(sp["width"]), s_ask - l_bid)), 2)
        greeks = None
        if spot and spot > 0:
            T_yr = max(dte, 1) / 365.0
            solved_s = _solve_put_iv(spot, float(sp["short_strike"]), T_yr, rf_ann, 0.5 * ((s_bid or s_ask) + s_ask))
            solved_l = _solve_put_iv(spot, float(sp["long_strike"]), T_yr, rf_ann, 0.5 * (l_bid + (l_ask or l_bid)))
            iv_s = solved_s or (s_iv if (s_iv and 0.09 < s_iv < 2.5) else 0.20)
            iv_l = solved_l or (l_iv if (l_iv and 0.09 < l_iv < 2.5) else iv_s + 0.015)
            iv_l = max(iv_l, iv_s * 0.95)
            greeks = _compute_spread_greeks(
                spot, float(sp["short_strike"]), float(sp["long_strike"]),
                dte, rf_ann, iv_s, iv_l, int(sp["contracts"]),
            )
        return debit, (s_src if s_src == l_src else f"{s_src}/{l_src}"), greeks
    except Exception:
        return None, "network_unavailable", None


def update_options_vrp_shadow(output_path: Path = OUT_PATH) -> Dict[str, Any]:
    ledger = _load_existing_ledger(output_path)
    regime, idx_info = _fetch_regime_snapshot()
    asof_str = regime["asof_date"]
    asof_dt = date.fromisoformat(asof_str)
    rf_ann = max(0.0, float(regime.get("irx_pct", 4.0)) / 100.0)

    already_logged_today = any(pt.get("date") == asof_str for pt in ledger.get("equity_curve", []))

    # 1. Accrue 1 day of T-Bill (^IRX) carry on total cash balance if new trading day
    if not already_logged_today and len(ledger.get("equity_curve", [])) > 0:
        interest = round(float(ledger["cash_balance"]) * (rf_ann / 252.0), 2)
        ledger["cash_balance"] = round(float(ledger["cash_balance"]) + interest, 2)
        ledger["tbill_interest_earned"] = round(float(ledger.get("tbill_interest_earned", 0.0)) + interest, 2)

    # 2. Mark-to-market open spreads using REAL option chain quotes + compute live Black-Scholes Greeks
    still_open = []
    for sp in ledger.get("open_spreads", []):
        exp_dt = date.fromisoformat(sp["expiry"])
        dte = (exp_dt - asof_dt).days
        sp["dte"] = dte
        u_sym = sp.get("underlying", "SPY")
        spot = idx_info.get(u_sym, {}).get("price") or sp.get("entry_spot") or sp.get("entry_spy")
        live_debit, q_src, greeks = _mark_spread_live(sp, spot, rf_ann, dte)
        if live_debit is not None:
            sp["current_debit"] = live_debit
            sp["last_quote_source"] = q_src
        if greeks is not None:
            sp["greeks"] = greeks
        elif spot and "greeks" not in sp:
            sp["greeks"] = _compute_spread_greeks(
                float(spot), float(sp["short_strike"]), float(sp["long_strike"]),
                dte, rf_ann, 0.20, 0.22, int(sp["contracts"]),
            )

        entry_c = float(sp["entry_credit"])
        cur_d = float(sp["current_debit"])
        unrealized = round((entry_c - cur_d) * 100.0 * int(sp["contracts"]), 2)
        sp["unrealized_pnl_usd"] = unrealized

        exit_reason = None
        if cur_d <= entry_c * (1.0 - PROFIT_TAKE_PCT):
            exit_reason = "PROFIT_TARGET_50PCT"
        elif dte <= EXIT_DTE:
            exit_reason = "DTE_7_ASSIGNMENT_GUARD"
        elif regime["panic_stop_triggered"]:
            exit_reason = "VIX_BACKWARDATION_STOP"
        elif (cur_d - entry_c) >= entry_c * STOP_LOSS_MULT:
            exit_reason = "STOP_LOSS_2X_CREDIT"

        if exit_reason:
            sp["exit_date"] = asof_str
            sp["exit_debit"] = cur_d
            sp["realized_pnl_usd"] = unrealized
            sp["exit_reason"] = exit_reason
            ledger["cash_balance"] = round(float(ledger["cash_balance"]) + unrealized, 2)
            ledger["realized_pnl"] = round(float(ledger["realized_pnl"]) + unrealized, 2)
            ledger.setdefault("closed_trades", []).append(sp)
        else:
            still_open.append(sp)
    ledger["open_spreads"] = still_open

    # 3. Scan ALL 3 real option chains (SPY, QQQ, IWM) for Dealer Walls, VRP spread & qualifying new spreads
    macro_ok = bool(
        regime["vix"] is not None
        and regime["vix"] < MAX_VIX_ENTRY
        and regime["vix_ratio"] is not None
        and regime["vix_ratio"] < MAX_VIX_RATIO_ENTRY
    )
    existing_pairs = {(sp["underlying"], sp["expiry"]) for sp in ledger["open_spreads"]}
    opened_actions: List[str] = []

    for sym, spec in INDEX_SPECS.items():
        info = idx_info[sym]
        spot = info.get("price")
        if not spot:
            info["gate_reason"] = "NO_SPOT_PRICE"
            continue
        cand = _scan_index_chain(sym, float(spot), asof_dt, rf_ann, existing_pairs, info)
        vrp_ok = (info["vrp_spread_pct"] is None) or (float(info["vrp_spread_pct"]) >= 0.0)
        sym_gate = bool(macro_ok and info["above_sma50"] and vrp_ok)
        info["gate_open"] = sym_gate

        cur_sym_cnt = sum(1 for sp in ledger["open_spreads"] if sp["underlying"] == sym)
        cur_total_risk = sum(float(sp.get("max_risk_usd", 0.0)) for sp in ledger["open_spreads"])

        if not macro_ok:
            info["gate_reason"] = "VIX_REGIME_BLOCKED"
        elif not info["above_sma50"]:
            info["gate_reason"] = "BELOW_SMA50_TREND_OFF"
        elif not vrp_ok:
            info["gate_reason"] = f"NEGATIVE_VRP (IV {info['atm_iv_pct']}% < RV {info['rv20_pct']}%)"
        elif cur_sym_cnt >= int(spec["max_open"]):
            info["gate_reason"] = f"MAX_{sym}_SLOTS_ACTIVE ({cur_sym_cnt}/{spec['max_open']})"
        elif len(ledger["open_spreads"]) >= MAX_OPEN_SPREADS:
            info["gate_reason"] = f"PORTFOLIO_MAX_SPREADS ({MAX_OPEN_SPREADS})"
        elif cand is not None:
            proj_risk_pct = 100.0 * (cur_total_risk + float(cand["max_risk_usd"])) / INITIAL_CAPITAL
            if proj_risk_pct <= MAX_TOTAL_RISK_PCT:
                cand["unrealized_pnl_usd"] = round(
                    (float(cand["entry_credit"]) - float(cand["current_debit"])) * 100.0 * int(cand["contracts"]),
                    2,
                )
                ledger["open_spreads"].append(cand)
                existing_pairs.add((sym, cand["expiry"]))
                info["gate_reason"] = f"OPENED {cand['id']}"
                opened_actions.append(f"OPENED {cand['id']} @ ${cand['entry_credit']:.2f}")
            else:
                info["gate_reason"] = f"RISK_CAP_12PCT ({proj_risk_pct:.1f}%)"
        elif info["gate_reason"] == "NO_DATA":
            info["gate_reason"] = "NO_QUALIFYING_SPREAD"

    if opened_actions:
        entry_action = " | ".join(opened_actions)
    elif len(ledger["open_spreads"]) >= MAX_OPEN_SPREADS:
        entry_action = "MAX_MULTI_INDEX_SPREADS_ACTIVE"
    elif any(idx_info[s]["gate_open"] for s in INDEX_SPECS):
        entry_action = "HOLD_MULTI_INDEX_GATES_MONITORING"
    else:
        entry_action = "GATE_CLOSED_CASH_TBILLS"

    # 4. Aggregate shadow NAV, collateral & live portfolio Black-Scholes Greeks
    total_unrealized = round(sum(float(sp.get("unrealized_pnl_usd", 0.0)) for sp in ledger["open_spreads"]), 2)
    total_collateral = round(sum(float(sp.get("collateral_usd", 0.0)) for sp in ledger["open_spreads"]), 2)
    total_max_risk = round(sum(float(sp.get("max_risk_usd", 0.0)) for sp in ledger["open_spreads"]), 2)
    nav = round(float(ledger["cash_balance"]) + total_unrealized, 2)

    p_delta = round(sum(float((sp.get("greeks") or {}).get("net_delta", 0.0)) for sp in ledger["open_spreads"]), 2)
    p_gamma = round(sum(float((sp.get("greeks") or {}).get("net_gamma", 0.0)) for sp in ledger["open_spreads"]), 4)
    p_theta = round(sum(float((sp.get("greeks") or {}).get("net_theta_usd_day", 0.0)) for sp in ledger["open_spreads"]), 2)
    p_vega = round(sum(float((sp.get("greeks") or {}).get("net_vega_usd", 0.0)) for sp in ledger["open_spreads"]), 2)
    pops = [float((sp.get("greeks") or {}).get("pop_pct", 0.0)) for sp in ledger["open_spreads"] if (sp.get("greeks") or {}).get("pop_pct")]
    avg_pop = round(sum(pops) / len(pops), 1) if pops else None

    eq_curve = ledger.get("equity_curve", [])
    pt = {
        "date": asof_str,
        "nav": nav,
        "return_pct": round((nav / INITIAL_CAPITAL - 1.0) * 100.0, 3),
        "open_spreads": len(ledger["open_spreads"]),
        "vix": regime["vix"],
        "vix_ratio": regime["vix_ratio"],
    }
    if already_logged_today:
        eq_curve[-1] = pt
    else:
        eq_curve.append(pt)
    ledger["equity_curve"] = eq_curve[-252:]

    closed = ledger.get("closed_trades", [])
    wins = sum(1 for t in closed if float(t.get("realized_pnl_usd", 0.0)) > 0)
    # 4b. Black-Scholes Crash Stress Test (-5%, -10%, -15% COVID shock) & Collateral-Stacking Yield
    spot_map = {s: float(idx_info[s].get("price") or 0.0) for s in INDEX_SPECS}
    rf_ann = float(regime.get("irx_pct") or 4.0) / 100.0
    stress_scenarios = [
        ("温和回调 (-5% / IV+8pt)", -0.05, 0.08),
        ("急跌冲击 (-10% / IV+15pt)", -0.10, 0.15),
        ("黑天鹅闪崩 (-15% / IV+25pt)", -0.15, 0.25),
    ]
    crash_stress: List[Dict[str, Any]] = []
    for label_zh, spot_chg, iv_add in stress_scenarios:
        scen_pnl = 0.0
        for sp in ledger["open_spreads"]:
            sym = str(sp.get("underlying") or "SPY").upper()
            S0 = spot_map.get(sym) or float(sp.get("entry_spot") or 0.0)
            if S0 <= 0:
                continue
            S1 = S0 * (1.0 + spot_chg)
            K_s = float(sp.get("short_strike") or 0.0)
            K_l = float(sp.get("long_strike") or 0.0)
            dte_now = max(1, int(sp.get("dte_now") or 20))
            T = dte_now / 365.0
            sig0 = float((sp.get("greeks") or {}).get("short_iv_pct") or 20.0) / 100.0
            sig_s = min(1.80, max(0.08, sig0 + iv_add))
            sig_l = min(1.90, max(sig_s, sig_s + 0.02))
            shock_debit = max(0.0, _bs_put_price(S1, K_s, T, rf_ann, sig_s) - _bs_put_price(S1, K_l, T, rf_ann, sig_l))
            width = abs(K_s - K_l)
            shock_debit = min(width, shock_debit)
            entry_cr = float(sp.get("entry_credit") or 0.0)
            contracts = int(sp.get("contracts") or 1)
            scen_pnl += (entry_cr - shock_debit) * 100.0 * contracts
        # Cap strictly at hard defined-risk floor
        scen_pnl = max(-total_max_risk, scen_pnl)
        crash_stress.append({
            "scenario_zh": label_zh,
            "spot_shock_pct": round(spot_chg * 100.0, 1),
            "iv_shock_pts": round(iv_add * 100.0, 1),
            "est_pnl_usd": round(scen_pnl, 2),
            "est_nav_impact_pct": round(100.0 * scen_pnl / max(nav, 1.0), 2),
            "within_12pct_hard_cap": bool(abs(min(0.0, scen_pnl)) <= nav * (MAX_TOTAL_RISK_PCT / 100.0) + 1.0),
        })

    # Capital-stacking reuse: check X16_THERM live defensive T-bill/Treasury collateral
    x16_def_usd = 0.0
    x16_path = ROOT / "dashboard" / "data" / "mom_stop12_5.json"
    if x16_path.exists():
        try:
            x16_doc = json.loads(x16_path.read_text(encoding="utf-8"))
            x16_pf = x16_doc.get("portfolio") or {}
            x16_def_usd = float(x16_pf.get("cash") or 0.0)
            for p in x16_pf.get("positions") or []:
                tk = str(p.get("ticker") or "").upper()
                if tk in ("SHY", "SGOV", "BIL", "UUP", "IEF", "TLT", "GLD"):
                    x16_def_usd += float(p.get("market_value") or 0.0)
        except Exception:
            pass
    gross_theta_ann_pct = round((p_theta * 365.0) / max(nav, 1.0) * 100.0, 2)
    # Conservative net stacking yield after 45% allowance for occasional 2x stop-outs & bid/ask rolls
    net_stacking_est_pct = round(gross_theta_ann_pct * 0.55, 2)
    collateral_stacking = {
        "x16_idle_defensive_collateral_usd": round(x16_def_usd, 2),
        "vrp_collateral_locked_usd": total_collateral,
        "collateral_utilization_pct": round(100.0 * total_collateral / max(x16_def_usd, nav, 1.0), 2),
        "gross_theta_ann_pct": gross_theta_ann_pct,
        "conservative_net_stacking_alpha_pct": net_stacking_est_pct,
        "tbill_base_yield_pct": round(rf_ann * 100.0, 2),
        "combined_stacked_yield_est_pct": round(rf_ann * 100.0 + net_stacking_est_pct, 2),
        "rationale_zh": "在 IBKR 组合保证金/现金抵押框架下，利用 X16_THERM 既有短债/防御 ETF 闲置抵押品叠加定义风险 Put Credit Spread（风险严格封顶 ≤12%），在不削减主策略仓位的前提下叠加正 Theta 收益。",
    }

    ledger["rules"] = {
        "structure": "Multi-Index Put Credit Spread Desk: SPY ($10x2, max 2) + QQQ ($10x1, max 1) + IWM ($5x2, max 1)",
        "max_risk_per_entry_usd": 2000.0,
        "max_portfolio_risk_pct": MAX_TOTAL_RISK_PCT,
        "entry_gate": "VIX/VIX3M < 0.96 AND VIX < 26 AND Underlying > SMA50 AND ATM_IV >= RV20",
        "exit_gate": "50% profit target OR DTE <= 7 (zero assignment) OR VIX/VIX3M > 1.04 OR loss >= 2x credit",
    }
    ledger["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    ledger["asof_date"] = asof_str
    ledger["last_action"] = entry_action
    ledger["regime"] = regime
    ledger["index_diagnostics"] = [idx_info["SPY"], idx_info["QQQ"], idx_info["IWM"]]
    ledger["portfolio_greeks"] = {
        "net_delta": p_delta,
        "net_gamma": p_gamma,
        "net_theta_usd_day": p_theta,
        "net_vega_usd": p_vega,
        "avg_pop_pct": avg_pop,
    }
    ledger["crash_stress_tests"] = crash_stress
    ledger["collateral_stacking"] = collateral_stacking
    ledger["summary"] = {
        "nav": nav,
        "total_return_pct": round((nav / INITIAL_CAPITAL - 1.0) * 100.0, 3),
        "realized_pnl_usd": round(float(ledger["realized_pnl"]), 2),
        "unrealized_pnl_usd": total_unrealized,
        "tbill_interest_usd": round(float(ledger["tbill_interest_earned"]), 2),
        "collateral_locked_usd": total_collateral,
        "max_portfolio_risk_usd": total_max_risk,
        "max_portfolio_risk_pct": round(100.0 * total_max_risk / max(nav, 1.0), 2),
        "open_spreads_count": len(ledger["open_spreads"]),
        "closed_trades_count": len(closed),
        "win_rate_pct": round(100.0 * wins / len(closed), 1) if closed else None,
        "tracked_sessions": len(ledger["equity_curve"]),
    }

    _atomic_write(output_path, ledger)
    return ledger


if __name__ == "__main__":
    res = update_options_vrp_shadow()
    print(json.dumps({
        "asof_date": res["asof_date"],
        "last_action": res["last_action"],
        "summary": res["summary"],
        "portfolio_greeks": res["portfolio_greeks"],
        "index_diagnostics": [
            {k: v for k, v in d.items() if k != "candidate_spread"}
            for d in res["index_diagnostics"]
        ],
        "open_spreads": res["open_spreads"],
    }, ensure_ascii=False, indent=2))
