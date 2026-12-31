"""Offline unit tests for independent Dead-Man's Switch Mobile Push Watchdog."""
from __future__ import annotations

import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import scripts.watchdog_mobile_alert as wd

ROOT = Path(__file__).resolve().parent.parent


def _write_fixture(d: Path, scan_ts: str, rev_ts: str, dash_ts: str, broker_ts: str, scan_conc: str = "success", ks: bool = False):
    (d / "last_run.json").write_text(json.dumps({
        "generated_at": dash_ts,
        "runtimes": {
            "scan": {"latest": {"status": "completed", "conclusion": scan_conc, "updated_at": scan_ts}},
            "review": {"latest": {"status": "completed", "conclusion": "success", "updated_at": rev_ts}},
        },
    }), encoding="utf-8")
    (d / "dashboard_data.json").write_text(json.dumps({"generated_at": dash_ts}), encoding="utf-8")
    (d / "broker_paper.json").write_text(json.dumps({
        "generated_at": broker_ts,
        "kill_switch": {"triggered": ks, "reasons": ["TEST_KS"] if ks else []},
    }), encoding="utf-8")


def test_watchdog_christmas_holiday_no_false_alarm(tmp_path):
    # Thu Dec 24 -> Mon Dec 28 morning (66h calendar, <10h NYSE trading hours -> MUST stay OK!)
    _write_fixture(tmp_path, "2026-12-24T14:10:00Z", "2026-12-24T22:25:00Z", "2026-12-28T13:00:00Z", "2026-12-24T21:15:00Z")
    res = wd.evaluate_watchdog(tmp_path, now_dt=datetime(2026, 12, 28, 13, 30, tzinfo=timezone.utc))
    assert res["status"] == "OK" and res["alert_count"] == 0


def test_watchdog_catches_broken_external_cron_and_kill_switch(tmp_path):
    # Missed 2 full weekdays (Mon Dec 14 -> Wed Dec 16 18:00 UTC = 52h > 32h SCAN critH!)
    _write_fixture(tmp_path, "2026-12-14T14:10:00Z", "2026-12-15T22:25:00Z", "2026-12-16T17:50:00Z", "2026-12-16T16:00:00Z", ks=True)
    res = wd.evaluate_watchdog(tmp_path, now_dt=datetime(2026, 12, 16, 18, 0, tzinfo=timezone.utc))
    assert res["status"] == "ALERT" and res["alert_count"] == 2
    by_id = {a["id"]: a["reason"] for a in res["alerts"]}
    assert by_id["scan_cron"] == "deadman_timeout"
    assert by_id["broker"] == "kill_switch"


def test_watchdog_mobile_fanout_dry_run_all_channels():
    env = {
        "BARK_URL": "https://api.day.app/demo_key/",
        "PUSHPLUS_TOKEN": "demo_pp",
        "SERVERCHAN_SENDKEY": "SCT_demo",
        "NTFY_TOPIC": "us_quant_demo_topic",
        "TG_BOT_TOKEN": "123:abc",
        "TG_CHAT_ID": "999",
        "ALERT_WEBHOOK_URL": "https://open.feishu.cn/open-apis/bot/v2/hook/demo",
    }
    sent = wd.send_mobile_alerts("Test", "Body", env=env, dry_run=True)
    assert len(sent) == 6
    assert all(x["ok"] for x in sent)


def test_overnight_23h_session_classifier():
    import scripts.overnight_23h_sentinel as ov

    # Sunday 21:15 ET (Mon 02:15 UTC in EST) -> NIGHT_23_5
    assert ov.classify_us_23h_session(datetime(2026, 12, 21, 2, 15, tzinfo=timezone.utc)) == "NIGHT_23_5"
    # Sunday 18:00 ET (Sun 23:00 UTC) -> WEEKEND_CLOSED
    assert ov.classify_us_23h_session(datetime(2026, 12, 20, 23, 0, tzinfo=timezone.utc)) == "WEEKEND_CLOSED"
    # Tuesday 02:30 ET (Tue 07:30 UTC) -> NIGHT_23_5
    assert ov.classify_us_23h_session(datetime(2026, 12, 22, 7, 30, tzinfo=timezone.utc)) == "NIGHT_23_5"
    # Tuesday 07:00 ET (Tue 12:00 UTC) -> PRE_MARKET
    assert ov.classify_us_23h_session(datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)) == "PRE_MARKET"
    # Tuesday 11:00 ET (Tue 16:00 UTC) -> RTH_CORE
    assert ov.classify_us_23h_session(datetime(2026, 12, 22, 16, 0, tzinfo=timezone.utc)) == "RTH_CORE"
    # Tuesday 17:30 ET (Tue 22:30 UTC) -> AFTER_HOURS
    assert ov.classify_us_23h_session(datetime(2026, 12, 22, 22, 30, tzinfo=timezone.utc)) == "AFTER_HOURS"
    # Tuesday 20:30 ET (Wed 01:30 UTC) -> MAINTENANCE_PAUSE
    assert ov.classify_us_23h_session(datetime(2026, 12, 23, 1, 30, tzinfo=timezone.utc)) == "MAINTENANCE_PAUSE"


def test_overnight_23h_sentinel_blackswan_and_anti_dirty_guards(tmp_path):
    import scripts.overnight_23h_sentinel as ov

    (tmp_path / "broker_paper.json").write_text(json.dumps({
        "positions": [
            {"symbol": "NVDA", "market_value": 25000.0},
            {"symbol": "UUP", "market_value": 15000.0},
            {"symbol": "SHY", "market_value": 10000.0},
        ]
    }), encoding="utf-8")

    # Tuesday 23:15 ET (Wed 04:15 UTC) = NIGHT_23_5
    now_night = datetime(2026, 12, 23, 4, 15, tzinfo=timezone.utc)
    reg_ts = 1798059600
    fresh_ts = reg_ts + 3600

    mock_quotes = {
        "ES=F": {"symbol": "ES=F", "regular_price": 7150.0, "prev_close": 7400.0, "last_bar_price": 7150.0, "last_bar_time": fresh_ts, "regular_time": reg_ts},  # -3.38% WARN
        "NQ=F": {"symbol": "NQ=F", "regular_price": 27600.0, "prev_close": 27800.0, "last_bar_price": 27600.0, "last_bar_time": fresh_ts, "regular_time": reg_ts},  # -0.72% OK
        "SPY": {"symbol": "SPY", "regular_price": 730.0, "prev_close": 735.0, "last_bar_price": 730.0, "last_bar_time": reg_ts, "regular_time": reg_ts},  # stale bar -> 0.0% OK!
        "QQQ": {"symbol": "QQQ", "regular_price": 670.0, "prev_close": 675.0, "last_bar_price": 668.0, "last_bar_time": fresh_ts, "regular_time": reg_ts},  # -0.30% OK
        "^VIX": {"symbol": "^VIX", "regular_price": 31.5, "prev_close": 24.0, "last_bar_price": 31.5, "last_bar_time": fresh_ts, "regular_time": reg_ts},  # >=30 CRITICAL
        "NVDA": {"symbol": "NVDA", "regular_price": 150.0, "prev_close": 148.0, "last_bar_price": 140.0, "last_bar_time": fresh_ts, "regular_time": reg_ts},  # -6.67% CRITICAL
        "UUP": {"symbol": "UUP", "regular_price": 30.0, "prev_close": 30.0, "last_bar_price": 10.0, "last_bar_time": fresh_ts, "regular_time": reg_ts},  # -66.7% dirty tick -> FILTERED!
        "SHY": {"symbol": "SHY", "regular_price": 81.0, "prev_close": 81.0, "last_bar_price": 80.9, "last_bar_time": fresh_ts, "regular_time": reg_ts},  # -0.12% OK
    }

    res = ov.evaluate_overnight_sentinel(
        data_dir=tmp_path,
        now_dt=now_night,
        quote_fetcher=lambda s: mock_quotes.get(s),
    )
    assert res["session"] == "NIGHT_23_5"
    assert res["status"] == "ALERT"
    alert_syms = {a["symbol"] for a in res["alerts"]}
    assert alert_syms == {"ES=F", "^VIX", "NVDA"}
    assert "UUP" not in alert_syms  # dirty tick rejected!
    assert "SPY" not in alert_syms  # stale print rejected!

    title, body = ov.format_overnight_push_message(res, is_test=False)
    assert "23/5" in title and "绝不在夜盘薄流动性中自动市价砍仓" in body and "09:35 ET" in body
