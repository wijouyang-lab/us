"""Unit tests for Phase 4A Execution Quality Audit & X16_DEF_CTA20 read-only shadow benchmark."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

import shadow_race as sr
from scripts.execution_audit import build_execution_audit

ROOT = Path(__file__).resolve().parents[1]


def _mk_tmp() -> Path:
    base = ROOT / ".pytest_tmp"
    base.mkdir(exist_ok=True)
    return Path(tempfile.mkdtemp(dir=base))


def test_execution_audit_computes_fill_rate_collar_improvement_and_kill_switch_log():
    d = _mk_tmp()
    (d / "broker_paper.json").write_text(json.dumps({
        "generated_at": "2026-12-16T14:40:00Z",
        "session_date_ny": "2026-12-16",
        "kill_switch": {"triggered": False, "reasons": []},
        "execution_policy": {"mode": "limit"},
        "guardrails": {"macro_shock_active": False},
        "recent_orders": [
            {"created_at": "2026-12-16T14:40:00Z", "symbol": "UUP", "side": "BUY", "order_type": "LIMIT", "qty": 100, "filled_qty": 100, "limit_price": 30.10, "filled_avg_price": 30.01, "status": "FILLED"},
            {"created_at": "2026-12-16T14:40:01Z", "symbol": "SHY", "side": "BUY", "order_type": "LIMIT", "qty": 50, "filled_qty": 0, "limit_price": 82.00, "filled_avg_price": None, "status": "EXPIRED"},
            {"created_at": "2026-12-16T14:40:05Z", "symbol": "NVDA", "side": "SELL", "order_type": "STOP", "qty": 10, "filled_qty": 0, "stop_price": 115.0, "status": "NEW"},
        ],
        "last_run_actions": [],
    }), encoding="utf-8")
    (d / "reconcile_audit.json").write_text(json.dumps({
        "position_parity": {"weighted_slippage_bps": 6.5},
        "rolling_health": {"sessions_tracked": 6, "mean_slippage_bps": 5.4},
        "live_readiness_gates": {"min_20_sessions_tracked": False, "max_drift_under_1pct": True, "mean_slippage_under_30bps": True},
    }), encoding="utf-8")

    res = build_execution_audit(data_dir=d)
    eq = res["execution_quality"]
    # STOP order excluded; 1 FILLED + 1 EXPIRED -> 50.0% fill rate
    assert eq["filled_count"] == 1
    assert eq["unfilled_or_canceled_count"] == 1
    assert eq["limit_fill_rate_pct"] == 50.0
    # BUY limit 30.10 filled at 30.01 -> +29.9 bps improvement
    assert abs(eq["mean_collar_improvement_bps"] - 29.9) <= 0.2
    assert eq["weighted_arrival_slippage_bps"] == 6.5
    assert res["kill_switch_audit"]["current_status"] == "ARMED_OK"
    assert res["kill_switch_audit"]["sessions_audited"] == 1
    assert (d / "execution_audit.json").exists()


def test_shadow_race_includes_x16_def_cta20_and_performance_html_wiring():
    ids = [sid for sid, _, _ in sr.RACE_STRATEGIES]
    assert "X16_DEF_CTA20" in ids
    assert "X16_THERM" in ids
    assert "execution_audit.json" in (ROOT / "performance.html").read_text(encoding="utf-8")
    assert "execution_audit.py" in (ROOT / ".github" / "workflows" / "alpaca-paper.yml").read_text(encoding="utf-8")
