#!/usr/bin/env python3
"""Daily EOD idempotency guard.

One completed EOD per America/New_York trade date. `--check` prints run/skip;
`--mark-done` records success only after the paper ledger and report succeed.
"""
from __future__ import annotations

import argparse, json, os
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")

class StateError(RuntimeError):
    pass


def load_state(path: Path) -> dict:
    """Load and validate; missing is the only acceptable 'never completed'."""
    if not path.exists():
        return {}
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise StateError(f"invalid EOD state JSON: {exc}") from exc
    if not isinstance(state, dict):
        raise StateError("EOD state root must be a JSON object")
    raw = state.get("last_completed_et_date")
    if not isinstance(raw, str) or not raw.strip():
        raise StateError("EOD state missing/invalid last_completed_et_date")
    try:
        completed = datetime.strptime(raw, "%Y-%m-%d").date()
    except ValueError as exc:
        raise StateError("EOD state last_completed_et_date must be YYYY-MM-DD") from exc
    if completed > datetime.now(NY).date():
        raise StateError("EOD state date is in the future")
    return state


def atomic_write(path: Path, state: dict) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", default="portfolio_paper_eod_state.json")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--mark-done", action="store_true")
    args = ap.parse_args()
    path = Path(args.state)
    today = datetime.now(NY).date().isoformat()
    try:
        state = load_state(path)
    except StateError as exc:
        print(f"::error::EOD state fail-closed: {exc}")
        return 2
    if args.check:
        done = str(state.get("last_completed_et_date") or "") == today
        print("skip" if done else "run")
        return 0
    if args.mark_done:
        state.update({
            "last_completed_et_date": today,
            "completed_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "run_id": os.environ.get("GITHUB_RUN_ID", ""),
        })
        try:
            atomic_write(path, state)
        except Exception as exc:
            print(f"::error::EOD state write failed: {exc}")
            return 3
        print(f"marked EOD complete for {today}")
        return 0
    ap.error("choose --check or --mark-done")
    return 2

if __name__ == "__main__":
    raise SystemExit(main())
