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
  4. Sell-Before-Buy + Integer Shares + -15% GTC Hard Stop on Individual Stocks (exempting macro/haven ETFs).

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
from brokers.base import BrokerAdapter, LiveQuote
from brokers.ibkr_paper import IBKRPaperAdapter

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
INTRADAY_HARD_STOP_PCT = 0.15      # R78B verified: wide -15% GTC broker stop on individual stocks (not ETFs)
REBALANCE_DEADBAND = 0.02          # 2% weight deadband matching X15_APEX
MAX_TOTAL_EXPOSURE = 0.98          # 1.0x zero-leverage cap (keep >= 2% cash buffer)


def _ny_today(now_utc: Optional[datetime] = None) -> str:
    dt = now_utc or datetime.now(timezone.utc)
    return dt.astimezone(NY_TZ).date().isoformat()


def _make_client_order_id(prefix: str, session_date: str, side: str, symbol: str, qty: int) -> str:
    raw = f"{prefix}_{session_date}_{side.upper()}_{symbol.upper()}_{int(qty)}"
    if len(raw) <= 48:
        return raw
    h = hashlib.sha1(raw.encode("utf-8")).hexdigest()[:10]
    return f"{prefix[:10]}_{session_date}_{side[:1].upper()}_{symbol[:8].upper()}_{h}"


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


def run_broker_cycle(
    adapter: BrokerAdapter,
    pending_csv: Path = ROOT / "mom_stop12_5_pending_orders.csv",
    positions_csv: Path = ROOT / "mom_stop12_5_positions.csv",
    output_json: Path = OUT_JSON,
    sync_only: bool = False,
    now_utc: Optional[datetime] = None,
    settle_wait_sec: float = 4.0,
) -> Dict[str, object]:
    """Run one complete broker-agnostic execution or read-only sync cycle."""
    if not adapter.is_paper:
        raise RuntimeError("SAFETY_BLOCK: broker_executor.py currently permits PAPER adapters only!")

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

    if sync_only:
        actions.append({"action": "SYNC_ONLY", "detail": "Read-only broker state refresh"})
    elif not market_open:
        actions.append({"action": "SKIP_MARKET_CLOSED", "detail": f"US market closed on {today_ny}; no orders submitted"})
    elif not targets and not positions:
        actions.append({"action": "NO_TARGETS", "detail": "No X15_APEX targets or open broker positions"})
    else:
        # Track client_order_ids already submitted today (open or filled) for strict idempotency
        todays_coids = {
            str(o.get("client_order_id") or "")
            for o in recent_orders
            if str(o.get("created_at") or "").startswith(today_ny)
            and str(o.get("status") or "").upper() not in ("CANCELED", "EXPIRED", "REJECTED")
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
            res = adapter.submit_limit_order(sym, "SELL", qty, lim, coid, time_in_force="day")
            sells_submitted += 1
            todays_coids.add(coid)
            actions.append({
                "symbol": sym,
                "side": "SELL",
                "qty": qty,
                "limit_price": lim,
                "status": res.status,
                "order_id": res.order_id,
                "detail": reason,
            })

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
            res = adapter.submit_limit_order(sym, "BUY", qty, lim_px, coid, time_in_force="day")
            avail_cash = max(0.0, avail_cash - qty * lim_px)
            todays_coids.add(coid)
            actions.append({
                "symbol": sym,
                "side": "BUY",
                "qty": qty,
                "limit_price": lim_px,
                "status": res.status,
                "order_id": res.order_id,
                "detail": f"target {tgt_w * 100:.1f}% · {reason}",
            })

        # Refresh broker state briefly before checking protective -15% stops on individual stocks
        if actions and settle_wait_sec > 0:
            time.sleep(min(2.0, settle_wait_sec))
        acct = adapter.get_account()
        positions = adapter.get_positions()
        open_orders = adapter.get_open_orders()
        open_stops = {
            str(o.get("symbol", "")).upper()
            for o in open_orders
            if str(o.get("side", "")).upper() == "SELL" and "STOP" in str(o.get("order_type", "")).upper()
        }

        # 3. Guardrail #4: Attach wide -15% GTC hard crash stop on held INDIVIDUAL STOCKS (exempting ETFs)
        for sym, pos in sorted(positions.items()):
            if sym in m.X11_ETF_SET or sym in open_stops or pos.qty < 1:
                continue
            base_px = pos.avg_entry_price if pos.avg_entry_price > 0 else pos.current_price
            stop_px = round(base_px * (1.0 - INTRADAY_HARD_STOP_PCT), 2)
            if stop_px <= 0:
                continue
            coid = _make_client_order_id("X15STP", today_ny, "SELL", sym, pos.qty)
            if coid in todays_coids:
                continue
            res = adapter.submit_stop_order(sym, "SELL", pos.qty, stop_px, coid, time_in_force="gtc")
            actions.append({
                "symbol": sym,
                "side": "SELL_STOP",
                "qty": pos.qty,
                "stop_price": stop_px,
                "status": res.status,
                "order_id": res.order_id,
                "detail": f"protective -{int(INTRADAY_HARD_STOP_PCT * 100)}% GTC hard stop",
            })

        recent_orders = adapter.get_recent_orders(limit=25)

    # Refresh final read-only snapshot for web dashboard
    initial_cap = 50000.0
    pos_list = [
        {
            "symbol": p.symbol,
            "qty": p.qty,
            "avg_entry_price": round(p.avg_entry_price, 4),
            "current_price": round(p.current_price, 4),
            "market_value": round(p.market_value, 2),
            "weight_pct": round((p.market_value / acct.equity * 100.0) if acct.equity > 0 else 0.0, 2),
            "unrealized_pl": round(p.unrealized_pl, 2),
            "unrealized_plpc": round(p.unrealized_plpc * 100.0, 2),
            "is_etf": p.symbol in m.X11_ETF_SET,
        }
        for _, p in sorted(positions.items(), key=lambda x: -x[1].market_value)
    ]

    snapshot = {
        "schema": 1,
        "generated_at": ts_now.replace(microsecond=0).isoformat(),
        "session_date_ny": today_ny,
        "broker": adapter.broker_name,
        "is_paper": True,
        "market_open": market_open,
        "target_source": target_source,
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
            "intraday_hard_stop_pct": round(-INTRADAY_HARD_STOP_PCT * 100.0, 1),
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
        meta_json=ROOT / "mom_stop12_5_meta.json",
        positions_csv=positions_csv,
    )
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
    ap = argparse.ArgumentParser(description="X15_APEX Paper Broker Executor (Alpaca Paper / IBKR Paper)")
    ap.add_argument("--broker", choices=["alpaca_paper", "ibkr_paper"], default="alpaca_paper")
    ap.add_argument("--sync-only", action="store_true", help="Read-only sync of broker account/positions/orders")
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
    snap = run_broker_cycle(adapter, sync_only=args.sync_only)
    print(json.dumps({
        "broker": snap["broker"],
        "is_paper": snap["is_paper"],
        "market_open": snap["market_open"],
        "equity": snap["account"]["equity"],
        "cash": snap["account"]["cash"],
        "positions_count": snap["account"]["positions_count"],
        "macro_shock_active": snap["guardrails"]["macro_shock_active"],
        "actions": snap["last_run_actions"],
    }, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
