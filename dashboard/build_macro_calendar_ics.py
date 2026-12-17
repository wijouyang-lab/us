#!/usr/bin/env python3
"""Generate standard RFC 5545 iCalendar (.ics) feed for US Macro Releases & FOMC Decisions.

Strictly read-only display utility ($0 free, zero external deps).
Users can click "📅 订阅美股宏观日历 (.ics)" on the dashboard to import or subscribe in
Apple Calendar, Google Calendar, or Outlook with automatic 30-minute reminders.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Tuple
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
MACRO_JSON = ROOT / "dashboard" / "data" / "macro_indicators.json"
OUT_ICS = ROOT / "dashboard" / "data" / "us_macro_calendar.ics"
US_ET = ZoneInfo("America/New_York")

FOMC_SCHEDULE: List[Tuple[str, bool]] = [
    ("2026-01-28", False),
    ("2026-03-18", True),
    ("2026-04-29", False),
    ("2026-06-17", True),
    ("2026-07-29", False),
    ("2026-09-16", True),
    ("2026-10-28", False),
    ("2026-12-09", True),
    ("2027-01-27", False),
    ("2027-03-17", True),
    ("2027-04-28", False),
    ("2027-06-16", True),
    ("2027-07-28", False),
    ("2027-09-22", True),
    ("2027-10-27", False),
    ("2027-12-15", True),
]


def _ics_escape(text: str) -> str:
    return (
        str(text or "")
        .replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\n", "\\n")
    )


def _fmt_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _build_vevent(
    uid: str,
    start_et: datetime,
    duration_min: int,
    summary: str,
    description: str,
    dtstamp: str,
) -> List[str]:
    end_et = start_et + timedelta(minutes=duration_min)
    return [
        "BEGIN:VEVENT",
        f"UID:{uid}",
        f"DTSTAMP:{dtstamp}",
        f"DTSTART:{_fmt_utc(start_et)}",
        f"DTEND:{_fmt_utc(end_et)}",
        f"SUMMARY:{_ics_escape(summary)}",
        f"DESCRIPTION:{_ics_escape(description)}",
        "BEGIN:VALARM",
        "TRIGGER:-PT30M",
        "ACTION:DISPLAY",
        f"DESCRIPTION:{_ics_escape('30分钟后发布：' + summary)}",
        "END:VALARM",
        "END:VEVENT",
    ]


def build_macro_calendar_ics(
    macro_json: Path = MACRO_JSON,
    out_ics: Path = OUT_ICS,
    ref_date: date | None = None,
) -> Dict[str, object]:
    today = ref_date or datetime.now(US_ET).date()
    dtstamp = _fmt_utc(datetime.now(timezone.utc))
    lines: List[str] = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Invest Terminal US Quant//Macro & FOMC Calendar//ZH",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "X-WR-CALNAME:美股宏观与FOMC日历 (Invest Terminal)",
        "X-WR-TIMEZONE:Asia/Shanghai",
    ]
    event_count = 0

    # 1. Upcoming FOMC decisions (from 7 days ago onward through 2027)
    cutoff = today - timedelta(days=7)
    for iso_d, has_sep in FOMC_SCHEDULE:
        d = date.fromisoformat(iso_d)
        if d < cutoff:
            continue
        start_et = datetime(d.year, d.month, d.day, 14, 0, tzinfo=US_ET)
        sep_txt = "（含点阵图 SEP + 鲍威尔发布会）" if has_sep else "（含鲍威尔发布会）"
        lines.extend(
            _build_vevent(
                uid=f"fomc-{iso_d}@wijouyang-lab.github.io",
                start_et=start_et,
                duration_min=90,
                summary=f"🏛️ 美联储 FOMC 利率决议{sep_txt}",
                description=f"美东 14:00 公布利率声明，14:30 主席新闻发布会。来源：Federal Reserve 官方议息日程。",
                dtstamp=dtstamp,
            )
        )
        event_count += 1

    # 2. Upcoming official US macro indicator releases from macro_indicators.json
    if macro_json.exists():
        try:
            payload = json.loads(macro_json.read_text(encoding="utf-8"))
            items = payload.get("items") or []
        except Exception:
            items = []
        seen_uid = set()
        for it in items:
            if not isinstance(it, dict):
                continue
            key = str(it.get("key") or "")
            name = str(it.get("name") or key)
            nxt_et = str(it.get("next_release_et") or "").strip()
            if not nxt_et or len(nxt_et) < 16:
                continue
            try:
                # Format: "YYYY-MM-DD HH:MM ET"
                dt_naive = datetime.strptime(nxt_et[:16], "%Y-%m-%d %H:%M")
                start_et = dt_naive.replace(tzinfo=US_ET)
            except Exception:
                continue
            uid = f"macro-{key}-{nxt_et[:10]}@wijouyang-lab.github.io"
            if uid in seen_uid:
                continue
            seen_uid.add(uid)
            prev_val = f"{it.get('value')}{it.get('unit') or ''}" if it.get("value") is not None else "—"
            desc = (
                f"前值：{prev_val}（数据期 {it.get('date') or '—'}）\n"
                f"发布规律：{it.get('release_rule') or '—'}\n"
                f"北京时间：{it.get('next_release_bj') or '—'}"
            )
            lines.extend(
                _build_vevent(
                    uid=uid,
                    start_et=start_et,
                    duration_min=30,
                    summary=f"📊 美国宏观：{name}",
                    description=desc,
                    dtstamp=dtstamp,
                )
            )
            event_count += 1

    lines.append("END:VCALENDAR")
    out_ics.parent.mkdir(parents=True, exist_ok=True)
    out_ics.write_text("\r\n".join(lines) + "\r\n", encoding="utf-8")
    print(f"[OK] Macro Calendar ICS ({event_count} events) -> {out_ics}")
    return {"events": event_count, "path": str(out_ics)}


def main() -> int:
    build_macro_calendar_ics()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
