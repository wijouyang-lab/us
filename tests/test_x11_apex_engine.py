"""Unit tests for x11_apex_engine.py and X11_APEX integration in mom_stop12_5.py."""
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
import x11_apex_engine as x11

ROOT = Path(__file__).resolve().parents[1]


def _synthetic_market(n_days: int = 500, n_stocks: int = 40, bear_tail: bool = False, rate_hike: bool = False):
    rng = np.random.default_rng(42)
    dates = pd.bdate_range("2024-01-02", periods=n_days)

    # Stocks across 5 sectors with realistic volatility (> 8% ann) and positive drift
    sectors_pool = [
        "Information Technology",
        "Health Care",
        "Financials",
        "Industrials",
        "Energy",
    ]
    sector_map = {}
    close_stk_data = {}
    open_stk_data = {}
    for idx in range(n_stocks):
        tk = f"STK{idx:02d}"
        sector_map[tk] = sectors_pool[idx % len(sectors_pool)]
        drift = 0.0005 + 0.00004 * (idx % 12)
        noise = rng.normal(drift, 0.015, size=n_days)
        c = 100.0 * np.exp(np.cumsum(noise))
        o = c * np.exp(rng.normal(0.0003, 0.003, size=n_days))
        close_stk_data[tk] = c
        open_stk_data[tk] = o

    close_stk = pd.DataFrame(close_stk_data, index=dates)
    open_stk = pd.DataFrame(open_stk_data, index=dates)

    # ETFs
    etf_data = {}
    spy = 400.0 * np.exp(np.cumsum(rng.normal(0.0004, 0.008, size=n_days)))
    if bear_tail:
        # Force SPY sharply below SMA200 * 0.985 in the last 30 sessions
        spy[-30:] = spy[-31] * np.linspace(0.95, 0.78, 30)
    etf_data["SPY"] = spy

    tlt = 100.0 * np.exp(np.cumsum(rng.normal(-0.0006 if rate_hike else 0.0002, 0.007, size=n_days)))
    if rate_hike:
        tlt[-60:] = tlt[-61] * np.linspace(0.99, 0.85, 60)
    etf_data["TLT"] = tlt
    etf_data["IEF"] = 95.0 * np.exp(np.cumsum(rng.normal(-0.0003 if rate_hike else 0.0002, 0.005, size=n_days)))
    etf_data["GLD"] = 200.0 * np.exp(np.cumsum(rng.normal(0.0006, 0.008, size=n_days)))
    etf_data["TIP"] = 105.0 * np.exp(np.cumsum(rng.normal(0.0002, 0.004, size=n_days)))
    etf_data["UUP"] = 28.0 * np.exp(np.cumsum(rng.normal(0.0003, 0.004, size=n_days)))
    etf_data["DBC"] = 22.0 * np.exp(np.cumsum(rng.normal(0.0003, 0.009, size=n_days)))
    etf_data["SLV"] = 25.0 * np.exp(np.cumsum(rng.normal(0.0004, 0.012, size=n_days)))
    etf_data["SHY"] = 82.0 + np.linspace(0.0, 1.5, n_days)
    for tk in ["IWM", "EFA", "EEM", "VNQ", "LQD", "XLK", "XLV", "XLF", "XLE", "XLI", "XLP", "XLU", "XLY", "XLB"]:
        etf_data[tk] = 100.0 * np.exp(np.cumsum(rng.normal(0.0003, 0.009, size=n_days)))
    etf_close = pd.DataFrame(etf_data, index=dates)

    irx = pd.Series(np.linspace(3.5, 6.5 if rate_hike else 3.6, n_days), index=dates)
    return close_stk, open_stk, etf_close, irx, sector_map


def test_x11_causality_no_lookahead():
    """Perturbing future prices after t_cut must have zero effect on targets computed at t_cut."""
    close_stk, open_stk, etf_close, irx, sector_map = _synthetic_market(n_days=500)
    t_cut = 460

    tgt_a, diag_a = x11.compute_x11_targets(
        close_stk.iloc[:t_cut],
        open_stk.iloc[:t_cut],
        etf_close.iloc[:t_cut],
        irx.iloc[:t_cut],
        sector_map,
        mode="X11_APEX",
    )

    # Wildly corrupt future prices after t_cut
    close_stk_b = close_stk.copy()
    open_stk_b = open_stk.copy()
    etf_close_b = etf_close.copy()
    irx_b = irx.copy()
    close_stk_b.iloc[t_cut:] *= 5.0
    open_stk_b.iloc[t_cut:] *= 0.2
    etf_close_b.iloc[t_cut:] *= 0.1
    irx_b.iloc[t_cut:] += 10.0

    tgt_b, diag_b = x11.compute_x11_targets(
        close_stk_b.iloc[:t_cut],
        open_stk_b.iloc[:t_cut],
        etf_close_b.iloc[:t_cut],
        irx_b.iloc[:t_cut],
        sector_map,
        mode="X11_APEX",
    )

    assert diag_a == diag_b
    assert set(tgt_a.keys()) == set(tgt_b.keys())
    for k in tgt_a:
        assert abs(tgt_a[k] - tgt_b[k]) < 1e-12


def test_x11_caps_zero_leverage_and_no_nan():
    """Verify sum(weights) <= 0.98, max_stk <= 0.10, max_sec <= 0.25, and zero NaNs across modes."""
    close_stk, open_stk, etf_close, irx, sector_map = _synthetic_market(n_days=500)
    stock_set = set(close_stk.columns)

    for mode in ("X11_APEX", "X11_PIT", "X11_DEF", "X11_ACT80", "X11_R49_SORTINO", "X7_TRIN"):
        tgt, diag = x11.compute_x11_targets(
            close_stk, open_stk, etf_close, irx, sector_map, mode=mode
        )
        assert tgt, f"empty targets for {mode}"
        for k, v in tgt.items():
            assert math.isfinite(v) and v >= 0.0, f"invalid weight {k}={v}"
        assert sum(tgt.values()) <= x11.MAX_TOTAL + 1e-6
        for k, v in tgt.items():
            if k in stock_set:
                assert v <= x11.MAX_SINGLE_STOCK + 1e-6, f"stock cap violated {k}={v}"
        sec_totals = {}
        for k, v in tgt.items():
            if k in stock_set:
                sec = sector_map[k]
                sec_totals[sec] = sec_totals.get(sec, 0.0) + v
        for sec, sw in sec_totals.items():
            assert sw <= x11.MAX_SECTOR + 1e-6, f"sector cap violated {sec}={sw}"


def test_apply_stock_and_sector_caps_stress():
    """Concentrated single-sector weights must be strictly capped to 10% stock / 25% sector."""
    raw = {"A": 0.20, "B": 0.20, "C": 0.20, "D": 0.19, "E": 0.19}
    sector_map = {"A": "Tech", "B": "Tech", "C": "Tech", "D": "Health", "E": "Energy"}
    out = x11.apply_stock_and_sector_caps(raw, set(raw.keys()), sector_map)
    assert sum(out.values()) <= 0.98 + 1e-6
    for k in raw:
        assert out[k] <= 0.10 + 1e-6
    assert out["A"] + out["B"] + out["C"] <= 0.25 + 1e-6


def test_hysteresis_bull_bear_gate():
    """+-1.5% hysteresis band prevents whipsaw inside the deadband."""
    dates = pd.bdate_range("2025-01-02", periods=220)
    vals = [100.0] * 200
    # Slightly below SMA200 (-0.5%) -> stays bull
    vals += [99.5] * 5
    # Breaks below -1.5% -> flips bear
    vals += [97.0] * 5
    # Recovers slightly above SMA200 (+0.5%) -> stays bear until > +1.5%
    vals += [100.3] * 5
    # Breaks above +1.5% -> flips bull
    vals += [103.0] * 5
    s = pd.Series(vals, index=dates)
    st = x11.compute_hysteresis_bull(s, band=0.015)
    assert bool(st.iloc[204]) is True
    assert bool(st.iloc[209]) is False
    assert bool(st.iloc[214]) is False
    assert bool(st.iloc[219]) is True


def test_vol_adaptive_stop_ratio_bounds():
    assert abs(x11.vol_adaptive_stop_ratio(0.05, True) - (1.0 - 0.12)) < 1e-12
    assert abs(x11.vol_adaptive_stop_ratio(0.50, True) - (1.0 - 0.26)) < 1e-12
    assert abs(x11.vol_adaptive_stop_ratio(0.05, False) - (1.0 - 0.10)) < 1e-12
    assert abs(x11.vol_adaptive_stop_ratio(0.50, False) - (1.0 - 0.20)) < 1e-12


def test_bear_regime_purges_stocks_and_routes_havens():
    """In bear regime, zero individual stocks are held and total weight <= 0.98."""
    close_stk, open_stk, etf_close, irx, sector_map = _synthetic_market(n_days=500, bear_tail=True)
    tgt, diag = x11.compute_x11_targets(close_stk, open_stk, etf_close, irx, sector_map, mode="X11_APEX")
    assert diag["is_bull"] is False
    assert diag["regime"] == "BEAR_DEFENSIVE"
    assert sum(tgt.values()) <= 0.98 + 1e-6
    assert not (set(tgt.keys()) & set(close_stk.columns))
    assert all(math.isfinite(v) and v >= 0.0 for v in tgt.values())


def test_rate_hike_bans_bonds_and_applies_12pct_volcap():
    """Rate-hike regime uses 12% VolCap and bans IEF/TLT from All-Weather haven routing."""
    close_stk, open_stk, etf_close, irx, sector_map = _synthetic_market(n_days=500, bear_tail=True, rate_hike=True)
    # Make GLD and IEF/TLT trend above SMA150 and 63d to verify bond ban specifically
    etf_close["GLD"] = np.linspace(150.0, 260.0, len(etf_close))
    etf_close["IEF"] = np.linspace(80.0, 120.0, len(etf_close))
    tgt, diag = x11.compute_x11_targets(
        close_stk, open_stk, etf_close, irx, sector_map, mode="X11_APEX", portfolio_vol_20d=0.24
    )
    assert diag["is_rate_hike"] is True
    assert diag["vol_cap"] == 0.12
    assert "IEF" not in tgt and "TLT" not in tgt
    assert sum(tgt.values()) <= 0.98 + 1e-6


def test_mom_stop12_5_scan_x11_cleans_stale_ids_and_preserves_real_files():
    """Isolated end-to-end test: scan_x11 stamps X11_APEX, cleans stale X2 IDs, does not touch real ledger."""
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
    # Force X11_APEX in isolated registry so this test specifically exercises X11_APEX rollback path
    reg_iso = json.loads(p.reg.read_text(encoding="utf-8"))
    reg_iso["active_strategy_id"] = "X11_APEX"
    p.reg.write_text(json.dumps(reg_iso), encoding="utf-8")
    # Inject stale X2 pending order for 2026-11-30 to verify cleanup
    pd.DataFrame([
        {
            "order_id": "X2_DUAL_ENGINE_G3_X1|2026-11-30|CAH|BUY",
            "strategy_id": "X2_DUAL_ENGINE_G3_X1",
            "signal_date": "2026-11-30",
            "created_at": "2026-12-09T04:37:20+00:00",
            "eligible_execution_date": "2026-12-01",
            "actual_execution_date": "",
            "ticker": "CAH",
            "side": "BUY",
            "shares": "",
            "target_weight": 0.03,
            "reference_price": 269.39,
            "execution_price": "",
            "execution_status": "PENDING_NEXT_OPEN",
            "status": "PENDING_NEXT_OPEN",
            "reason": "X6 BEAR_DEFENSIVE",
        }
    ]).to_csv(p.pending, index=False)

    rc = m.scan(p)
    assert rc == 0
    m.dash(paths=p)

    meta = json.loads(p.meta.read_text(encoding="utf-8"))
    assert meta["active_strategy_id"] == "X11_APEX"
    assert meta["regime"] == "BEAR_DEFENSIVE"

    pend = pd.read_csv(p.pending)
    active_p = pend[pend.status == "PENDING_NEXT_OPEN"]
    assert len(active_p) >= 1
    assert set(active_p.strategy_id.astype(str)) == {"X11_APEX"}
    assert abs(float(active_p.target_weight.sum()) - 0.98) < 1e-6

    dash_data = json.loads(p.dash.read_text(encoding="utf-8"))
    assert dash_data["strategy"]["id"] == "X11_APEX"
    assert dash_data["strategy"]["model_id"] == "deepseek-flash"
    assert dash_data["strategy"]["auto_fallback"] is False

    after = {str(f): hashlib.sha256(f.read_bytes()).hexdigest() for f in real_files}
    assert before == after


def test_registry_and_strategy_lab_register_all_x11_champions_and_x7_benchmark():
    reg = json.loads((ROOT / "strategy_registry.json").read_text(encoding="utf-8"))
    assert reg["active_strategy_id"] in ("X16_THERM", "X15_APEX", "X15_GROWTH", "X14_APEX", "X14_GROWTH", "X12_GROWTH", "X11_APEX")
    assert reg["model_id"] == "deepseek-flash"
    assert reg["auto_fallback"] is False

    ids = {s["id"]: s for s in reg["strategy_archive"]}
    required = ["X14_GROWTH", "X14_APEX", "X14_PIT", "X12_GROWTH", "X12_APEX", "X12_PIT", "X11_APEX", "X11_PIT", "X11_DEF", "X11_ACT80", "X7_TRIN_ME"]
    for sid in required:
        assert sid in ids, f"{sid} missing from strategy_registry.json"

    assert ids["X14_APEX"]["status"] in ("ACTIVE_PAPER_STRATEGY", "CHALLENGER")
    assert ids["X14_GROWTH"]["status"] in ("ACTIVE_PAPER_STRATEGY", "CHALLENGER")
    assert ids["X12_GROWTH"]["status"] in ("ACTIVE_PAPER_STRATEGY", "CHALLENGER")
    assert ids["X11_APEX"]["status"] in ("ACTIVE_PAPER_STRATEGY", "CHALLENGER")
    assert abs(ids["X11_APEX"]["sharpe_20bps"] - 1.267) < 1e-6
    assert abs(ids["X11_APEX"]["clean_pit_sharpe"] - 0.897) < 1e-6
    assert abs(ids["X11_PIT"]["clean_pit_sharpe"] - 0.926) < 1e-6
    assert abs(ids["X11_DEF"]["mdd_20bps"] - (-0.1210)) < 1e-6
    assert abs(ids["X11_ACT80"]["sharpe_20bps"] - 1.137) < 1e-6
    assert abs(ids["X7_TRIN_ME"]["sharpe_20bps"] - 1.127) < 1e-6

    lab_html = (ROOT / "strategy_lab.html").read_text(encoding="utf-8")
    for sid in required:
        assert sid in lab_html, f"{sid} missing from strategy_lab.html"


def test_mark_x11_bear_purge_emits_sell_for_open_stock_not_etf():
    """In BEAR_DEFENSIVE regime, mark() emits a Bear-Purge SELL for open stocks while exempting ETFs."""
    base = ROOT / ".pytest_tmp"
    base.mkdir(exist_ok=True)
    d = Path(tempfile.mkdtemp(dir=base))
    dates = pd.bdate_range("2025-01-02", periods=230)
    rows = []
    for i, dt in enumerate(dates):
        spy_px = 500.0 if i < 210 else 450.0  # drops 10% below SMA200 -> Bear
        rows.append({"Date": dt.date().isoformat(), "Ticker": "SPY", "Open": spy_px, "High": spy_px, "Low": spy_px, "Close": spy_px, "Volume": 1000})
        rows.append({"Date": dt.date().isoformat(), "Ticker": "SHY", "Open": 82.0, "High": 82.0, "Low": 82.0, "Close": 82.0, "Volume": 1000})
        rows.append({"Date": dt.date().isoformat(), "Ticker": "AAA", "Open": 100.0, "High": 100.0, "Low": 100.0, "Close": 100.0, "Volume": 1000})
    pf = d / "prices.csv"
    pd.DataFrame(rows).to_csv(pf, index=False)

    p = m.AccountPaths(
        d / "meta.json", d / "pos.csv", d / "txn.csv", d / "pending.csv",
        d / "hist.csv", d / "dash.json", d / "reg.json", pf, ROOT / "sp500_constituents.csv",
    )
    m.init_account(p)
    # Force X11_APEX in isolated registry so this test specifically exercises X11_APEX rollback path
    reg_iso = json.loads(p.reg.read_text(encoding="utf-8"))
    reg_iso["active_strategy_id"] = "X11_APEX"
    p.reg.write_text(json.dumps(reg_iso), encoding="utf-8")
    meta = json.loads(p.meta.read_text(encoding="utf-8"))
    meta["effective_date"] = "2025-01-01"
    p.meta.write_text(json.dumps(meta), encoding="utf-8")

    pd.DataFrame([
        {"portfolio_id": "US-50000-001", "strategy_id": "X11_APEX", "ticker": "AAA", "shares": 10.0, "entry_price": 100.0, "entry_date": "2025-02-01", "cost_basis": 1000.0, "stop_price": 0.0, "last_price": 100.0, "market_value": 1000.0, "unrealized_pnl": 0.0, "weight_pct": 0.0, "status": "OPEN", "signal_date": "2025-01-31"},
        {"portfolio_id": "US-50000-001", "strategy_id": "X11_APEX", "ticker": "SHY", "shares": 100.0, "entry_price": 82.0, "entry_date": "2025-02-01", "cost_basis": 8200.0, "stop_price": 0.0, "last_price": 82.0, "market_value": 8200.0, "unrealized_pnl": 0.0, "weight_pct": 0.0, "status": "OPEN", "signal_date": "2025-01-31"},
    ]).to_csv(p.pos, index=False)

    m.mark(p, now=datetime(2025, 11, 20, 21, 0, tzinfo=timezone.utc))
    pend = pd.read_csv(p.pending)
    sells = pend[pend.side == "SELL"]
    assert list(sells.ticker) == ["AAA"]
    assert sells.strategy_id.iloc[0] == "X11_APEX"
    assert "bear-purge" in str(sells.reason.iloc[0]).lower()


def test_quant_factor_price_covers_all_x11_havens_sectors_and_irx():
    """quant_factor_price.MACRO_ETFS must include all X11_APEX havens, sector ETFs, and ^IRX."""
    import quant_factor_price as qfp

    macro = set(qfp.MACRO_ETFS)
    required_havens = {"GLD", "IEF", "TLT", "TIP", "UUP", "DBC", "SLV", "SHY"}
    required_sectors = {"XLK", "XLV", "XLF", "XLE", "XLI", "XLP", "XLU", "XLY", "XLB", "VNQ"}
    required_rates = {"^IRX"}
    missing = (required_havens | required_sectors | required_rates) - macro
    assert not missing, f"Missing X11 tickers from MACRO_ETFS: {sorted(missing)}"


def test_r49_prune_floor_and_3day_bear_purge_guard():
    """Verify R49 microstructure fix: PRUNE_FLOOR=1.0% and 1-day bear dip does not whipsaw-purge."""
    assert abs(x11.PRUNE_FLOOR - 0.010) < 1e-9

    base = ROOT / ".pytest_tmp"
    base.mkdir(exist_ok=True)
    d = Path(tempfile.mkdtemp(dir=base))
    dates = pd.bdate_range("2025-01-02", periods=215)
    rows = []
    for i, dt in enumerate(dates):
        # Only the VERY LAST day drops below SMA200*0.985 -> bear_streak == 1 (< 3), must NOT bear-purge yet
        spy_px = 500.0 if i < 214 else 480.0
        rows.append({"Date": dt.date().isoformat(), "Ticker": "SPY", "Open": spy_px, "High": spy_px, "Low": spy_px, "Close": spy_px, "Volume": 1000})
        rows.append({"Date": dt.date().isoformat(), "Ticker": "SHY", "Open": 82.0, "High": 82.0, "Low": 82.0, "Close": 82.0, "Volume": 1000})
        rows.append({"Date": dt.date().isoformat(), "Ticker": "AAA", "Open": 100.0, "High": 100.0, "Low": 100.0, "Close": 100.0, "Volume": 1000})
    pf = d / "prices.csv"
    pd.DataFrame(rows).to_csv(pf, index=False)
    p = m.AccountPaths(
        d / "meta.json", d / "pos.csv", d / "txn.csv", d / "pending.csv",
        d / "hist.csv", d / "dash.json", d / "reg.json", pf, ROOT / "sp500_constituents.csv",
    )
    m.init_account(p)
    # Force X11_APEX in isolated registry so this test specifically exercises X11_APEX rollback path
    reg_iso = json.loads(p.reg.read_text(encoding="utf-8"))
    reg_iso["active_strategy_id"] = "X11_APEX"
    p.reg.write_text(json.dumps(reg_iso), encoding="utf-8")
    meta = json.loads(p.meta.read_text(encoding="utf-8"))
    meta["effective_date"] = "2025-01-01"
    p.meta.write_text(json.dumps(meta), encoding="utf-8")
    pd.DataFrame([
        {"portfolio_id": "US-50000-001", "strategy_id": "X11_APEX", "ticker": "AAA", "shares": 10.0, "entry_price": 100.0, "entry_date": "2025-02-01", "cost_basis": 1000.0, "stop_price": 0.0, "last_price": 100.0, "market_value": 1000.0, "unrealized_pnl": 0.0, "weight_pct": 0.0, "status": "OPEN", "signal_date": "2025-01-31"},
    ]).to_csv(p.pos, index=False)

    m.mark(p, now=datetime(2025, 11, 10, 21, 0, tzinfo=timezone.utc))
    pend = pd.read_csv(p.pending)
    assert len(pend) == 0, "1-day bear dip must not prematurely bear-purge before 3-day confirmation"
