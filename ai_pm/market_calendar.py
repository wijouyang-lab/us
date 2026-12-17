#!/usr/bin/env python3
"""NYSE Full-Holiday, 13:00 ET Half-Day & Macro Event (FOMC/CPI/NFP) Execution Blackout Guard (MCP Tool #13).

Prevents automated & AI execution systems from:
  1. Submitting orders on full NYSE market holidays (2026-2028 deterministic calendar).
  2. Submitting late MOC (Market-On-Close) orders on NYSE 13:00 ET early-close half-days
     (Black Friday, Christmas Eve, July 3rd -> MOC cutoff is 12:45 ET, not 15:45 ET!).
  3. Launching aggressive equity rebalances into imminent FOMC rate decision / CPI / NFP volatility windows.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "dashboard" / "data"
NY_TZ = ZoneInfo("America/New_York")

# Official NYSE Full Market Holidays (2026-2028)
NYSE_FULL_HOLIDAYS: Dict[str, str] = {
    # 2026
    "2026-01-01": "New Year's Day",
    "2026-01-19": "Martin Luther King Jr. Day",
    "2026-02-16": "Washington's Birthday",
    "2026-04-03": "Good Friday",
    "2026-05-25": "Memorial Day",
    "2026-06-19": "Juneteenth National Independence Day",
    "2026-07-03": "Independence Day (Observed)",
    "2026-09-07": "Labor Day",
    "2026-11-26": "Thanksgiving Day",
    "2026-12-25": "Christmas Day",
    # 2027
    "2027-01-01": "New Year's Day",
    "2027-01-18": "Martin Luther King Jr. Day",
    "2027-02-15": "Washington's Birthday",
    "2027-03-26": "Good Friday",
    "2027-05-31": "Memorial Day",
    "2027-06-18": "Juneteenth (Observed)",
    "2027-07-05": "Independence Day (Observed)",
    "2027-09-06": "Labor Day",
    "2027-11-25": "Thanksgiving Day",
    "2027-12-24": "Christmas Day (Observed)",
    # 2028
    "2028-01-17": "Martin Luther King Jr. Day",
    "2028-02-21": "Washington's Birthday",
    "2028-04-14": "Good Friday",
    "2028-05-29": "Memorial Day",
    "2028-06-19": "Juneteenth",
    "2028-07-04": "Independence Day",
    "2028-09-04": "Labor Day",
    "2028-11-23": "Thanksgiving Day",
    "2028-12-25": "Christmas Day",
}

# Official NYSE 13:00 ET Early-Close Half-Days (2026-2028)
NYSE_HALF_DAYS: Dict[str, str] = {
    "2026-11-27": "Day After Thanksgiving (13:00 ET Early Close)",
    "2026-12-24": "Christmas Eve (13:00 ET Early Close)",
    "2027-11-26": "Day After Thanksgiving (13:00 ET Early Close)",
    "2028-07-03": "Day Before Independence Day (13:00 ET Early Close)",
    "2028-11-24": "Day After Thanksgiving (13:00 ET Early Close)",
}


def check_market_calendar_and_blackout(
    target_date: Optional[str] = None,
    data_dir: Path = DATA_DIR,
) -> Dict[str, Any]:
    """Check whether target_date (default NY today) is a holiday, 13:00 ET half-day, or macro blackout day."""
    if target_date:
        d = date.fromisoformat(str(target_date)[:10])
    else:
        d = datetime.now(timezone.utc).astimezone(NY_TZ).date()
    ds = d.isoformat()
    is_weekend = d.weekday() >= 5
    holiday_name = NYSE_FULL_HOLIDAYS.get(ds)
    half_day_name = NYSE_HALF_DAYS.get(ds)

    is_open_session = (not is_weekend) and (holiday_name is None)
    close_et = "CLOSED" if not is_open_session else ("13:00 ET" if half_day_name else "16:00 ET")
    moc_cutoff_et = None if not is_open_session else ("12:45 ET" if half_day_name else "15:45 ET")

    # Find next trading session
    nxt = d + timedelta(days=1)
    while nxt.weekday() >= 5 or nxt.isoformat() in NYSE_FULL_HOLIDAYS:
        nxt += timedelta(days=1)

    # Check catalyst_timeline.json for FOMC / CPI / NFP high-impact macro blackout within 0..1 day
    macro_blackout_events: List[Dict[str, Any]] = []
    cat_p = data_dir / "catalyst_timeline.json"
    if cat_p.exists():
        try:
            cat = json.loads(cat_p.read_text(encoding="utf-8"))
            for ev in (cat.get("events") or []):
                ev_d = str(ev.get("date") or "")[:10]
                if not ev_d:
                    continue
                delta = (date.fromisoformat(ev_d) - d).days
                cat_k = str(ev.get("category") or "").lower()
                if cat_k in ("fomc", "macro", "opex") and ev.get("impact") == "high" and 0 <= delta <= 1:
                    macro_blackout_events.append({
                        "date": ev_d,
                        "days_until": delta,
                        "category": cat_k,
                        "title": ev.get("title"),
                    })
        except Exception:
            pass

    execution_advice = "NORMAL_EXECUTION_ALLOWED"
    if not is_open_session:
        execution_advice = f"MARKET_CLOSED ({holiday_name or 'Weekend'}) -> defer orders to {nxt.isoformat()}"
    elif half_day_name:
        execution_advice = f"HALF_DAY_EARLY_CLOSE ({half_day_name}) -> use 09:35-09:45 ET limit orders; MOC cutoff is 12:45 ET"
    elif macro_blackout_events:
        execution_advice = "HIGH_VOL_MACRO_EVENT_WINDOW -> keep strict limit collars (+0.3%/-0.5%), avoid aggressive chase"

    return {
        "schema": "ai_market_calendar.v1",
        "date_ny": ds,
        "weekday": d.strftime("%A"),
        "is_open_session": is_open_session,
        "is_weekend": is_weekend,
        "is_nyse_holiday": holiday_name is not None,
        "holiday_name": holiday_name,
        "is_half_day": half_day_name is not None,
        "half_day_name": half_day_name,
        "market_close_et": close_et,
        "moc_cutoff_et": moc_cutoff_et,
        "next_trading_session": nxt.isoformat(),
        "macro_blackout_active": len(macro_blackout_events) > 0,
        "macro_blackout_events": macro_blackout_events,
        "execution_advice": execution_advice,
    }
