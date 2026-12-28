"""Unit tests for upgraded scripts/notify.py (--daily-brief & enriched --check-events)."""
from __future__ import annotations

import json
from pathlib import Path

from scripts import notify


def test_build_daily_morning_brief_live_repo():
    root = Path(__file__).resolve().parent.parent
    title, body = notify.build_daily_morning_brief(root)
    assert "美股量化晨报" in title
    assert "X16_THERM" in body and "UNKNOWN" not in body
    assert "AI_CIO_DYNAMIC" in body and "VLTO" in body
    assert "三指数期权 VRP" in body and "持仓 3 组" in body and "None" not in body
    assert "TWAP" in body
    assert "SEC 8-K" in body


def test_detect_material_events_sec_and_ai_scouts(tmp_path: Path):
    data_dir = tmp_path / "dashboard" / "data"
    data_dir.mkdir(parents=True)
    (data_dir / "sec_8k_alerts.json").write_text(
        json.dumps({"alerts": [{"ticker": "NVDA", "item": "Item 1.01", "severity": "HIGH"}]}),
        encoding="utf-8",
    )
    (data_dir / "ai_cio_dynamic.json").write_text(
        json.dumps({
            "playbook_version": 2,
            "latest_decision": {"right_side_scouts": [{"ticker": "AVGO", "weight_pct": 5.0}]},
        }),
        encoding="utf-8",
    )
    events = notify.detect_material_events(tmp_path)
    assert any("SEC 8-K 高危公告预警" in e and "NVDA" in e for e in events)
    assert any("AI_CIO_DYNAMIC 启用右侧侦察仓" in e and "AVGO" in e for e in events)


def test_dispatch_message_noop_when_unconfigured():
    sent = notify.dispatch_message("Test Title", "Test Body", env={})
    assert sent == []
