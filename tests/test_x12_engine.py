"""Unit tests for x12_engine.py and X12_GROWTH/X12_APEX/X12_PIT integration in mom_stop12_5.py."""
from __future__ import annotations

import hashlib
import json
import math
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

import mom_stop12_5 as m
import x12_engine as x12

ROOT = Path(__file__).resolve().parents[1]


def _synthetic_market(n_days: int = 340, n_stocks: int = 40, bear_tail: bool = False, rate_hike: bool = False):
    rng = np.random.default_rng(123)
    dates = pd.bdate_range("2024-01-02", periods=n_days)

    sectors_pool = [
        "Information Technology",
        "Health Care",
        "Financials",
        "Industrials",
        "Energy",
    ]
    sector_map = {}
    close_stk_data = {}
    for idx in range(n_stocks):
        tk = f"STK{idx:02d}"
        sector_map[tk] = sectors_pool[idx % len(sectors_pool)]
        drift = 0.0006 + 0.00004 * (idx % 12)
        noise = rng.normal(drift, 0.015, size=n_days)
        close_stk_data[tk] = 100.0 * np.exp(np.cumsum(noise))
    close_stk = pd.DataFrame(close_stk_data, index=dates)

    etf_data = {}
    spy = 400.0 * np.exp(np.cumsum(rng.normal(0.0004, 0.008, size=n_days)))
    if bear_tail:
        spy[-30:] = spy[-31] * np.linspace(0.95, 0.78, 30)
    etf_data["SPY"] = spy

    tlt = 100.0 * np.exp(np.cumsum(rng.normal(-0.0006 if rate_hike else 0.0003, 0.007, size=n_days)))
    if rate_hike:
        tlt[-60:] = tlt[-61] * np.linspace(0.99, 0.85, 60)
    etf_data["TLT"] = tlt
    etf_data["IEF"] = 95.0 * np.exp(np.cumsum(rng.normal(-0.0003 if rate_hike else 0.0003, 0.005, size=n_days)))
    etf_data["GLD"] = 200.0 * np.exp(np.cumsum(rng.normal(0.0007, 0.008, size=n_days)))
    etf_data["TIP"] = 105.0 * np.exp(np.cumsum(rng.normal(0.0003, 0.004, size=n_days)))
    etf_data["UUP"] = 28.0 * np.exp(np.cumsum(rng.normal(0.0004, 0.004, size=n_days)))
    etf_data["DBC"] = 22.0 * np.exp(np.cumsum(rng.normal(0.0004, 0.009, size=n_days)))
    etf_data["SLV"] = 25.0 * np.exp(np.cumsum(rng.normal(0.0005, 0.012, size=n_days)))
    etf_data["SHY"] = 82.0 + np.linspace(0.0, 1.5, n_days)
    for tk in ["XLK", "XLV", "XLF", "XLE", "XLI", "XLP", "XLU", "XLY", "XLB", "VNQ"]:
        etf_data[tk] = 100.0 * np.exp(np.cumsum(rng.normal(0.0003, 0.009, size=n_days)))
    etf_close = pd.DataFrame(etf_data, index=dates)
    irx = pd.Series(np.linspace(3.5, 6.5 if rate_hike else 3.6, n_days), index=dates)
    return close_stk, etf_close, irx, sector_map


def test_x12_causality_no_lookahead_all_modes():
    """Corrupting all future bars after t_cut must produce bit-identical X12 targets across all 3 modes."""
    close_stk, etf_close, irx, sector_map = _synthetic_market(n_days=340)
    t_cut = 300

    close_stk_b = close_stk.copy()
    etf_close_b = etf_close.copy()
    irx_b = irx.copy()
    close_stk_b.iloc[t_cut:] *= 4.0
    etf_close_b.iloc[t_cut:] *= 0.2
    irx_b.iloc[t_cut:] += 12.0

    for mode in x12.X12_MODES:
        tgt_a, diag_a = x12.compute_x12_targets(
            close_stk.iloc[:t_cut], etf_close.iloc[:t_cut], irx.iloc[:t_cut], sector_map, mode=mode
        )
        tgt_b, diag_b = x12.compute_x12_targets(
            close_stk_b.iloc[:t_cut], etf_close_b.iloc[:t_cut], irx_b.iloc[:t_cut], sector_map, mode=mode
        )
        assert diag_a == diag_b
        assert set(tgt_a.keys()) == set(tgt_b.keys())
        for k in tgt_a:
            assert abs(tgt_a[k] - tgt_b[k]) < 1e-12, f"Lookahead detected in {mode} for {k}"


def test_x12_caps_zero_leverage_and_no_nan():
    """Verify sum(weights) <= 0.98, single stock <= 10%, GICS sector <= 25%, and zero NaNs across all X12 modes."""
    close_stk, etf_close, irx, sector_map = _synthetic_market(n_days=340)
    stock_set = set(close_stk.columns)

    for mode in x12.X12_MODES:
        for pv in (None, 0.10, 0.24):
            tgt, diag = x12.compute_x12_targets(
                close_stk, etf_close, irx, sector_map, mode=mode, portfolio_vol_20d=pv
            )
            assert tgt, f"empty targets for {mode}"
            for k, v in tgt.items():
                assert math.isfinite(v) and v >= 0.0, f"invalid weight {k}={v}"
            assert sum(tgt.values()) <= x12.MAX_TOTAL + 1e-6
            sec_totals = {}
            for k, v in tgt.items():
                if k in stock_set:
                    assert v <= x12.MAX_SINGLE_STOCK + 1e-6, f"stock cap violated {k}={v}"
                    sec = sector_map[k]
                    sec_totals[sec] = sec_totals.get(sec, 0.0) + v
            for sec, sw in sec_totals.items():
                assert sw <= x12.MAX_SECTOR + 1e-6, f"sector cap violated {sec}={sw}"


def test_x12_bear_and_rate_hike_defensive_rules():
    """In bear+rate-hike regime, X12 holds zero individual stocks, bans IEF/TLT, and stays <= 0.98."""
    close_stk, etf_close, irx, sector_map = _synthetic_market(n_days=340, bear_tail=True, rate_hike=True)
    etf_close["GLD"] = np.linspace(150.0, 260.0, len(etf_close))
    etf_close["IEF"] = np.linspace(80.0, 120.0, len(etf_close))
    etf_close["UUP"] = np.linspace(25.0, 32.0, len(etf_close))

    for mode in x12.X12_MODES:
        tgt, diag = x12.compute_x12_targets(close_stk, etf_close, irx, sector_map, mode=mode)
        assert diag["is_bull"] is False
        assert diag["is_rate_hike"] is True
        assert diag["regime"] == "BEAR_DEFENSIVE"
        assert diag["vol_cap"] == 0.12
        assert not (set(tgt.keys()) & set(close_stk.columns))
        assert "IEF" not in tgt and "TLT" not in tgt
        assert sum(tgt.values()) <= x12.MAX_TOTAL + 1e-6


def test_x12_cta_v3_rate_hike_bans_bonds_in_bull():
    """Even in bull rate-hike mode, CTA_V3 must never allocate to TLT or IEF."""
    close_stk, etf_close, irx, sector_map = _synthetic_market(n_days=340, bear_tail=False, rate_hike=True)
    etf_close["IEF"] = np.linspace(80.0, 130.0, len(etf_close))
    etf_close["GLD"] = np.linspace(150.0, 260.0, len(etf_close))
    etf_close["UUP"] = np.linspace(25.0, 32.0, len(etf_close))

    tgt, diag = x12.compute_x12_targets(close_stk, etf_close, irx, sector_map, mode="X12_GROWTH")
    assert diag["is_bull"] is True
    assert diag["is_rate_hike"] is True
    assert "IEF" not in tgt and "TLT" not in tgt
    assert sum(tgt.values()) <= x12.MAX_TOTAL + 1e-6


def test_x12_vol_adaptive_stop_ratio_bounds():
    assert abs(x12.vol_adaptive_stop_ratio(0.05, True) - (1.0 - 0.14)) < 1e-12
    assert abs(x12.vol_adaptive_stop_ratio(0.50, True) - (1.0 - 0.28)) < 1e-12
    assert abs(x12.vol_adaptive_stop_ratio(0.05, False) - (1.0 - 0.10)) < 1e-12
    assert abs(x12.vol_adaptive_stop_ratio(0.50, False) - (1.0 - 0.20)) < 1e-12


def test_mom_stop12_5_scan_x12_growth_supersedes_prior_orders_and_preserves_real_files():
    """Isolated end-to-end test: X12_GROWTH stamps cleanly, expires stale X11 orders, and leaves real ledger untouched."""
    real_files = [
        ROOT / "mom_stop12_5_meta.json",
        ROOT / "mom_stop12_5_positions.csv",
        ROOT / "mom_stop12_5_pending_orders.csv",
        ROOT / "mom_stop12_5_transactions.csv",
        ROOT / "dashboard" / "data" / "mom_stop12_5.json",
    ]
    before = {str(f): hashlib.sha256(f.read_bytes()).hexdigest() for f in real_files}

    base = ROOT / ".pytest_tmp"
    base.mkdir(exist_ok=True)
    d = Path(tempfile.mkdtemp(dir=base))
    p = m.AccountPaths(
        d / "meta.json",
        d / "pos.csv",
        d / "txn.csv",
        d / "pending.csv",
        d / "hist.csv",
        d / "dash.json",
        d / "reg.json",
        ROOT / "quant_factor_price_history.csv",
        ROOT / "sp500_constituents.csv",
    )
    m.init_account(p)
    # Force X12_GROWTH in isolated registry so this test specifically exercises X12_GROWTH rollback path
    reg_iso = json.loads(p.reg.read_text(encoding="utf-8"))
    reg_iso["active_strategy_id"] = "X12_GROWTH"
    p.reg.write_text(json.dumps(reg_iso), encoding="utf-8")
    # Inject stale prior-strategy pending order from an earlier signal date to verify zero double-buy
    pd.DataFrame([
        {
            "order_id": "X11_APEX|2026-12-07|UUP|BUY",
            "strategy_id": "X11_APEX",
            "signal_date": "2026-12-07",
            "created_at": "2026-12-08T04:37:20+00:00",
            "eligible_execution_date": "2026-12-08",
            "actual_execution_date": "",
            "ticker": "UUP",
            "side": "BUY",
            "shares": "",
            "target_weight": 0.637,
            "reference_price": 27.9,
            "execution_price": "",
            "execution_status": "PENDING_NEXT_OPEN",
            "status": "PENDING_NEXT_OPEN",
            "reason": "X11_APEX BEAR_DEFENSIVE",
        }
    ]).to_csv(p.pending, index=False)

    rc = m.scan(p)
    assert rc == 0
    m.dash(paths=p)

    meta = json.loads(p.meta.read_text(encoding="utf-8"))
    assert meta["active_strategy_id"] == "X12_GROWTH"
    assert meta["source_poc"] == "R55_S5_APEX_CTA35"

    pend = pd.read_csv(p.pending)
    active_p = pend[pend.status == "PENDING_NEXT_OPEN"]
    assert len(active_p) >= 1
    assert set(active_p.strategy_id.astype(str)) == {"X12_GROWTH"}
    assert abs(float(active_p.target_weight.sum()) - 0.98) < 1e-5
    old_x11 = pend[pend.order_id == "X11_APEX|2026-12-07|UUP|BUY"]
    assert old_x11.status.iloc[0] == "EXPIRED_INVALID_TIMING"

    dash_data = json.loads(p.dash.read_text(encoding="utf-8"))
    assert dash_data["strategy"]["id"] == "X12_GROWTH"
    assert dash_data["strategy"]["model_id"] == "deepseek-flash"
    assert dash_data["strategy"]["auto_fallback"] is False

    after = {str(f): hashlib.sha256(f.read_bytes()).hexdigest() for f in real_files}
    assert before == after


def test_registry_and_strategy_lab_register_x12_family_and_x7_benchmark():
    reg = json.loads((ROOT / "strategy_registry.json").read_text(encoding="utf-8"))
    assert reg["active_strategy_id"] in ("X16_THERM", "X15_APEX", "X15_GROWTH", "X14_APEX", "X14_GROWTH", "X12_GROWTH")
    assert reg["model_id"] == "deepseek-flash"
    assert reg["auto_fallback"] is False

    ids = {s["id"]: s for s in reg["strategy_archive"]}
    required = ["X12_GROWTH", "X12_APEX", "X12_PIT", "X11_APEX", "X11_PIT", "X11_DEF", "X11_ACT80", "X7_TRIN_ME"]
    for sid in required:
        assert sid in ids, f"{sid} missing from strategy_registry.json"

    assert ids["X12_GROWTH"]["status"] in ("ACTIVE_PAPER_STRATEGY", "CHALLENGER")
    assert abs(ids["X12_GROWTH"]["sharpe_20bps"] - 1.073) < 1e-6
    assert abs(ids["X12_GROWTH"]["clean_pit_sharpe"] - 0.847) < 1e-6
    assert abs(ids["X12_APEX"]["sharpe_20bps"] - 1.114) < 1e-6
    assert abs(ids["X12_PIT"]["clean_pit_sharpe"] - 0.947) < 1e-6
    assert ids["X7_TRIN_ME"]["status"] == "BASELINE"

    lab_html = (ROOT / "strategy_lab.html").read_text(encoding="utf-8")
    for sid in required:
        assert sid in lab_html, f"{sid} missing from strategy_lab.html"


def test_mark_x12_3day_bear_purge_guard():
    """X12_GROWTH requires 3 consecutive bear sessions before Bear-Purge and exempts ETFs."""
    base = ROOT / ".pytest_tmp"
    base.mkdir(exist_ok=True)
    d = Path(tempfile.mkdtemp(dir=base))
    dates = pd.bdate_range("2025-01-02", periods=225)
    rows = []
    for i, dt in enumerate(dates):
        spy_px = 500.0 if i < 215 else 450.0  # 10 consecutive bear sessions
        rows.append({"Date": dt.date().isoformat(), "Ticker": "SPY", "Open": spy_px, "High": spy_px, "Low": spy_px, "Close": spy_px, "Volume": 1000})
        rows.append({"Date": dt.date().isoformat(), "Ticker": "GLD", "Open": 210.0, "High": 210.0, "Low": 210.0, "Close": 210.0, "Volume": 1000})
        rows.append({"Date": dt.date().isoformat(), "Ticker": "AAA", "Open": 100.0, "High": 100.0, "Low": 100.0, "Close": 100.0, "Volume": 1000})
    pf = d / "prices.csv"
    pd.DataFrame(rows).to_csv(pf, index=False)

    p = m.AccountPaths(
        d / "meta.json", d / "pos.csv", d / "txn.csv", d / "pending.csv",
        d / "hist.csv", d / "dash.json", d / "reg.json", pf, ROOT / "sp500_constituents.csv",
    )
    m.init_account(p)
    # Force X12_GROWTH in isolated registry so this test specifically exercises X12_GROWTH rollback path
    reg_iso = json.loads(p.reg.read_text(encoding="utf-8"))
    reg_iso["active_strategy_id"] = "X12_GROWTH"
    p.reg.write_text(json.dumps(reg_iso), encoding="utf-8")
    meta = json.loads(p.meta.read_text(encoding="utf-8"))
    meta["effective_date"] = "2025-01-01"
    p.meta.write_text(json.dumps(meta), encoding="utf-8")

    pd.DataFrame([
        {"portfolio_id": "US-50000-001", "strategy_id": "X12_GROWTH", "ticker": "AAA", "shares": 10.0, "entry_price": 100.0, "entry_date": "2025-02-01", "cost_basis": 1000.0, "stop_price": 0.0, "last_price": 100.0, "market_value": 1000.0, "unrealized_pnl": 0.0, "weight_pct": 0.0, "status": "OPEN", "signal_date": "2025-01-31"},
        {"portfolio_id": "US-50000-001", "strategy_id": "X12_GROWTH", "ticker": "GLD", "shares": 20.0, "entry_price": 210.0, "entry_date": "2025-02-01", "cost_basis": 4200.0, "stop_price": 0.0, "last_price": 210.0, "market_value": 4200.0, "unrealized_pnl": 0.0, "weight_pct": 0.0, "status": "OPEN", "signal_date": "2025-01-31"},
    ]).to_csv(p.pos, index=False)

    m.mark(p, now=datetime(2025, 11, 20, 21, 0, tzinfo=timezone.utc))
    pend = pd.read_csv(p.pending)
    sells = pend[pend.side == "SELL"]
    assert list(sells.ticker) == ["AAA"]
    assert sells.strategy_id.iloc[0] == "X12_GROWTH"
    assert "bear-purge" in str(sells.reason.iloc[0]).lower()
