"""Unit tests for Phase 2.1 DataProvider abstraction layer & strict publication-lag alignment."""
from __future__ import annotations

import tempfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from data_providers import (
    FreeLocalYahooFredProvider,
    NorgateDataProvider,
    apply_publication_lag,
    get_data_provider,
)

ROOT = Path(__file__).resolve().parents[1]


def _mk_tmp() -> Path:
    base = ROOT / ".pytest_tmp"
    base.mkdir(exist_ok=True)
    return Path(tempfile.mkdtemp(dir=base))


def test_free_provider_reads_prices_pit_constituents_and_local_fred():
    d = _mk_tmp()
    p_csv = d / "prices.csv"
    c_csv = d / "constituents.csv"
    fred_dir = d / "fred"
    fred_dir.mkdir()

    pd.DataFrame([
        {"Date": "2020-01-02", "Ticker": "AAPL", "Open": 74.0, "High": 75.0, "Low": 73.5, "Close": 74.8, "Volume": 1000},
        {"Date": "2020-01-03", "Ticker": "AAPL", "Open": 74.5, "High": 75.2, "Low": 74.0, "Close": 74.1, "Volume": 1200},
        {"Date": "2020-01-02", "Ticker": "TSLA", "Open": 85.0, "High": 86.0, "Low": 84.0, "Close": 85.5, "Volume": 900},
    ]).to_csv(p_csv, index=False)

    pd.DataFrame([
        {"Ticker": "AAPL", "Sector": "Information Technology", "Date_Added": "1982-11-30"},
        {"Ticker": "TSLA", "Sector": "Consumer Discretionary", "Date_Added": "2020-12-21"},
    ]).to_csv(c_csv, index=False)

    (fred_dir / "WALCL.csv").write_text(
        "observation_date,WALCL\n2020-01-01,4165597\n2020-01-08,4149257\n",
        encoding="utf-8",
    )

    prov = get_data_provider(
        "free",
        price_csv=p_csv,
        constituents_csv=c_csv,
        fred_cache_dir=fred_dir,
        allow_network=False,
    )
    assert isinstance(prov, FreeLocalYahooFredProvider)
    assert prov.is_free_tier is True
    assert prov.supports_delisted is False

    px = prov.get_price_history(tickers=["AAPL"], start_date="2020-01-02", end_date="2020-01-03")
    assert list(px["Ticker"].unique()) == ["AAPL"]
    assert len(px) == 2

    # PIT constituent check: TSLA added 2020-12-21 MUST NOT appear on 2020-06-01!
    c_before = prov.get_constituents(asof_date="2020-06-01")
    assert list(c_before["Ticker"]) == ["AAPL"]
    c_after = prov.get_constituents(asof_date="2021-01-05")
    assert set(c_after["Ticker"]) == {"AAPL", "TSLA"}

    # Macro series read
    s = prov.get_macro_series("WALCL")
    assert len(s) == 2
    assert float(s.iloc[-1]) == 4149257.0


def test_apply_publication_lag_prevents_lookahead():
    # Wed 2024-01-03 H.4.1 observation is released Thu 2024-01-04 16:30 ET ->
    # with lag_calendar_days=2 (Fri 2024-01-05) & min_trading_days=0, must be NaN on Wed/Thu and observable Fri!
    raw = pd.Series([7000.0], index=pd.to_datetime(["2024-01-03"]))
    t_idx = pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05", "2024-01-08"])
    aligned = apply_publication_lag(raw, t_idx, lag_calendar_days=2, min_trading_days=0)
    assert np.isnan(aligned.loc["2024-01-03"])
    assert np.isnan(aligned.loc["2024-01-04"])
    assert aligned.loc["2024-01-05"] == 7000.0
    assert aligned.loc["2024-01-08"] == 7000.0

    # Daily close series (e.g. HY OAS) with lag_calendar_days=0, min_trading_days=1 -> strict T+1
    daily = pd.Series([3.5, 4.2], index=pd.to_datetime(["2024-01-03", "2024-01-04"]))
    aligned_d = apply_publication_lag(daily, t_idx, lag_calendar_days=0, min_trading_days=1)
    assert np.isnan(aligned_d.loc["2024-01-03"])
    assert aligned_d.loc["2024-01-04"] == 3.5
    assert aligned_d.loc["2024-01-05"] == 4.2


def test_norgate_provider_stub_contract():
    ng = get_data_provider("norgate")
    assert isinstance(ng, NorgateDataProvider)
    assert ng.supports_delisted is True
    assert ng.is_free_tier is False
    if not ng.is_available():
        with pytest.raises(RuntimeError, match="FreeLocalYahooFredProvider"):
            ng.get_price_history(["SPY"])


def test_free_provider_reads_production_repo_files():
    prov = FreeLocalYahooFredProvider(data_dir=ROOT, allow_network=False)
    cons = prov.get_constituents(asof_date="2026-12-15")
    assert len(cons) >= 400
    assert "SPY" not in set(cons["Ticker"])
    px = prov.get_price_history(tickers=["SPY", "UUP"], start_date="2026-12-01")
    assert {"SPY", "UUP"}.issubset(set(px["Ticker"].unique()))
