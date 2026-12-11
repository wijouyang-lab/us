#!/usr/bin/env python3
"""Standard FIFO Realized Gain/Loss & Brokerage Tax Ledger Exporter.

Reads mom_stop12_5_transactions.csv (strictly read-only) and computes exact FIFO lot matching:
  - Holding period (days) and Short-Term (<=365d) vs Long-Term (>365d) classification
  - Cost basis (including pro-rata buy commission/slippage), proceeds (net of sell cost), realized PnL
  - Open remaining FIFO tax lots summary
Exports clean CSV to exports/fifo_tax_ledger.csv (or custom --out path).
"""
from __future__ import annotations

import argparse
import json
from collections import deque
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Deque, Dict, List, Optional

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent


@dataclass
class _TaxLot:
    acquire_date: str
    ticker: str
    shares: float
    unit_cost: float  # includes pro-rata buy cost


def compute_fifo_tax_report(
    txn_csv: Path,
    out_csv: Optional[Path] = None,
    tax_year: Optional[int] = None,
) -> Dict[str, object]:
    if not txn_csv.exists():
        realized_df = pd.DataFrame(columns=[
            "ticker", "acquire_date", "dispose_date", "holding_days", "term",
            "shares", "cost_basis", "net_proceeds", "realized_pnl",
        ])
        if out_csv:
            out_csv.parent.mkdir(parents=True, exist_ok=True)
            realized_df.to_csv(out_csv, index=False)
        return {"realized_lots": 0, "short_term_pnl": 0.0, "long_term_pnl": 0.0, "total_realized_pnl": 0.0, "open_lots_count": 0}

    df = pd.read_csv(txn_csv)
    if df.empty:
        return {"realized_lots": 0, "short_term_pnl": 0.0, "long_term_pnl": 0.0, "total_realized_pnl": 0.0, "open_lots_count": 0}

    df = df.copy()
    df["execution_date"] = df["execution_date"].astype(str).str.slice(0, 10)
    df = df.sort_values(["execution_date", "txn_id"] if "txn_id" in df.columns else ["execution_date"])

    lots: Dict[str, Deque[_TaxLot]] = {}
    realized_rows: List[Dict[str, object]] = []

    for _, r in df.iterrows():
        status = str(r.get("status", "FILLED")).upper()
        if status != "FILLED":
            continue
        act = str(r.get("action", "")).strip().upper()
        tk = str(r.get("ticker", "")).strip().upper()
        dt = str(r.get("execution_date", ""))[:10]
        sh = float(r.get("shares") or 0.0)
        px = float(r.get("price") or 0.0)
        cost = float(r.get("cost") or 0.0)
        if not tk or sh <= 1e-9 or px <= 0:
            continue

        if act == "BUY":
            uc = (sh * px + cost) / sh
            lots.setdefault(tk, deque()).append(_TaxLot(acquire_date=dt, ticker=tk, shares=sh, unit_cost=uc))
        elif act == "SELL":
            q = lots.setdefault(tk, deque())
            rem = sh
            unit_proceeds = (sh * px - cost) / sh
            while rem > 1e-9 and q:
                lot = q[0]
                take = min(rem, lot.shares)
                basis = take * lot.unit_cost
                proc = take * unit_proceeds
                pnl = proc - basis
                try:
                    hdays = max(0, (date.fromisoformat(dt) - date.fromisoformat(lot.acquire_date)).days)
                except Exception:
                    hdays = 0
                term = "LONG_TERM" if hdays > 365 else "SHORT_TERM"
                if tax_year is None or (len(dt) >= 4 and int(dt[:4]) == int(tax_year)):
                    realized_rows.append({
                        "ticker": tk,
                        "acquire_date": lot.acquire_date,
                        "dispose_date": dt,
                        "holding_days": hdays,
                        "term": term,
                        "shares": round(take, 6),
                        "cost_basis": round(basis, 2),
                        "net_proceeds": round(proc, 2),
                        "realized_pnl": round(pnl, 2),
                    })
                lot.shares -= take
                rem -= take
                if lot.shares <= 1e-9:
                    q.popleft()

    realized_df = pd.DataFrame(realized_rows, columns=[
        "ticker", "acquire_date", "dispose_date", "holding_days", "term",
        "shares", "cost_basis", "net_proceeds", "realized_pnl",
    ])
    if out_csv:
        out_csv.parent.mkdir(parents=True, exist_ok=True)
        realized_df.to_csv(out_csv, index=False, encoding="utf-8")

    st_pnl = round(float(realized_df.loc[realized_df["term"] == "SHORT_TERM", "realized_pnl"].sum()), 2) if len(realized_df) else 0.0
    lt_pnl = round(float(realized_df.loc[realized_df["term"] == "LONG_TERM", "realized_pnl"].sum()), 2) if len(realized_df) else 0.0
    open_cnt = sum(len(q) for q in lots.values())
    return {
        "realized_lots": len(realized_df),
        "short_term_pnl": st_pnl,
        "long_term_pnl": lt_pnl,
        "total_realized_pnl": round(st_pnl + lt_pnl, 2),
        "open_lots_count": open_cnt,
        "output_csv": str(out_csv) if out_csv else None,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="FIFO Realized Gain/Loss Tax Ledger Exporter")
    ap.add_argument("--txn-csv", default=str(ROOT / "mom_stop12_5_transactions.csv"))
    ap.add_argument("--out", default=str(ROOT / "exports" / "fifo_tax_ledger.csv"))
    ap.add_argument("--year", type=int, default=None, help="Filter disposals by calendar tax year")
    args = ap.parse_args()
    res = compute_fifo_tax_report(Path(args.txn_csv), Path(args.out), tax_year=args.year)
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
