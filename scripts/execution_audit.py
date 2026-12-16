#!/usr/bin/env python3
"""Institutional Execution Quality & Kill-Switch Audit Report (Phase 4A).

Strictly read-only on production ledgers (NEVER modifies mom_stop12_5_*.csv or X16_THERM).
Reads:
  - dashboard/data/broker_paper.json
  - dashboard/data/reconcile_audit.json
  - dashboard/data/execution_audit.json (prior audit history, idempotently upserted by session_date_ny)
Writes:
  - dashboard/data/execution_audit.json

Tracks:
  1. Rebalance Limit-Order Fill Rate (%) — excluding protective GTC STOP orders.
  2. Arrival vs Fill Execution Slippage (bps) — broker fill price vs CSV T+1 open arrival price & limit collar headroom.
  3. Kill Switch & Guardrail Event Audit Log — persistent session-by-session health & trigger history.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "dashboard" / "data"


def _load_json(path: Path) -> Dict[str, object]:
    if not path.exists():
        return {}
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def build_execution_audit(data_dir: Path = DATA_DIR, max_log_entries: int = 120) -> Dict[str, object]:
    broker = _load_json(data_dir / "broker_paper.json")
    rec = _load_json(data_dir / "reconcile_audit.json")
    out_path = data_dir / "execution_audit.json"
    prior = _load_json(out_path)

    orders = broker.get("recent_orders") or []
    rebal_orders: List[Dict[str, object]] = []
    filled_rebal = 0
    unfilled_rebal = 0
    collar_savings_bps: List[float] = []

    for o in orders:
        if not isinstance(o, dict):
            continue
        otype = str(o.get("order_type") or "").upper()
        if "STOP" in otype:
            continue  # Protective GTC hard stops stay open by design
        st = str(o.get("status") or "").upper()
        side = str(o.get("side") or "").upper()
        lim = o.get("limit_price")
        fill = o.get("filled_avg_price")
        sav_bps: Optional[float] = None
        if st == "FILLED":
            filled_rebal += 1
            if lim and fill and float(lim) > 0 and float(fill) > 0:
                # Positive = filled better than limit collar (lower on BUY, higher on SELL)
                if side == "BUY":
                    sav_bps = round((float(lim) - float(fill)) / float(lim) * 10000.0, 1)
                elif side == "SELL":
                    sav_bps = round((float(fill) - float(lim)) / float(lim) * 10000.0, 1)
                if sav_bps is not None:
                    collar_savings_bps.append(sav_bps)
        elif st in ("CANCELED", "CANCELLED", "EXPIRED", "REJECTED"):
            unfilled_rebal += 1

        rebal_orders.append({
            "created_at": o.get("created_at"),
            "symbol": o.get("symbol"),
            "side": side,
            "order_type": otype,
            "qty": o.get("qty"),
            "filled_qty": o.get("filled_qty"),
            "limit_price": lim,
            "filled_avg_price": fill,
            "collar_improvement_bps": sav_bps,
            "status": st,
        })

    terminal_total = filled_rebal + unfilled_rebal
    fill_rate_pct = round(100.0 * filled_rebal / terminal_total, 1) if terminal_total > 0 else None
    mean_collar_imp = round(sum(collar_savings_bps) / len(collar_savings_bps), 1) if collar_savings_bps else None

    # Arrival price (CSV open) vs broker fill slippage from reconcile_audit
    pos_par = rec.get("position_parity") or {}
    roll = rec.get("rolling_health") or {}
    gates = rec.get("live_readiness_gates") or {}
    weighted_arrival_slip_bps = pos_par.get("weighted_slippage_bps")

    # Persistent Kill Switch & Guardrail Event Audit Log (upsert by session_date_ny)
    ks = broker.get("kill_switch") or {}
    grd = broker.get("guardrails") or {}
    exec_pol = broker.get("execution_policy") or {}
    session_date = str(broker.get("session_date_ny") or "")

    prior_log = prior.get("kill_switch_log") if isinstance(prior.get("kill_switch_log"), list) else []
    by_date: Dict[str, Dict[str, object]] = {
        str(e.get("session_date")): e for e in prior_log if isinstance(e, dict) and e.get("session_date")
    }
    if session_date:
        blocked_acts = [
            a for a in (broker.get("last_run_actions") or [])
            if isinstance(a, dict) and str(a.get("status") or "").upper() in (
                "KILL_SWITCH_TRIGGERED", "BLOCKED_GUARDRAIL", "BLOCKED_MACRO_SHOCK", "SKIP_OPEN_VOLATILITY_WINDOW"
            )
        ]
        by_date[session_date] = {
            "session_date": session_date,
            "checked_at": broker.get("generated_at"),
            "kill_switch_triggered": bool(ks.get("triggered", False)),
            "kill_switch_reasons": list(ks.get("reasons") or []),
            "macro_shock_active": bool(grd.get("macro_shock_active", False)),
            "execution_mode": exec_pol.get("mode") or grd.get("execution_mode") or "limit",
            "blocked_actions_count": len(blocked_acts),
        }

    ordered_log = [by_date[k] for k in sorted(by_date.keys())[-max_log_entries:]]
    ks_triggers_total = sum(1 for e in ordered_log if e.get("kill_switch_triggered"))

    payload: Dict[str, object] = {
        "schema": 1,
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "session_date_ny": session_date or None,
        "execution_quality": {
            "rebalance_orders_seen": len(rebal_orders),
            "filled_count": filled_rebal,
            "unfilled_or_canceled_count": unfilled_rebal,
            "limit_fill_rate_pct": fill_rate_pct,
            "mean_collar_improvement_bps": mean_collar_imp,
            "weighted_arrival_slippage_bps": weighted_arrival_slip_bps,
            "rolling_mean_slippage_bps": roll.get("mean_slippage_bps"),
            "sessions_tracked": roll.get("sessions_tracked", 0),
        },
        "kill_switch_audit": {
            "current_status": "TRIGGERED" if ks.get("triggered") else "ARMED_OK",
            "sessions_audited": len(ordered_log),
            "triggers_total": ks_triggers_total,
            "last_reasons": list(ks.get("reasons") or []),
        },
        "live_readiness_gates": gates,
        "recent_rebalance_orders": rebal_orders[:15],
        "kill_switch_log": ordered_log,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return payload


def main() -> int:
    ap = argparse.ArgumentParser(description="Build Execution Quality & Kill Switch Audit JSON")
    ap.add_argument("--data-dir", type=Path, default=DATA_DIR)
    ap.add_argument("--summary", action="store_true")
    args = ap.parse_args()
    res = build_execution_audit(data_dir=args.data_dir)
    if args.summary:
        eq = res["execution_quality"]
        ks = res["kill_switch_audit"]
        print(
            f"[ExecAudit] fill_rate={eq['limit_fill_rate_pct']}% ({eq['filled_count']}/{eq['filled_count'] + eq['unfilled_or_canceled_count']}) "
            f"| arrival_slip={eq['weighted_arrival_slippage_bps']}bps | collar_imp={eq['mean_collar_improvement_bps']}bps "
            f"| kill_switch={ks['current_status']} (triggers={ks['triggers_total']}/{ks['sessions_audited']})"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
