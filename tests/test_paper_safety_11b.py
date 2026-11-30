from __future__ import annotations

import json, sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import paper_trading_schedule as sched

NY = ZoneInfo("America/New_York")

def test_manual_1559_rejected():
    assert sched.eod_gate(datetime(2026, 11, 27, 15, 59, tzinfo=NY)) == (False, "PRE_CLOSE")

def test_manual_1600_allowed():
    assert sched.eod_gate(datetime(2026, 11, 27, 16, 0, tzinfo=NY))[0] is True

def test_manual_thanksgiving_rejected():
    assert sched.eod_gate(datetime(2026, 11, 26, 16, 30, tzinfo=NY)) == (False, "HOLIDAY")

def test_manual_saturday_rejected():
    assert sched.eod_gate(datetime(2026, 11, 28, 22, 30, tzinfo=NY)) == (False, "WEEKEND")

def test_manual_late_2224_allowed():
    assert sched.eod_gate(datetime(2026, 11, 27, 22, 24, tzinfo=NY))[0] is True

def test_good_friday_rejected():
    assert sched.eod_gate(datetime(2026, 4, 3, 16, 30, tzinfo=NY)) == (False, "HOLIDAY")

def test_christmas_rejected():
    assert sched.eod_gate(datetime(2026, 12, 25, 17, 0, tzinfo=NY)) == (False, "HOLIDAY")

def test_calendar_missing_fallback_still_rejects_holiday():
    old = sched._XNYS
    sched._XNYS = None
    try:
        assert sched.eod_gate(datetime(2026, 11, 27, 16, 30, tzinfo=NY))[0] is True
        assert sched.eod_gate(datetime(2026, 11, 26, 16, 30, tzinfo=NY))[0] is False
    finally:
        sched._XNYS = old

def test_calendar_exception_fails_closed():
    class Bad:
        def is_session(self, _): raise RuntimeError("calendar down")
    old = sched._XNYS
    sched._XNYS = Bad()
    try:
        assert sched.eod_gate(datetime(2026, 11, 27, 16, 30, tzinfo=NY)) == (False, "CALENDAR_ERROR")
    finally:
        sched._XNYS = old

def test_both_dst_crons_are_after_close_but_guard_dedupes(tmp_path):
    # 20:30 UTC = 16:30 EDT; 21:30 UTC = 17:30 EDT. Both are post-close;
    # the persisted guard, not the clock, prevents a duplicate EOD.
    assert sched.eod_gate(datetime(2026, 7, 20, 20, 30, tzinfo=timezone.utc))[0] is True
    assert sched.eod_gate(datetime(2026, 7, 20, 21, 30, tzinfo=timezone.utc))[0] is True


def _guard_run(tmp_path, mode):
    import os, subprocess
    env = dict(os.environ); env["GITHUB_RUN_ID"] = "test-1"
    return subprocess.check_output(
        [sys.executable, str(ROOT/"scripts/paper_eod_guard.py"), "--state", str(tmp_path/"state.json"), mode],
        text=True, env=env,
    ).strip()

def test_guard_first_then_duplicate_skips(tmp_path):
    assert _guard_run(tmp_path, "--check") == "run"
    _guard_run(tmp_path, "--mark-done")
    assert _guard_run(tmp_path, "--check") == "skip"
    data = json.loads((tmp_path/"state.json").read_text())
    assert data["last_completed_et_date"] == datetime.now(NY).date().isoformat()
    assert data["run_id"] == "test-1"

def test_workflow_has_no_manual_bypass():
    wf = (ROOT/".github/workflows/paper-trading.yml").read_text(encoding="utf-8")
    assert "bypassing clock gate" not in wf
    assert "GATE_OUTPUT=$(python scripts/paper_trading_schedule.py)" in wf
    assert "paper_eod_guard.py --check" in wf
    assert "paper_eod_guard.py --mark-done" in wf
