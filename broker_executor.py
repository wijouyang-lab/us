#!/usr/bin/env python3
"""Unified Broker-Agnostic Execution Engine for X15_APEX (Alpaca Paper / future IBKR).

Architecture:
  Strategy Brain (x15_engine / mom_stop12_5 CSVs)
        -> Unified Risk & Order Engine (THIS FILE — 100% broker-agnostic)
        -> Thin Broker Adapter (brokers/alpaca_paper.py -> future brokers/ibkr_adapter.py)

4 Institutional Pre-Trade & Intraday Guardrails:
  1. Macro Shock Pause: if live SPY <= -3.0% vs prev close OR ^VIX >= 35.0, block ALL new BUYs (SELLs still run).
  2. Gap-Up Limit Collar: block BUY if live price > +3.0% above ref close; approved BUYs use Limit Order
     at min(live_price * 1.003, ref_close * 1.03) — NEVER bare market orders on BUYs.
  3. Gap-Down Black-Swan Cancel: block BUY if live price < -7.0% below ref close (avoid catching falling knives).
  4. Sell-Before-Buy + Integer Shares + GTC Hard Crash Stops: -15% on Individual Stocks and -10% Black-Swan Stop
     on Non-Cash Macro/Sector ETFs (only cash-proxy short-Treasury ETFs like SHY/SGOV/BIL/SHV remain exempt).

Physical isolation:
  - Strictly paper-only (refuses any adapter where is_paper is not True).
  - NEVER writes to mom_stop12_5_*.csv production ledger files.
  - Writes read-only snapshot to dashboard/data/broker_paper.json for live side-by-side comparison.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

import pandas as pd

import mom_stop12_5 as m
from brokers.alpaca_paper import AlpacaPaperAdapter
from brokers.base import BrokerAdapter, LiveQuote, OrderResult
from brokers.ibkr_paper import IBKRPaperAdapter
from brokers.kill_switch import KillSwitchConfig, KillSwitchReport, evaluate_kill_switch

ROOT = Path(__file__).resolve().parent
OUT_JSON = ROOT / "dashboard" / "data" / "broker_paper.json"
NY_TZ = ZoneInfo("America/New_York")

# Institutional Guardrail Thresholds
MACRO_SPY_DROP_LIMIT = -0.03       # Pause all new BUYs if SPY drops >= 3.0% intraday
MACRO_VIX_LIMIT = 35.0             # Pause all new BUYs if VIX >= 35.0
BUY_GAP_UP_MAX = 0.03              # Limit Collar: block BUY if gapped up > +3.0% vs reference close
BUY_GAP_DOWN_MIN = -0.07           # Black-Swan Guard: block BUY if gapped down < -7.0% vs reference close
BUY_LIMIT_SLIP_BUFFER = 0.003      # +0.30% marketable limit buffer on approved BUYs
SELL_LIMIT_SLIP_BUFFER = 0.005     # -0.50% marketable limit buffer on protective SELLs
INTRADAY_HARD_STOP_PCT = 0.15      # R78B verified: wide -15% GTC broker stop on individual stocks
INTRADAY_HARD_STOP_MIN_PCT = 0.12  # Floor: never tighter than -12% (avoid interfering with T+1 daily logic)
INTRADAY_HARD_STOP_MAX_PCT = 0.15  # Ceiling: black-swan catastrophic protection cap (-15%)
ETF_CATASTROPHIC_STOP_PCT = 0.10   # Wide -10% black-swan GTC hard stop on non-cash ETFs (UUP/GLD/TLT/DBC/QQQ...)
ETF_CATASTROPHIC_STOP_MIN_PCT = 0.08
ETF_CATASTROPHIC_STOP_MAX_PCT = 0.15
CASH_PROXY_ETF_SET = frozenset({"SHY", "SGOV", "BIL", "SHV"})  # Cash-equivalent short-Treasury safe harbors (exempt)
INTRADAY_STOP_REPLACE_TOL = 0.015  # Auto cancel-old / replace-new if open stop price drifts > 1.5% or qty differs
OPEN_AVOID_FIRST_MINUTES = 5       # Avoid 09:30-09:35 ET opening-bell spread/slippage chop
DEFAULT_TWAP_THRESHOLD_USD = 15000.0
DEFAULT_TWAP_WAIT_SEC = 180.0
DEFAULT_CHASE_MAX_ROUNDS = 2       # In-job partial-fill / unfilled limit chase rounds (works inside cron-triggered CI!)
DEFAULT_CHASE_POLL_SEC = 15.0      # Poll Alpaca every 15s before cancelling & re-pricing unfilled remainder
VALID_EXECUTION_MODES = ("limit", "twap2", "moc")
REBALANCE_DEADBAND = 0.02          # 2% weight deadband matching X16_THERM / X15_APEX
MAX_TOTAL_EXPOSURE = 0.98          # 1.0x zero-leverage cap (keep >= 2% cash buffer)


def _ny_today(now_utc: Optional[datetime] = None) -> str:
    dt = now_utc or datetime.now(timezone.utc)
    return dt.astimezone(NY_TZ).date().isoformat()


def _is_in_open_avoid_window(now_utc: datetime, avoid_minutes: int = OPEN_AVOID_FIRST_MINUTES) -> Tuple[bool, str]:
    """Return True if NY wall-clock time is within the high-slippage opening chop window (09:30..09:30+N ET)."""
    if avoid_minutes <= 0:
        return False, ""
    ny_dt = now_utc.astimezone(NY_TZ)
    mins_since_midnight = ny_dt.hour * 60 + ny_dt.minute
    open_start = 9 * 60 + 30
    open_end = open_start + int(avoid_minutes)
    if open_start <= mins_since_midnight < open_end:
        return True, (
            f"{ny_dt.strftime('%H:%M:%S')} ET is inside the 09:30-{open_end // 60:02d}:{open_end % 60:02d} ET "
            f"high-slippage open window; deferring orders to 09:35-09:45 ET marketable-limit window"
        )
    return False, ""


def _validate_intraday_stop_pct(pct: float) -> float:
    val = float(pct)
    if not (INTRADAY_HARD_STOP_MIN_PCT <= val <= INTRADAY_HARD_STOP_MAX_PCT):
        raise ValueError(
            f"intraday_stop_pct must be between {INTRADAY_HARD_STOP_MIN_PCT:.2f} and "
            f"{INTRADAY_HARD_STOP_MAX_PCT:.2f} (12%-15% black-swan band), got {pct}"
        )
    return val


def _validate_etf_stop_pct(pct: float) -> float:
    val = float(pct)
    if not (ETF_CATASTROPHIC_STOP_MIN_PCT <= val <= ETF_CATASTROPHIC_STOP_MAX_PCT):
        raise ValueError(
            f"etf_catastrophic_stop_pct must be between {ETF_CATASTROPHIC_STOP_MIN_PCT:.2f} and "
            f"{ETF_CATASTROPHIC_STOP_MAX_PCT:.2f} (8%-15% ETF black-swan band), got {pct}"
        )
    return val


def _make_client_order_id(prefix: str, session_date: str, side: str, symbol: str, qty: int, suffix: str = "") -> str:
    sfx = f"_{suffix}" if suffix else ""
    raw = f"{prefix}_{session_date}_{side.upper()}_{symbol.upper()}_{int(qty)}{sfx}"
    if len(raw) <= 48:
        return raw
    h = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:10]
    return f"{prefix[:8]}_{session_date}_{side[:1].upper()}_{symbol[:6].upper()}_{h}{sfx[:4]}"


def load_x15_desired_targets(
    pending_csv: Path,
    positions_csv: Path,
    today_ny: str,
    active_strategy: Optional[str] = None,
) -> Tuple[Dict[str, float], Dict[str, float], str]:
    """Derive broker target weights and reference prices from X15_APEX pending orders or open positions.

    Returns (target_weights, ref_prices, source_label):
      - If active PENDING_NEXT_OPEN orders exist with eligible_execution_date <= today_ny,
        combine current open CSV positions with those pending BUY/SELL intents.
      - Otherwise, mirror open CSV positions directly so a newly connected paper broker account
        automatically synchronizes to X15_APEX's live holdings on its first open!
    """
    pos_weights: Dict[str, float] = {}
    ref_prices: Dict[str, float] = {}

    if positions_csv.exists():
        pos = pd.read_csv(positions_csv)
        if len(pos):
            for _, r in pos.iterrows():
                if str(r.get("status", "OPEN")).upper() != "OPEN":
                    continue
                tk = str(r.get("ticker", "")).strip().upper()
                if not tk:
                    continue
                w = float(r.get("weight_pct", 0.0) or 0.0) / 100.0
                if w > 0:
                    pos_weights[tk] = w
                lp = r.get("last_price")
                if pd.notna(lp) and float(lp) > 0:
                    ref_prices[tk] = float(lp)

    eligible_pending = []
    if pending_csv.exists():
        pend = pd.read_csv(pending_csv)
        if len(pend):
            for _, r in pend.iterrows():
                if str(r.get("status", "")) != "PENDING_NEXT_OPEN":
                    continue
                elig = str(r.get("eligible_execution_date", "")).strip()
                if not elig or elig > today_ny:
                    continue
                row_strat = str(r.get("strategy_id", "")).strip()
                allowed_strats = {active_strategy} if active_strategy else set(m.X15_STRATEGY_IDS)
                if row_strat and row_strat not in allowed_strats:
                    continue
                eligible_pending.append(r)

    if eligible_pending:
        targets = dict(pos_weights)
        for r in eligible_pending:
            tk = str(r.get("ticker", "")).strip().upper()
            side = str(r.get("side", "")).strip().upper()
            rp = r.get("reference_price")
            if pd.notna(rp) and float(rp) > 0:
                ref_prices[tk] = float(rp)
            if side == "SELL":
                targets.pop(tk, None)
            elif side == "BUY":
                tw = float(r.get("target_weight", 0.0) or 0.0)
                if tw > 0:
                    targets[tk] = tw
        # Enforce 1.0x zero-leverage cap (<= 0.98)
        tot = sum(targets.values())
        if tot > MAX_TOTAL_EXPOSURE and tot > 0:
            scale = MAX_TOTAL_EXPOSURE / tot
            targets = {k: v * scale for k, v in targets.items()}
        return targets, ref_prices, f"pending_orders ({len(eligible_pending)} eligible)"

    if pos_weights:
        tot = sum(pos_weights.values())
        if tot > MAX_TOTAL_EXPOSURE and tot > 0:
            scale = MAX_TOTAL_EXPOSURE / tot
            pos_weights = {k: v * scale for k, v in pos_weights.items()}
        return pos_weights, ref_prices, f"open_positions_sync ({len(pos_weights)} open)"

    return {}, ref_prices, "no_targets"


def evaluate_macro_shock(adapter: BrokerAdapter) -> Dict[str, object]:
    """Guardrail #1: Check live SPY intraday drop and VIX level."""
    spy_chg: Optional[float] = None
    vix_lvl: Optional[float] = None
    reasons: List[str] = []

    try:
        q_spy = adapter.get_quote("SPY")
        if q_spy.prev_close and q_spy.prev_close > 0:
            spy_chg = (q_spy.price / q_spy.prev_close) - 1.0
            if spy_chg <= MACRO_SPY_DROP_LIMIT:
                reasons.append(f"SPY intraday {spy_chg * 100:.2f}% <= {MACRO_SPY_DROP_LIMIT * 100:.1f}%")
    except Exception as exc:
        reasons.append(f"SPY quote unavailable ({exc})")

    try:
        q_vix = adapter.get_quote("^VIX")
        vix_lvl = q_vix.price
        if vix_lvl >= MACRO_VIX_LIMIT:
            reasons.append(f"VIX {vix_lvl:.2f} >= {MACRO_VIX_LIMIT:.1f}")
    except Exception:
        pass

    # Only pause on confirmed macro breach (never fail-open on SPY breach; allow missing ^VIX if SPY is calm)
    shock_active = bool(
        (spy_chg is not None and spy_chg <= MACRO_SPY_DROP_LIMIT)
        or (vix_lvl is not None and vix_lvl >= MACRO_VIX_LIMIT)
    )
    return {
        "macro_shock_active": shock_active,
        "spy_change_pct": round(spy_chg * 100.0, 2) if spy_chg is not None else None,
        "vix_level": round(vix_lvl, 2) if vix_lvl is not None else None,
        "reasons": reasons,
    }


def evaluate_buy_price_guardrails(quote: LiveQuote, ref_close: Optional[float]) -> Tuple[bool, Optional[float], str]:
    """Guardrails #2 & #3: Gap-Up Limit Collar (+3%) & Gap-Down Black-Swan Cancel (-7%).

    Returns (allowed, limit_price, reason).
    """
    ref = ref_close if (ref_close is not None and ref_close > 0) else quote.prev_close
    px = quote.price
    if px <= 0 or not math.isfinite(px):
        return False, None, "INVALID_LIVE_PRICE"

    if ref is not None and ref > 0:
        gap = (px / ref) - 1.0
        if gap > BUY_GAP_UP_MAX:
            return False, None, f"BLOCKED_GAP_UP_COLLAR (+{gap * 100:.2f}% > +{BUY_GAP_UP_MAX * 100:.1f}% vs ref ${ref:.2f})"
        if gap < BUY_GAP_DOWN_MIN:
            return False, None, f"BLOCKED_GAP_DOWN_BLACKSWAN ({gap * 100:.2f}% < {BUY_GAP_DOWN_MIN * 100:.1f}% vs ref ${ref:.2f})"
        limit_px = min(px * (1.0 + BUY_LIMIT_SLIP_BUFFER), ref * (1.0 + BUY_GAP_UP_MAX))
        return True, round(limit_px, 2), f"OK (gap {gap * 100:+.2f}%, limit ${limit_px:.2f})"

    limit_px = px * (1.0 + BUY_LIMIT_SLIP_BUFFER)
    return True, round(limit_px, 2), f"OK (no ref close, limit ${limit_px:.2f})"


def _submit_side_order(
    *,
    adapter: BrokerAdapter,
    symbol: str,
    side: str,
    qty: int,
    limit_price: float,
    today_ny: str,
    execution_mode: str,
    twap_threshold_usd: float,
    twap_wait_sec: float,
    ref_close: Optional[float] = None,
) -> List[OrderResult]:
    """Submit a SELL or BUY order using configured execution_mode ('limit', 'twap2', or 'moc')."""
    mode = execution_mode.lower()
    if mode == "moc":
        coid = _make_client_order_id("X15MOC", today_ny, side, symbol, qty)
        return [adapter.submit_moc_order(symbol, side, qty, coid)]

    notional = qty * limit_price
    if mode == "twap2" and notional >= twap_threshold_usd and qty >= 2:
        q1 = qty // 2
        q2 = qty - q1
        results: List[OrderResult] = []
        coid1 = _make_client_order_id("X15", today_ny, side, symbol, q1, suffix="T1")
        results.append(adapter.submit_limit_order(symbol, side, q1, limit_price, coid1, time_in_force="day"))
        if twap_wait_sec > 0:
            time.sleep(twap_wait_sec)
        # Re-quote tranche 2 & enforce collar on BUY
        q_fresh = adapter.get_quote(symbol)
        if side.upper() == "BUY":
            ok2, lim2, _ = evaluate_buy_price_guardrails(q_fresh, ref_close)
            if not ok2 or lim2 is None:
                return results
            px2 = lim2
        else:
            px2 = round(q_fresh.price * (1.0 - SELL_LIMIT_SLIP_BUFFER), 2)
        coid2 = _make_client_order_id("X15", today_ny, side, symbol, q2, suffix="T2")
        results.append(adapter.submit_limit_order(symbol, side, q2, px2, coid2, time_in_force="day"))
        return results

    coid = _make_client_order_id("X15", today_ny, side, symbol, qty)
    return [adapter.submit_limit_order(symbol, side, qty, limit_price, coid, time_in_force="day")]


def chase_unfilled_limit_orders(
    adapter: BrokerAdapter,
    tracked_order_ids: List[str],
    side: str,
    today_ny: str,
    ref_prices: Dict[str, float],
    todays_coids: set,
    max_rounds: int = DEFAULT_CHASE_MAX_ROUNDS,
    poll_sec: float = DEFAULT_CHASE_POLL_SEC,
) -> List[Dict[str, object]]:
    """$0 in-job Partial-Fill & Unfilled Limit Order Chase State Machine (zero VPS needed!).

    Polls working LIMIT orders submitted in the current external-triggered run; if any order
    remains NEW / ACCEPTED / PARTIALLY_FILLED after `poll_sec`, cancels the unfilled remainder
    and re-submits an integer-share marketable limit order strictly within BUY/SELL guardrails.
    """
    if max_rounds <= 0 or not tracked_order_ids:
        return []
    chase_actions: List[Dict[str, object]] = []
    active_ids = {str(oid) for oid in tracked_order_ids if oid}
    side_u = side.strip().upper()
    working_statuses = {"NEW", "ACCEPTED", "PARTIALLY_FILLED", "PENDING_NEW", "REPLACED"}

    for rnd in range(1, max_rounds + 1):
        if not active_ids:
            break
        if poll_sec > 0:
            time.sleep(poll_sec)
        open_orders = adapter.get_open_orders()
        matching = [
            o for o in open_orders
            if str(o.get("order_id") or "") in active_ids
            and str(o.get("side") or "").upper() == side_u
            and "LIMIT" in str(o.get("order_type") or "").upper()
            and str(o.get("status") or "").upper() in working_statuses
        ]
        if not matching:
            break

        next_active_ids: set = set()
        for o in matching:
            oid = str(o.get("order_id") or "")
            sym = str(o.get("symbol") or "").upper()
            orig_qty = int(round(float(o.get("qty") or 0)))
            filled_qty = int(round(float(o.get("filled_qty") or 0)))
            rem_qty = max(0, orig_qty - filled_qty)
            if rem_qty < 1:
                continue

            status_u = str(o.get("status") or "").upper()
            old_lim = float(o.get("limit_price") or 0.0)
            q = adapter.get_quote(sym)
            if side_u == "BUY":
                allowed, new_lim, reason = evaluate_buy_price_guardrails(q, ref_prices.get(sym))
                if not allowed or new_lim is None:
                    chase_actions.append({
                        "symbol": sym,
                        "side": "BUY_CHASE",
                        "qty": rem_qty,
                        "filled_qty_before": filled_qty,
                        "status": "CHASE_BLOCKED_GUARDRAIL",
                        "order_id": oid,
                        "detail": f"round {rnd}: kept working order ({reason})",
                    })
                    next_active_ids.add(oid)
                    continue
            else:
                new_lim = round(q.price * (1.0 - SELL_LIMIT_SLIP_BUFFER), 2)
                reason = f"fresh quote ${q.price:.2f}"

            # Cancel stale order and replace exact unfilled integer remainder
            adapter.cancel_order(oid)
            coid = _make_client_order_id("X15", today_ny, side_u, sym, rem_qty, suffix=f"CH{rnd}")
            if coid in todays_coids:
                coid = _make_client_order_id("X15", today_ny, side_u, sym, rem_qty, suffix=f"CH{rnd}X")
            res = adapter.submit_limit_order(sym, side_u, rem_qty, new_lim, coid, time_in_force="day")
            todays_coids.add(res.client_order_id)
            if res.order_id:
                next_active_ids.add(str(res.order_id))
            tag = "PARTIAL_FILL_CHASED" if (status_u == "PARTIALLY_FILLED" or filled_qty > 0) else "UNFILLED_LIMIT_CHASED"
            chase_actions.append({
                "symbol": sym,
                "side": f"{side_u}_CHASE",
                "qty": rem_qty,
                "filled_qty_before": filled_qty,
                "old_limit_price": old_lim,
                "limit_price": res.limit_price or new_lim,
                "status": tag,
                "order_id": res.order_id,
                "replaced_order_id": oid,
                "detail": f"round {rnd}: filled {filled_qty}/{orig_qty}, repriced rem {rem_qty}sh @ ${new_lim:.2f} ({reason})",
            })
        active_ids = next_active_ids
    return chase_actions


def run_broker_cycle(
    adapter: BrokerAdapter,
    pending_csv: Path = ROOT / "mom_stop12_5_pending_orders.csv",
    positions_csv: Path = ROOT / "mom_stop12_5_positions.csv",
    output_json: Path = OUT_JSON,
    sync_only: bool = False,
    now_utc: Optional[datetime] = None,
    settle_wait_sec: float = 4.0,
    execution_mode: str = "limit",
    twap_threshold_usd: float = DEFAULT_TWAP_THRESHOLD_USD,
    twap_wait_sec: float = DEFAULT_TWAP_WAIT_SEC,
    enable_intraday_stop: bool = True,
    intraday_stop_pct: float = INTRADAY_HARD_STOP_PCT,
    etf_catastrophic_stop_pct: float = ETF_CATASTROPHIC_STOP_PCT,
    open_avoid_minutes: int = OPEN_AVOID_FIRST_MINUTES,
    chase_max_rounds: int = DEFAULT_CHASE_MAX_ROUNDS,
    chase_poll_sec: float = DEFAULT_CHASE_POLL_SEC,
    price_history_csv: Optional[Path] = None,
    meta_json: Optional[Path] = None,
    kill_switch_config: Optional[KillSwitchConfig] = None,
) -> Dict[str, object]:
    """Run one complete broker-agnostic execution or read-only sync cycle."""
    if not adapter.is_paper:
        raise RuntimeError("SAFETY_BLOCK: broker_executor.py currently permits PAPER adapters only!")

    exec_mode = execution_mode.strip().lower()
    if exec_mode not in VALID_EXECUTION_MODES:
        raise ValueError(f"Unsupported execution_mode={execution_mode!r}; expected one of {VALID_EXECUTION_MODES}")
    stop_pct = _validate_intraday_stop_pct(intraday_stop_pct)
    etf_stop_pct = _validate_etf_stop_pct(etf_catastrophic_stop_pct)

    ts_now = now_utc or datetime.now(timezone.utc)
    today_ny = _ny_today(ts_now)
    actions: List[Dict[str, object]] = []

    acct = adapter.get_account()
    if acct.trading_blocked:
        raise RuntimeError(f"Broker account {acct.account_id} has trading_blocked=True")

    market_open = adapter.is_market_open()
    macro = evaluate_macro_shock(adapter)
    positions = adapter.get_positions()
    open_orders = adapter.get_open_orders()
    recent_orders = adapter.get_recent_orders(limit=25)

    targets, ref_prices, target_source = load_x15_desired_targets(
        pending_csv=pending_csv,
        positions_csv=positions_csv,
        today_ny=today_ny,
    )

    # Resolve kill-switch reference files cleanly (production uses ROOT files; isolated temp-dir tests stay isolated)
    is_prod_pending = pending_csv.resolve() == (ROOT / "mom_stop12_5_pending_orders.csv").resolve()
    eff_price_csv = price_history_csv
    if eff_price_csv is None:
        if is_prod_pending:
            eff_price_csv = ROOT / "quant_factor_price_history.csv"
        else:
            cand = pending_csv.parent / "quant_factor_price_history.csv"
            eff_price_csv = cand if cand.exists() else None
    eff_meta_json = meta_json
    if eff_meta_json is None:
        if is_prod_pending:
            eff_meta_json = ROOT / "mom_stop12_5_meta.json"
        else:
            cand_m = pending_csv.parent / "mom_stop12_5_meta.json"
            eff_meta_json = cand_m if cand_m.exists() else None

    # Pre-compute intended SELL/BUY symbols + gather live quotes for dirty-data jump detection
    equity_pre = max(acct.equity, 0.0)
    planned_sides: List[Tuple[str, str]] = []
    for sym, pos in sorted(positions.items()):
        tgt_w = targets.get(sym, 0.0)
        cur_w = (pos.market_value / equity_pre) if equity_pre > 0 else 0.0
        if tgt_w <= 1e-6 or (cur_w - tgt_w) >= REBALANCE_DEADBAND:
            planned_sides.append((sym, "SELL"))
    for sym, tgt_w in sorted(targets.items(), key=lambda x: -x[1]):
        cur_val = positions[sym].market_value if sym in positions else 0.0
        cur_w = (cur_val / equity_pre) if equity_pre > 0 else 0.0
        if (tgt_w - cur_w) >= REBALANCE_DEADBAND and max(0.0, tgt_w * equity_pre - cur_val) > 10.0:
            planned_sides.append((sym, "BUY"))

    watch_syms = set(targets.keys()) | set(positions.keys())
    live_q_map: Dict[str, Tuple[float, Optional[float]]] = {}
    for sym in sorted(watch_syms | {"SPY"}):
        try:
            q_chk = adapter.get_quote(sym)
            live_q_map[sym] = (q_chk.price, q_chk.prev_close)
        except Exception:
            pass

    ks_report: KillSwitchReport = evaluate_kill_switch(
        today_ny=today_ny,
        broker_equity=acct.equity,
        recent_orders=recent_orders,
        planned_sides=[] if sync_only else planned_sides,
        price_history_csv=eff_price_csv,
        meta_json=eff_meta_json,
        live_quotes=live_q_map,
        watch_symbols=watch_syms,
        config=kill_switch_config,
    )

    in_open_avoid, open_avoid_detail = _is_in_open_avoid_window(ts_now, avoid_minutes=open_avoid_minutes)

    if sync_only:
        actions.append({"action": "SYNC_ONLY", "detail": "Read-only broker state refresh"})
    elif ks_report.triggered:
        ks_msg = " | ".join(ks_report.reasons)
        print(f"::error::[KILL_SWITCH] Aborting all orders on {today_ny}: {ks_msg}", file=sys.stderr)
        actions.append({
            "action": "KILL_SWITCH_TRIGGERED",
            "status": "KILL_SWITCH_TRIGGERED",
            "detail": ks_msg,
        })
    elif not market_open:
        actions.append({"action": "SKIP_MARKET_CLOSED", "detail": f"US market closed on {today_ny}; no orders submitted"})
    elif in_open_avoid and exec_mode != "moc":
        actions.append({
            "action": "SKIP_OPEN_VOLATILITY_WINDOW",
            "status": "SKIP_OPEN_VOLATILITY_WINDOW",
            "detail": open_avoid_detail,
        })
    elif not targets and not positions:
        actions.append({"action": "NO_TARGETS", "detail": "No X16_THERM / X15_APEX targets or open broker positions"})
    else:
        # Track client_order_ids already submitted today (open or filled) for strict idempotency
        todays_coids = {
            str(o.get("client_order_id") or "")
            for o in recent_orders
            if str(o.get("created_at") or "").startswith(today_ny)
            and str(o.get("status") or "").upper() not in ("CANCELED", "CANCELLED", "EXPIRED", "REJECTED")
        }
        open_by_sym: Dict[str, List[Dict[str, object]]] = {}
        for o in open_orders:
            open_by_sym.setdefault(str(o.get("symbol", "")).upper(), []).append(o)

        equity = max(acct.equity, 0.0)
        sell_intents: List[Tuple[str, int, str]] = []
        buy_intents: List[Tuple[str, float, float]] = []  # (symbol, delta_dollars, target_w)

        # 1. Compute SELL exits & trims FIRST (always sell before buying!)
        for sym, pos in sorted(positions.items()):
            tgt_w = targets.get(sym, 0.0)
            cur_w = (pos.market_value / equity) if equity > 0 else 0.0
            if tgt_w <= 1e-6:
                sell_intents.append((sym, pos.qty, "exit_not_in_target"))
            elif (cur_w - tgt_w) >= REBALANCE_DEADBAND:
                trim_dollars = (cur_w - tgt_w) * equity
                trim_qty = int(math.floor(trim_dollars / max(pos.current_price, 1e-6)))
                trim_qty = min(trim_qty, pos.qty)
                if trim_qty >= 1:
                    sell_intents.append((sym, trim_qty, f"trim_to_{tgt_w * 100:.1f}pct"))

        # Execute SELLs first (cancel any blocking protective stop orders on those tickers first)
        sells_submitted = 0
        sell_order_ids: List[str] = []
        for sym, qty, reason in sell_intents:
            coid = _make_client_order_id("X15", today_ny, "SELL", sym, qty)
            if coid in todays_coids:
                actions.append({"symbol": sym, "side": "SELL", "status": "SKIPPED_IDEMPOTENT", "detail": coid})
                continue
            # Cancel existing open orders (e.g. GTC stop) on this symbol so shares aren't held
            for oo in open_by_sym.get(sym, []):
                oid = str(oo.get("order_id") or "")
                if oid:
                    adapter.cancel_order(oid)
            q = adapter.get_quote(sym)
            lim = round(q.price * (1.0 - SELL_LIMIT_SLIP_BUFFER), 2)
            res_list = _submit_side_order(
                adapter=adapter,
                symbol=sym,
                side="SELL",
                qty=qty,
                limit_price=lim,
                today_ny=today_ny,
                execution_mode=exec_mode,
                twap_threshold_usd=twap_threshold_usd,
                twap_wait_sec=twap_wait_sec,
            )
            sells_submitted += len(res_list)
            for res in res_list:
                if res.order_id:
                    sell_order_ids.append(str(res.order_id))
                todays_coids.add(res.client_order_id)
                actions.append({
                    "symbol": sym,
                    "side": "SELL",
                    "qty": res.qty,
                    "order_type": res.order_type,
                    "limit_price": res.limit_price,
                    "status": res.status,
                    "order_id": res.order_id,
                    "detail": f"{reason} ({exec_mode})",
                })

        if sells_submitted > 0 and exec_mode != "moc" and chase_max_rounds > 0 and (settle_wait_sec > 0 or chase_poll_sec == 0):
            actions.extend(
                chase_unfilled_limit_orders(
                    adapter=adapter,
                    tracked_order_ids=sell_order_ids,
                    side="SELL",
                    today_ny=today_ny,
                    ref_prices=ref_prices,
                    todays_coids=todays_coids,
                    max_rounds=chase_max_rounds,
                    poll_sec=chase_poll_sec if settle_wait_sec > 0 else 0.0,
                )
            )

        if sells_submitted > 0 and settle_wait_sec > 0:
            time.sleep(settle_wait_sec)
            acct = adapter.get_account()
            positions = adapter.get_positions()

        # 2. Compute BUY intents (strictly 1.0x cash-only — never exceed available cash!)
        avail_cash = max(0.0, min(acct.cash, acct.buying_power))
        equity = max(acct.equity, 0.0)
        for sym, tgt_w in sorted(targets.items(), key=lambda x: -x[1]):
            cur_val = positions[sym].market_value if sym in positions else 0.0
            cur_w = (cur_val / equity) if equity > 0 else 0.0
            if (tgt_w - cur_w) < REBALANCE_DEADBAND:
                continue
            delta_dollars = max(0.0, tgt_w * equity - cur_val)
            if delta_dollars > 10.0:
                buy_intents.append((sym, delta_dollars, tgt_w))

        buy_order_ids: List[str] = []
        for sym, delta_dollars, tgt_w in buy_intents:
            if macro["macro_shock_active"]:
                actions.append({
                    "symbol": sym,
                    "side": "BUY",
                    "status": "BLOCKED_MACRO_SHOCK",
                    "detail": "; ".join(macro["reasons"]),
                })
                continue
            q = adapter.get_quote(sym)
            allowed, lim_px, reason = evaluate_buy_price_guardrails(q, ref_prices.get(sym))
            if not allowed or lim_px is None:
                actions.append({"symbol": sym, "side": "BUY", "status": "BLOCKED_GUARDRAIL", "detail": reason})
                continue
            # Strictly 1.0x cash cap + integer shares ONLY (IBKR parity)
            budget = min(delta_dollars, avail_cash * 0.995)
            qty = int(math.floor(budget / lim_px))
            if qty < 1:
                actions.append({
                    "symbol": sym,
                    "side": "BUY",
                    "status": "SKIPPED_INSUFFICIENT_CASH",
                    "detail": f"budget ${budget:.2f} < 1 share @ ${lim_px:.2f}",
                })
                continue
            coid = _make_client_order_id("X15", today_ny, "BUY", sym, qty)
            if coid in todays_coids or any(
                str(o.get("side", "")).upper() == "BUY" for o in open_by_sym.get(sym, [])
            ):
                actions.append({"symbol": sym, "side": "BUY", "status": "SKIPPED_IDEMPOTENT", "detail": coid})
                continue
            res_list = _submit_side_order(
                adapter=adapter,
                symbol=sym,
                side="BUY",
                qty=qty,
                limit_price=lim_px,
                today_ny=today_ny,
                execution_mode=exec_mode,
                twap_threshold_usd=twap_threshold_usd,
                twap_wait_sec=twap_wait_sec,
                ref_close=ref_prices.get(sym),
            )
            for res in res_list:
                if res.order_id:
                    buy_order_ids.append(str(res.order_id))
                avail_cash = max(0.0, avail_cash - res.qty * (res.limit_price or lim_px))
                todays_coids.add(res.client_order_id)
                actions.append({
                    "symbol": sym,
                    "side": "BUY",
                    "qty": res.qty,
                    "order_type": res.order_type,
                    "limit_price": res.limit_price,
                    "status": res.status,
                    "order_id": res.order_id,
                    "detail": f"target {tgt_w * 100:.1f}% · {reason} ({exec_mode})",
                })

        if buy_order_ids and exec_mode != "moc" and chase_max_rounds > 0 and (settle_wait_sec > 0 or chase_poll_sec == 0):
            actions.extend(
                chase_unfilled_limit_orders(
                    adapter=adapter,
                    tracked_order_ids=buy_order_ids,
                    side="BUY",
                    today_ny=today_ny,
                    ref_prices=ref_prices,
                    todays_coids=todays_coids,
                    max_rounds=chase_max_rounds,
                    poll_sec=chase_poll_sec if settle_wait_sec > 0 else 0.0,
                )
            )

        # Refresh broker state briefly before synchronizing protective -12%..-15% stops on individual stocks
        if actions and settle_wait_sec > 0:
            time.sleep(min(2.0, settle_wait_sec))
        acct = adapter.get_account()
        positions = adapter.get_positions()
        open_orders = adapter.get_open_orders()
        open_stops_by_sym: Dict[str, List[Dict[str, object]]] = {}
        for o in open_orders:
            if str(o.get("side", "")).upper() == "SELL" and "STOP" in str(o.get("order_type", "")).upper():
                open_stops_by_sym.setdefault(str(o.get("symbol", "")).upper(), []).append(o)

        # 3. Guardrail #4: Auto-synchronized wide GTC crash stops on ALL risk assets:
        #    - Individual stocks: -12%..-15% (default -15%)
        #    - Non-cash Macro/Sector ETFs (UUP, GLD, TLT, DBC, SLV, QQQ...): -8%..-15% (default -10%)
        #    - Cash-proxy short-Treasury ETFs (SHY, SGOV, BIL, SHV): exempt (final cash safe harbor)
        #    Auto cancel-old / replace-new whenever qty changes or stop price drifts > 1.5%; zero conflict with T+1 SELLs.
        if enable_intraday_stop:
            for sym, pos in sorted(positions.items()):
                if sym in CASH_PROXY_ETF_SET or pos.qty < 1:
                    continue
                is_etf_pos = sym in m.X11_ETF_SET
                eff_stop_pct = etf_stop_pct if is_etf_pos else stop_pct
                base_px = pos.avg_entry_price if pos.avg_entry_price > 0 else pos.current_price
                stop_px = round(base_px * (1.0 - eff_stop_pct), 2)
                if stop_px <= 0:
                    continue

                existing_stops = open_stops_by_sym.get(sym, [])
                if len(existing_stops) == 1:
                    ex = existing_stops[0]
                    ex_qty = int(round(float(ex.get("qty") or 0)))
                    ex_sp = float(ex.get("stop_price") or 0.0)
                    qty_matches = ex_qty == pos.qty
                    price_close = ex_sp > 0 and abs(ex_sp / stop_px - 1.0) <= INTRADAY_STOP_REPLACE_TOL
                    if qty_matches and price_close:
                        continue

                # Cancel stale / mismatched stops before replacing
                replaced_count = 0
                for ex in existing_stops:
                    oid = str(ex.get("order_id") or "")
                    if oid:
                        adapter.cancel_order(oid)
                        replaced_count += 1

                sp_tag = f"S{int(round(stop_px * 100))}"
                coid = _make_client_order_id("X15STP", today_ny, "SELL", sym, pos.qty, suffix=sp_tag)
                if coid in todays_coids:
                    continue
                res = adapter.submit_stop_order(sym, "SELL", pos.qty, stop_px, coid, time_in_force="gtc")
                todays_coids.add(coid)
                stop_kind = "ETF black-swan" if is_etf_pos else "protective"
                actions.append({
                    "symbol": sym,
                    "side": "SELL_STOP",
                    "qty": pos.qty,
                    "stop_price": stop_px,
                    "status": res.status,
                    "order_id": res.order_id,
                    "replaced_stops": replaced_count,
                    "detail": (
                        f"{stop_kind} -{eff_stop_pct * 100:.1f}% GTC hard stop"
                        + (f" (auto-replaced {replaced_count} stale)" if replaced_count else "")
                    ),
                })

        recent_orders = adapter.get_recent_orders(limit=25)

    # Refresh final read-only snapshot for web dashboard
    final_open_orders = adapter.get_open_orders() if (not sync_only and market_open) else open_orders
    open_stop_map: Dict[str, Dict[str, object]] = {}
    for oo in final_open_orders:
        if str(oo.get("side", "")).upper() == "SELL" and "STOP" in str(oo.get("order_type", "")).upper():
            sym_k = str(oo.get("symbol", "")).upper()
            sp_val = float(oo.get("stop_price") or 0.0)
            if sym_k and sp_val > 0 and sym_k not in open_stop_map:
                open_stop_map[sym_k] = {
                    "order_id": oo.get("order_id"),
                    "stop_price": round(sp_val, 2),
                    "qty": int(round(float(oo.get("qty") or 0))),
                    "status": oo.get("status"),
                }

    initial_cap = 50000.0
    pos_list = []
    for _, p in sorted(positions.items(), key=lambda x: -x[1].market_value):
        sym_u = p.symbol.upper()
        is_cash_etf = sym_u in CASH_PROXY_ETF_SET
        is_etf = sym_u in m.X11_ETF_SET
        stp_info = open_stop_map.get(sym_u)
        open_sp = stp_info["stop_price"] if stp_info else None
        open_sq = stp_info["qty"] if stp_info else 0
        cushion = (
            round(((p.current_price - float(open_sp)) / p.current_price) * 100.0, 2)
            if (open_sp is not None and p.current_price > 0)
            else None
        )
        policy_lbl = (
            "CASH_EXEMPT"
            if is_cash_etf
            else (f"ETF_BLACKSWAN_-{int(round(etf_stop_pct * 100))}%" if is_etf else f"STOCK_-{int(round(stop_pct * 100))}%")
        )
        pos_list.append({
            "symbol": p.symbol,
            "qty": p.qty,
            "avg_entry_price": round(p.avg_entry_price, 4),
            "current_price": round(p.current_price, 4),
            "market_value": round(p.market_value, 2),
            "weight_pct": round((p.market_value / acct.equity * 100.0) if acct.equity > 0 else 0.0, 2),
            "unrealized_pl": round(p.unrealized_pl, 2),
            "unrealized_plpc": round(p.unrealized_plpc * 100.0, 2),
            "is_etf": is_etf,
            "is_cash_proxy": is_cash_etf,
            "stop_policy": policy_lbl,
            "open_stop_price": open_sp,
            "open_stop_qty": open_sq,
            "stop_cushion_pct": cushion,
        })

    snapshot = {
        "schema": 1,
        "generated_at": ts_now.replace(microsecond=0).isoformat(),
        "session_date_ny": today_ny,
        "broker": adapter.broker_name,
        "is_paper": True,
        "market_open": market_open,
        "target_source": target_source,
        "kill_switch": ks_report.to_dict(),
        "execution_policy": {
            "mode": exec_mode,
            "open_avoid_minutes": int(open_avoid_minutes),
            "recommended_window_et": "09:35-09:45 ET",
            "buy_collar_pct": round(BUY_LIMIT_SLIP_BUFFER * 100.0, 2),
            "sell_collar_pct": round(-SELL_LIMIT_SLIP_BUFFER * 100.0, 2),
            "twap_threshold_usd": round(float(twap_threshold_usd), 2),
            "order_chase_enabled": bool(chase_max_rounds > 0 and exec_mode != "moc"),
            "order_chase_max_rounds": int(chase_max_rounds),
            "order_chase_poll_sec": float(chase_poll_sec),
            "intraday_stop_enabled": bool(enable_intraday_stop),
            "intraday_stop_pct": round(-stop_pct * 100.0, 1),
            "etf_catastrophic_stop_pct": round(-etf_stop_pct * 100.0, 1),
            "cash_proxy_exempt_etfs": sorted(CASH_PROXY_ETF_SET),
        },
        "account": {
            "account_id": acct.account_id,
            "status": acct.status,
            "equity": round(acct.equity, 2),
            "cash": round(acct.cash, 2),
            "buying_power": round(acct.buying_power, 2),
            "initial_capital": initial_cap,
            "return_pct": round(((acct.equity / initial_cap) - 1.0) * 100.0, 2) if initial_cap > 0 else 0.0,
            "positions_count": len(pos_list),
        },
        "guardrails": {
            **macro,
            "buy_gap_up_max_pct": round(BUY_GAP_UP_MAX * 100.0, 1),
            "buy_gap_down_min_pct": round(BUY_GAP_DOWN_MIN * 100.0, 1),
            "intraday_hard_stop_pct": round(-stop_pct * 100.0, 1) if enable_intraday_stop else None,
            "etf_catastrophic_stop_pct": round(-etf_stop_pct * 100.0, 1) if enable_intraday_stop else None,
            "cash_proxy_exempt_etfs": sorted(CASH_PROXY_ETF_SET),
            "open_avoid_minutes": int(open_avoid_minutes),
            "execution_mode": exec_mode,
            "integer_shares_only": True,
            "zero_leverage_cap_pct": round(MAX_TOTAL_EXPOSURE * 100.0, 1),
        },
        "positions": pos_list,
        "recent_orders": recent_orders[:20],
        "last_run_actions": actions,
    }
    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(json.dumps(snapshot, indent=2, ensure_ascii=False), encoding="utf-8")
    _record_broker_history(
        history_json=output_json.parent / "broker_paper_history.json",
        snapshot=snapshot,
        meta_json=eff_meta_json or (ROOT / "mom_stop12_5_meta.json"),
        positions_csv=positions_csv,
    )
    # Optional $0 mobile push alerts (ntfy / Bark / Telegram / Discord / PushPlus) — fail-silent no-op if unconfigured
    try:
        from notifications.alert_dispatcher import notify_broker_execution, notify_kill_switch
        if ks_report.triggered:
            notify_kill_switch(list(ks_report.reasons), today_ny)
        elif not sync_only and actions:
            notify_broker_execution(today_ny, adapter.broker_name, list(actions), float(acct.equity))
    except Exception:
        pass
    return snapshot


def _record_broker_history(
    history_json: Path,
    snapshot: Dict[str, object],
    meta_json: Path,
    positions_csv: Path,
    max_days: int = 365,
) -> None:
    """Idempotently upsert today's Broker vs CSV equity & fill-slippage snapshot into broker_paper_history.json."""
    acct = snapshot.get("account") or {}
    if not acct.get("account_id"):
        return
    session_date = str(snapshot.get("session_date_ny") or "")
    if not session_date:
        return

    csv_eq: Optional[float] = None
    csv_pos_map: Dict[str, float] = {}
    try:
        if meta_json.exists():
            meta_d = json.loads(meta_json.read_text(encoding="utf-8"))
            if meta_d.get("equity") is not None:
                csv_eq = round(float(meta_d["equity"]), 2)
        if positions_csv.exists():
            pdf = pd.read_csv(positions_csv)
            if len(pdf):
                op = pdf[pdf["status"].astype(str).str.upper() == "OPEN"] if "status" in pdf.columns else pdf
                for _, r in op.iterrows():
                    tk = str(r.get("ticker", "")).strip().upper()
                    ep = r.get("entry_price")
                    if tk and pd.notna(ep) and float(ep) > 0:
                        csv_pos_map[tk] = float(ep)
    except Exception:
        pass

    br_eq = round(float(acct.get("equity") or 0.0), 2)
    br_pos = snapshot.get("positions") or []
    slips: List[float] = []
    for bp in br_pos:
        sym = str(bp.get("symbol") or "").upper()
        b_ep = float(bp.get("avg_entry_price") or 0.0)
        c_ep = csv_pos_map.get(sym, 0.0)
        if b_ep > 0 and c_ep > 0:
            slips.append((b_ep / c_ep - 1.0) * 10000.0)

    eq_diff = round(br_eq - csv_eq, 2) if csv_eq is not None else None
    eq_diff_pct = round((br_eq / csv_eq - 1.0) * 100.0, 3) if (csv_eq is not None and csv_eq > 0) else None
    point = {
        "date": session_date,
        "broker": snapshot.get("broker", "alpaca_paper"),
        "broker_equity": br_eq,
        "broker_cash": round(float(acct.get("cash") or 0.0), 2),
        "broker_return_pct": round(float(acct.get("return_pct") or 0.0), 2),
        "broker_positions_count": len(br_pos),
        "csv_equity": csv_eq,
        "csv_positions_count": len(csv_pos_map),
        "equity_diff": eq_diff,
        "equity_diff_pct": eq_diff_pct,
        "avg_slippage_bps": round(sum(slips) / len(slips), 1) if slips else None,
    }

    existing_pts: List[Dict[str, object]] = []
    if history_json.exists():
        try:
            old = json.loads(history_json.read_text(encoding="utf-8"))
            if isinstance(old, dict) and isinstance(old.get("points"), list):
                existing_pts = [p for p in old["points"] if isinstance(p, dict) and p.get("date")]
        except Exception:
            existing_pts = []

    by_date = {str(p["date"]): p for p in existing_pts}
    by_date[session_date] = point
    ordered = [by_date[k] for k in sorted(by_date.keys())[-max_days:]]
    payload = {
        "schema": 1,
        "updated_at": snapshot.get("generated_at"),
        "broker": snapshot.get("broker", "alpaca_paper"),
        "points": ordered,
    }
    history_json.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description="X16_THERM / X15_APEX Paper Broker Executor (Alpaca Paper / IBKR Paper)")
    ap.add_argument("--broker", choices=["alpaca_paper", "ibkr_paper"], default="alpaca_paper")
    ap.add_argument("--sync-only", action="store_true", help="Read-only sync of broker account/positions/orders")
    ap.add_argument(
        "--execution-mode",
        choices=list(VALID_EXECUTION_MODES),
        default="limit",
        help="Execution mode: limit (09:35-09:45 ET marketable limit collar), twap2 (2-tranche limit), or moc (close auction)",
    )
    ap.add_argument("--twap-threshold-usd", type=float, default=DEFAULT_TWAP_THRESHOLD_USD, help="Notional threshold for twap2 split")
    ap.add_argument("--twap-wait-sec", type=float, default=DEFAULT_TWAP_WAIT_SEC, help="Seconds between twap2 tranches")
    ap.add_argument(
        "--intraday-stop-pct",
        type=float,
        default=INTRADAY_HARD_STOP_PCT,
        help="Wide black-swan intraday stop on individual stocks (0.12 to 0.15)",
    )
    ap.add_argument(
        "--etf-stop-pct",
        type=float,
        default=ETF_CATASTROPHIC_STOP_PCT,
        help="Wide black-swan intraday stop on non-cash ETFs such as UUP/GLD/TLT/DBC (0.08 to 0.15; SHY exempt)",
    )
    ap.add_argument("--disable-intraday-stop", action="store_true", help="Disable optional intraday black-swan hard stops")
    ap.add_argument(
        "--open-avoid-minutes",
        type=int,
        default=OPEN_AVOID_FIRST_MINUTES,
        help="Avoid submitting non-MOC orders in first N minutes after 09:30 ET open (default: 5)",
    )
    args = ap.parse_args()

    if args.broker == "ibkr_paper":
        acct_id = os.environ.get("IBKR_PAPER_ACCOUNT_ID", "").strip()
        if not acct_id:
            print("SKIP_NO_CREDENTIALS: IBKR_PAPER_ACCOUNT_ID not set.", file=sys.stderr)
            return 0
        gw_url = os.environ.get("IBKR_GATEWAY_URL", "").strip() or None
        adapter: BrokerAdapter = IBKRPaperAdapter(account_id=acct_id, gateway_url=gw_url)
    else:
        key = os.environ.get("ALPACA_PAPER_API_KEY", "").strip()
        sec = os.environ.get("ALPACA_PAPER_SECRET_KEY", "").strip()
        if not key or not sec:
            print("SKIP_NO_CREDENTIALS: ALPACA_PAPER_API_KEY / ALPACA_PAPER_SECRET_KEY not set.", file=sys.stderr)
            return 0
        adapter = AlpacaPaperAdapter(api_key=key, secret_key=sec)
    snap = run_broker_cycle(
        adapter,
        sync_only=args.sync_only,
        execution_mode=args.execution_mode,
        twap_threshold_usd=args.twap_threshold_usd,
        twap_wait_sec=args.twap_wait_sec,
        enable_intraday_stop=not args.disable_intraday_stop,
        intraday_stop_pct=args.intraday_stop_pct,
        etf_catastrophic_stop_pct=args.etf_stop_pct,
        open_avoid_minutes=args.open_avoid_minutes,
    )
    print(json.dumps({
        "broker": snap["broker"],
        "is_paper": snap["is_paper"],
        "market_open": snap["market_open"],
        "equity": snap["account"]["equity"],
        "cash": snap["account"]["cash"],
        "positions_count": snap["account"]["positions_count"],
        "kill_switch_triggered": snap["kill_switch"]["triggered"],
        "execution_mode": snap["execution_policy"]["mode"],
        "macro_shock_active": snap["guardrails"]["macro_shock_active"],
        "actions": snap["last_run_actions"],
    }, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
