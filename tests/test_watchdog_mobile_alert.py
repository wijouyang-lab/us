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


def test_watchdog_christmas_holiday_no_false_alarm():
    tmp = Path(tempfile.mkdtemp(dir=ROOT / ".pytest_tmp"))
    # Thu Dec 24 -> Mon Dec 28 morning (66h calendar, <10h NYSE trading hours -> MUST stay OK!)
    _write_fixture(tmp, "2026-12-24T14:10:00Z", "2026-12-24T22:25:00Z", "2026-12-28T13:00:00Z", "2026-12-24T21:15:00Z")
    res = wd.evaluate_watchdog(tmp, now_dt=datetime(2026, 12, 28, 13, 30, tzinfo=timezone.utc))
    assert res["status"] == "OK" and res["alert_count"] == 0


def test_watchdog_catches_broken_external_cron_and_kill_switch():
    tmp = Path(tempfile.mkdtemp(dir=ROOT / ".pytest_tmp"))
    # Missed 2 full weekdays (Mon Dec 14 -> Wed Dec 16 18:00 UTC = 52h > 32h SCAN critH!)
    _write_fixture(tmp, "2026-12-14T14:10:00Z", "2026-12-15T22:25:00Z", "2026-12-16T17:50:00Z", "2026-12-16T16:00:00Z", ks=True)
    res = wd.evaluate_watchdog(tmp, now_dt=datetime(2026, 12, 16, 18, 0, tzinfo=timezone.utc))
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
