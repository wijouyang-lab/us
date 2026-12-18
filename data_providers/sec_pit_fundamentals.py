#!/usr/bin/env python3
"""$0 Official SEC EDGAR Point-in-Time (PIT) Quarterly Fundamental Harvester.

STRICT ZERO-LOOKAHEAD GUARANTEE:
  - Uses ONLY official SEC EDGAR XBRL CompanyFacts JSON (`data.sec.gov/api/xbrl/companyfacts/`).
  - Every fundamental observation is stamped strictly by its official SEC `filed` date
    (the exact date the 10-Q/10-K became public), NEVER by fiscal period `end` date!
  - Downstream backtests must apply an additional +1 trading day shift (T+1) after `filed`.
  - Computes 3 institutional cross-sectional quality/earnings factors:
      1. Novy-Marx Gross Profitability (GPA) = TTM GrossProfit (or OperatingIncome) / TotalAssets
      2. Sloan Cash-Flow Quality / Low Accruals (CFQ) = (TTM OperatingCashFlow - TTM NetIncome) / TotalAssets
      3. PIT YoY EPS Acceleration (SUE_YOY) = (EPS_q - EPS_{q-4}) / max(|EPS_{q-4}|, 0.25)

Output cache: `dashboard/data/sec_pit_fundamentals.csv` (compact, reusable offline!)
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DATA_DIR = ROOT / "dashboard" / "data"
CACHE_CSV = DATA_DIR / "sec_pit_fundamentals.csv"
SEC_HEADERS = {"User-Agent": "USQuantResearch/1.0 (institutional-pit-research@example.com)", "Accept-Encoding": "gzip, deflate"}

# Priority XBRL tag lists (us-gaap)
ASSETS_TAGS = ("Assets",)
GROSS_PROFIT_TAGS = ("GrossProfit",)
OP_INC_TAGS = ("OperatingIncomeLoss", "IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest")
NET_INC_TAGS = ("NetIncomeLoss", "ProfitLoss")
OCF_TAGS = ("NetCashProvidedByUsedInOperatingActivities", "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations")
EPS_TAGS = ("EarningsPerShareDiluted", "EarningsPerShareBasic")

_RATE_LOCK = threading.Lock()
_LAST_REQ_TS = 0.0


def _sec_get_json(url: str, timeout: int = 18) -> Optional[Dict[str, Any]]:
    global _LAST_REQ_TS
    import gzip

    with _RATE_LOCK:
        now = time.monotonic()
        wait = 0.13 - (now - _LAST_REQ_TS)  # <= 7.5 req/sec polite SEC compliance
        if wait > 0:
            time.sleep(wait)
        _LAST_REQ_TS = time.monotonic()

    req = urllib.request.Request(url, headers=SEC_HEADERS)
    for attempt in range(2):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                if resp.headers.get("Content-Encoding") == "gzip" or raw[:2] == b"\x1f\x8b":
                    raw = gzip.decompress(raw)
                return json.loads(raw.decode("utf-8", errors="ignore"))
        except Exception:
            if attempt == 0:
                time.sleep(0.5)
    return None


def fetch_sec_cik_map() -> Dict[str, str]:
    obj = _sec_get_json("https://www.sec.gov/files/company_tickers.json", timeout=20)
    if not isinstance(obj, dict):
        return {}
    out: Dict[str, str] = {}
    for v in obj.values():
        if isinstance(v, dict) and v.get("ticker") and v.get("cik_str") is not None:
            tk = str(v["ticker"]).upper().strip()
            out[tk] = f"{int(v['cik_str']):010d}"
    return out


def _extract_quarterly_series(us_gaap: Dict[str, Any], tags: Tuple[str, ...], unit_key: str, is_flow: bool) -> pd.DataFrame:
    """Extract clean single-quarter (for flows) or point-in-time balance-sheet facts stamped by `filed` date."""
    rows = []
    for tag in tags:
        node = us_gaap.get(tag)
        if not isinstance(node, dict):
            continue
        units = node.get("units") or {}
        entries = units.get(unit_key)
        if not entries and unit_key == "USD/shares":
            for uk, uv in units.items():
                if "USD" in uk and "share" in uk.lower():
                    entries = uv
                    break
        if not entries:
            continue
        for e in entries:
            form = str(e.get("form") or "")
            if form not in ("10-Q", "10-K", "10-Q/A", "10-K/A"):
                continue
            filed = str(e.get("filed") or "")[:10]
            end = str(e.get("end") or "")[:10]
            val = e.get("val")
            if not (filed >= "2012-01-01" and end and val is not None):
                continue
            try:
                fval = float(val)
            except (TypeError, ValueError):
                continue
            if not math.isfinite(fval):
                continue
            if is_flow:
                start = str(e.get("start") or "")[:10]
                if not start:
                    continue
                try:
                    days = (pd.Timestamp(end) - pd.Timestamp(start)).days
                except Exception:
                    continue
                # Keep quarterly (~65-115d) or annual (~340-385d) flows!
                if 65 <= days <= 115:
                    kind = "Q"
                elif 340 <= days <= 385:
                    kind = "FY"
                else:
                    continue
            else:
                kind = "INST"
            rows.append({"filed": filed, "end": end, "kind": kind, "val": fval})
        if rows:
            break  # Found primary populated tag
    if not rows:
        return pd.DataFrame(columns=["filed", "end", "kind", "val"])
    df = pd.DataFrame(rows)
    # Keep first filing for each (end, kind) to preserve true Point-in-Time original release (no lookahead restatements!)
    df = df.sort_values(["end", "filed"]).drop_duplicates(subset=["end", "kind"], keep="first")
    return df.sort_values("filed").reset_index(drop=True)


def _compute_ttm_at_filings(flow_df: pd.DataFrame) -> Dict[str, float]:
    """Compute strictly causal TTM value available on each `filed` date."""
    if flow_df.empty:
        return {}
    out: Dict[str, float] = {}
    q_by_end: Dict[str, float] = {}
    fy_by_end: Dict[str, float] = {}
    for _, r in flow_df.sort_values("filed").iterrows():
        fdt, end, kind, val = r["filed"], r["end"], r["kind"], float(r["val"])
        if kind == "Q":
            q_by_end[end] = val
        else:
            fy_by_end[end] = val
        # Prefer sum of last 4 distinct quarterly ends if available, else latest FY
        if len(q_by_end) >= 4:
            last4 = [q_by_end[k] for k in sorted(q_by_end.keys())[-4:]]
            out[fdt] = float(sum(last4))
        elif fy_by_end:
            out[fdt] = float(fy_by_end[sorted(fy_by_end.keys())[-1]])
    return out


def parse_companyfacts_pit(ticker: str, raw: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Parse one SEC CompanyFacts JSON into strictly PIT quarterly factor rows stamped by `filed`."""
    us_gaap = (raw.get("facts") or {}).get("us-gaap") or {}
    if not us_gaap:
        return []

    assets_df = _extract_quarterly_series(us_gaap, ASSETS_TAGS, "USD", is_flow=False)
    gp_df = _extract_quarterly_series(us_gaap, GROSS_PROFIT_TAGS, "USD", is_flow=True)
    op_df = _extract_quarterly_series(us_gaap, OP_INC_TAGS, "USD", is_flow=True)
    ni_df = _extract_quarterly_series(us_gaap, NET_INC_TAGS, "USD", is_flow=True)
    ocf_df = _extract_quarterly_series(us_gaap, OCF_TAGS, "USD", is_flow=True)
    eps_df = _extract_quarterly_series(us_gaap, EPS_TAGS, "USD/shares", is_flow=True)

    if assets_df.empty or (gp_df.empty and op_df.empty):
        return []

    ttm_gp = _compute_ttm_at_filings(gp_df if not gp_df.empty else op_df)
    ttm_ni = _compute_ttm_at_filings(ni_df)
    ttm_ocf = _compute_ttm_at_filings(ocf_df)

    # Quarterly EPS YoY acceleration (strictly causal by filed date!)
    eps_q_only = eps_df[eps_df["kind"] == "Q"].sort_values("filed") if not eps_df.empty else pd.DataFrame()
    sue_by_filed: Dict[str, float] = {}
    eps_hist: Dict[str, float] = {}
    for _, r in eps_q_only.iterrows():
        fdt, end, val = r["filed"], r["end"], float(r["val"])
        eps_hist[end] = val
        # Find prior-year same quarter (end ~340..395 days earlier)
        e_ts = pd.Timestamp(end)
        prior_val = None
        for pe, pv in eps_hist.items():
            dd = (e_ts - pd.Timestamp(pe)).days
            if 335 <= dd <= 395:
                prior_val = pv
                break
        if prior_val is not None:
            sue = (val - prior_val) / max(abs(prior_val), 0.25)
            sue_by_filed[fdt] = float(np.clip(sue, -3.0, 3.0))

    # Build sorted timeline of all filing dates for this company
    all_dates = sorted(set(assets_df["filed"]) | set(ttm_gp.keys()) | set(ttm_ocf.keys()) | set(sue_by_filed.keys()))
    assets_map = dict(zip(assets_df["filed"], assets_df["val"]))

    cur_assets = None
    cur_gp = None
    cur_ni = None
    cur_ocf = None
    cur_sue = None
    out_rows = []

    for fdt in all_dates:
        if fdt in assets_map:
            cur_assets = float(assets_map[fdt])
        if fdt in ttm_gp:
            cur_gp = float(ttm_gp[fdt])
        if fdt in ttm_ni:
            cur_ni = float(ttm_ni[fdt])
        if fdt in ttm_ocf:
            cur_ocf = float(ttm_ocf[fdt])
        if fdt in sue_by_filed:
            cur_sue = float(sue_by_filed[fdt])

        if cur_assets and cur_assets > 1e6:
            gpa = (cur_gp / cur_assets) if cur_gp is not None else np.nan
            cfq = ((cur_ocf - cur_ni) / cur_assets) if (cur_ocf is not None and cur_ni is not None) else np.nan
            if math.isfinite(gpa) or math.isfinite(cfq) or (cur_sue is not None):
                out_rows.append({
                    "Ticker": ticker,
                    "FiledDate": fdt,
                    "GPA": round(float(np.clip(gpa, -1.5, 2.5)), 4) if math.isfinite(gpa) else np.nan,
                    "CFQ": round(float(np.clip(cfq, -1.0, 1.0)), 4) if math.isfinite(cfq) else np.nan,
                    "SUE_YOY": round(float(cur_sue), 4) if cur_sue is not None else np.nan,
                })
    return out_rows


def harvest_sp500_sec_pit(
    tickers: List[str],
    out_csv: Path = CACHE_CSV,
    max_workers: int = 5,
    force_refresh: bool = False,
) -> pd.DataFrame:
    """Harvest or load cached strictly PIT SEC EDGAR quarterly fundamentals for given tickers."""
    if out_csv.exists() and not force_refresh and out_csv.stat().st_size > 100_000:
        df_c = pd.read_csv(out_csv)
        if len(df_c) >= 1000 and df_c["Ticker"].nunique() >= min(100, len(tickers) // 2):
            return df_c

    cik_map = fetch_sec_cik_map()
    if not cik_map:
        raise RuntimeError("Could not fetch SEC company_tickers.json CIK map.")

    targets = [(tk, cik_map[tk]) for tk in tickers if tk in cik_map]
    print(f"[SEC PIT] Harvesting official XBRL CompanyFacts for {len(targets)}/{len(tickers)} S&P 500 stocks...", flush=True)

    all_rows: List[Dict[str, Any]] = []
    ok_cnt = 0

    def _one(pair: Tuple[str, str]) -> List[Dict[str, Any]]:
        tk, cik = pair
        raw = _sec_get_json(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json", timeout=18)
        if not raw:
            return []
        return parse_companyfacts_pit(tk, raw)

    t0 = time.time()
    with ThreadPoolExecutor(max_workers=max_workers) as ex:
        futs = [ex.submit(_one, pair) for pair in targets]
        for i, fut in enumerate(as_completed(futs), 1):
            rows = fut.result()
            if rows:
                all_rows.extend(rows)
                ok_cnt += 1
            if i % 100 == 0 or i == len(targets):
                print(f"  [SEC PIT] {i}/{len(targets)} scanned ({ok_cnt} valid tickers, {len(all_rows)} PIT rows, {time.time()-t0:.1f}s)", flush=True)

    df = pd.DataFrame(all_rows)
    if not df.empty:
        df = df.sort_values(["Ticker", "FiledDate"]).drop_duplicates(subset=["Ticker", "FiledDate"], keep="last")
        out_csv.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(out_csv, index=False)
    print(f"[SEC PIT] Done: {ok_cnt}/{len(targets)} tickers ({ok_cnt/max(len(targets),1)*100:.1f}% coverage), {len(df)} PIT rows -> {out_csv}", flush=True)
    return df


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Harvest $0 Official SEC EDGAR PIT Quarterly Fundamentals")
    ap.add_argument("--limit", type=int, default=550)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    import mom_stop12_5 as m
    tks = sorted(list(m._sector_map().keys()))[: args.limit]
    harvest_sp500_sec_pit(tks, force_refresh=bool(args.force))
