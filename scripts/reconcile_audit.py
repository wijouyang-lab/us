#!/usr/bin/env python3
"""Automated CSV Paper Ledger vs Live Paper Broker Reconciliation & Health Audit.

Read-only on production CSVs (mom_stop12_5_*). Outputs:
  - dashboard/data/reconcile_audit.json (parity status, per-ticker slippage bps, 30-day promotion readiness)
  - Idempotently updates dashboard/data/broker_paper_history.json with the latest synchronized point.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent


def run_reconcile_audit(
    root: Path = ROOT,
    out_audit_json: Optional[Path] = None,
    history_json: Optional[Path] = None,
) -> Dict[str, object]:
    meta_path = root / "mom_stop12_5_meta.json"
    pos_path = root / "mom_stop12_5_positions.csv"
    broker_path = root / "dashboard" / "data" / "broker_paper.json"
    hist_path = history_json or (root / "dashboard" / "data" / "broker_paper_history.json")
    audit_path = out_audit_json or (root / "dashboard" / "data" / "reconcile_audit.json")

    meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    broker = json.loads(broker_path.read_text(encoding="utf-8")) if broker_path.exists() else {}
    acct = broker.get("account") or {}

    csv_equity = round(float(meta.get("equity") or 50000.0), 2)
    csv_cash = round(float(meta.get("cash") or 50000.0), 2)
    broker_equity = round(float(acct.get("equity") or 0.0), 2) if acct.get("account_id") else None
    broker_cash = round(float(acct.get("cash") or 0.0), 2) if acct.get("account_id") else None

    csv_pos: Dict[str, Dict[str, float]] = {}
    if pos_path.exists():
        pdf = pd.read_csv(pos_path)
        if len(pdf):
            op = pdf[pdf["status"].astype(str).str.upper() == "OPEN"] if "status" in pdf.columns else pdf
            for _, r in op.iterrows():
                tk = str(r.get("ticker", "")).strip().upper()
                if not tk:
                    continue
                csv_pos[tk] = {
                    "shares": round(float(r.get("shares") or 0.0), 4),
                    "entry_price": round(float(r.get("entry_price") or 0.0), 4),
                    "market_value": round(float(r.get("market_value") or 0.0), 2),
                    "weight_pct": round(float(r.get("weight_pct") or 0.0), 2),
                }

    br_pos: Dict[str, Dict[str, float]] = {}
    for bp in broker.get("positions") or []:
        sym = str(bp.get("symbol") or "").strip().upper()
        if not sym:
            continue
        br_pos[sym] = {
            "shares": int(bp.get("qty") or 0),
            "entry_price": round(float(bp.get("avg_entry_price") or 0.0), 4),
            "market_value": round(float(bp.get("market_value") or 0.0), 2),
            "weight_pct": round(float(bp.get("weight_pct") or 0.0), 2),
        }

    csv_syms = set(csv_pos.keys())
    br_syms = set(br_pos.keys())
    matched_syms = sorted(csv_syms & br_syms)
    csv_only = sorted(csv_syms - br_syms)
    broker_only = sorted(br_syms - csv_syms)

    ticker_diffs: List[Dict[str, object]] = []
    slips: List[float] = []
    w_slips_num = 0.0
    w_slips_den = 0.0
    for sym in matched_syms:
        c_ep = csv_pos[sym]["entry_price"]
        b_ep = br_pos[sym]["entry_price"]
        slip_bps = round((b_ep / c_ep - 1.0) * 10000.0, 1) if (c_ep > 0 and b_ep > 0) else None
        if slip_bps is not None:
            slips.append(slip_bps)
            mv = br_pos[sym]["market_value"]
            w_slips_num += slip_bps * mv
            w_slips_den += mv
        ticker_diffs.append({
            "symbol": sym,
            "csv_shares": csv_pos[sym]["shares"],
            "broker_shares": br_pos[sym]["shares"],
            "csv_entry_price": c_ep,
            "broker_entry_price": b_ep,
            "slippage_bps": slip_bps,
            "weight_diff_pct": round(br_pos[sym]["weight_pct"] - csv_pos[sym]["weight_pct"], 2),
        })

    weighted_slip_bps = round(w_slips_num / w_slips_den, 1) if w_slips_den > 0 else (round(sum(slips) / len(slips), 1) if slips else None)
    eq_diff = round(broker_equity - csv_equity, 2) if broker_equity is not None else None
    eq_diff_pct = round((broker_equity / csv_equity - 1.0) * 100.0, 3) if (broker_equity is not None and csv_equity > 0) else None

    # Update rolling daily broker_paper_history.json if broker snapshot has an active session date
    pts: List[Dict[str, object]] = []
    if hist_path.exists():
        try:
            old = json.loads(hist_path.read_text(encoding="utf-8"))
            if isinstance(old, dict) and isinstance(old.get("points"), list):
                pts = [p for p in old["points"] if isinstance(p, dict) and p.get("date")]
        except Exception:
            pts = []

    sess_date = str(broker.get("session_date_ny") or "").strip()
    if broker_equity is not None and sess_date:
        by_date = {str(p["date"]): p for p in pts}
        by_date[sess_date] = {
            "date": sess_date,
            "broker": broker.get("broker", "alpaca_paper"),
            "broker_equity": broker_equity,
            "broker_cash": broker_cash,
            "broker_return_pct": round(float(acct.get("return_pct") or 0.0), 2),
            "broker_positions_count": len(br_pos),
            "csv_equity": csv_equity,
            "csv_positions_count": len(csv_pos),
            "equity_diff": eq_diff,
            "equity_diff_pct": eq_diff_pct,
            "avg_slippage_bps": weighted_slip_bps,
        }
        pts = [by_date[k] for k in sorted(by_date.keys())[-365:]]
        hist_path.parent.mkdir(parents=True, exist_ok=True)
        hist_path.write_text(
            json.dumps(
                {
                    "schema": 1,
                    "updated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
                    "broker": broker.get("broker", "alpaca_paper"),
                    "points": pts,
                },
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

    diff_vals = [abs(float(p["equity_diff_pct"])) for p in pts if p.get("equity_diff_pct") is not None]
    slip_vals = [float(p["avg_slippage_bps"]) for p in pts if p.get("avg_slippage_bps") is not None]
    sessions_tracked = len(pts)
    max_abs_diff_pct = round(max(diff_vals), 3) if diff_vals else 0.0
    mean_slip_bps = round(sum(slip_vals) / len(slip_vals), 1) if slip_vals else None

    symbols_aligned = (len(csv_only) == 0 and len(broker_only) == 0)
    if broker_equity is None:
        health = "AWAITING_BROKER"
    elif symbols_aligned and abs(eq_diff_pct or 0.0) <= 1.0:
        health = "HEALTHY_ALIGNED"
    elif not symbols_aligned and len(csv_pos) == 0 and len(br_pos) > 0:
        health = "INTRADAY_SETTLEMENT_LAG"
    else:
        health = "ATTENTION_DRIFT"

    audit = {
        "schema": 1,
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "session_date_ny": sess_date or None,
        "broker": broker.get("broker", "alpaca_paper"),
        "account_id": acct.get("account_id"),
        "health_status": health,
        "equity_parity": {
            "csv_equity": csv_equity,
            "csv_cash": csv_cash,
            "broker_equity": broker_equity,
            "broker_cash": broker_cash,
            "diff_usd": eq_diff,
            "diff_pct": eq_diff_pct,
        },
        "position_parity": {
            "symbols_aligned": symbols_aligned,
            "matched_count": len(matched_syms),
            "csv_only": csv_only,
            "broker_only": broker_only,
            "weighted_slippage_bps": weighted_slip_bps,
            "tickers": ticker_diffs,
        },
        "rolling_health": {
            "sessions_tracked": sessions_tracked,
            "max_abs_equity_diff_pct": max_abs_diff_pct,
            "mean_slippage_bps": mean_slip_bps,
            "live_readiness_gates": {
                "min_20_sessions": sessions_tracked >= 20,
                "max_drift_under_1pct": max_abs_diff_pct <= 1.0,
                "mean_slippage_under_30bps": (mean_slip_bps is not None and abs(mean_slip_bps) <= 30.0),
            },
        },
    }
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    audit_path.write_text(json.dumps(audit, indent=2, ensure_ascii=False), encoding="utf-8")
    return audit


def main() -> int:
    ap = argparse.ArgumentParser(description="CSV vs Paper Broker Reconciliation & Health Audit")
    ap.add_argument("--summary", action="store_true", help="Print concise one-block human summary")
    args = ap.parse_args()
    res = run_reconcile_audit()
    if args.summary:
        ep = res["equity_parity"]
        pp = res["position_parity"]
        rh = res["rolling_health"]
        print(
            f"[Reconcile Audit] {res['health_status']} | session={res['session_date_ny']} | "
            f"CSV=${ep['csv_equity']} vs {res['broker']}=${ep['broker_equity']} "
            f"(diff={ep['diff_usd']} / {ep['diff_pct']}%) | "
            f"matched={pp['matched_count']} slip={pp['weighted_slippage_bps']}bps | "
            f"tracked={rh['sessions_tracked']}d max_drift={rh['max_abs_equity_diff_pct']}%"
        )
    else:
        print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
