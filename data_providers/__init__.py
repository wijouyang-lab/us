"""Pluggable DataProvider abstraction layer (Phase 2.1).

Decouples price, constituent, and macro-series reads from any single vendor:
  - Default ($0 free): FreeLocalYahooFredProvider (reads local CSV/cache + optional yfinance/FRED)
  - Future institutional drop-in: NorgateDataProvider (survivorship-bias-free with delisted stocks)
"""
from data_providers.base import DataProvider, apply_publication_lag
from data_providers.free_provider import FreeLocalYahooFredProvider
from data_providers.norgate_stub import NorgateDataProvider


def get_data_provider(name: str = "free", **kwargs) -> DataProvider:
    key = (name or "free").strip().lower()
    if key in ("free", "local", "yahoo_fred", "local_yahoo_fred"):
        return FreeLocalYahooFredProvider(**kwargs)
    if key in ("norgate", "norgate_data"):
        return NorgateDataProvider(**kwargs)
    raise ValueError(f"Unknown data provider {name!r}; expected 'free' or 'norgate'")


__all__ = [
    "DataProvider",
    "FreeLocalYahooFredProvider",
    "NorgateDataProvider",
    "apply_publication_lag",
    "get_data_provider",
]
