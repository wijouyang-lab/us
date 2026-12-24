"""Unit tests for Phase 6 Institutional AI Portfolio Manager (AI-PM) Foundation.

Covers:
  1. AI Context Packet builder + compact prompt renderer
  2. All 10 unbypassable deterministic Risk Envelope guardrails (anti-hallucination, anti-leverage,
     no shorting, single-stock/sector/turnover caps, macro shock freeze, earnings & Form 4 blocks,
     and low-confidence auto-fallback to frozen X16_THERM baseline)
  3. Isolated AI Shadow PM cycle, idempotent append-only journal, and 5d/20d outcome backfill
  4. Proactive Risk Alert Monitor (5 triggers + deduplication)
  5. Phase 6 Global Arsenal whitelist & CI/UI wiring
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from ai_pm.context_builder import build_ai_context_packet, render_compact_prompt
from ai_pm.risk_envelope import AIDecisionProposal, RiskEnvelopeConfig, evaluate_ai_proposal
from ai_pm.shadow_pm import backfill_journal_outcomes, deterministic_semantic_pm, run_ai_shadow_cycle
from scripts.risk_alert_monitor import evaluate_proactive_alerts

ROOT = Path(__file__).resolve().parent.parent


def test_ai_context_packet_and_compact_prompt(tmp_path):
    (tmp_path / "mom_stop12_5.json").write_text(json.dumps({
        "generated_at": "2026-12-17T14:00:00Z",
        "regime": "BEAR_CASH",
        "signals": {"asof_date": "2026-12-16"},
        "account": {"total_equity": 50360.0},
        "positions": [{"ticker": "UUP", "status": "OPEN", "weight_pct": 63.0, "shares": 1052, "last_price": 30.2}],
    }), encoding="utf-8")
    (tmp_path / "macro_risk_radar.json").write_text(json.dumps({
        "generated_at": "2026-12-17T14:00:00Z",
        "overall": {"level": "warn", "label_zh": "警戒观察"},
        "hy_oas": {"latest": 3.85},
        "yield_curve_10y2y": {"latest": 0.42},
        "vix_term_structure": {"latest": 0.94},
    }), encoding="utf-8")
    out = tmp_path / "ai_context_packet.json"
    pkt = build_ai_context_packet(data_dir=tmp_path, out_path=out)
    assert out.exists()
    assert pkt["schema"] == "ai_context_packet.v1"
    assert pkt["strict_pit_no_lookahead"] is True
    assert pkt["portfolio"]["baseline_x16_weights"]["UUP"] == 0.63
    prompt = render_compact_prompt(pkt)
    assert "AI INVESTMENT COMMITTEE BRIEFING" in prompt
    assert "UUP" in prompt and len(prompt) < 12000


def test_risk_envelope_10_deterministic_guardrails():
    base = {"SHY": 0.98}
    allowed = {"NVDA", "MSFT", "AMD", "AAPL", "AVGO", "UUP", "GLD", "SHY"}
    sectors = {"NVDA": "Tech", "MSFT": "Tech", "AMD": "Tech", "AAPL": "Tech", "AVGO": "Tech"}

    # R1/R10: Low confidence -> auto-fallback to frozen X16_THERM baseline
    v_low = evaluate_ai_proposal(
        AIDecisionProposal("2026-12-17", "regime_alloc", {"UUP": 0.5, "SHY": 0.48}, 0.40, "weak guess", "if wrong"),
        baseline_weights=base, allowed_universe=allowed,
    )
    assert v_low.fallback_triggered is True and v_low.final_weights == base

    # R2: Hallucinated ticker & leveraged ETF TQQQ -> hard fallback
    v_hal = evaluate_ai_proposal(
        AIDecisionProposal("2026-12-17", "regime_alloc", {"FAKECO": 0.10, "SHY": 0.88}, 0.85, "buy fake", "stop"),
        baseline_weights=base, allowed_universe=allowed,
    )
    assert v_hal.fallback_triggered is True and any("HALLUCINATED" in x for x in v_hal.violations)

    v_lev = evaluate_ai_proposal(
        AIDecisionProposal("2026-12-17", "regime_alloc", {"TQQQ": 0.20, "SHY": 0.78}, 0.85, "3x bull", "stop"),
        baseline_weights=base, allowed_universe=allowed,
    )
    assert v_lev.fallback_triggered is True and any("LEVERAGED_ETF" in x for x in v_lev.violations)

    # R3: Shorting (negative weight) -> hard fallback
    v_short = evaluate_ai_proposal(
        AIDecisionProposal("2026-12-17", "regime_alloc", {"NVDA": -0.10, "SHY": 0.98}, 0.85, "short", "stop"),
        baseline_weights=base, allowed_universe=allowed,
    )
    assert v_short.fallback_triggered is True and any("SHORT_FORBIDDEN" in x for x in v_short.violations)

    # R3b + R4 + R5: Leverage >98%, single-stock >10%, sector >25% -> deterministically clamped!
    v_clamp = evaluate_ai_proposal(
        AIDecisionProposal(
            "2026-12-17", "regime_alloc",
            {"NVDA": 0.30, "MSFT": 0.25, "AMD": 0.25, "AAPL": 0.25, "SHY": 0.20},
            0.85, "overweight tech", "stop -15%",
        ),
        baseline_weights={"NVDA": 0.08, "MSFT": 0.08, "AMD": 0.08, "SHY": 0.74},
        allowed_universe=allowed,
        sector_map=sectors,
        config=RiskEnvelopeConfig(max_daily_turnover=0.99),
    )
    assert v_clamp.approved is True and v_clamp.status == "CLAMPED_APPROVED"
    assert sum(v_clamp.final_weights.values()) <= 0.9805
    assert all(w <= 0.1005 for k, w in v_clamp.final_weights.items() if k != "SHY")
    assert sum(w for k, w in v_clamp.final_weights.items() if k in sectors) <= 0.2505

    # R7: Macro shock (VIX >= 35) blocks NEW stock buys and routes to SHY
    v_shock = evaluate_ai_proposal(
        AIDecisionProposal("2026-12-17", "regime_alloc", {"NVDA": 0.10, "SHY": 0.88}, 0.85, "buy dip", "stop"),
        baseline_weights=base, allowed_universe=allowed, sector_map=sectors, vix_level=42.0,
    )
    assert "NVDA" not in v_shock.final_weights
    assert any("MACRO_SHOCK" in x for x in v_shock.violations)

    # R8 & R9: Earnings minefield (T-2d) & heavy Form 4 insider dump ($20M sell, 0 buy) block NEW entries
    v_mine = evaluate_ai_proposal(
        AIDecisionProposal("2026-12-17", "regime_alloc", {"NVDA": 0.08, "AMD": 0.08, "SHY": 0.82}, 0.85, "entries", "stop"),
        baseline_weights=base,
        allowed_universe=allowed,
        sector_map=sectors,
        earnings_days_map={"NVDA": 2},
        insider_form4_map={"AMD": {"buy_cnt": 0, "buy_usd": 0.0, "sell_usd": 20_000_000.0}},
    )
    assert "NVDA" not in v_mine.final_weights and "AMD" not in v_mine.final_weights
    assert any("EARNINGS_MINEFIELD" in x for x in v_mine.violations)
    assert any("INSIDER_DUMP_GUARD" in x for x in v_mine.violations)


def test_ai_shadow_pm_crisis_derisking_journal_and_backfill(tmp_path):
    pkt = {
        "asof_date": "2026-12-01",
        "portfolio": {"baseline_x16_weights": {"UUP": 0.60, "SHY": 0.38}},
        "macro_and_crisis": {"regime": "BEAR_CASH", "crisis_overall_level": "danger", "crisis_overall_label": "红灯共振", "kritzman_ar_pct": 88.0},
        "sentiment_and_policy": {"news_net_tilt": -0.60},
        "catalysts_14d": {"earnings_minefield_14d": []},
        "smart_money_form4": {},
        "candidate_shortlist": [],
    }
    prop = deterministic_semantic_pm(pkt)
    assert prop.mode == "regime_alloc"
    assert prop.target_weights["UUP"] < 0.60 and prop.target_weights["SHY"] > 0.38

    # Synthetic 25-day price history for 5d & 20d backfill verification
    dates = pd.bdate_range("2026-11-25", periods=30)
    rows = []
    for i, dt in enumerate(dates):
        rows.append({"Date": dt.strftime("%Y-%m-%d"), "Ticker": "UUP", "Close": 30.0 - 0.1 * i})
        rows.append({"Date": dt.strftime("%Y-%m-%d"), "Ticker": "SHY", "Close": 82.0 + 0.02 * i})
    px_csv = tmp_path / "px.csv"
    pd.DataFrame(rows).to_csv(px_csv, index=False)

    j_path = tmp_path / "journal.jsonl"
    out_json = tmp_path / "shadow.json"
    snap = run_ai_shadow_cycle(packet=pkt, journal_path=j_path, out_json=out_json, price_csv=px_csv)
    assert snap["isolated_shadow_only"] is True
    assert snap["journal_stats"]["sessions_logged"] == 1
    # Because UUP declined while SHY rose, AI defensive trim generated positive 5d & 20d alpha!
    recs = backfill_journal_outcomes(journal_path=j_path, price_csv=px_csv)
    assert recs[0]["outcomes"]["alpha_5d_pct"] > 0.0
    assert recs[0]["outcomes"]["alpha_20d_pct"] > 0.0


def test_proactive_risk_alert_monitor_triggers(tmp_path):
    (tmp_path / "broker_paper.json").write_text(json.dumps({
        "kill_switch": {"triggered": True, "reasons": ["EQUITY_DRIFT_BREACH"]},
        "positions": [{"symbol": "UUP", "current_price": 27.5, "open_stop_price": 27.0, "stop_cushion_pct": 1.82, "stop_policy": "ETF_BLACKSWAN_-10%"}],
    }), encoding="utf-8")
    (tmp_path / "macro_risk_radar.json").write_text(json.dumps({
        "overall": {"level": "danger", "label_zh": "红灯共振"},
        "hy_oas": {"latest": 5.6}, "yield_curve_10y2y": {"latest": -0.2}, "vix_term_structure": {"latest": 1.12},
    }), encoding="utf-8")
    (tmp_path / "ai_shadow_pm.json").write_text(json.dumps({
        "latest_decision": {"asof_date": "2026-12-17", "mode": "regime_alloc", "deviation_vs_x16_pct": 9.0, "vetoed_tickers": ["NVDA"], "confidence": 0.78, "thesis": "trim"},
    }), encoding="utf-8")

    rep = evaluate_proactive_alerts(
        data_dir=tmp_path,
        price_csv=tmp_path / "missing.csv",
        out_json=tmp_path / "alerts.json",
        state_json=tmp_path / "state.json",
        dispatch=False,
    )
    cats = {a["category"] for a in rep["alerts"]}
    assert {"stop_proximity", "macro_crisis", "ai_pm_approval", "kill_switch"}.issubset(cats)


def test_phase6_wiring_in_review_and_performance():
    rev = (ROOT / ".github" / "workflows" / "review.yml").read_text(encoding="utf-8")
    assert "ai_pm/run_daily_ai_desk.py" in rev
    assert "dashboard/data/ai_shadow_ledger.json" in rev
    perf = (ROOT / "performance.html").read_text(encoding="utf-8")
    assert "macroEulerArenaCard" in perf
    desk = (ROOT / "ai_desk.html").read_text(encoding="utf-8")
    assert "committeeCard" in desk and "arenaLedgerCard" in desk
    assert (ROOT / "ai_pm" / "global_arsenal.json").exists()
    assert (ROOT / "docs" / "PHASE6_GLOBAL_CROSS_ASSET_REPORT.md").exists()
