#!/usr/bin/env python3
"""Emergency Halt Red Button & Broker Order Cancel Utility (Paper-Only Safety Locked).

Provides instant 1-command emergency controls for human fund managers:
  1. `--halt-ai --reason "..."`  : Immediately freezes ALL AI Shadow/LLM proposals -> forces 100% frozen X16_THERM baseline.
  2. `--resume-ai`               : Lifts the AI emergency halt cleanly.
  3. `--cancel-broker-orders`    : Cancels ALL open orders at Alpaca/IBKR Paper (dry-run by default; requires `--confirm`).
  4. `--status`                  : Prints a concise 5-line emergency operational status summary.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DATA_DIR = ROOT / "dashboard" / "data"
HALT_JSON = DATA_DIR / "ai_emergency_halt.json"


def get_ai_halt_state(halt_path: Path = HALT_JSON) -> Dict[str, Any]:
    if not halt_path.exists():
        return {"halted": False, "reason": None, "updated_at": None}
    try:
        d = json.loads(halt_path.read_text(encoding="utf-8"))
        return {
            "halted": bool(d.get("halted")),
            "reason": d.get("reason"),
            "updated_at": d.get("updated_at"),
            "actor": d.get("actor"),
        }
    except Exception:
        return {"halted": False, "reason": None, "updated_at": None}


def set_ai_halt(halted: bool, reason: str = "", actor: str = "human_pm", halt_path: Path = HALT_JSON) -> Dict[str, Any]:
    state = {
        "schema": "ai_emergency_halt.v1",
        "halted": bool(halted),
        "reason": reason.strip() or ("Manual emergency AI halt -> locked to X16_THERM" if halted else "AI Shadow Desk resumed"),
        "actor": actor,
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    halt_path.parent.mkdir(parents=True, exist_ok=True)
    halt_path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return state


def cancel_all_broker_orders(adapter: Any, confirm: bool = False) -> Dict[str, Any]:
    if not getattr(adapter, "is_paper", False):
        raise RuntimeError("SAFETY_BLOCK: emergency_halt.py only permits PAPER adapters.")
    open_orders = adapter.get_open_orders() or []
    canceled: List[str] = []
    if confirm:
        for o in open_orders:
            oid = str(o.get("order_id") or "")
            if oid:
                adapter.cancel_order(oid)
                canceled.append(oid)
    return {
        "broker": getattr(adapter, "broker_name", "unknown"),
        "dry_run": not confirm,
        "open_orders_found": len(open_orders),
        "canceled_ids": canceled,
    }


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Emergency Halt Red Button for AI-PM & Paper Broker")
    ap.add_argument("--halt-ai", action="store_true", help="Immediately halt AI Desk and lock to frozen X16_THERM")
    ap.add_argument("--resume-ai", action="store_true", help="Resume AI Shadow Desk after halt")
    ap.add_argument("--reason", default="", help="Audit reason for halt/resume")
    ap.add_argument("--cancel-broker-orders", action="store_true", help="Cancel all open orders on Paper broker")
    ap.add_argument("--broker", choices=["alpaca_paper", "ibkr_paper"], default="alpaca_paper")
    ap.add_argument("--confirm", action="store_true", help="Actually execute order cancellations (omit for dry-run)")
    ap.add_argument("--status", action="store_true", help="Show current emergency halt & Kill Switch status")
    args = ap.parse_args(argv)

    if args.halt_ai:
        st = set_ai_halt(True, reason=args.reason)
        print(f"🚨 [EMERGENCY HALT ACTIVE] AI Desk locked to frozen X16_THERM: {st['reason']}")
        return 0
    if args.resume_ai:
        st = set_ai_halt(False, reason=args.reason)
        print(f"✅ [AI DESK RESUMED] {st['reason']}")
        return 0
    if args.cancel_broker_orders:
        if args.broker == "alpaca_paper":
            from brokers.alpaca_paper import AlpacaPaperAdapter
            key = os.environ.get("ALPACA_PAPER_API_KEY", "").strip()
            sec = os.environ.get("ALPACA_PAPER_SECRET_KEY", "").strip()
            if not key or not sec:
                print("[ERR] ALPACA_PAPER_API_KEY / SECRET_KEY not set.", file=sys.stderr)
                return 2
            adp = AlpacaPaperAdapter(api_key=key, secret_key=sec)
        else:
            from brokers.ibkr_paper import IBKRPaperAdapter
            acct = os.environ.get("IBKR_PAPER_ACCOUNT_ID", "").strip()
            if not acct:
                print("[ERR] IBKR_PAPER_ACCOUNT_ID not set.", file=sys.stderr)
                return 2
            adp = IBKRPaperAdapter(account_id=acct)
        res = cancel_all_broker_orders(adp, confirm=bool(args.confirm))
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    st = get_ai_halt_state()
    bp = {}
    if (DATA_DIR / "broker_paper.json").exists():
        try:
            bp = json.loads((DATA_DIR / "broker_paper.json").read_text(encoding="utf-8"))
        except Exception:
            pass
    ks = (bp.get("kill_switch") or {}).get("triggered", False)
    print(f"AI Emergency Halt : {'🚨 HALTED (' + str(st['reason']) + ')' if st['halted'] else '✅ NORMAL (Active Shadow)'}")
    print(f"Broker Kill Switch: {'🚨 TRIGGERED' if ks else '✅ ARMED_OK'}")
    print(f"Frozen Strategy   : X16_THERM (Paper-Only, 1.0x Zero Leverage)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
