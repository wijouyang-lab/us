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

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", default="portfolio_paper_eod_state.json")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--mark-done", action="store_true")
    args = ap.parse_args()
    path = Path(args.state)
    today = datetime.now(NY).date().isoformat()
    state = {}
    if path.exists():
        try:
            state = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            state = {}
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
        path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        print(f"marked EOD complete for {today}")
        return 0
    ap.error("choose --check or --mark-done")
    return 2

if __name__ == "__main__":
    raise SystemExit(main())
