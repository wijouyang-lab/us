"""Unit tests for Path 3 -> IBKR Paper Dry-Run Execution Blueprint."""
from __future__ import annotations

import json
from pathlib import Path

from scripts.path3_ibkr_blueprint import build_path3_ibkr_blueprint


def _write_fixture_data(tmp_path: Path, vrp_gate_open: bool) -> tuple[Path, Path]:
    dd = tmp_path / "data"
    dd.mkdir(parents=True, exist_ok=True)
    price_csv = tmp_path / "prices.csv"
    price_csv.write_text(
        "Date,Ticker,Close\n"
        "2026-12-22,UUP,29.68\n"
        "2026-12-22,SHY,81.07\n"
        "2026-12-22,SPY,728.70\n"
        "2026-12-22,QQQ,610.00\n"
        "2026-12-22,AVGO,220.50\n"
        "2026-12-22,IBIT,55.20\n",
        encoding="utf-8",
    )
    (dd / "x11_shadow_race.json").write_text(
        json.dumps({
            "asof_date": "2026-12-22",
            "strategies": [
                {"id": "X16_ENTROPY20", "top_holdings": [{"ticker": "UUP", "weight_pct": 60.0}, {"ticker": "SHY", "weight_pct": 38.0}]},
                {"id": "X16_CRYPTO_PEAD", "top_holdings": [{"ticker": "UUP", "weight_pct": 40.0}, {"ticker": "IBIT", "weight_pct": 15.0}, {"ticker": "AVGO", "weight_pct": 8.0}, {"ticker": "SHY", "weight_pct": 35.0}]},
            ],
        }),
        encoding="utf-8",
    )
    (dd / "options_vrp_shadow_ledger.json").write_text(
        json.dumps({
            "regime": {"entry_gate_open": vrp_gate_open},
            "summary": {"tracked_sessions": 7},
            "open_spreads": [],
        }),
        encoding="utf-8",
    )
    (dd / "reconcile_audit.json").write_text(
        json.dumps({"rolling_health": {"sessions_tracked": 7, "max_abs_drift_pct": 0.45}}),
        encoding="utf-8",
    )
    (dd / "broker_paper.json").write_text(
        json.dumps({"account": {"equity": 50000.0}, "positions": []}),
        encoding="utf-8",
    )
    return dd, price_csv


def test_path3_ibkr_blueprint_integer_shares_and_zero_leverage(tmp_path: Path):
    dd, price_csv = _write_fixture_data(tmp_path, vrp_gate_open=False)
    out = dd / "path3_ibkr_blueprint.json"
    res = build_path3_ibkr_blueprint(data_dir=dd, price_csv=price_csv, out_path=out)

    assert res["dry_run_only"] is True
    assert res["never_submits_orders"] is True
    assert res["all_checks_passed"] is True
    assert res["capital_summary"]["gross_exposure_pct"] <= 98.5
    assert res["capital_summary"]["cash_reserve_usd"] >= 750.0
    assert res["options_vrp_leg"]["status"] == "GATE_CLOSED_TBILL_PARK"

    by_sym = {t["symbol"]: t for t in res["order_tickets"]}
    assert set(["UUP", "SHY", "IBIT", "AVGO"]).issubset(by_sym.keys())
    for t in res["order_tickets"]:
        assert isinstance(t["qty"], int) and t["qty"] >= 1
        assert t["order_type"] == "LMT"
    assert by_sym["SHY"]["stop_policy"] == "CASH_EXEMPT"
    assert by_sym["UUP"]["stop_policy"] == "ETF_BLACKSWAN_-10%"
    assert by_sym["AVGO"]["stop_policy"] == "STOCK_HARD_-15%"


def test_path3_ibkr_blueprint_active_options_vrp_gate(tmp_path: Path):
    dd, price_csv = _write_fixture_data(tmp_path, vrp_gate_open=True)
    res = build_path3_ibkr_blueprint(data_dir=dd, price_csv=price_csv, out_path=None)

    assert res["options_vrp_leg"]["status"] == "ACTIVE_SPREAD_READY"
    assert res["options_vrp_leg"]["max_defined_risk_pct"] == 4.0
    assert res["all_checks_passed"] is True
