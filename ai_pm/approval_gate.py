#!/usr/bin/env python3
"""Human-in-the-Loop Approval Gate for AI-PM Deviations (Safe-Timeout Fallback to X16_THERM).

Bridge between Shadow Mode and Supervised Autonomy:
  - If AI Shadow PM proposes a material deviation (>= 5% weight shift or ticker veto) from X16_THERM,
    this gate creates a time-boxed approval ticket (`dashboard/data/ai_approval_queue.json`).
  - Human fund manager can APPROVE or REJECT via CLI (`python ai_pm/approval_gate.py --approve <id>`).
  - Fail-Safe Rule: if a ticket expires (default 30 minutes) without human approval -> automatically
    resolves to frozen `X16_THERM` baseline weights so trading never stalls or executes unapproved AI bets!
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai_pm.context_builder import DATA_DIR

QUEUE_PATH = DATA_DIR / "ai_approval_queue.json"
DEFAULT_TTL_MINUTES = 30
MATERIAL_DEVIATION_PCT = 5.0


def _load_queue(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {"schema": "ai_approval_queue.v1", "tickets": []}
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) and isinstance(d.get("tickets"), list) else {"schema": "ai_approval_queue.v1", "tickets": []}
    except Exception:
        return {"schema": "ai_approval_queue.v1", "tickets": []}


def _save_queue(q: Dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    q["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    path.write_text(json.dumps(q, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def enqueue_if_material(
    decision_entry: Dict[str, Any],
    queue_path: Path = QUEUE_PATH,
    ttl_minutes: int = DEFAULT_TTL_MINUTES,
    now_utc: Optional[datetime] = None,
) -> Optional[Dict[str, Any]]:
    """Create a pending human-approval ticket if AI proposal deviates >= 5% or vetoes a ticker."""
    dev = float(decision_entry.get("deviation_vs_x16_pct") or 0.0)
    vetoes = decision_entry.get("vetoed_tickers") or []
    if dev < MATERIAL_DEVIATION_PCT and not vetoes:
        return None

    now = now_utc or datetime.now(timezone.utc)
    asof = str(decision_entry.get("asof_date") or now.date().isoformat())
    sig_raw = f"{asof}|{json.dumps(decision_entry.get('final_weights') or {}, sort_keys=True)}"
    tid = f"AIPM-{asof.replace('-', '')}-{hashlib.sha256(sig_raw.encode()).hexdigest()[:6].upper()}"

    q = _load_queue(queue_path)
    for t in q["tickets"]:
        if t.get("ticket_id") == tid:
            return t

    ticket = {
        "ticket_id": tid,
        "asof_date": asof,
        "created_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "expires_at": (now + timedelta(minutes=ttl_minutes)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "status": "PENDING_HUMAN_APPROVAL",
        "deviation_vs_x16_pct": dev,
        "vetoed_tickers": vetoes,
        "confidence": decision_entry.get("confidence"),
        "thesis": decision_entry.get("thesis"),
        "invalidation": decision_entry.get("invalidation"),
        "baseline_weights": decision_entry.get("baseline_weights") or {},
        "proposed_weights": decision_entry.get("final_weights") or {},
        "resolved_by": None,
        "resolved_at": None,
    }
    q["tickets"].append(ticket)
    q["tickets"] = q["tickets"][-50:]
    _save_queue(q, queue_path)
    return ticket


def decide_ticket(
    ticket_id: str,
    approve: bool,
    reviewer: str = "human_pm",
    queue_path: Path = QUEUE_PATH,
    now_utc: Optional[datetime] = None,
) -> Dict[str, Any]:
    now = now_utc or datetime.now(timezone.utc)
    q = _load_queue(queue_path)
    for t in q["tickets"]:
        if t.get("ticket_id") == ticket_id:
            t["status"] = "APPROVED_BY_HUMAN" if approve else "REJECTED_BY_HUMAN"
            t["resolved_by"] = reviewer
            t["resolved_at"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
            _save_queue(q, queue_path)
            return t
    raise KeyError(f"Ticket not found: {ticket_id}")


def resolve_effective_weights(
    ticket_id: str,
    queue_path: Path = QUEUE_PATH,
    now_utc: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Return approved AI weights ONLY if explicitly human-approved; expired/pending/rejected -> X16 baseline!"""
    now = now_utc or datetime.now(timezone.utc)
    q = _load_queue(queue_path)
    for t in q["tickets"]:
        if t.get("ticket_id") != ticket_id:
            continue
        st = t.get("status")
        if st == "APPROVED_BY_HUMAN":
            return {"status": "APPROVED_BY_HUMAN", "weights": dict(t["proposed_weights"]), "used_ai": True}
        if st == "PENDING_HUMAN_APPROVAL":
            exp = datetime.fromisoformat(str(t["expires_at"]).replace("Z", "+00:00"))
            if now >= exp:
                t["status"] = "EXPIRED_FALLBACK_X16"
                t["resolved_by"] = "timeout_guard"
                t["resolved_at"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
                _save_queue(q, queue_path)
                return {"status": "EXPIRED_FALLBACK_X16", "weights": dict(t["baseline_weights"]), "used_ai": False}
            return {"status": "PENDING_WAIT_FALLBACK_X16", "weights": dict(t["baseline_weights"]), "used_ai": False}
        return {"status": str(st), "weights": dict(t["baseline_weights"]), "used_ai": False}
    raise KeyError(f"Ticket not found: {ticket_id}")


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Human-in-the-Loop AI-PM Approval Gate")
    ap.add_argument("--approve", default=None, help="Approve pending ticket ID")
    ap.add_argument("--reject", default=None, help="Reject pending ticket ID")
    ap.add_argument("--list", action="store_true", help="List recent approval tickets")
    args = ap.parse_args(argv)
    if args.approve:
        t = decide_ticket(args.approve, approve=True)
        print(f"[OK] Approved {t['ticket_id']} -> {t['status']}")
    elif args.reject:
        t = decide_ticket(args.reject, approve=False)
        print(f"[OK] Rejected {t['ticket_id']} -> {t['status']}")
    else:
        q = _load_queue(QUEUE_PATH)
        print(json.dumps(q, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
