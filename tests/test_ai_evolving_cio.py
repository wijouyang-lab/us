"""Unit tests for Self-Thinking & Self-Evolving AI_CIO_DYNAMIC Strategy Engine & Playbook Memory."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from ai_pm.evolving_cio import run_evolving_ai_cio_cycle
from ai_pm.playbook_memory import (
    HARD_SAFETY_CAGE,
    SAFE_PARAM_BOUNDS,
    clamp_playbook_params,
    load_or_init_playbook,
    reflect_and_evolve_playbook,
)


def test_playbook_memory_clamps_unsafe_params_and_evolves_with_audit_trail(tmp_path):
    # 1. Verify clamping rejects out-of-bounds parameter attempts (cannot loosen stops past safe bounds!)
    clamped, notes = clamp_playbook_params({
        "tightened_stop_pct": -45.0,            # Attempt to weaken stop -> must clamp to -10.0!
        "right_side_scout_max_pct": 0.90,       # Attempt 90% scout -> must clamp to 0.24!
        "conviction_tilt_strength": 5.0,        # Attempt huge tilt -> must clamp to 0.35!
    })
    assert clamped["tightened_stop_pct"] == SAFE_PARAM_BOUNDS["tightened_stop_pct"][0]
    assert clamped["right_side_scout_max_pct"] == SAFE_PARAM_BOUNDS["right_side_scout_max_pct"][1]
    assert clamped["conviction_tilt_strength"] == SAFE_PARAM_BOUNDS["conviction_tilt_strength"][1]
    assert len(notes) == 3

    # 2. Verify closed-loop negative-alpha reflection automatically tightens deviation levers & increments version
    pb_path = tmp_path / "ai_playbook_memory.json"
    j_path = tmp_path / "ai_decision_journal.jsonl"
    pb0 = load_or_init_playbook(pb_path)
    assert pb0["version"] == 1
    assert pb0["hard_safety_cage"]["stock_hard_stop_floor_pct"] == HARD_SAFETY_CAGE["stock_hard_stop_floor_pct"]

    j_path.write_text(
        json.dumps({"asof_date": "2026-12-10", "mode": "right_side_scout", "deviation_vs_x16_pct": 15.0, "outcomes": {"alpha_5d_pct": -0.8}}) + "\n"
        + json.dumps({"asof_date": "2026-12-17", "mode": "right_side_scout", "deviation_vs_x16_pct": 12.0, "outcomes": {"alpha_5d_pct": -0.6}}) + "\n",
        encoding="utf-8",
    )
    pb1 = reflect_and_evolve_playbook(
        asof_date="2026-12-29",
        journal_path=j_path,
        playbook_path=pb_path,
    )
    assert pb1["version"] == 2
    assert pb1["active_params"]["right_side_scout_max_pct"] < pb0["active_params"]["right_side_scout_max_pct"]
    assert len(pb1["evolution_history"]) == 2
    assert pb1["evolution_history"][0]["version"] == 2

    # 3. Verify same-day idempotency (second call on same asof_date must NOT inflate version!)
    pb2 = reflect_and_evolve_playbook(asof_date="2026-12-29", journal_path=j_path, playbook_path=pb_path)
    assert pb2["version"] == 2


def test_ai_cio_dynamic_right_side_scout_hard_cage_and_idempotency(tmp_path):
    dd = tmp_path / "data"
    dd.mkdir(parents=True, exist_ok=True)
    # Build synthetic price CSV
    rows = []
    for dt in pd.bdate_range("2026-11-10", periods=30):
        d = dt.strftime("%Y-%m-%d")
        rows += [
            {"Date": d, "Ticker": "UUP", "Close": 29.7},
            {"Date": d, "Ticker": "SHY", "Close": 81.1},
            {"Date": d, "Ticker": "NVDA", "Close": 140.0},
            {"Date": d, "Ticker": "LLY", "Close": 820.0},
            {"Date": d, "Ticker": "JPM", "Close": 240.0},
        ]
    px_csv = tmp_path / "prices.csv"
    pd.DataFrame(rows).to_csv(px_csv, index=False)

    (dd / "mom_stop12_5.json").write_text(json.dumps({"account": {"total_equity": 50180.0}}), encoding="utf-8")
    (dd / "options_vrp_shadow_ledger.json").write_text(json.dumps({
        "regime": {"spy_price": 740.0, "spy_above_sma50": True, "vix": 14.8, "vix_ratio": 0.79},
        "index_diagnostics": [{"symbol": "SPY", "vrp_spread_pct": -5.0, "call_wall": 790.0}],
    }), encoding="utf-8")
    (dd / "ai_sector_stock_research.json").write_text(json.dumps({
        "stocks": [
            {"ticker": "NVDA", "sector": "Technology", "composite_score": 88, "passes_x16_filter": True},
            {"ticker": "LLY", "sector": "Healthcare", "composite_score": 82, "passes_x16_filter": True},
            {"ticker": "JPM", "sector": "Financials", "composite_score": 76, "passes_x16_filter": True},
        ],
    }), encoding="utf-8")

    pkt = {
        "asof_date": "2026-12-24",
        "portfolio": {"baseline_x16_weights": {"UUP": 0.60, "SHY": 0.38}},
        "macro_and_crisis": {"regime": "BEAR_CASH", "crisis_overall_level": "ok", "vix_vix3m_ratio": 0.79},
        "sentiment_and_policy": {"news_net_tilt": 0.2},
        "catalysts_14d": {"earnings_minefield_14d": [{"ticker": "NVDA", "days_until": 2}]},  # Earnings minefield blocks NVDA!
        "smart_money_form4": {},
        "sec_8k_material_events": [],
    }
    res = run_evolving_ai_cio_cycle(data_dir=dd, price_csv=px_csv, packet=pkt)
    ld = res["latest_decision"]
    assert res["isolated_shadow_only"] is True
    assert res["never_mutates_x16_therm"] is True
    assert ld["envelope_checks_passed"] == 10
    assert sum(ld["final_weights"].values()) <= 0.9805
    # NVDA must be blocked by T-2d earnings minefield, while LLY & JPM enter the right-side scout sleeve!
    assert "NVDA" not in ld["final_weights"]
    assert "LLY" in ld["final_weights"] and "JPM" in ld["final_weights"]
    # Dynamic stop rules MUST enforce >= -15% hard stop floor on every stock
    for st in res["dynamic_stop_rules"]:
        if st["asset_type"] == "STOCK":
            assert st["dynamic_stop_pct"] >= -15.0
            assert st["hard_cage_floor_pct"] == -15.0

    # Same-day idempotency: running again must NOT duplicate trades or NAV history points
    n_trades_1 = len(res["ledger"]["trades"])
    res2 = run_evolving_ai_cio_cycle(data_dir=dd, price_csv=px_csv, packet=pkt)
    assert len(res2["ledger"]["trades"]) == n_trades_1
    assert len(res2["ledger"]["nav_history"]) == 1
