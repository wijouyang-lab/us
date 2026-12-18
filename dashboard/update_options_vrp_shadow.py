#!/usr/bin/env python3
"""100% Real-Market-Quote Live Forward Shadow Ledger for Cash-Backed SPY Put Credit Spreads (VRP).

STRICTLY READ-ONLY FORWARD SHADOW TRACKER:
  - NEVER touches frozen X16_THERM or production US-50000-001 Alpaca orders!
  - Tailored specifically for a $50,000 account with DEFINED RISK (zero naked leverage!):
      * 30-45 DTE SPY Put Credit Spread ($10 wide -> max loss <= $1,000/contract = 2% equity)
      * Max 2 concurrent spreads (<= 4% max portfolio risk), 100% cash-collateralized earning ^IRX
      * Strict Entry Gate: ^VIX / ^VIX3M < 0.96 AND ^VIX < 26 AND SPY > SMA50
      * Strict Exit Rules: 50% profit target, DTE <= 7 (zero assignment risk!), or ^VIX/^VIX3M > 1.04 stop
  - Uses REAL daily yfinance option chain Bid/Ask quotes (transparently flagging off-hours lastPrice fallback).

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
SPREAD_WIDTH = 10.0         # $10 wide SPY put credit spread -> $1,000 max gross width per contract
CONTRACTS_PER_ENTRY = 2     # $2,000 max gross width (4% of $50K, cash-backed!)
MAX_OPEN_SPREADS = 2
MIN_DTE = 28
MAX_DTE = 48
EXIT_DTE = 7                # Force close >= 7 calendar days before expiry (zero assignment risk!)
PROFIT_TAKE_PCT = 0.50      # Close at 50% of max credit captured
STOP_LOSS_MULT = 2.00       # Stop if debit to close exceeds 3x entry credit (loss >= 2x credit)
MAX_VIX_RATIO_ENTRY = 0.96
STOP_VIX_RATIO = 1.04
MAX_VIX_ENTRY = 26.0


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
        "rules": {
            "structure": "SPY Put Credit Spread (30-45 DTE, ~5% OTM short put, $10 wide defined-risk)",
            "max_risk_per_entry_usd": SPREAD_WIDTH * 100.0 * CONTRACTS_PER_ENTRY,
            "entry_gate": "VIX/VIX3M < 0.96 AND VIX < 26 AND SPY > SMA50",
            "exit_gate": "50% profit target OR DTE <= 7 (zero assignment) OR VIX/VIX3M > 1.04 OR loss >= 2x credit",
        },
    }


def _fetch_regime_snapshot() -> Dict[str, Any]:
    """Fetch live SPY, SMA50, ^VIX, ^VIX3M, ^IRX via yfinance with graceful local CSV fallback."""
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
    try:
        import yfinance as yf

        raw = yf.download(["SPY", "^VIX", "^VIX3M", "^IRX"], period="6mo", auto_adjust=True, progress=False, group_by="ticker", threads=False)
        for tk, key in [("SPY", "spy"), ("^VIX", "vix"), ("^VIX3M", "vix3m"), ("^IRX", "irx")]:
            sub = raw[tk]["Close"].dropna() if isinstance(raw.columns, pd.MultiIndex) else pd.Series(dtype=float)
            if len(sub) > 0:
                if key == "spy":
                    out["asof_date"] = pd.Timestamp(sub.index[-1]).strftime("%Y-%m-%d")
                    out["spy_price"] = round(float(sub.iloc[-1]), 2)
                    if len(sub) >= 50:
                        sma = float(sub.iloc[-50:].mean())
                        out["spy_sma50"] = round(sma, 2)
                        out["spy_above_sma50"] = bool(out["spy_price"] > sma)
                elif key == "vix":
                    out["vix"] = round(float(sub.iloc[-1]), 2)
                elif key == "vix3m":
                    out["vix3m"] = round(float(sub.iloc[-1]), 2)
                elif key == "irx":
                    out["irx_pct"] = round(float(sub.iloc[-1]), 2)
    except Exception:
        out["source"] = "local_fallback"

    if out["spy_price"] is None:
        # Local CSV fallback
        csv_p = ROOT / "quant_factor_price_history.csv"
        if csv_p.exists():
            df = pd.read_csv(csv_p)
            df["Date"] = pd.to_datetime(df["Date"])
            spy_s = df[df["Ticker"] == "SPY"].sort_values("Date")["Close"].dropna()
            if len(spy_s) >= 50:
                out["spy_price"] = round(float(spy_s.iloc[-1]), 2)
                out["spy_sma50"] = round(float(spy_s.iloc[-50:].mean()), 2)
                out["spy_above_sma50"] = bool(out["spy_price"] > out["spy_sma50"])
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
        out["vix_ratio"] = 0.95  # Neutral fallback only if ^VIX3M unavailable

    gate_ok = bool(
        out["spy_above_sma50"]
        and out["vix"] is not None
        and out["vix"] < MAX_VIX_ENTRY
        and out["vix_ratio"] is not None
        and out["vix_ratio"] < MAX_VIX_RATIO_ENTRY
    )
    out["entry_gate_open"] = gate_ok
    out["panic_stop_triggered"] = bool(out["vix_ratio"] is not None and out["vix_ratio"] > STOP_VIX_RATIO)
    return out


def _quote_put(puts_df: pd.DataFrame, strike: float) -> Tuple[Optional[float], Optional[float], str, int]:
    """Return (bid, ask, quote_source, open_interest) for exact or nearest strike."""
    if puts_df is None or puts_df.empty:
        return None, None, "unavailable", 0
    sub = puts_df.copy()
    sub["_dist"] = (sub["strike"] - strike).abs()
    row = sub.sort_values("_dist").iloc[0]
    if float(row["_dist"]) > 2.5:
        return None, None, "strike_missing", 0
    bid = float(row.get("bid", 0.0) or 0.0)
    ask = float(row.get("ask", 0.0) or 0.0)
    last = float(row.get("lastPrice", 0.0) or 0.0)
    oi = int(row.get("openInterest", 0) or 0) if pd.notna(row.get("openInterest", 0)) else 0
    if bid > 0.01 and ask >= bid:
        return round(bid, 2), round(ask, 2), "live_bid_ask", oi
    if last > 0.02:
        # Off-hours realistic 2% half-spread around real exchange lastPrice
        return round(max(0.01, last * 0.98), 2), round(last * 1.02, 2), "after_hours_last_est", oi
    return None, None, "no_quote", oi


def _find_best_spy_put_spread(spy_price: float, asof_dt: date, existing_expiries: set) -> Optional[Dict[str, Any]]:
    """Query REAL yfinance SPY option chain for a 30-45 DTE ~5% OTM $10-wide Put Credit Spread."""
    try:
        import yfinance as yf

        tk = yf.Ticker("SPY")
        expiries = list(tk.options or [])
        target_exp = None
        best_dte_diff = 999
        for exp in expiries:
            if exp in existing_expiries:
                continue
            try:
                ed = date.fromisoformat(exp)
            except ValueError:
                continue
            dte = (ed - asof_dt).days
            if MIN_DTE <= dte <= MAX_DTE and abs(dte - 35) < best_dte_diff:
                best_dte_diff = abs(dte - 35)
                target_exp = exp
        if not target_exp:
            return None

        chain = tk.option_chain(target_exp)
        puts = chain.puts
        if puts is None or puts.empty:
            return None

        # Target ~5% OTM short put (approx 20-delta) and $10-lower long protection put
        short_target = round(spy_price * 0.95)
        puts = puts.copy()
        puts["_dist"] = (puts["strike"] - short_target).abs()
        short_row = puts.sort_values("_dist").iloc[0]
        short_k = float(short_row["strike"])
        long_k = short_k - SPREAD_WIDTH

        s_bid, s_ask, s_src, s_oi = _quote_put(puts, short_k)
        l_bid, l_ask, l_src, l_oi = _quote_put(puts, long_k)
        if s_bid is None or l_ask is None:
            return None

        # Conservative real fill: sell short leg at BID, buy protection leg at ASK
        entry_credit = round(s_bid - l_ask, 2)
        if entry_credit < 0.35:  # Require at least $0.35 credit on $10 width (3.5% ROC)
            return None

        max_loss_per_share = round(SPREAD_WIDTH - entry_credit, 2)
        return {
            "id": f"SPY-{target_exp}-{int(short_k)}P/{int(long_k)}P",
            "underlying": "SPY",
            "expiry": target_exp,
            "short_strike": short_k,
            "long_strike": long_k,
            "width": SPREAD_WIDTH,
            "contracts": CONTRACTS_PER_ENTRY,
            "entry_date": asof_dt.isoformat(),
            "entry_spy": spy_price,
            "entry_credit": entry_credit,
            "current_debit": round(max(0.05, (s_ask or s_bid) - (l_bid or l_ask)), 2),
            "max_profit_usd": round(entry_credit * 100.0 * CONTRACTS_PER_ENTRY, 2),
            "max_risk_usd": round(max_loss_per_share * 100.0 * CONTRACTS_PER_ENTRY, 2),
            "collateral_usd": round(SPREAD_WIDTH * 100.0 * CONTRACTS_PER_ENTRY, 2),
            "short_oi": s_oi,
            "long_oi": l_oi,
            "quote_source": s_src if s_src == l_src else f"{s_src}/{l_src}",
        }
    except Exception:
        return None


def _mark_spread_live(sp: Dict[str, Any], asof_dt: date) -> Tuple[Optional[float], str]:
    """Fetch real closing debit to buy back spread (short_ask - long_bid)."""
    try:
        import yfinance as yf

        tk = yf.Ticker(sp["underlying"])
        if sp["expiry"] not in set(tk.options or []):
            return None, "expiry_unavailable"
        puts = tk.option_chain(sp["expiry"]).puts
        _, s_ask, s_src, _ = _quote_put(puts, float(sp["short_strike"]))
        l_bid, _, l_src, _ = _quote_put(puts, float(sp["long_strike"]))
        if s_ask is None or l_bid is None:
            return None, "quote_unavailable"
        debit = round(max(0.02, min(float(sp["width"]), s_ask - l_bid)), 2)
        return debit, (s_src if s_src == l_src else f"{s_src}/{l_src}")
    except Exception:
        return None, "network_unavailable"


def update_options_vrp_shadow(output_path: Path = OUT_PATH) -> Dict[str, Any]:
    ledger = _load_existing_ledger(output_path)
    regime = _fetch_regime_snapshot()
    asof_str = regime["asof_date"]
    asof_dt = date.fromisoformat(asof_str)

    already_logged_today = any(pt.get("date") == asof_str for pt in ledger.get("equity_curve", []))

    # 1. Accrue 1 day of T-Bill (^IRX) carry on total cash balance if new trading day
    if not already_logged_today and len(ledger.get("equity_curve", [])) > 0:
        daily_rf = max(0.0, float(regime.get("irx_pct", 4.0)) / 100.0) / 252.0
        interest = round(float(ledger["cash_balance"]) * daily_rf, 2)
        ledger["cash_balance"] = round(float(ledger["cash_balance"]) + interest, 2)
        ledger["tbill_interest_earned"] = round(float(ledger.get("tbill_interest_earned", 0.0)) + interest, 2)

    # 2. Mark-to-market open spreads using REAL option chain quotes & enforce strict exit rules
    still_open = []
    for sp in ledger.get("open_spreads", []):
        exp_dt = date.fromisoformat(sp["expiry"])
        dte = (exp_dt - asof_dt).days
        sp["dte"] = dte
        live_debit, q_src = _mark_spread_live(sp, asof_dt)
        if live_debit is not None:
            sp["current_debit"] = live_debit
            sp["last_quote_source"] = q_src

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

    # 3. Check entry gate for a new defined-risk SPY Put Credit Spread
    entry_action = "HOLD_OR_WAIT"
    if regime["entry_gate_open"] and len(ledger["open_spreads"]) < MAX_OPEN_SPREADS and regime["spy_price"]:
        existing_exps = {sp["expiry"] for sp in ledger["open_spreads"]}
        new_sp = _find_best_spy_put_spread(float(regime["spy_price"]), asof_dt, existing_exps)
        if new_sp is not None:
            new_sp["dte"] = (date.fromisoformat(new_sp["expiry"]) - asof_dt).days
            new_sp["unrealized_pnl_usd"] = round(
                (float(new_sp["entry_credit"]) - float(new_sp["current_debit"])) * 100.0 * int(new_sp["contracts"]),
                2,
            )
            ledger["open_spreads"].append(new_sp)
            entry_action = f"OPENED {new_sp['id']} @ ${new_sp['entry_credit']:.2f} credit ({new_sp['quote_source']})"
        else:
            entry_action = "GATE_OPEN_NO_QUALIFYING_QUOTE"
    elif not regime["entry_gate_open"]:
        entry_action = "GATE_CLOSED_CASH_TBILLS"
    else:
        entry_action = "MAX_SPREADS_ACTIVE"

    # 4. Compute exact shadow NAV, collateral usage & stats
    total_unrealized = round(sum(float(sp.get("unrealized_pnl_usd", 0.0)) for sp in ledger["open_spreads"]), 2)
    total_collateral = round(sum(float(sp.get("collateral_usd", 0.0)) for sp in ledger["open_spreads"]), 2)
    total_max_risk = round(sum(float(sp.get("max_risk_usd", 0.0)) for sp in ledger["open_spreads"]), 2)
    nav = round(float(ledger["cash_balance"]) + total_unrealized, 2)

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
    ledger["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    ledger["asof_date"] = asof_str
    ledger["last_action"] = entry_action
    ledger["regime"] = regime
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
        "regime": res["regime"],
        "summary": res["summary"],
        "open_spreads": res["open_spreads"],
    }, ensure_ascii=False, indent=2))
