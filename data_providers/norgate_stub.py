"""Future institutional Norgate Data adapter contract (survivorship-bias-free with delisted stocks).

Zero runtime dependency on `norgatedata` in $0 free production mode.
If a user installs Norgate Data Updater + `pip install norgatedata` in the future,
this adapter implements the exact DataProvider contract without modifying strategy or backtest code.
"""
from __future__ import annotations

import importlib.util
from typing import Optional, Sequence

import pandas as pd

from data_providers.base import (
    STANDARD_CONSTITUENT_COLUMNS,
    STANDARD_PRICE_COLUMNS,
    DataProvider,
)


class NorgateDataProvider(DataProvider):
    """Drop-in institutional adapter for Norgate Data (supports delisted US equities & PIT index membership)."""

    provider_name: str = "norgate_data"
    supports_delisted: bool = True
    is_free_tier: bool = False

    def __init__(self, index_name: str = "S&P 500", adjustment: str = "TOTALRETURN"):
        self.index_name = index_name
        self.adjustment = adjustment

    @staticmethod
    def is_available() -> bool:
        return importlib.util.find_spec("norgatedata") is not None

    def _require_sdk(self):
        if not self.is_available():
            raise RuntimeError(
                "Norgate Data SDK (`norgatedata`) is not installed. "
                "Production runs on $0 FreeLocalYahooFredProvider by default; "
                "install Norgate Data Updater + `norgatedata` to enable delisted-stock institutional feeds."
            )
        import norgatedata  # type: ignore[import-not-found]
        return norgatedata

    def get_price_history(
        self,
        tickers: Optional[Sequence[str]] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        auto_adjust: bool = True,
    ) -> pd.DataFrame:
        nd = self._require_sdk()
        syms = list(tickers) if tickers else nd.watchlist_symbols(f"{self.index_name} Current & Past")
        adj = nd.StockPriceAdjustmentType.TOTALRETURN if auto_adjust else nd.StockPriceAdjustmentType.NONE
        frames = []
        for sym in syms:
            df = nd.price_timeseries(
                sym,
                stock_price_adjustment_setting=adj,
                padding_setting=nd.PaddingType.NONE,
                start_date=start_date,
                end_date=end_date,
                timeseriesformat="pandas-dataframe",
            )
            if df is None or df.empty:
                continue
            df = df.reset_index().rename(columns={"index": "Date"})
            df["Date"] = pd.to_datetime(df["Date"]).dt.strftime("%Y-%m-%d")
            df["Ticker"] = str(sym).upper()
            frames.append(df[list(STANDARD_PRICE_COLUMNS)])
        if not frames:
            return pd.DataFrame(columns=list(STANDARD_PRICE_COLUMNS))
        return pd.concat(frames, ignore_index=True).sort_values(["Date", "Ticker"]).reset_index(drop=True)

    def get_constituents(self, asof_date: Optional[str] = None) -> pd.DataFrame:
        nd = self._require_sdk()
        syms = nd.watchlist_symbols(f"{self.index_name} Current & Past")
        rows = []
        for sym in syms:
            ts = nd.index_constituent_timeseries(sym, self.index_name, timeseriesformat="pandas-dataframe")
            if ts is None or ts.empty:
                continue
            if asof_date:
                sub = ts.loc[:asof_date]
                if sub.empty or int(sub.iloc[-1, 0]) != 1:
                    continue
            active_idx = ts.index[ts.iloc[:, 0] == 1]
            rows.append({
                "Ticker": str(sym).upper(),
                "Sector": nd.classification_at_level(sym, "GICS", "Name", 1) or "Unknown",
                "Date_Added": active_idx.min().strftime("%Y-%m-%d") if len(active_idx) else pd.NA,
                "Date_Removed": pd.NA,
            })
        return pd.DataFrame(rows, columns=list(STANDARD_CONSTITUENT_COLUMNS))

    def get_macro_series(
        self,
        series_id: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
    ) -> pd.Series:
        nd = self._require_sdk()
        df = nd.price_timeseries(
            f"%{series_id}",
            start_date=start_date,
            end_date=end_date,
            timeseriesformat="pandas-dataframe",
        )
        if df is None or df.empty:
            return pd.Series(dtype=float, name=series_id)
        return df["Close"].astype(float).rename(series_id)
