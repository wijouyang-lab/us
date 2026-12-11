"""Offline unit tests for scripts/reconcile_audit.py, broker history persistence, and ops manual contracts."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pandas as pd

import scripts.reconcile_audit as ra

ROOT = Path(__file__).resolve().parent.parent


def test_reconcile_audit_isolated_parity_and_idempotent_history():
    """Verify exact equity diff, weighted slippage bps, health status, and idempotent history upsert."""
    tmp = Path(tempfile.mkdtemp(dir=ROOT / ".pytest_tmp"))
    (tmp / "dashboard" / "data").mkdir(parents=True, exist_ok=True)
    (tmp / "mom_stop12_5_meta.json").write_text(json.dumps({"equity": 50200.0, "cash": 1000.0}), encoding="utf-8")
    pd.DataFrame([
        {"ticker": "UUP", "status": "OPEN", "shares": 1000.0, "entry_price": 30.00, "market_value": 30200.0, "weight_pct": 60.16},
        {"ticker": "SHY", "status": "OPEN", "shares": 230.0, "entry_price": 80.00, "market_value": 19000.0, "weight_pct": 37.85},
    ]).to_csv(tmp / "mom_stop12_5_positions.csv", index=False)
    (tmp / "dashboard" / "data" / "broker_paper.json").write_text(json.dumps({
        "session_date_ny": "2026-12-10",
        "broker": "alpaca_paper",
        "account": {"account_id": "PA3TEST", "equity": 50100.0, "cash": 1100.0, "return_pct": 0.20},
        "positions": [
            {"symbol": "UUP", "qty": 1000, "avg_entry_price": 30.06, "market_value": 30100.0, "weight_pct": 60.08},
            {"symbol": "SHY", "qty": 230, "avg_entry_price": 80.08, "market_value": 18900.0, "weight_pct": 37.72},
        ],
    }), encoding="utf-8")

    # Run twice for the same session -> history must stay length 1 (idempotent!)
    res1 = ra.run_reconcile_audit(root=tmp)
    res2 = ra.run_reconcile_audit(root=tmp)
    assert res1["health_status"] == "HEALTHY_ALIGNED"
    assert res1["equity_parity"]["diff_usd"] == -100.0
    assert res1["position_parity"]["symbols_aligned"] is True
    assert res1["position_parity"]["matched_count"] == 2
    # UUP +20.0 bps, SHY +10.0 bps -> weighted ~ +16.1 bps
    assert 15.0 <= float(res1["position_parity"]["weighted_slippage_bps"]) <= 17.5
    assert res2["rolling_health"]["sessions_tracked"] == 1
    assert (tmp / "dashboard" / "data" / "reconcile_audit.json").exists()
    assert (tmp / "dashboard" / "data" / "broker_paper_history.json").exists()


def test_dual_curve_ui_workflows_and_ops_manual_contracts():
    """Verify dual-curve UI, workflow reconcile persistence, and operations manual are all wired."""
    js = (ROOT / "dashboard" / "mom_stop12_5.js").read_text(encoding="utf-8")
    assert "brokerDualCurveBox" in js
    assert "broker_paper_history.json" in js

    for wf in ("alpaca-paper.yml", "review.yml"):
        txt = (ROOT / ".github" / "workflows" / wf).read_text(encoding="utf-8")
        assert "scripts/reconcile_audit.py" in txt
        assert "broker_paper_history.json" in txt
        assert "reconcile_audit.json" in txt

    manual = (ROOT / "docs" / "OPERATIONS_MANUAL.md").read_text(encoding="utf-8")
    assert "X15_APEX" in manual and "X16_THERM" in manual and "reconcile_audit.py" in manual
    assert (ROOT / "dashboard" / "data" / "broker_paper_history.json").exists()
    assert (ROOT / "dashboard" / "data" / "reconcile_audit.json").exists()


def test_weekly_digest_and_pluggable_notifier():
    """Verify weekly digest generation, event filtering, and zero-secret no-op + mocked dispatch."""
    import scripts.notify as nf
    import scripts.weekly_digest as wd

    tmp = Path(tempfile.mkdtemp(dir=ROOT / ".pytest_tmp"))
    out_w = tmp / "weekly_digest.json"
    res = wd.build_weekly_digest(root=ROOT, out_path=out_w)
    assert out_w.exists()
    assert res["promotion_gate"]["candidate_id"] == "X16_THERM_IBIT5"
    assert res["promotion_gate"]["min_days_required"] == 90
    assert "X16_THERM" in res["headline_zh"]

    # No secrets -> empty dispatch, never raises
    assert nf.dispatch_message("title", "body", env={}) == []

    # Mocked Telegram + Feishu dispatch
    class _FakeResp:
        status_code = 200

    class _FakeSess:
        def __init__(self):
            self.calls = []
        def post(self, url, json=None, timeout=10.0):
            self.calls.append((url, json))
            return _FakeResp()
        def get(self, url, timeout=10.0):
            self.calls.append((url, None))
            return _FakeResp()

    sess = _FakeSess()
    sent = nf.dispatch_message(
        "Test Alert",
        "Line 1",
        env={
            "NOTIFY_TELEGRAM_BOT_TOKEN": "123:ABC",
            "NOTIFY_TELEGRAM_CHAT_ID": "999",
            "NOTIFY_FEISHU_WEBHOOK": "https://open.feishu.cn/hook/test",
            "NOTIFY_BARK_URL": "https://api.day.app/testkey",
        },
        session=sess,
    )
    assert sent == ["telegram", "feishu", "bark"]
    assert len(sess.calls) == 3

    # Material event detector catches macro shock + guardrail block
    (tmp / "dashboard" / "data").mkdir(parents=True, exist_ok=True)
    (tmp / "dashboard" / "data" / "broker_paper.json").write_text(json.dumps({
        "guardrails": {"macro_shock_active": True, "spy_change_pct": -3.5, "vix_level": 36.2},
        "last_run_actions": [{"status": "BLOCKED_GUARDRAIL", "side": "BUY", "symbol": "NVDA", "detail": "GAP_UP"}],
    }), encoding="utf-8")
    evs = nf.detect_material_events(root=tmp)
    assert len(evs) == 2 and any("熔断" in e for e in evs) and any("NVDA" in e for e in evs)

