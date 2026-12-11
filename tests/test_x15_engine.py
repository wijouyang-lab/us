"""Unit tests for x15_engine.py and X15_APEX/X15_GROWTH/X15_HAR3 integration in mom_stop12_5.py."""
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
import x15_engine as x15

ROOT = Path(__file__).resolve().parents[1]


def _synthetic_market(
    n_days: int = 340,
    n_stocks: int = 40,
    bear_tail: bool = False,
    rate_hike: bool = False,
    low_vix: bool = False,
    credit_stress: bool = False,
    idle_cta_shy: bool = False,
):
    rng = np.random.default_rng(150)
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
    vol_stk_data = {}
    for idx in range(n_stocks):
        tk = f"STK{idx:02d}"
        sector_map[tk] = sectors_pool[idx % len(sectors_pool)]
        drift = 0.0006 + 0.00004 * (idx % 12)
        noise = rng.normal(drift, 0.015, size=n_days)
        close_stk_data[tk] = 100.0 * np.exp(np.cumsum(noise))
        vols = rng.lognormal(mean=14.0, sigma=0.35, size=n_days)
        if idx % 3 == 0:
            vols[-15] *= 3.2
            close_stk_data[tk][-15:] *= 1.04
        vol_stk_data[tk] = vols
    close_stk = pd.DataFrame(close_stk_data, index=dates)
    vol_stk = pd.DataFrame(vol_stk_data, index=dates)

    etf_data = {}
    spy = 400.0 * np.exp(np.cumsum(rng.normal(0.0005, 0.007, size=n_days)))
    if bear_tail:
        spy[-30:] = spy[-31] * np.linspace(0.95, 0.78, 30)
    elif credit_stress:
        spy = np.linspace(380.0, 520.0, n_days)
        spy[-15:] = np.linspace(518.0, 492.0, 15)
    etf_data["SPY"] = spy

    tlt = 100.0 * np.exp(np.cumsum(rng.normal(-0.0006 if rate_hike else 0.0003, 0.007, size=n_days)))
    if rate_hike:
        tlt[-60:] = tlt[-61] * np.linspace(0.99, 0.85, 60)
    elif idle_cta_shy:
        tlt = np.linspace(120.0, 88.0, n_days)
    etf_data["TLT"] = tlt
    etf_data["IEF"] = (
        np.linspace(110.0, 88.0, n_days)
        if idle_cta_shy
        else 95.0 * np.exp(np.cumsum(rng.normal(-0.0003 if rate_hike else 0.0003, 0.005, size=n_days)))
    )
    etf_data["GLD"] = np.linspace(220.0, 175.0, n_days) if idle_cta_shy else 200.0 * np.exp(np.cumsum(rng.normal(0.0007, 0.008, size=n_days)))
    etf_data["TIP"] = np.linspace(112.0, 96.0, n_days) if idle_cta_shy else 105.0 * np.exp(np.cumsum(rng.normal(0.0003, 0.004, size=n_days)))
    etf_data["UUP"] = np.linspace(30.0, 24.0, n_days) if idle_cta_shy else 28.0 * np.exp(np.cumsum(rng.normal(0.0004, 0.004, size=n_days)))
    etf_data["DBC"] = np.linspace(26.0, 18.0, n_days) if idle_cta_shy else 22.0 * np.exp(np.cumsum(rng.normal(0.0004, 0.009, size=n_days)))
    etf_data["SLV"] = np.linspace(30.0, 20.0, n_days) if idle_cta_shy else 25.0 * np.exp(np.cumsum(rng.normal(0.0005, 0.012, size=n_days)))
    etf_data["SHY"] = 82.0 + np.linspace(0.0, 1.5, n_days)
    lqd = 110.0 * np.exp(np.cumsum(rng.normal(0.0002, 0.004, size=n_days)))
    if credit_stress:
        etf_data["IEF"] = np.linspace(95.0, 102.0, n_days)
        lqd = np.linspace(110.0, 112.0, n_days)
        lqd[-65:] = np.linspace(112.0, 104.0, 65)
    etf_data["LQD"] = lqd
    for tk in ["XLK", "XLV", "XLF", "XLE", "XLI", "XLP", "XLU", "XLY", "XLB", "VNQ"]:
        etf_data[tk] = 100.0 * np.exp(np.cumsum(rng.normal(0.0003, 0.009, size=n_days)))
    etf_close = pd.DataFrame(etf_data, index=dates)
    irx = pd.Series(np.linspace(3.5, 6.5 if rate_hike else 3.6, n_days), index=dates)
    vix = pd.Series(np.full(n_days, 14.2 if low_vix else 22.5), index=dates)
    return close_stk, vol_stk, etf_close, irx, vix, sector_map


def test_x15_causality_no_lookahead_all_modes():
    """Corrupting all future prices/volumes/ETFs/IRX/VIX after t_cut must produce bit-identical X15 targets."""
    close_stk, vol_stk, etf_close, irx, vix, sector_map = _synthetic_market(n_days=340, low_vix=True)
    t_cut = 300

    close_stk_b = close_stk.copy()
    vol_stk_b = vol_stk.copy()
    etf_close_b = etf_close.copy()
    irx_b = irx.copy()
    vix_b = vix.copy()
    close_stk_b.iloc[t_cut:] *= 4.0
    vol_stk_b.iloc[t_cut:] *= 9.0
    etf_close_b.iloc[t_cut:] *= 0.2
    irx_b.iloc[t_cut:] += 12.0
    vix_b.iloc[t_cut:] += 25.0

    for mode in x15.X15_MODES:
        tgt_a, diag_a = x15.compute_x15_targets(
            close_stk.iloc[:t_cut],
            vol_stk.iloc[:t_cut],
            etf_close.iloc[:t_cut],
            irx.iloc[:t_cut],
            vix.iloc[:t_cut],
            sector_map,
            mode=mode,
        )
        tgt_b, diag_b = x15.compute_x15_targets(
            close_stk_b.iloc[:t_cut],
            vol_stk_b.iloc[:t_cut],
            etf_close_b.iloc[:t_cut],
            irx_b.iloc[:t_cut],
            vix_b.iloc[:t_cut],
            sector_map,
            mode=mode,
        )
        assert diag_a == diag_b
        assert set(tgt_a.keys()) == set(tgt_b.keys())
        for k in tgt_a:
            assert abs(tgt_a[k] - tgt_b[k]) < 1e-12, f"Lookahead detected in {mode} for {k}"


def test_x15_caps_zero_leverage_and_no_nan():
    """Verify sum(weights) <= 0.98, single stock <= 10%, GICS sector <= 25%, and zero NaNs across all X15 modes."""
    scenarios = [
        dict(low_vix=False, credit_stress=False, idle_cta_shy=False),
        dict(low_vix=True, credit_stress=False, idle_cta_shy=True),
        dict(low_vix=False, credit_stress=True, idle_cta_shy=False),
    ]
    for sc in scenarios:
        close_stk, vol_stk, etf_close, irx, vix, sector_map = _synthetic_market(n_days=340, **sc)
        stock_set = set(close_stk.columns)
        for mode in x15.X15_MODES:
            for pv in (None, 0.10, 0.24):
                tgt, diag = x15.compute_x15_targets(
                    close_stk,
                    vol_stk,
                    etf_close,
                    irx,
                    vix,
                    sector_map,
                    mode=mode,
                    portfolio_vol_20d=pv,
                )
                assert tgt, f"empty targets for {mode} under {sc}"
                for k, v in tgt.items():
                    assert math.isfinite(v) and v >= 0.0, f"invalid weight {k}={v}"
                assert sum(tgt.values()) <= x15.MAX_TOTAL + 1e-6
                sec_totals = {}
                for k, v in tgt.items():
                    if k in stock_set:
                        assert v <= x15.MAX_SINGLE_STOCK + 1e-6, f"stock cap violated {k}={v}"
                        sec = sector_map[k]
                        sec_totals[sec] = sec_totals.get(sec, 0.0) + v
                for sec, sw in sec_totals.items():
                    assert sw <= x15.MAX_SECTOR + 1e-6, f"sector cap violated {sec}={sw}"


def test_x15_calm_bull_shy_recycle_and_credit_guard():
    """Verify X15 calm-bull SHY recycling to BAB_MV, Multi-Horizon Tangency band, and credit stress guard."""
    close_stk, vol_stk, etf_close, irx, vix, sector_map = _synthetic_market(
        n_days=340, low_vix=True, idle_cta_shy=True, rate_hike=False
    )
    tgt_calm, diag_calm = x15.compute_x15_targets(
        close_stk, vol_stk, etf_close, irx, vix, sector_map, mode="X15_APEX"
    )
    assert diag_calm["is_bull"] is True
    assert diag_calm["is_rate_hike"] is False
    assert diag_calm["shy_recycled_to_bab"] is True
    assert diag_calm["deadband"] == 0.02
    assert sum(tgt_calm.values()) <= x15.MAX_TOTAL + 1e-6

    vix_hi = pd.Series(np.full(len(vix), 24.0), index=vix.index)
    _, diag_hi = x15.compute_x15_targets(
        close_stk, vol_stk, etf_close, irx, vix_hi, sector_map, mode="X15_APEX"
    )
    assert diag_hi["shy_recycled_to_bab"] is False

    cs_stk, cs_vol, cs_etf, cs_irx, cs_vix, cs_sec = _synthetic_market(
        n_days=340, credit_stress=True, rate_hike=False
    )
    tgt_cs, diag_cs = x15.compute_x15_targets(
        cs_stk, cs_vol, cs_etf, cs_irx, cs_vix, cs_sec, mode="X15_APEX"
    )
    assert diag_cs["is_bull"] is True
    assert diag_cs["credit_stress"] is True
    assert sum(tgt_cs.values()) <= x15.MAX_TOTAL + 1e-6


def test_x15_bear_and_rate_hike_defensive_rules():
    """In bear+rate-hike regime, X15 holds zero individual stocks, bans IEF/TLT, and stays <= 0.98."""
    close_stk, vol_stk, etf_close, irx, vix, sector_map = _synthetic_market(
        n_days=340, bear_tail=True, rate_hike=True
    )
    etf_close["GLD"] = np.linspace(150.0, 260.0, len(etf_close))
    etf_close["IEF"] = np.linspace(80.0, 120.0, len(etf_close))
    etf_close["UUP"] = np.linspace(25.0, 32.0, len(etf_close))

    for mode in x15.X15_MODES:
        tgt, diag = x15.compute_x15_targets(
            close_stk, vol_stk, etf_close, irx, vix, sector_map, mode=mode
        )
        assert diag["is_bull"] is False
        assert diag["is_rate_hike"] is True
        assert diag["regime"] == "BEAR_DEFENSIVE"
        assert diag["vol_cap"] == 0.12
        assert not (set(tgt.keys()) & set(close_stk.columns))
        assert "IEF" not in tgt and "TLT" not in tgt
        assert sum(tgt.values()) <= x15.MAX_TOTAL + 1e-6


def test_x15_vol_adaptive_stop_ratio_and_deadband():
    assert abs(x15.vol_adaptive_stop_ratio(0.05, True) - (1.0 - 0.14)) < 1e-12
    assert abs(x15.vol_adaptive_stop_ratio(0.50, True) - (1.0 - 0.28)) < 1e-12
    assert abs(x15.vol_adaptive_stop_ratio(0.05, False) - (1.0 - 0.10)) < 1e-12
    assert abs(x15.vol_adaptive_stop_ratio(0.50, False) - (1.0 - 0.20)) < 1e-12
    assert abs(x15.deadband_for_mode("X15_APEX") - 0.02) < 1e-12
    assert abs(x15.deadband_for_mode("X15_GROWTH") - 0.03) < 1e-12
    assert abs(x15.deadband_for_mode("X15_HAR3") - 0.02) < 1e-12


def test_mom_stop12_5_scan_x15_apex_supersedes_prior_orders_and_preserves_real_files():
    """Isolated end-to-end test: X15_APEX stamps cleanly, expires stale X14 orders, leaves real ledger untouched."""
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
    pd.DataFrame([
        {
            "order_id": "X14_APEX|2026-12-07|UUP|BUY",
            "strategy_id": "X14_APEX",
            "signal_date": "2026-12-07",
            "created_at": "2026-12-10T04:37:20+00:00",
            "eligible_execution_date": "2026-12-08",
            "actual_execution_date": "",
            "ticker": "UUP",
            "side": "BUY",
            "shares": "",
            "target_weight": 0.40,
            "reference_price": 27.9,
            "execution_price": "",
            "execution_status": "PENDING_NEXT_OPEN",
            "status": "PENDING_NEXT_OPEN",
            "reason": "X14_APEX BEAR_DEFENSIVE",
        }
    ]).to_csv(p.pending, index=False)

    rc = m.scan(p)
    assert rc == 0
    m.dash(paths=p)

    meta = json.loads(p.meta.read_text(encoding="utf-8"))
    assert meta["active_strategy_id"] == "X16_THERM"
    assert meta["source_poc"] == "R85_X16_THERM_PW45"

    pend = pd.read_csv(p.pending)
    active_p = pend[pend.status == "PENDING_NEXT_OPEN"]
    assert len(active_p) >= 1
    assert set(active_p.strategy_id.astype(str)) == {"X16_THERM"}
    assert abs(float(active_p.target_weight.sum()) - 0.98) < 1e-5
    old_x14 = pend[pend.order_id == "X14_APEX|2026-12-07|UUP|BUY"]
    assert old_x14.status.iloc[0] == "EXPIRED_INVALID_TIMING"

    dash_data = json.loads(p.dash.read_text(encoding="utf-8"))
    assert dash_data["strategy"]["id"] == "X16_THERM"
    assert dash_data["strategy"]["model_id"] == "deepseek-flash"
    assert dash_data["strategy"]["auto_fallback"] is False

    after = {str(f): hashlib.sha256(f.read_bytes()).hexdigest() for f in real_files}
    assert before == after


def test_registry_and_strategy_lab_register_x15_family_and_benchmarks():
    reg = json.loads((ROOT / "strategy_registry.json").read_text(encoding="utf-8"))
    assert reg["active_strategy_id"] == "X16_THERM"
    assert reg["model_id"] == "deepseek-flash"
    assert reg["auto_fallback"] is False

    ids = {s["id"]: s for s in reg["strategy_archive"]}
    required = [
        "X16_THERM", "X15_APEX", "X15_GROWTH",
        "X14_APEX", "X14_GROWTH", "X14_PIT",
        "X12_GROWTH", "X12_APEX", "X12_PIT",
        "X11_APEX", "X11_PIT", "X11_DEF", "X11_ACT80",
        "X7_TRIN_ME",
    ]
    for sid in required:
        assert sid in ids, f"{sid} missing from strategy_registry.json"

    assert ids["X16_THERM"]["status"] == "ACTIVE_PAPER_STRATEGY"
    assert ids["X15_APEX"]["status"] == "CHALLENGER"
    assert ids["X15_GROWTH"]["status"] == "CHALLENGER"
    assert ids["X14_APEX"]["status"] == "CHALLENGER"
    assert abs(ids["X15_APEX"]["sharpe_20bps"] - 1.270) < 1e-6
    assert abs(ids["X15_APEX"]["clean_pit_sharpe"] - 1.067) < 1e-6
    assert abs(ids["X15_GROWTH"]["sharpe_20bps"] - 1.245) < 1e-6
    assert abs(ids["X15_GROWTH"]["clean_pit_sharpe"] - 1.025) < 1e-6
    assert ids["X7_TRIN_ME"]["status"] == "BASELINE"

    lab_html = (ROOT / "strategy_lab.html").read_text(encoding="utf-8")
    for sid in required:
        assert sid in lab_html, f"{sid} missing from strategy_lab.html"


def test_mark_x15_3day_bear_purge_guard():
    """X15_APEX requires 3 consecutive bear sessions before Bear-Purge and exempts ETFs."""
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
    meta = json.loads(p.meta.read_text(encoding="utf-8"))
    meta["effective_date"] = "2025-01-01"
    p.meta.write_text(json.dumps(meta), encoding="utf-8")

    pd.DataFrame([
        {"portfolio_id": "US-50000-001", "strategy_id": "X15_APEX", "ticker": "AAA", "shares": 10.0, "entry_price": 100.0, "entry_date": "2025-02-01", "cost_basis": 1000.0, "stop_price": 0.0, "last_price": 100.0, "market_value": 1000.0, "unrealized_pnl": 0.0, "weight_pct": 0.0, "status": "OPEN", "signal_date": "2025-01-31"},
        {"portfolio_id": "US-50000-001", "strategy_id": "X15_APEX", "ticker": "GLD", "shares": 20.0, "entry_price": 210.0, "entry_date": "2025-02-01", "cost_basis": 4200.0, "stop_price": 0.0, "last_price": 210.0, "market_value": 4200.0, "unrealized_pnl": 0.0, "weight_pct": 0.0, "status": "OPEN", "signal_date": "2025-01-31"},
    ]).to_csv(p.pos, index=False)

    m.mark(p, now=datetime(2025, 11, 20, 21, 0, tzinfo=timezone.utc))
    pend = pd.read_csv(p.pending)
    sells = pend[pend.side == "SELL"]
    assert list(sells.ticker) == ["AAA"]
    assert sells.strategy_id.iloc[0] == "X16_THERM"
    assert "bear-purge" in str(sells.reason.iloc[0]).lower()


def test_quant_factor_price_covers_full_sp500_universe():
    """Verify quant_factor_price pulls all sp500_constituents.csv stocks (not just legacy snapshot) and live CSV has >=495 S&P 500 stocks."""
    import quant_factor_price as qfp

    sp500 = set(qfp.get_sp500_universe_tickers(str(ROOT / "sp500_constituents.csv")))
    assert len(sp500) >= 500
    assert {"FIX", "EME", "FDX", "AZO", "EQIX"}.issubset(sp500)

    df = pd.read_csv(ROOT / "quant_factor_price_history.csv", usecols=["Date", "Ticker"])
    latest = df["Date"].max()
    latest_tks = set(df[df["Date"] == latest]["Ticker"].astype(str))
    covered = sp500 & latest_tks
    assert len(covered) >= 495, f"Expected >=495 S&P 500 tickers on {latest}, got {len(covered)}"


def test_execute_processes_sells_before_buys_and_delta_rebalances():
    """Verify SELL exits free cash BEFORE new BUYs fill, and held positions delta-rebalance cleanly."""
    base = ROOT / ".pytest_tmp"
    base.mkdir(exist_ok=True)
    d = Path(tempfile.mkdtemp(dir=base))
    dates = pd.bdate_range("2025-01-02", periods=10)
    rows = []
    for dt in dates:
        for tk, px in [("OLD", 100.0), ("NEW", 50.0), ("HOLD", 100.0)]:
            rows.append({"Date": dt.date().isoformat(), "Ticker": tk, "Open": px, "High": px, "Low": px, "Close": px, "Volume": 1000})
    pf = d / "prices.csv"
    pd.DataFrame(rows).to_csv(pf, index=False)

    p = m.AccountPaths(
        d / "meta.json", d / "pos.csv", d / "txn.csv", d / "pending.csv",
        d / "hist.csv", d / "dash.json", d / "reg.json", pf, ROOT / "sp500_constituents.csv",
    )
    m.init_account(p)
    meta = json.loads(p.meta.read_text(encoding="utf-8"))
    meta.update({"effective_date": "2025-01-01", "cash": 1000.0, "equity": 50000.0})
    p.meta.write_text(json.dumps(meta), encoding="utf-8")

    # Portfolio is 98% invested: OLD ($30k) + HOLD ($19k) + $1k cash
    pd.DataFrame([
        {"portfolio_id": "US-50000-001", "strategy_id": "X15_APEX", "ticker": "OLD", "shares": 300.0, "entry_price": 100.0, "entry_date": "2025-01-02", "cost_basis": 30000.0, "stop_price": 0.0, "last_price": 100.0, "market_value": 30000.0, "unrealized_pnl": 0.0, "weight_pct": 60.0, "status": "OPEN", "signal_date": "2025-01-02"},
        {"portfolio_id": "US-50000-001", "strategy_id": "X15_APEX", "ticker": "HOLD", "shares": 190.0, "entry_price": 100.0, "entry_date": "2025-01-02", "cost_basis": 19000.0, "stop_price": 0.0, "last_price": 100.0, "market_value": 19000.0, "unrealized_pnl": 0.0, "weight_pct": 38.0, "status": "OPEN", "signal_date": "2025-01-02"},
    ]).to_csv(p.pos, index=False)

    # Deliberately place BUY orders BEFORE the SELL order in CSV row order!
    pd.DataFrame([
        {"order_id": "X15_APEX|2025-01-06|NEW|BUY", "strategy_id": "X15_APEX", "signal_date": "2025-01-06", "created_at": "2025-01-06T22:00:00+00:00", "eligible_execution_date": "2025-01-07", "actual_execution_date": "", "ticker": "NEW", "side": "BUY", "shares": "", "target_weight": 0.50, "reference_price": 50.0, "execution_price": "", "execution_status": "PENDING_NEXT_OPEN", "status": "PENDING_NEXT_OPEN", "reason": "rebalance"},
        {"order_id": "X15_APEX|2025-01-06|HOLD|BUY", "strategy_id": "X15_APEX", "signal_date": "2025-01-06", "created_at": "2025-01-06T22:00:00+00:00", "eligible_execution_date": "2025-01-07", "actual_execution_date": "", "ticker": "HOLD", "side": "BUY", "shares": "", "target_weight": 0.20, "reference_price": 100.0, "execution_price": "", "execution_status": "PENDING_NEXT_OPEN", "status": "PENDING_NEXT_OPEN", "reason": "rebalance trim"},
        {"order_id": "X15_APEX|2025-01-06|OLD|SELL", "strategy_id": "X15_APEX", "signal_date": "2025-01-06", "created_at": "2025-01-06T22:00:00+00:00", "eligible_execution_date": "2025-01-07", "actual_execution_date": "", "ticker": "OLD", "side": "SELL", "shares": 300.0, "target_weight": 0.0, "reference_price": 100.0, "execution_price": "", "execution_status": "PENDING_NEXT_OPEN", "status": "PENDING_NEXT_OPEN", "reason": "rebalance exit"},
    ]).to_csv(p.pending, index=False)

    assert m.execute(p) == 0
    pos = pd.read_csv(p.pos)
    pos_map = dict(zip(pos.ticker, pos.market_value))
    assert "OLD" not in pos_map, "OLD should have been sold first"
    assert abs(pos_map["NEW"] - 25000.0) < 200.0, f"NEW should fill ~50% ($25k), got {pos_map.get('NEW')}"
    assert abs(pos_map["HOLD"] - 10000.0) < 200.0, f"HOLD should delta-trim to ~20% ($10k), got {pos_map.get('HOLD')}"


def test_scan_x15_mid_month_skips_stale_prior_month_orders():
    """Once account has open positions, mid-month scan() must NOT emit stale prior-month-end orders."""
    base = ROOT / ".pytest_tmp"
    base.mkdir(exist_ok=True)
    d = Path(tempfile.mkdtemp(dir=base))
    p = m.AccountPaths(
        d / "meta.json", d / "pos.csv", d / "txn.csv", d / "pending.csv",
        d / "hist.csv", d / "dash.json", d / "reg.json",
        ROOT / "quant_factor_price_history.csv", ROOT / "sp500_constituents.csv",
    )
    m.init_account(p)
    pd.DataFrame([
        {"portfolio_id": "US-50000-001", "strategy_id": "X15_APEX", "ticker": "UUP", "shares": 1000.0, "entry_price": 29.9, "entry_date": "2026-12-09", "cost_basis": 29900.0, "stop_price": 0.0, "last_price": 29.9, "market_value": 29900.0, "unrealized_pnl": 0.0, "weight_pct": 60.0, "status": "OPEN", "signal_date": "2026-12-09"},
    ]).to_csv(p.pos, index=False)

    assert m.scan(p) == 0
    pend = pd.read_csv(p.pending)
    assert len(pend) == 0, f"Mid-month scan should not emit stale Nov-30 orders; got {len(pend)}"


def test_paper_trading_workflow_runs_x15_eod_pipeline():
    """Verify scheduled EOD paper-trading.yml executes, marks, scans, exports, and shadow-races X15_APEX."""
    wf = (ROOT / ".github" / "workflows" / "paper-trading.yml").read_text(encoding="utf-8")
    assert "python quant_factor_price.py" in wf
    assert "python mom_stop12_5.py --mode execute" in wf
    assert "python mom_stop12_5.py --mode mark" in wf
    assert "python mom_stop12_5.py --mode scan" in wf
    assert "python mom_stop12_5.py --mode dashboard" in wf
    assert "python shadow_race.py" in wf
    assert "mom_stop12_5_pending_orders.csv" in wf
    assert "dashboard/data/x11_shadow_race.json" in wf


def test_review_workflow_self_sufficient_for_x15_external_trigger():
    """Verify external-triggered review.yml refreshes prices before execute and persists X15 even if legacy skips."""
    wf = (ROOT / ".github" / "workflows" / "review.yml").read_text(encoding="utf-8")
    assert wf.index("python quant_factor_price.py") < wf.index("python mom_stop12_5.py --mode execute")
    assert "python mom_stop12_5.py --mode mark" in wf
    assert "python shadow_race.py" in wf
    assert "python broker_executor.py --broker alpaca_paper --sync-only" in wf
    assert 'if: "!cancelled()"' in wf
    assert "CLAWSOCKET_API_KEY" in wf and "skipped" in wf
    assert "提交 X15_APEX 独立账本" in wf


def test_x15_lev14_margin_research_benchmark_isolated_from_live_production():
    """Verify X15_LEV14 (C5 1.4x Margin Research) is registered ONLY for read-only Shadow Race, never live 1.0x US-50000-001."""
    import shadow_race as sr

    # Hard production isolation: live engine must never accept or execute X15_LEV14
    assert "X15_LEV14" not in m.X15_STRATEGY_IDS
    assert "X15_LEV14" not in x15.X15_MODES

    reg = json.loads((ROOT / "strategy_registry.json").read_text(encoding="utf-8"))
    assert reg["active_strategy_id"] == "X16_THERM"
    ids = {s["id"]: s for s in reg["strategy_archive"]}
    assert "X15_LEV14" in ids
    assert ids["X15_LEV14"]["status"] == "RESEARCH_MARGIN"
    assert abs(ids["X15_LEV14"]["sharpe_20bps"] - 1.263) < 1e-6

    race_ids = [sid for sid, _, _ in sr.RACE_STRATEGIES]
    assert "X15_LEV14" in race_ids
    assert race_ids[0] == "X16_THERM"

    # Vol-targeted scaling math: 1.4x when calm (pv20 <= 0.11), throttles down toward 1.0x when vol spikes, never borrows for SHY
    base = {"AAPL": 0.50, "GLD": 0.20, "SHY": 0.28}
    w_calm, sc_calm = sr._scale_x15_margin_14x(base, pv20=0.09)
    assert abs(sc_calm - 1.40) < 1e-9
    assert abs(w_calm["AAPL"] - 0.70) < 1e-9
    assert abs(w_calm["GLD"] - 0.28) < 1e-9
    assert "SHY" not in w_calm  # 0.70 + 0.28 == 0.98 == MAX_TOTAL, no margin borrowed for SHY

    w_hi, sc_hi = sr._scale_x15_margin_14x({"AAPL": 0.60, "GLD": 0.38}, pv20=0.20)
    assert abs(sc_hi - 1.00) < 1e-9
    assert abs(sum(w_hi.values()) - 0.98) < 1e-9

    lab_html = (ROOT / "strategy_lab.html").read_text(encoding="utf-8")
    assert "X15_LEV14" in lab_html
    assert "RESEARCH_MARGIN" in lab_html


def test_x16_shield_shadow_challenger_isolated_and_breadth_logic_verified():
    """Verify X16_SHIELD (R80 Breadth Shield + Bull Mid-Month Leader Replacement) is shadow-only and causal."""
    import shadow_race as sr

    # Hard production isolation: live engine must never execute X16_SHIELD automatically
    assert "X16_SHIELD" not in m.X15_STRATEGY_IDS
    assert "X16_SHIELD" not in x15.X15_MODES
    assert "X16_SHIELD" in x15.SHADOW_ONLY_MODES

    reg = json.loads((ROOT / "strategy_registry.json").read_text(encoding="utf-8"))
    assert reg["active_strategy_id"] == "X16_THERM"
    ids = {s["id"]: s for s in reg["strategy_archive"]}
    assert "X16_SHIELD" in ids
    assert ids["X16_SHIELD"]["status"] == "SHADOW_CHALLENGER"
    assert abs(ids["X16_SHIELD"]["sharpe_20bps"] - 1.255) < 1e-6

    race_ids = [sid for sid, _, _ in sr.RACE_STRATEGIES]
    assert "X16_SHIELD" in race_ids
    assert race_ids[0] == "X16_THERM"

    # Synthetic breadth_shield_state check: breadth50 < 32% AND LQD/IEF < SMA100 -> fires=True
    dates = pd.bdate_range("2025-01-02", periods=110)
    stk_down = pd.DataFrame({f"S{i}": np.linspace(100.0, 80.0, 110) for i in range(60)}, index=dates)
    etf_weak = pd.DataFrame({"LQD": np.linspace(110.0, 95.0, 110), "IEF": np.full(110, 100.0)}, index=dates)
    fires, b50, cred_ok = x15.breadth_shield_state(stk_down, etf_weak)
    assert fires is True and b50 < 0.32 and cred_ok is False

    # Healthy credit -> does NOT fire even if breadth dips
    etf_strong = pd.DataFrame({"LQD": np.linspace(100.0, 115.0, 110), "IEF": np.full(110, 100.0)}, index=dates)
    fires2, _, cred_ok2 = x15.breadth_shield_state(stk_down, etf_strong)
    assert fires2 is False and cred_ok2 is True

    lab_html = (ROOT / "strategy_lab.html").read_text(encoding="utf-8")
    assert "X16_SHIELD" in lab_html


def test_x16_therm_5factor_bidirectional_thermometer_isolated_and_causal():
    """Verify X16_THERM (R85 5-Factor Bidirectional Thermometer + PW-Corr45) is active live champion and causal."""
    import shadow_race as sr

    assert "X16_THERM" in m.X15_STRATEGY_IDS
    assert "X16_THERM" in x15.X15_MODES
    assert "X16_THERM" not in x15.SHADOW_ONLY_MODES

    reg = json.loads((ROOT / "strategy_registry.json").read_text(encoding="utf-8"))
    assert reg["active_strategy_id"] == "X16_THERM"
    ids = {s["id"]: s for s in reg["strategy_archive"]}
    assert "X16_THERM" in ids
    assert ids["X16_THERM"]["status"] == "ACTIVE_PAPER_STRATEGY"
    assert abs(ids["X16_THERM"]["sharpe_20bps"] - 1.270) < 1e-6

    race_ids = [sid for sid, _, _ in sr.RACE_STRATEGIES]
    assert "X16_THERM" in race_ids
    assert race_ids[0] == "X16_THERM"

    dates = pd.bdate_range("2025-01-02", periods=90)
    # Calm broad bull -> low risk score (< 0.30)
    stk_up = pd.DataFrame({f"S{i}": np.linspace(80.0, 115.0, 90) for i in range(60)}, index=dates)
    etf_calm = pd.DataFrame({
        "LQD": np.linspace(100.0, 108.0, 90), "IEF": np.full(90, 100.0),
        "DBC": np.linspace(100.0, 112.0, 90), "GLD": np.full(90, 100.0),
        "XLU": np.full(90, 100.0), "XLP": np.full(90, 100.0), "XLV": np.full(90, 100.0),
        "XLY": np.linspace(100.0, 115.0, 90), "XLK": np.linspace(100.0, 115.0, 90), "XLI": np.linspace(100.0, 115.0, 90),
    }, index=dates)
    vix_calm = pd.Series(np.linspace(18.0, 13.5, 90), index=dates)
    r_calm, _ = x15.compute_regime_thermometer_5f(stk_up, etf_calm, vix_calm)
    assert 0.0 <= r_calm < 0.30, f"Expected calm risk_5f < 0.30, got {r_calm}"

    # Eroding top stress -> high risk score (> 0.70)
    stk_dn = pd.DataFrame({f"S{i}": np.linspace(115.0, 80.0, 90) for i in range(60)}, index=dates)
    etf_stress = pd.DataFrame({
        "LQD": np.linspace(108.0, 96.0, 90), "IEF": np.full(90, 100.0),
        "DBC": np.linspace(112.0, 92.0, 90), "GLD": np.full(90, 100.0),
        "XLU": np.linspace(100.0, 115.0, 90), "XLP": np.linspace(100.0, 115.0, 90), "XLV": np.linspace(100.0, 115.0, 90),
        "XLY": np.full(90, 100.0), "XLK": np.full(90, 100.0), "XLI": np.full(90, 100.0),
    }, index=dates)
    vix_stress = pd.Series(np.linspace(15.0, 28.0, 90), index=dates)
    r_stress, _ = x15.compute_regime_thermometer_5f(stk_dn, etf_stress, vix_stress)
    assert r_stress > 0.70, f"Expected stressed risk_5f > 0.70, got {r_stress}"

    # Pollet-Wilson Implied Correlation: lockstep stocks -> >0.80, independent random stocks -> <0.20
    rng = np.random.default_rng(42)
    spy_r = rng.normal(0.0, 0.015, size=50)
    spy_px = pd.DataFrame({"SPY": 100.0 * np.cumprod(1.0 + spy_r)}, index=dates[:50])
    stk_lock = pd.DataFrame({f"S{i}": 100.0 * np.cumprod(1.0 + spy_r) for i in range(40)}, index=dates[:50])
    assert x15.compute_implied_stock_correlation(stk_lock, spy_px) > 0.80
    stk_indep = pd.DataFrame({f"S{i}": 100.0 * np.cumprod(1.0 + rng.normal(0.0, 0.02, size=50)) for i in range(40)}, index=dates[:50])
    spy_indep = pd.DataFrame({"SPY": stk_indep.mean(axis=1)}, index=dates[:50])
    assert x15.compute_implied_stock_correlation(stk_indep, spy_indep) < 0.15
    assert "X16_THERM" in (ROOT / "strategy_lab.html").read_text(encoding="utf-8")


def test_homepage_thermometer_reconcile_and_review_guard_contracts():
    """Verify thermometer export, CSV-vs-Alpaca reconcile UI hooks, and review.yml missing-key graceful skip."""
    dash = json.loads((ROOT / "dashboard" / "data" / "mom_stop12_5.json").read_text(encoding="utf-8"))
    th = dash.get("signals", {}).get("thermometer")
    assert isinstance(th, dict)
    assert 0.0 <= float(th["score_100"]) <= 100.0
    assert 0.0 <= float(th["implied_corr_10d"]) <= 1.0
    assert th["gear"] in {"CALM_BULL_OFFENSE", "BALANCED_BULL", "TOP_WARNING", "BEAR_DEFENSIVE"}

    idx_html = (ROOT / "index.html").read_text(encoding="utf-8")
    mom_js = (ROOT / "dashboard" / "mom_stop12_5.js").read_text(encoding="utf-8")
    assert 'id="momThermometerBox"' in idx_html
    assert "momThermometerBox" in mom_js
    assert "brokerReconcileBar" in mom_js
    assert "__renderBrokerReconcile" in mom_js

    rev_yml = (ROOT / ".github" / "workflows" / "review.yml").read_text(encoding="utf-8")
    assert "CLAWSOCKET_API_KEY" in rev_yml
    assert "exit 0" in rev_yml


def test_x16_therm_ibit5_shadow_only_and_x15_invariance():
    """Verify X16_THERM_IBIT5 is strictly shadow-only, IBIT is isolated from X15_APEX, and trend gate is exact."""
    import quant_factor_price as qfp
    import shadow_race as sr

    assert "IBIT" in qfp.MACRO_ETFS
    assert "IBIT" not in m.X11_ETF_SET
    assert "X16_THERM_IBIT5" not in m.X15_STRATEGY_IDS
    assert "X16_THERM_IBIT5" not in x15.X15_MODES
    assert "X16_THERM_IBIT5" in x15.SHADOW_ONLY_MODES

    reg = json.loads((ROOT / "strategy_registry.json").read_text(encoding="utf-8"))
    assert reg["active_strategy_id"] == "X16_THERM"
    ids = {s["id"]: s for s in reg["strategy_archive"]}
    assert ids["X16_THERM_IBIT5"]["status"] == "SHADOW_CHALLENGER"
    assert "X16_THERM_IBIT5" in [sid for sid, _, _ in sr.RACE_STRATEGIES]
    assert "X16_THERM_IBIT5" in (ROOT / "strategy_lab.html").read_text(encoding="utf-8")

    base = {"UUP": 0.68, "SHY": 0.30}
    dates = pd.bdate_range("2025-01-02", periods=120)
    # Uptrend IBIT (> SMA100 & r63 > 0) -> exact 5% IBIT, core scaled pro-rata, total weight preserved (0.98)
    up_ibit = pd.Series(np.linspace(40.0, 75.0, 120), index=dates)
    tgt_on, d_on = x15.apply_ibit_trend_satellite(base, up_ibit, weight=0.05)
    assert d_on["ibit_gate_on"] is True
    assert abs(tgt_on["IBIT"] - 0.05) < 1e-9
    assert abs(sum(tgt_on.values()) - 0.98) < 1e-9

    # Downtrend IBIT -> 0% IBIT, base 100% untouched
    dn_ibit = pd.Series(np.linspace(75.0, 40.0, 120), index=dates)
    tgt_off, d_off = x15.apply_ibit_trend_satellite(base, dn_ibit, weight=0.05)
    assert d_off["ibit_gate_on"] is False
    assert "IBIT" not in tgt_off and tgt_off == base

    # Short history (<100 bars) -> safely 0%
    short_ibit = pd.Series(np.linspace(40.0, 60.0, 50), index=dates[:50])
    tgt_s, d_s = x15.apply_ibit_trend_satellite(base, short_ibit, weight=0.05)
    assert d_s["ibit_gate_on"] is False and tgt_s == base








