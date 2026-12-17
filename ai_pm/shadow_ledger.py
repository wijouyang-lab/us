#!/usr/bin/env python3
"""Independent $50,000 AI Shadow Compounding NAV Ledger (Integer Shares + 15 bps Friction).

Compounds the isolated AI Shadow PM's approved target weights (`dashboard/data/ai_shadow_pm.json`)
into a real, auditable `$50,000` shadow portfolio ledger (`dashboard/data/ai_shadow_ledger.json`)
with strict integer shares, 15 bps one-way friction, and side-by-side comparison vs frozen X16_THERM & SPY.

ZERO writes to production CSVs (`mom_stop12_5_*.csv`) or broker accounts!
"""
from __future__ import annotations

import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DATA_DIR = ROOT / "dashboard" / "data"
LEDGER_JSON = DATA_DIR / "ai_shadow_ledger.json"
SHADOW_PM_JSON = DATA_DIR / "ai_shadow_pm.json"
PRICE_CSV = ROOT / "quant_factor_price_history.csv"

INITIAL_CAPITAL = 50000.0
ONE_WAY_FRICTION = 0.0015  # 15 bps realistic friction
REBALANCE_DEADBAND = 0.02


def _latest_prices(price_csv: Path) -> Dict[str, float]:
    if not price_csv.exists():
        return {}
    df = pd.read_csv(price_csv, usecols=["Date", "Ticker", "Close"])
    df["Ticker"] = df["Ticker"].astype(str).str.upper().str.strip()
    df["Close"] = pd.to_numeric(df["Close"], errors="coerce")
    df = df.dropna().sort_values("Date")
    return df.groupby("Ticker")["Close"].last().to_dict()


def update_ai_shadow_ledger(
    shadow_pm_json: Path = SHADOW_PM_JSON,
    ledger_json: Path = LEDGER_JSON,
    price_csv: Path = PRICE_CSV,
    initial_capital: float = INITIAL_CAPITAL,
) -> Dict[str, Any]:
    """Mark-to-market & idempotently rebalance the isolated $50K AI Shadow NAV Ledger."""
    if not shadow_pm_json.exists():
        return {"schema": "ai_shadow_ledger.v1", "status": "AWAITING_SHADOW_PM"}

    sp = json.loads(shadow_pm_json.read_text(encoding="utf-8"))
    ld = sp.get("latest_decision") or {}
    asof = str(ld.get("asof_date") or datetime.now(timezone.utc).date().isoformat())
    target_w: Dict[str, float] = {
        str(k).upper(): float(v)
        for k, v in (ld.get("final_weights") or {}).items()
        if float(v or 0.0) > 1e-4
    }
    px_map = _latest_prices(price_csv)

    # Load or initialize ledger
    if ledger_json.exists():
        try:
            state = json.loads(ledger_json.read_text(encoding="utf-8"))
        except Exception:
            state = {}
    else:
        state = {}

    cash = float(state.get("cash", initial_capital))
    positions: Dict[str, Dict[str, Any]] = dict(state.get("positions") or {})
    history: List[Dict[str, Any]] = list(state.get("nav_history") or [])
    trades: List[Dict[str, Any]] = list(state.get("trades") or [])
    last_rebal = str(state.get("last_asof_date") or "")

    # Mark existing positions to latest prices
    mv = 0.0
    for tk, pos in positions.items():
        px = float(px_map.get(tk) or pos.get("last_price") or 0.0)
        pos["last_price"] = round(px, 4)
        pos["market_value"] = round(int(pos["shares"]) * px, 2)
        mv += pos["market_value"]
    equity = cash + mv

    # Rebalance once per new asof_date (idempotent on repeated runs same day!)
    if target_w and asof != last_rebal:
        # 1. SELL exits & trims first
        for tk in list(positions.keys()):
            px = float(px_map.get(tk) or positions[tk].get("last_price") or 0.0)
            if px <= 0:
                continue
            cur_w = (int(positions[tk]["shares"]) * px) / max(equity, 1.0)
            tw = target_w.get(tk, 0.0)
            if tw <= 1e-4:
                qty = int(positions[tk]["shares"])
                proceeds = qty * px * (1.0 - ONE_WAY_FRICTION)
                cash += proceeds
                del positions[tk]
                trades.append({"date": asof, "side": "SELL", "ticker": tk, "shares": qty, "price": round(px, 4), "net_usd": round(proceeds, 2)})
            elif (cur_w - tw) >= REBALANCE_DEADBAND:
                trim_qty = min(int(positions[tk]["shares"]), int(math.floor(((cur_w - tw) * equity) / px)))
                if trim_qty >= 1:
                    proceeds = trim_qty * px * (1.0 - ONE_WAY_FRICTION)
                    cash += proceeds
                    positions[tk]["shares"] = int(positions[tk]["shares"]) - trim_qty
                    trades.append({"date": asof, "side": "SELL", "ticker": tk, "shares": trim_qty, "price": round(px, 4), "net_usd": round(proceeds, 2)})

        # 2. BUY integer shares strictly within available cash (1.0x zero leverage!)
        for tk, tw in sorted(target_w.items(), key=lambda x: -x[1]):
            px = float(px_map.get(tk) or 0.0)
            if px <= 0:
                continue
            cur_qty = int((positions.get(tk) or {}).get("shares", 0))
            cur_w = (cur_qty * px) / max(equity, 1.0)
            if (tw - cur_w) < REBALANCE_DEADBAND and cur_qty > 0:
                continue
            desired_usd = max(0.0, (tw - cur_w) * equity)
            buy_usd = min(desired_usd, cash / (1.0 + ONE_WAY_FRICTION))
            buy_qty = int(math.floor(buy_usd / px))
            if buy_qty >= 1:
                cost = buy_qty * px * (1.0 + ONE_WAY_FRICTION)
                if cost <= cash + 1e-6:
                    cash -= cost
                    old_sh = cur_qty
                    old_avg = float((positions.get(tk) or {}).get("avg_price", px))
                    new_sh = old_sh + buy_qty
                    new_avg = ((old_sh * old_avg) + (buy_qty * px)) / new_sh
                    positions[tk] = {"shares": new_sh, "avg_price": round(new_avg, 4), "last_price": round(px, 4), "market_value": round(new_sh * px, 2)}
                    trades.append({"date": asof, "side": "BUY", "ticker": tk, "shares": buy_qty, "price": round(px, 4), "net_usd": round(-cost, 2)})

    # Recompute final mark-to-market equity
    mv_final = 0.0
    for tk, pos in positions.items():
        px = float(px_map.get(tk) or pos.get("last_price") or 0.0)
        pos["last_price"] = round(px, 4)
        pos["market_value"] = round(int(pos["shares"]) * px, 2)
        mv_final += pos["market_value"]
    final_eq = round(cash + mv_final, 2)
    ret_pct = round((final_eq / initial_capital - 1.0) * 100.0, 2)

    # Upsert today's NAV point
    history = [h for h in history if h.get("date") != asof]
    history.append({"date": asof, "equity": final_eq, "return_pct": ret_pct, "cash": round(cash, 2)})
    history = sorted(history, key=lambda h: str(h.get("date")))[-365:]

    out = {
        "schema": "ai_shadow_ledger.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "last_asof_date": asof,
        "isolated_shadow_only": True,
        "initial_capital": initial_capital,
        "equity": final_eq,
        "cash": round(cash, 2),
        "market_value": round(mv_final, 2),
        "return_pct": ret_pct,
        "friction_bps_one_way": int(ONE_WAY_FRICTION * 10000),
        "integer_shares_only": True,
        "positions": positions,
        "nav_history": history,
        "trades": trades[-100:],
    }
    ledger_json.parent.mkdir(parents=True, exist_ok=True)
    ledger_json.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return out


def main() -> int:
    res = update_ai_shadow_ledger()
    print(f"[OK] AI Shadow $50K Ledger -> {LEDGER_JSON} | asof={res.get('last_asof_date')} equity=${res.get('equity')} ({res.get('return_pct', 0):+.2f}%)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
