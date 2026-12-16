"""Default $0 Free DataProvider backed by local CSVs/cache + optional yfinance/FRED fallback."""
from __future__ import annotations

import csv
import io
import urllib.request
from pathlib import Path
from typing import Optional, Sequence

import pandas as pd

from data_providers.base import (
    STANDARD_CONSTITUENT_COLUMNS,
    STANDARD_PRICE_COLUMNS,
    DataProvider,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
UA = {"User-Agent": "Mozilla/5.0 (compatible; US-Quant-DataProvider/1.0)"}


class FreeLocalYahooFredProvider(DataProvider):
    """Zero-cost ($0) provider reading production CSVs/cache with optional live FRED/yfinance fallback."""

    provider_name: str = "free_local_yahoo_fred"
    supports_delisted: bool = False
    is_free_tier: bool = True

    def __init__(
        self,
        data_dir: Optional[Path] = None,
        price_csv: Optional[Path] = None,
        constituents_csv: Optional[Path] = None,
        fred_cache_dir: Optional[Path] = None,
        allow_network: bool = False,
    ):
        self.data_dir = Path(data_dir) if data_dir is not None else REPO_ROOT
        self.price_csv = Path(price_csv) if price_csv is not None else (self.data_dir / "quant_factor_price_history.csv")
        self.constituents_csv = (
            Path(constituents_csv) if constituents_csv is not None else (self.data_dir / "sp500_constituents.csv")
        )
        self.fred_cache_dir = Path(fred_cache_dir) if fred_cache_dir is not None else (self.data_dir / "dashboard" / "data" / "fred")
        self.allow_network = bool(allow_network)

    def get_price_history(
        self,
        tickers: Optional[Sequence[str]] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        auto_adjust: bool = False,
    ) -> pd.DataFrame:
        del auto_adjust  # Local production CSV stores canonical quant_factor_price.py schema
        if not self.price_csv.exists():
            return pd.DataFrame(columns=list(STANDARD_PRICE_COLUMNS))

        df = pd.read_csv(self.price_csv)
        if df.empty:
            return pd.DataFrame(columns=list(STANDARD_PRICE_COLUMNS))

        df["Ticker"] = df["Ticker"].astype(str).str.strip().str.upper()
        df["Date"] = df["Date"].astype(str).str.slice(0, 10)
        if tickers is not None:
            want = {str(t).strip().upper() for t in tickers if str(t).strip()}
            df = df[df["Ticker"].isin(want)]
        if start_date:
            df = df[df["Date"] >= str(start_date)[:10]]
        if end_date:
            df = df[df["Date"] <= str(end_date)[:10]]

        for col in STANDARD_PRICE_COLUMNS:
            if col not in df.columns:
                df[col] = pd.NA
        out = df[list(STANDARD_PRICE_COLUMNS)].sort_values(["Date", "Ticker"]).reset_index(drop=True)
        return out

    def get_constituents(self, asof_date: Optional[str] = None) -> pd.DataFrame:
        if not self.constituents_csv.exists():
            return pd.DataFrame(columns=list(STANDARD_CONSTITUENT_COLUMNS))

        df = pd.read_csv(self.constituents_csv)
        if df.empty:
            return pd.DataFrame(columns=list(STANDARD_CONSTITUENT_COLUMNS))

        # Normalize common column variants (Ticker/Symbol, Sector/GICS Sector, Date_Added/Date added)
        col_map = {}
        for c in df.columns:
            cl = c.strip().lower().replace(" ", "_")
            if cl in ("ticker", "symbol"):
                col_map[c] = "Ticker"
            elif cl in ("sector", "gics_sector"):
                col_map[c] = "Sector"
            elif cl in ("date_added", "date_first_added", "added_date"):
                col_map[c] = "Date_Added"
            elif cl in ("date_removed", "removed_date"):
                col_map[c] = "Date_Removed"
        df = df.rename(columns=col_map)

        for col in STANDARD_CONSTITUENT_COLUMNS:
            if col not in df.columns:
                df[col] = pd.NA

        df["Ticker"] = df["Ticker"].astype(str).str.strip().str.upper().str.replace(".", "-", regex=False)
        df["Date_Added"] = df["Date_Added"].astype(str).str.strip().str.slice(0, 10)
        df.loc[df["Date_Added"].isin(["", "nan", "None", "<NA>"]), "Date_Added"] = pd.NA
        df["Date_Removed"] = df["Date_Removed"].astype(str).str.strip().str.slice(0, 10)
        df.loc[df["Date_Removed"].isin(["", "nan", "None", "<NA>"]), "Date_Removed"] = pd.NA

        if asof_date:
            asof = str(asof_date)[:10]
            # Clean Date_Added PIT filter: exclude stocks added strictly after asof_date
            added_ok = df["Date_Added"].isna() | (df["Date_Added"] <= asof)
            removed_ok = df["Date_Removed"].isna() | (df["Date_Removed"] > asof)
            df = df[added_ok & removed_ok]

        return df[list(STANDARD_CONSTITUENT_COLUMNS)].drop_duplicates(subset=["Ticker"]).sort_values("Ticker").reset_index(drop=True)

    def get_macro_series(
        self,
        series_id: str,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
    ) -> pd.Series:
        sid = str(series_id).strip().upper()
        text = ""
        local_f = self.fred_cache_dir / f"{sid}.csv"
        if local_f.exists():
            text = local_f.read_text(encoding="utf-8", errors="replace")
        elif self.allow_network:
            qs = f"id={sid}" + (f"&cosd={str(start_date)[:10]}" if start_date else "")
            url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?{qs}"
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=20) as resp:
                text = resp.read().decode("utf-8", "replace")
        else:
            return pd.Series(dtype=float, name=sid)

        dates = []
        vals = []
        for row in csv.DictReader(io.StringIO(text)):
            d = (row.get("observation_date") or row.get("DATE") or "").strip()
            v = (row.get(sid) or "").strip()
            if not d or v in ("", "."):
                continue
            try:
                fv = float(v)
            except ValueError:
                continue
            if start_date and d < str(start_date)[:10]:
                continue
            if end_date and d > str(end_date)[:10]:
                continue
            dates.append(pd.Timestamp(d))
            vals.append(fv)

        if not dates:
            return pd.Series(dtype=float, name=sid)
        s = pd.Series(vals, index=pd.DatetimeIndex(dates), name=sid, dtype=float).sort_index()
        return s[~s.index.duplicated(keep="last")]
