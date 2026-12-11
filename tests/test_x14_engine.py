"""Unit tests for x14_engine.py and X14_GROWTH/X14_APEX/X14_PIT integration in mom_stop12_5.py."""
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
import x14_engine as x14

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
    rng = np.random.default_rng(140)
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
            # Inject catalyst volume surge for PEAD_SUV exercise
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
        # Keep SPY above SMA200 (bull) while dipping modestly below SMA50
        spy = np.linspace(380.0, 520.0, n_days)
        spy[-15:] = np.linspace(518.0, 492.0, 15)
    etf_data["SPY"] = spy

    tlt = 100.0 * np.exp(np.cumsum(rng.normal(-0.0006 if rate_hike else 0.0003, 0.007, size=n_days)))
    if rate_hike:
        tlt[-60:] = tlt[-61] * np.linspace(0.99, 0.85, 60)
    elif idle_cta_shy:
        # Make all CTA assets trend downward so CTA_V3 allocates heavily to SHY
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


def test_x14_causality_no_lookahead_all_modes():
    """Corrupting all future prices/volumes/ETFs/IRX/VIX after t_cut must produce bit-identical X14 targets."""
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

    for mode in x14.X14_MODES:
        tgt_a, diag_a = x14.compute_x14_targets(
            close_stk.iloc[:t_cut],
            vol_stk.iloc[:t_cut],
            etf_close.iloc[:t_cut],
            irx.iloc[:t_cut],
            vix.iloc[:t_cut],
            sector_map,
            mode=mode,
        )
        tgt_b, diag_b = x14.compute_x14_targets(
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


def test_x14_caps_zero_leverage_and_no_nan():
    """Verify sum(weights) <= 0.98, single stock <= 10%, GICS sector <= 25%, and zero NaNs across all X14 modes."""
    scenarios = [
        dict(low_vix=False, credit_stress=False, idle_cta_shy=False),
        dict(low_vix=True, credit_stress=False, idle_cta_shy=True),
        dict(low_vix=False, credit_stress=True, idle_cta_shy=False),
    ]
    for sc in scenarios:
        close_stk, vol_stk, etf_close, irx, vix, sector_map = _synthetic_market(n_days=340, **sc)
        stock_set = set(close_stk.columns)
        for mode in x14.X14_MODES:
            for pv in (None, 0.10, 0.24):
                tgt, diag = x14.compute_x14_targets(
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
                assert sum(tgt.values()) <= x14.MAX_TOTAL + 1e-6
                sec_totals = {}
                for k, v in tgt.items():
                    if k in stock_set:
                        assert v <= x14.MAX_SINGLE_STOCK + 1e-6, f"stock cap violated {k}={v}"
                        sec = sector_map[k]
                        sec_totals[sec] = sec_totals.get(sec, 0.0) + v
                for sec, sw in sec_totals.items():
                    assert sw <= x14.MAX_SECTOR + 1e-6, f"sector cap violated {sec}={sw}"


def test_x14_calm_bull_shy_recycle_and_credit_guard():
    """Verify calm-bull SHY recycling to BAB_MV (only when not hike & VIX<19.5) and credit stress guard."""
    close_stk, vol_stk, etf_close, irx, vix, sector_map = _synthetic_market(
        n_days=340, low_vix=True, idle_cta_shy=True, rate_hike=False
    )
    tgt_calm, diag_calm = x14.compute_x14_targets(
        close_stk, vol_stk, etf_close, irx, vix, sector_map, mode="X14_GROWTH"
    )
    assert diag_calm["is_bull"] is True
    assert diag_calm["is_rate_hike"] is False
    assert diag_calm["shy_recycled_to_bab"] is True
    assert sum(tgt_calm.values()) <= x14.MAX_TOTAL + 1e-6

    # High VIX disables calm-bull SHY recycling
    vix_hi = pd.Series(np.full(len(vix), 24.0), index=vix.index)
    _, diag_hi = x14.compute_x14_targets(
        close_stk, vol_stk, etf_close, irx, vix_hi, sector_map, mode="X14_GROWTH"
    )
    assert diag_hi["shy_recycled_to_bab"] is False

    # Credit stress triggers when SPY < SMA50 and LQD/IEF 63d < -1.5%
    cs_stk, cs_vol, cs_etf, cs_irx, cs_vix, cs_sec = _synthetic_market(
        n_days=340, credit_stress=True, rate_hike=False
    )
    tgt_cs, diag_cs = x14.compute_x14_targets(
        cs_stk, cs_vol, cs_etf, cs_irx, cs_vix, cs_sec, mode="X14_GROWTH"
    )
    assert diag_cs["is_bull"] is True
    assert diag_cs["credit_stress"] is True
    assert sum(tgt_cs.values()) <= x14.MAX_TOTAL + 1e-6


def test_x14_bear_and_rate_hike_defensive_rules():
    """In bear+rate-hike regime, X14 holds zero individual stocks, bans IEF/TLT, and stays <= 0.98."""
    close_stk, vol_stk, etf_close, irx, vix, sector_map = _synthetic_market(
        n_days=340, bear_tail=True, rate_hike=True
    )
    etf_close["GLD"] = np.linspace(150.0, 260.0, len(etf_close))
    etf_close["IEF"] = np.linspace(80.0, 120.0, len(etf_close))
    etf_close["UUP"] = np.linspace(25.0, 32.0, len(etf_close))

    for mode in x14.X14_MODES:
        tgt, diag = x14.compute_x14_targets(
            close_stk, vol_stk, etf_close, irx, vix, sector_map, mode=mode
        )
        assert diag["is_bull"] is False
        assert diag["is_rate_hike"] is True
        assert diag["regime"] == "BEAR_DEFENSIVE"
        assert diag["vol_cap"] == 0.12
        assert not (set(tgt.keys()) & set(close_stk.columns))
        assert "IEF" not in tgt and "TLT" not in tgt
        assert sum(tgt.values()) <= x14.MAX_TOTAL + 1e-6


def test_x14_vol_adaptive_stop_ratio_and_deadband():
    assert abs(x14.vol_adaptive_stop_ratio(0.05, True) - (1.0 - 0.14)) < 1e-12
    assert abs(x14.vol_adaptive_stop_ratio(0.50, True) - (1.0 - 0.28)) < 1e-12
    assert abs(x14.vol_adaptive_stop_ratio(0.05, False) - (1.0 - 0.10)) < 1e-12
    assert abs(x14.vol_adaptive_stop_ratio(0.50, False) - (1.0 - 0.20)) < 1e-12
    assert abs(x14.deadband_for_mode("X14_GROWTH") - 0.03) < 1e-12
    assert abs(x14.deadband_for_mode("X14_APEX") - 0.02) < 1e-12
    assert abs(x14.deadband_for_mode("X14_PIT") - 0.03) < 1e-12


def test_mom_stop12_5_scan_x14_apex_supersedes_prior_orders_and_preserves_real_files():
    """Isolated end-to-end test: X14_APEX stamps cleanly, expires stale X12 orders, leaves real ledger untouched."""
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
    # Force X14_APEX in isolated registry so this test specifically exercises X14_APEX rollback path
    reg_iso = json.loads(p.reg.read_text(encoding="utf-8"))
    reg_iso["active_strategy_id"] = "X14_APEX"
    p.reg.write_text(json.dumps(reg_iso), encoding="utf-8")
    # Inject stale prior-strategy X12 pending BUY order from earlier signal date to verify zero double-buy
    pd.DataFrame([
        {
            "order_id": "X12_GROWTH|2026-12-07|UUP|BUY",
            "strategy_id": "X12_GROWTH",
            "signal_date": "2026-12-07",
            "created_at": "2026-12-09T04:37:20+00:00",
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
            "reason": "X12_GROWTH BEAR_DEFENSIVE",
        }
    ]).to_csv(p.pending, index=False)

    rc = m.scan(p)
    assert rc == 0
    m.dash(paths=p)

    meta = json.loads(p.meta.read_text(encoding="utf-8"))
    assert meta["active_strategy_id"] == "X14_APEX"
    assert meta["source_poc"] == "R63_JOINT_MV_GRW"

    pend = pd.read_csv(p.pending)
    active_p = pend[pend.status == "PENDING_NEXT_OPEN"]
    assert len(active_p) >= 1
    assert set(active_p.strategy_id.astype(str)) == {"X14_APEX"}
    assert abs(float(active_p.target_weight.sum()) - 0.98) < 1e-5
    old_x12 = pend[pend.order_id == "X12_GROWTH|2026-12-07|UUP|BUY"]
    assert old_x12.status.iloc[0] == "EXPIRED_INVALID_TIMING"

    dash_data = json.loads(p.dash.read_text(encoding="utf-8"))
    assert dash_data["strategy"]["id"] == "X14_APEX"
    assert dash_data["strategy"]["model_id"] == "deepseek-flash"
    assert dash_data["strategy"]["auto_fallback"] is False

    after = {str(f): hashlib.sha256(f.read_bytes()).hexdigest() for f in real_files}
    assert before == after


def test_registry_and_strategy_lab_register_x14_family_and_benchmarks():
    reg = json.loads((ROOT / "strategy_registry.json").read_text(encoding="utf-8"))
    assert reg["active_strategy_id"] in ("X16_THERM", "X15_APEX", "X15_GROWTH", "X14_APEX", "X14_GROWTH")
    assert reg["model_id"] == "deepseek-flash"
    assert reg["auto_fallback"] is False

    ids = {s["id"]: s for s in reg["strategy_archive"]}
    required = [
        "X14_APEX", "X14_GROWTH", "X14_PIT",
        "X12_GROWTH", "X12_APEX", "X12_PIT",
        "X11_APEX", "X11_PIT", "X11_DEF", "X11_ACT80",
        "X7_TRIN_ME",
    ]
    for sid in required:
        assert sid in ids, f"{sid} missing from strategy_registry.json"

    assert ids["X14_APEX"]["status"] in ("ACTIVE_PAPER_STRATEGY", "CHALLENGER")
    assert ids["X14_GROWTH"]["status"] in ("ACTIVE_PAPER_STRATEGY", "CHALLENGER")
    assert abs(ids["X14_GROWTH"]["sharpe_20bps"] - 1.201) < 1e-6
    assert abs(ids["X14_GROWTH"]["clean_pit_sharpe"] - 1.023) < 1e-6
    assert abs(ids["X14_APEX"]["sharpe_20bps"] - 1.239) < 1e-6
    assert abs(ids["X14_APEX"]["clean_pit_sharpe"] - 1.058) < 1e-6
    assert abs(ids["X14_PIT"]["sharpe_20bps"] - 1.218) < 1e-6
    assert abs(ids["X14_PIT"]["clean_pit_sharpe"] - 1.118) < 1e-6
    assert ids["X7_TRIN_ME"]["status"] == "BASELINE"

    lab_html = (ROOT / "strategy_lab.html").read_text(encoding="utf-8")
    for sid in required:
        assert sid in lab_html, f"{sid} missing from strategy_lab.html"


def test_mark_x14_3day_bear_purge_guard():
    """X14_GROWTH requires 3 consecutive bear sessions before Bear-Purge and exempts ETFs."""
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
    # Force X14_APEX in isolated registry so this test specifically exercises X14_APEX rollback path
    reg_iso = json.loads(p.reg.read_text(encoding="utf-8"))
    reg_iso["active_strategy_id"] = "X14_APEX"
    p.reg.write_text(json.dumps(reg_iso), encoding="utf-8")
    meta = json.loads(p.meta.read_text(encoding="utf-8"))
    meta["effective_date"] = "2025-01-01"
    p.meta.write_text(json.dumps(meta), encoding="utf-8")

    pd.DataFrame([
        {"portfolio_id": "US-50000-001", "strategy_id": "X14_APEX", "ticker": "AAA", "shares": 10.0, "entry_price": 100.0, "entry_date": "2025-02-01", "cost_basis": 1000.0, "stop_price": 0.0, "last_price": 100.0, "market_value": 1000.0, "unrealized_pnl": 0.0, "weight_pct": 0.0, "status": "OPEN", "signal_date": "2025-01-31"},
        {"portfolio_id": "US-50000-001", "strategy_id": "X14_APEX", "ticker": "GLD", "shares": 20.0, "entry_price": 210.0, "entry_date": "2025-02-01", "cost_basis": 4200.0, "stop_price": 0.0, "last_price": 210.0, "market_value": 4200.0, "unrealized_pnl": 0.0, "weight_pct": 0.0, "status": "OPEN", "signal_date": "2025-01-31"},
    ]).to_csv(p.pos, index=False)

    m.mark(p, now=datetime(2025, 11, 20, 21, 0, tzinfo=timezone.utc))
    pend = pd.read_csv(p.pending)
    sells = pend[pend.side == "SELL"]
    assert list(sells.ticker) == ["AAA"]
    assert sells.strategy_id.iloc[0] == "X14_APEX"
    assert "bear-purge" in str(sells.reason.iloc[0]).lower()


def test_quant_factor_price_covers_x14_universe_and_volume():
    """Verify X14 uses 100% existing MACRO_ETFS (including ^VIX, LQD, IEF, ^IRX) and Volume is present."""
    import quant_factor_price as qfp

    macro = set(qfp.MACRO_ETFS)
    required = {
        "SPY", "GLD", "SLV", "TLT", "IEF", "TIP", "UUP", "DBC", "SHY", "LQD",
        "XLK", "XLV", "XLF", "XLE", "XLI", "XLP", "XLU", "XLY", "XLB", "VNQ",
        "^IRX", "^VIX",
    }
    missing = required - macro
    assert not missing, f"Missing X14 tickers from MACRO_ETFS: {sorted(missing)}"

    df = m.load_prices()
    assert "Volume" in df.columns
    assert float(df["Volume"].notna().mean()) > 0.99
