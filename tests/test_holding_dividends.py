"""Unit tests for holding ex-dividend banner payload & dividend-aware Kill-Switch drift protection."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from brokers.kill_switch import KillSwitchConfig, evaluate_kill_switch
from dashboard.build_holding_dividends import build_holding_dividends


def test_kill_switch_allows_verified_dividend_credit_but_still_blocks_losses(tmp_path: Path):
    meta = tmp_path / "mom_stop12_5_meta.json"
    meta.write_text(json.dumps({"equity": 49400.0}), encoding="utf-8")
    div_p = tmp_path / "dashboard" / "data" / "holding_dividends.json"
    div_p.parent.mkdir(parents=True, exist_ok=True)
    div_p.write_text(
        json.dumps({"summary": {"total_recent_div_broker_usd": 806.19}}),
        encoding="utf-8",
    )

    # Case 1: Broker equity +$820 (+1.66% raw > 1.5%), but explained by +$806.19 dividend -> MUST PASS!
    rep_ok = evaluate_kill_switch(
        today_ny="2026-12-28",
        broker_equity=50220.0,
        recent_orders=[],
        planned_sides=[],
        price_history_csv=None,
        meta_json=meta,
        config=KillSwitchConfig(max_equity_drift_pct=0.015),
    )
    assert rep_ok.triggered is False
    assert rep_ok.checks["equity_drift"]["ok"] is True
    assert rep_ok.checks["equity_drift"]["dividend_adjusted_usd"] == 806.19

    # Case 2: Broker equity drops -$1,000 (-2.02%) -> dividend adjustment MUST NOT mask a real loss!
    rep_loss = evaluate_kill_switch(
        today_ny="2026-12-28",
        broker_equity=48400.0,
        recent_orders=[],
        planned_sides=[],
        price_history_csv=None,
        meta_json=meta,
        config=KillSwitchConfig(max_equity_drift_pct=0.015),
    )
    assert rep_loss.triggered is True
    assert rep_loss.checks["equity_drift"]["ok"] is False


def test_build_holding_dividends_detects_uup_ex_div_without_network(tmp_path: Path, monkeypatch):
    (tmp_path / "mom_stop12_5_positions.csv").write_text(
        "portfolio_id,strategy_id,ticker,shares,entry_price,entry_date,cost_basis,stop_price,last_price,market_value,unrealized_pnl,weight_pct,status,signal_date\n"
        "US-50000-001,X16_THERM,UUP,1057.26,30.125,2026-12-11,31881.85,0,29.68,31379.52,-502.33,63.5,OPEN,2026-12-10\n",
        encoding="utf-8",
    )
    (tmp_path / "mom_stop12_5_meta.json").write_text(json.dumps({"equity": 49402.67}), encoding="utf-8")
    dd = tmp_path / "dashboard" / "data"
    dd.mkdir(parents=True, exist_ok=True)
    (dd / "broker_paper.json").write_text(
        json.dumps({"account": {"equity": 49440.43}, "positions": [{"symbol": "UUP", "qty": 1052, "avg_entry_price": 30.18, "current_price": 29.7}]}),
        encoding="utf-8",
    )

    monkeypatch.setattr("dashboard.build_holding_dividends._fetch_yf_dividends", lambda tk, since_date: ([], None))
    out_p = dd / "holding_dividends.json"
    res = build_holding_dividends(root=tmp_path, output_path=out_p, today=date(2026, 12, 23))
    assert res["has_active_notice"] is True
    assert len(res["events"]) == 1
    assert res["events"][0]["ticker"] == "UUP"
    assert res["events"][0]["cash_broker_usd"] == 750.33
    assert res["summary"]["broker_equity_with_pending_div"] == 50190.76


def test_shadow_race_ex_div_healing_and_no_double_counting(tmp_path: Path):
    import pandas as pd
    import shadow_race as sr

    div_p = tmp_path / "holding_dividends.json"
    div_p.write_text(
        json.dumps({"events": [{"ticker": "UUP", "ex_date": "2026-12-21", "amount_per_share": 0.71324, "source": "invesco"}]}),
        encoding="utf-8",
    )
    idx = pd.to_datetime(["2026-12-17", "2026-12-18", "2026-12-21", "2026-12-22"])

    # Case 1: Unadjusted Yahoo cliff (-2.62% on ex-date) -> must heal to ~-0.29% and preserve prior return
    raw_df = pd.DataFrame({"UUP": [30.34, 30.49, 29.69, 29.68]}, index=idx)
    c_adj, _, applied = sr._apply_unadjusted_ex_dividends(raw_df, raw_df.copy(), div_json_path=div_p)
    assert len(applied) == 1
    assert applied[0]["ticker"] == "UUP"
    healed_ret = float(c_adj["UUP"].iloc[2] / c_adj["UUP"].iloc[1] - 1.0)
    assert abs(healed_ret - (-0.00291)) < 0.0005
    # Prior day return (12-17 -> 12-18) must be 100% invariant
    assert abs(float(c_adj["UUP"].iloc[1] / c_adj["UUP"].iloc[0] - 1.0) - (30.49 / 30.34 - 1.0)) < 1e-9

    # Case 2: Already back-adjusted by Yahoo (only -0.29% drop on ex-date) -> must skip (NO double-counting!)
    c_adj2, _, applied2 = sr._apply_unadjusted_ex_dividends(c_adj, c_adj.copy(), div_json_path=div_p)
    assert applied2 == []
    assert float(c_adj2["UUP"].iloc[1]) == float(c_adj["UUP"].iloc[1])


def test_build_holding_dividends_pay_date_settlement_guard(tmp_path: Path, monkeypatch):
    """On pay_date before Alpaca credits cash (or when broker_paper is still from prior session),
    keep PENDING_PAYOUT so total equity never shows a phantom -$806 drop; once cash lands, flip to PAID_RECENT."""
    (tmp_path / "mom_stop12_5_positions.csv").write_text(
        "portfolio_id,strategy_id,ticker,shares,entry_price,entry_date,cost_basis,stop_price,last_price,market_value,unrealized_pnl,weight_pct,status,signal_date\n"
        "US-50000-001,X16_THERM,UUP,1135.75,30.125,2026-12-11,34214.0,0,29.68,33709.0,-505.0,68.0,OPEN,2026-12-10\n",
        encoding="utf-8",
    )
    (tmp_path / "mom_stop12_5_meta.json").write_text(json.dumps({"equity": 49415.29}), encoding="utf-8")
    dd = tmp_path / "dashboard" / "data"
    dd.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr("dashboard.build_holding_dividends._fetch_yf_dividends", lambda tk, since_date: ([], None))
    out_p = dd / "holding_dividends.json"

    # Case 1: Pay date (2026-12-28) but broker_paper is still 2026-12-25 and cash not credited -> PENDING_PAYOUT
    (dd / "broker_paper.json").write_text(
        json.dumps({"session_date_ny": "2026-12-25", "account": {"equity": 49431.99}, "positions": [{"symbol": "UUP", "qty": 1130, "avg_entry_price": 30.18, "current_price": 29.7}]}),
        encoding="utf-8",
    )
    res_pre = build_holding_dividends(root=tmp_path, output_path=out_p, today=date(2026, 12, 28))
    assert res_pre["events"][0]["status"] == "PENDING_PAYOUT"
    assert res_pre["summary"]["pending_payout_broker_usd"] == 805.96
    assert res_pre["summary"]["broker_equity_with_pending_div"] == 50237.95

    # Case 2: Pay date (2026-12-28) AFTER Alpaca credits $806 cash (broker equity jumped to $50,238) -> PAID_RECENT (no double count!)
    (dd / "broker_paper.json").write_text(
        json.dumps({"session_date_ny": "2026-12-28", "account": {"equity": 50237.95}, "positions": [{"symbol": "UUP", "qty": 1130, "avg_entry_price": 30.18, "current_price": 29.7}]}),
        encoding="utf-8",
    )
    res_post = build_holding_dividends(root=tmp_path, output_path=out_p, today=date(2026, 12, 28))
    assert res_post["events"][0]["status"] == "PAID_RECENT"
    assert res_post["events"][0]["paper_delay_notice"] is False
    assert res_post["summary"]["pending_payout_broker_usd"] == 0.0
    assert res_post["summary"]["broker_equity_with_pending_div"] == 50237.95

    # Case 3: 15 days past pay_date (2027-01-12), Alpaca Paper STILL hasn't credited cash -> keep PENDING_PAYOUT + paper_delay_notice=True!
    (dd / "broker_paper.json").write_text(
        json.dumps({"session_date_ny": "2027-01-12", "account": {"equity": 49440.00}, "positions": [{"symbol": "UUP", "qty": 1130, "avg_entry_price": 30.18, "current_price": 29.7}]}),
        encoding="utf-8",
    )
    res_delay = build_holding_dividends(root=tmp_path, output_path=out_p, today=date(2027, 1, 12))
    assert res_delay["has_paper_delay_notice"] is True
    assert res_delay["events"][0]["status"] == "PENDING_PAYOUT"
    assert res_delay["events"][0]["paper_delay_notice"] is True
    assert res_delay["events"][0]["days_past_pay_date"] == 15
    assert res_delay["summary"]["pending_payout_broker_usd"] == 805.96
    assert res_delay["summary"]["broker_equity_with_pending_div"] == 50245.96
