"""Abstract DataProvider contract and strict publication-lag alignment utilities."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional, Sequence

import pandas as pd

STANDARD_PRICE_COLUMNS = ("Date", "Ticker", "Open", "High", "Low", "Close", "Volume")
STANDARD_CONSTITUENT_COLUMNS = ("Ticker", "Sector", "Date_Added", "Date_Removed")


def apply_publication_lag(
    raw_series: pd.Series,
    trading_index: pd.DatetimeIndex,
    *,
    lag_calendar_days: int = 1,
    min_trading_days: int = 1,
) -> pd.Series:
    """Align a macro/liquidity series to trading_index with strict zero-look-ahead publication lag.

    Rules:
      1. Each observation dated `obs_dt` becomes publicly observable on
         `obs_dt + lag_calendar_days` (e.g., Wed H.4.1 WALCL/WTREGEN released Thu 16:30 ET ->
         effective Friday = `lag_calendar_days=2`, plus `min_trading_days=1` shift if intraday/close).
      2. Values are forward-filled onto `trading_index` ONLY AFTER their effective date,
         then shifted by `min_trading_days` if needed so signal computed on close[T] never uses
         information released after close[T].
      3. Never back-fills (leading NaNs stay NaN).
    """
    if raw_series is None or len(raw_series) == 0 or len(trading_index) == 0:
        return pd.Series(index=trading_index, dtype=float)

    s = pd.Series(raw_series).copy()
    s.index = pd.to_datetime(s.index, errors="coerce")
    s = pd.to_numeric(s, errors="coerce").dropna()
    s = s[~s.index.isna()].sort_index()
    if s.empty:
        return pd.Series(index=trading_index, dtype=float)

    # Shift index forward by calendar publication delay (e.g., Wed -> Fri = +2 cal days)
    if lag_calendar_days > 0:
        s.index = s.index + pd.Timedelta(days=int(lag_calendar_days))
    # Deduplicate if multiple observations map to same effective date (keep latest released)
    s = s.groupby(level=0).last()

    t_idx = pd.DatetimeIndex(pd.to_datetime(trading_index)).sort_values()
    union_idx = t_idx.union(s.index).sort_values()
    aligned = s.reindex(union_idx).ffill().reindex(t_idx)
    if min_trading_days > 0:
        aligned = aligned.shift(int(min_trading_days))
    return aligned.astype(float)


class DataProvider(ABC):
    """Unified vendor-agnostic interface for US equities prices, PIT constituents, and macro series."""

    provider_name: str = "abstract"
    supports_delisted: bool = False
    is_free_tier: bool = True

    @abstractmethod
    def get_price_history(
        self,
        tickers: Optional[Sequence[str]] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        auto_adjust: bool = False,
    ) -> pd.DataFrame:
        """Return OHLCV DataFrame with standard columns: Date, Ticker, Open, High, Low, Close, Volume."""

    @abstractmethod
    def get_constituents(self, asof_date: Optional[str] = None) -> pd.DataFrame:
        """Return PIT constituent DataFrame with columns: Ticker, Sector, Date_Added, Date_Removed.

        When `asof_date` is provided, filters out any constituent whose Date_Added > asof_date
        (or Date_Removed <= asof_date when removal dates are available).
        """

    @abstractmethod
    def get_macro_series(
        self,
        series_id: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
    ) -> pd.Series:
        """Return raw ascending pd.Series indexed by observation_date (caller applies publication lag)."""
