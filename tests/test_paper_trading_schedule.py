from __future__ import annotations

import os, sys
from datetime import datetime, timezone
from pathlib import Path

os.environ.setdefault("PAPER_ALLOW_CALENDAR_FALLBACK", "1")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from paper_trading_schedule import should_run_eod


def test_dst_late_cron_is_allowed():
    # July: both 16:30 and 17:30 EDT are post-close and must not be lost to late cron.
    assert should_run_eod(datetime(2026, 7, 20, 20, 30, tzinfo=timezone.utc))
    assert should_run_eod(datetime(2026, 7, 20, 21, 30, tzinfo=timezone.utc))


def test_standard_time_cron_only_one_schedule_is_allowed():
    # January: 20:30 UTC is 15:30 EST; 21:30 UTC is 16:30 EST.
    assert not should_run_eod(datetime(2026, 1, 20, 20, 30, tzinfo=timezone.utc))
    assert should_run_eod(datetime(2026, 1, 20, 21, 30, tzinfo=timezone.utc))


def test_weekends_never_run_eod():
    # Saturday 16:30 in New York.
    assert not should_run_eod(datetime(2026, 7, 25, 20, 30, tzinfo=timezone.utc))


def test_gate_uses_new_york_local_hour():
    assert not should_run_eod(datetime(2026, 7, 20, 19, 59, tzinfo=timezone.utc))  # 15:59 EDT
    assert should_run_eod(datetime(2026, 7, 20, 20, 59, tzinfo=timezone.utc))  # 16:59 EDT
    assert should_run_eod(datetime(2026, 7, 20, 21, 0, tzinfo=timezone.utc))  # 17:00 EDT, late cron


if __name__ == "__main__":
    tests = [
        test_dst_late_cron_is_allowed,
        test_standard_time_cron_only_one_schedule_is_allowed,
        test_weekends_never_run_eod,
        test_gate_uses_new_york_local_hour,
    ]
    for test in tests:
        test()
        print(f"[PASS] {test.__name__}")
    print(f"Result: {len(tests)}/{len(tests)} passed")
