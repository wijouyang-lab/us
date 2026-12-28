"""Offline unit tests for performance attribution, safe strategy switcher, FIFO tax exporter, and morning check."""
from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path

import pandas as pd
import pytest

import scripts.build_attribution as ba
import scripts.export_tax_ledger as etl
import scripts.switch_strategy as sw

ROOT = Path(__file__).resolve().parent.parent


def test_build_attribution_and_performance_html_contracts():
    tmp = Path(tempfile.mkdtemp(dir=ROOT / ".pytest_tmp"))
    out_p = tmp / "attribution.json"
    res = ba.build_attribution(root=ROOT, out_path=out_p)
    assert out_p.exists()
    assert len(res["months"]) >= 10
    assert "P63_C1_SEC_APEX_1X" in res["monthly_returns_pct"]
    assert "X16_THERM" in res["monthly_returns_pct"]
    assert "SPY" in res["monthly_returns_pct"]
    assert len(res["underwater_curves"]["X16_THERM"]) > 5
    assert len(res["underwater_curves"]["P63_C1_SEC_APEX_1X"]) > 5

    perf_html = (ROOT / "performance.html").read_text(encoding="utf-8")
    assert "attribution.json" in perf_html and "underwaterWrap" in perf_html
    assert "performance.html" in (ROOT / "index.html").read_text(encoding="utf-8")
    assert "performance.html" in (ROOT / "strategy_lab.html").read_text(encoding="utf-8")
    assert "33 策略赛马" in (ROOT / "dashboard" / "ui_tabs.js").read_text(encoding="utf-8")
    assert (ROOT / "scripts" / "morning_check.ps1").exists()


def test_switch_strategy_guardrails_dryrun_and_isolated_backup():
    tmp = Path(tempfile.mkdtemp(dir=ROOT / ".pytest_tmp"))
    shutil.copy2(ROOT / "strategy_registry.json", tmp / "strategy_registry.json")
    shutil.copy2(ROOT / "mom_stop12_5_meta.json", tmp / "mom_stop12_5_meta.json")

    # Leveraged margin research benchmark MUST be blocked
    with pytest.raises(RuntimeError, match="SAFETY_BLOCK"):
        sw.switch_strategy("X15_LEV14", root=tmp, apply=True)

    # Unknown ID MUST fail cleanly
    with pytest.raises(ValueError, match="Unknown strategy_id"):
        sw.switch_strategy("NO_SUCH_STRAT", root=tmp, apply=False)

    # Dry-run leaves files completely untouched
    plan = sw.switch_strategy("X15_APEX", root=tmp, apply=False)
    assert plan["applied"] is False and plan["previous_strategy_id"] == "X16_THERM"
    assert json.loads((tmp / "strategy_registry.json").read_text(encoding="utf-8"))["active_strategy_id"] == "X16_THERM"

    # Isolated --apply creates backup snapshot and flips active_strategy_id cleanly
    applied = sw.switch_strategy("X15_APEX", root=tmp, apply=True)
    assert applied["applied"] is True and applied["backup_dir"] is not None
    bdir = Path(applied["backup_dir"])
    assert (bdir / "strategy_registry.json").exists() and (bdir / "mom_stop12_5_meta.json").exists()
    assert json.loads((tmp / "strategy_registry.json").read_text(encoding="utf-8"))["active_strategy_id"] == "X15_APEX"
    assert json.loads((tmp / "mom_stop12_5_meta.json").read_text(encoding="utf-8"))["active_strategy_id"] == "X15_APEX"


def test_fifo_tax_ledger_exact_short_and_long_term_matching():
    tmp = Path(tempfile.mkdtemp(dir=ROOT / ".pytest_tmp"))
    txn_csv = tmp / "txns.csv"
    out_csv = tmp / "fifo.csv"
    pd.DataFrame([
        {"txn_id": "1", "execution_date": "2024-01-10", "ticker": "AAPL", "action": "BUY", "shares": 10, "price": 100.0, "cost": 1.0, "status": "FILLED"},
        {"txn_id": "2", "execution_date": "2025-02-01", "ticker": "AAPL", "action": "BUY", "shares": 10, "price": 150.0, "cost": 1.5, "status": "FILLED"},
        {"txn_id": "3", "execution_date": "2025-06-01", "ticker": "AAPL", "action": "SELL", "shares": 15, "price": 200.0, "cost": 3.0, "status": "FILLED"},
    ]).to_csv(txn_csv, index=False)

    res = etl.compute_fifo_tax_report(txn_csv, out_csv)
    assert res["realized_lots"] == 2
    assert res["open_lots_count"] == 1  # 5 remaining shares from lot #2
    # Lot 1 (10 sh held > 365d -> LONG_TERM): proceeds = 2000 - 2.0 = 1998, basis = 1001 -> +997.00
    # Lot 2 (5 sh held < 365d -> SHORT_TERM): proceeds = 1000 - 1.0 = 999, basis = 750.75 -> +248.25
    assert abs(res["long_term_pnl"] - 997.0) < 0.02
    assert abs(res["short_term_pnl"] - 248.25) < 0.02
    assert out_csv.exists()


def test_preflight_live_check_and_capital_calculator():
    import scripts.preflight_live_check as plc

    res = plc.run_preflight_checks(root=ROOT)
    assert res["fail_count"] == 0, f"Preflight failures: {res}"
    assert res["overall_status"] in ("PAPER_HEALTHY_OBSERVING", "READY_FOR_LIVE_REVIEW")
    by_name = {c["check"]: c["status"] for c in res["checks"]}
    assert by_name["production_guardrails"] == "PASS"
    assert by_name["physical_paper_locks"] == "PASS"
    assert by_name["ledger_accounting_integrity"] == "PASS"
    perf = (ROOT / "performance.html").read_text(encoding="utf-8")
    assert "capCalcOut" in perf and "signedUsd" in perf

