#!/usr/bin/env python3
"""DST-safe gate for the scheduled end-of-day paper-trading run.

Two UTC cron entries cover US daylight-saving and standard time. GitHub-hosted
cron delivery can be several hours late, so the gate accepts any time after the
16:00 ET close (16:00-23:59 ET) on a real XNYS session. It never accepts a
pre-close run and never accepts a weekend/holiday.
"""
from __future__ import annotations

from datetime import datetime, date, timedelta
from zoneinfo import ZoneInfo

NEW_YORK = ZoneInfo("America/New_York")

try:  # production requirements include exchange-calendars
    import exchange_calendars as xcals
    _XNYS = xcals.get_calendar("XNYS")
except Exception:  # pragma: no cover - conservative fallback
    _XNYS = None


def _easter(year: int) -> date:
    """Gregorian Easter Sunday (used for Good Friday)."""
    a = year % 19; b = year // 100; c = year % 100
    d = b // 4; e = b % 4; f = (b + 8) // 25; g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30; i = c // 4; k = c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = ((h + l - 7 * m + 114) % 31) + 1
    return date(year, month, day)

def _observed(day: date) -> date:
    if day.weekday() == 5: return day - timedelta(days=1)
    if day.weekday() == 6: return day + timedelta(days=1)
    return day

def _fallback_holiday(day: date) -> bool:
    y = day.year
    easter = _easter(y)
    # NYSE full-day holidays; early closes are still valid EOD sessions.
    fixed = {
        _observed(date(y, 1, 1)), _observed(date(y, 6, 19)),
        _observed(date(y, 7, 4)), _observed(date(y, 12, 25)),
        easter - timedelta(days=2),
    }
    def nth_weekday(month, weekday, n):
        d = date(y, month, 1)
        d += timedelta(days=(weekday - d.weekday()) % 7 + 7 * (n - 1))
        return d
    fixed.add(nth_weekday(1, 0, 3))   # MLK
    fixed.add(nth_weekday(2, 0, 3))   # Presidents
    # Memorial: last Monday in May
    d = date(y, 5, 31)
    while d.weekday() != 0: d -= timedelta(days=1)
    fixed.add(d)
    fixed.add(nth_weekday(9, 0, 1))   # Labor
    fixed.add(nth_weekday(11, 3, 4))  # Thanksgiving
    return day in fixed

def is_us_session(day: date) -> bool:
    if day.weekday() >= 5:
        return False
    if _fallback_holiday(day):
        return False
    if _XNYS is None:
        return True
    try:
        return bool(_XNYS.is_session(day.isoformat()))
    except Exception:
        return True


def should_run_eod(now: datetime | None = None) -> bool:
    """True only after 16:00 ET on a real XNYS session, including late cron."""
    local_now = datetime.now(NEW_YORK) if now is None else now.astimezone(NEW_YORK)
    if local_now.hour < 16:
        return False
    return is_us_session(local_now.date())


if __name__ == "__main__":
    now = datetime.now(NEW_YORK)
    allowed = should_run_eod(now)
    print(f"ET now={now.isoformat()} allowed={allowed}")
    print("true" if allowed else "false")
