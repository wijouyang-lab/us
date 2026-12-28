"""Unit tests for Global Dual-Currency Allocator, Options VRP Crash Stress & Phase 46 Low-Friction Study."""
from __future__ import annotations

import json
from pathlib import Path

from scripts.build_global_dual_allocator import build_global_dual_allocator
from scripts.path3_ibkr_blueprint import build_path3_ibkr_blueprint

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "dashboard" / "data"


def test_global_dual_allocator_builds_cleanly(tmp_path: Path):
    out = tmp_path / "global_dual_allocator.json"
    res = build_global_dual_allocator(data_dir=DATA_DIR, cn_strategy_path=tmp_path / "missing_cn.json", out_path=out)
    assert out.exists()
    assert res["schema"] == "global_dual_allocator.v1"
    assert res["never_mutates_live_ledgers"] is True
    assert res["combined_dual_book"]["total_equity_usd_equiv"] > 50000.0
    rp = res["combined_dual_book"]["recommended_risk_parity_live"]
    assert abs(rp["us_weight_pct"] + rp["cn_weight_pct"] - 100.0) < 0.2
    assert rp["verified_oos_sharpe"] > 1.50


def test_vrp_crash_stress_respects_12pct_cap():
    vrp = json.loads((DATA_DIR / "options_vrp_shadow_ledger.json").read_text(encoding="utf-8"))
    st = vrp.get("crash_stress_tests") or []
    assert len(st) == 3
    for row in st:
        assert row["within_12pct_hard_cap"] is True
        assert abs(float(row["est_nav_impact_pct"])) <= 12.0
    stk = vrp.get("collateral_stacking") or {}
    assert float(stk["combined_stacked_yield_est_pct"]) >= float(stk["tbill_base_yield_pct"])


def test_ibkr_blueprint_uses_midprice_and_6_checks(tmp_path: Path):
    bp = build_path3_ibkr_blueprint(data_dir=DATA_DIR, out_path=tmp_path / "bp.json")
    assert bp["all_checks_passed"] is True
    assert len(bp["pretrade_checks"]) >= 6
    assert "MIDPRICE" in bp["execution_microstructure_plan"]["algo"]


def test_phase46_cost_ladder_complete():
    p46 = json.loads((DATA_DIR / "phase46_ibkr_low_friction_alpha.json").read_text(encoding="utf-8"))
    for k in ("2bps", "5bps", "10bps", "20bps"):
        assert k in p46["cost_ladder"]
        assert "LF1_IBS_LIMIT_ETF" in p46["cost_ladder"][k]["engines"]
