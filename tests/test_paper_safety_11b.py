from __future__ import annotations

import json, sys
import pytest
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import paper_trading_schedule as sched

NY = ZoneInfo("America/New_York")

@pytest.fixture(autouse=True)
def _fallback_for_local_calendar(monkeypatch):
    # CI/production installs exchange_calendars; this makes the fallback tests
    # deterministic when the local test venv lacks it.
    monkeypatch.setenv("PAPER_ALLOW_CALENDAR_FALLBACK", "1")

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

def test_calendar_missing_fails_closed_by_default(monkeypatch):
    monkeypatch.delenv("PAPER_ALLOW_CALENDAR_FALLBACK", raising=False)
    old = sched._XNYS
    sched._XNYS = None
    try:
        assert sched.eod_gate(datetime(2026, 11, 27, 16, 30, tzinfo=NY)) == (False, "CALENDAR_UNAVAILABLE")
    finally:
        sched._XNYS = old

def test_calendar_missing_fallback_requires_explicit_opt_in(monkeypatch):
    old = sched._XNYS
    sched._XNYS = None
    monkeypatch.setenv("PAPER_ALLOW_CALENDAR_FALLBACK", "1")
    try:
        assert sched.eod_gate(datetime(2026, 11, 27, 16, 30, tzinfo=NY))[0] is True
        assert sched.eod_gate(datetime(2026, 11, 26, 16, 30, tzinfo=NY)) == (False, "HOLIDAY")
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

def _guard_code(path, mode):
    import os, subprocess
    env = dict(os.environ); env["GITHUB_RUN_ID"] = "test-1"
    return subprocess.run(
        [sys.executable, str(ROOT/"scripts/paper_eod_guard.py"), "--state", str(path), mode],
        text=True, env=env, capture_output=True,
    ).returncode

def test_guard_first_then_duplicate_skips(tmp_path):
    assert _guard_run(tmp_path, "--check") == "run"
    _guard_run(tmp_path, "--mark-done")
    assert _guard_run(tmp_path, "--check") == "skip"
    data = json.loads((tmp_path/"state.json").read_text())
    assert data["last_completed_et_date"] == datetime.now(NY).date().isoformat()
    assert data["run_id"] == "test-1"

def test_guard_yesterday_runs(tmp_path):
    import json
    p=tmp_path/"state.json"
    p.write_text(json.dumps({"last_completed_et_date":"2000-01-01"}),encoding="utf-8")
    assert _guard_run(tmp_path,"--check")=="run"

def test_guard_corrupt_json_fails_closed(tmp_path):
    p=tmp_path/"state.json"; p.write_text("{broken",encoding="utf-8")
    assert _guard_code(p,"--check") == 2
    assert _guard_code(p,"--mark-done") == 2

def test_guard_root_not_object_fails_closed(tmp_path):
    import json
    p=tmp_path/"state.json"; p.write_text(json.dumps([1,2]),encoding="utf-8")
    assert _guard_code(p,"--check") == 2

def test_guard_bad_date_fails_closed(tmp_path):
    import json
    p=tmp_path/"state.json"; p.write_text(json.dumps({"last_completed_et_date":"30-11-2026"}),encoding="utf-8")
    assert _guard_code(p,"--check") == 2

def test_guard_atomic_write_is_readable(tmp_path):
    p=tmp_path/"state.json"
    assert _guard_run(tmp_path,"--check")=="run"
    assert _guard_run(tmp_path,"--mark-done").startswith("marked")
    import json
    data=json.loads(p.read_text(encoding="utf-8"))
    assert data["last_completed_et_date"]
    assert not (tmp_path/"state.json.tmp").exists()

def test_guard_write_failure_returns_nonzero(tmp_path):
    p=tmp_path/"missing"/"state.json"
    assert _guard_code(p,"--mark-done") == 3

def test_workflow_has_no_manual_bypass():
    wf = (ROOT/".github/workflows/paper-trading.yml").read_text(encoding="utf-8")
    assert "bypassing clock gate" not in wf
    assert "inputs.eod == 'true'" not in wf and "inputs.eod != 'true'" not in wf
    assert "inputs.eod == true" in wf and "inputs.eod != true" in wf
    assert "GATE_OUTPUT=$(python scripts/paper_trading_schedule.py)" in wf
    assert "paper_eod_guard.py --check" in wf
    assert "paper_eod_guard.py --mark-done" in wf

def test_calendar_dependency_precedes_gate():
    wf = (ROOT/".github/workflows/paper-trading.yml").read_text(encoding="utf-8")
    assert wf.index("Install and verify fail-closed EOD calendar dependency") < wf.index("Check scheduled execution window")
    assert "exchange-calendars==4.13.2" in wf
    assert 'get_calendar("XNYS")' in wf

def test_shared_writer_concurrency():
    paper = (ROOT/".github/workflows/paper-trading.yml").read_text(encoding="utf-8")
    scan = (ROOT/".github/workflows/scan.yml").read_text(encoding="utf-8")
    rebuild = (ROOT/".github/workflows/rebuild-quant-price-history.yml").read_text(encoding="utf-8")
    backfill = (ROOT/".github/workflows/backfill-ohlcv-once.yml").read_text(encoding="utf-8")
    for wf in (paper, scan, rebuild, backfill):
        assert "group: us-stock-scan" in wf
        assert "cancel-in-progress: false" in wf


def test_ai_dates_stay_independent():
    dash = (ROOT/"dashboard_export.py").read_text(encoding="utf-8")
    scan = (ROOT/"scan.py").read_text(encoding="utf-8")
    app = (ROOT/"app.js").read_text(encoding="utf-8")
    assert 'astimezone(ZoneInfo("America/New_York"))' in dash
    assert 'Generated_At' in scan and 'Generated_At' in dash
    assert 'ai_snapshot_date' in app
    assert 'rows[i].scan_date' not in app[app.index("AI freshness"):app.index("AI freshness")+2500]


def _write_state(tmp_path, raw):
    p=tmp_path/"state.json"; p.write_text(raw,encoding="utf-8"); return p

def test_guard_strict_dates(tmp_path):
    from datetime import date
    valid = date.today().isoformat()
    p=_write_state(tmp_path, '{"last_completed_et_date":"%s"}' % valid)
    assert _guard_code(p,"--check")==0
    for bad in ("2026-1-1","2026/01/01"," 2026-01-01 ","2026-02-30","2099-01-01"):
        _write_state(tmp_path, '{"last_completed_et_date":"%s"}' % bad)
        assert _guard_code(tmp_path/"state.json","--check")==2, bad

def test_guard_rejects_wrong_timestamp_and_run_id(tmp_path):
    from datetime import date
    d=date.today().isoformat()
    cases=[
      '{"last_completed_et_date":"%s","completed_at_utc":123}' % d,
      '{"last_completed_et_date":"%s","completed_at_utc":"2026-11-30T14:00:00"}' % d,
      '{"last_completed_et_date":"%s","completed_at_utc":"2026-11-30T14:00:00-05:00"}' % d,
      '{"last_completed_et_date":"%s","run_id":123}' % d,
      '{"last_completed_et_date":"%s","unexpected":"x"}' % d,
    ]
    for raw in cases:
        _write_state(tmp_path, raw)
        assert _guard_code(tmp_path/"state.json","--check")==2, raw

def test_mark_done_does_not_overwrite_corrupt_state(tmp_path):
    p=_write_state(tmp_path, '{"last_completed_et_date":"bad')
    before=p.read_bytes()
    assert _guard_code(p,"--mark-done")==2
    assert p.read_bytes()==before
