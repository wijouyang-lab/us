"""Offline unit tests for US macro economic indicator dates & next-release calendar."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from dashboard.fetch_macro_indicators import RELEASE_SCHEDULES, compute_next_release, enrich_items_with_schedule

ROOT = Path(__file__).resolve().parent.parent


def test_all_11_macro_indicators_have_dates_and_next_release():
    mi = json.loads((ROOT / "dashboard" / "data" / "macro_indicators.json").read_text(encoding="utf-8"))
    items = mi.get("items") or []
    assert len(items) == 11
    for it in items:
        assert it["key"] in RELEASE_SCHEDULES
        assert it.get("date"), f"Missing observation date for {it['key']}"
        assert it.get("next_release_date"), f"Missing next_release_date for {it['key']}"
        assert it.get("next_release_et") and "ET" in it["next_release_et"]
        assert it.get("next_release_bj") and "北京" in it["next_release_bj"]
        assert it.get("release_freq") in ("weekly", "monthly")
        assert it.get("release_rule")


def test_compute_next_release_year_rollover_and_dst():
    # Winter (EST = UTC-5 -> Beijing +13h): Dec 11, 2026 (Fri) -> EIA Wed Dec 16 10:30 ET = 23:30 BJ; ISM Jan 4, 2027 (Mon)
    ref_winter = datetime(2026, 12, 11, 5, 0, tzinfo=timezone.utc)
    eia = compute_next_release("eia_crude", now_utc=ref_winter)
    assert eia["next_release_date"] == "2026-12-16"
    assert eia["next_release_et"] == "2026-12-16 10:30 ET"
    assert eia["next_release_bj"] == "2026-12-16 23:30 北京"

    claims = compute_next_release("claims", now_utc=ref_winter)
    assert claims["next_release_date"] == "2026-12-17"
    assert claims["next_release_bj"] == "2026-12-17 21:30 北京"

    ism = compute_next_release("ism", now_utc=ref_winter)
    assert ism["next_release_date"] == "2027-01-04"  # Jan 1 Fri holiday, Jan 2-3 weekend -> Mon Jan 4!
    assert ism["next_release_bj"] == "2027-01-04 23:00 北京"

    # Summer (EDT = UTC-4 -> Beijing +12h): Jul 1, 2026 -> Claims Thu Jul 2 08:30 ET = 20:30 BJ
    ref_summer = datetime(2026, 7, 1, 12, 0, tzinfo=timezone.utc)
    cl_s = compute_next_release("claims", now_utc=ref_summer)
    assert cl_s["next_release_date"] == "2026-07-02"
    assert cl_s["next_release_bj"] == "2026-07-02 20:30 北京"


def test_ism_missing_date_autofilled_and_app_js_renders_schedule():
    sample = [{"key": "ism", "name": "ISM制造业PMI", "value": 53.8, "unit": "", "date": None}]
    enriched = enrich_items_with_schedule(sample, now_utc=datetime(2026, 12, 11, 5, 0, tzinfo=timezone.utc))
    assert enriched[0]["date"] == "2026-11-01"
    assert enriched[0]["next_release_date"] == "2027-01-04"

    app_js = (ROOT / "app.js").read_text(encoding="utf-8")
    assert "macroScheduleInfo" in app_js and "⏰ 下次" in app_js and "macroDateLabel" in app_js
