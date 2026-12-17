#!/usr/bin/env python3
"""Almgren-Chriss Square-Root Market Impact & ADV Liquidity Capacity Estimator (MCP Tool #12).

Strictly local, $0 free computation reading `quant_factor_price_history.csv` (Close * Volume):
  - 20-day Average Daily Dollar Volume (ADV20 in USD)
  - Order Participation Rate = order_notional_usd / ADV20
  - Square-root temporary market impact (bps):
      impact_bps = spread_floor_bps + 10000 * Y * sigma_daily * sqrt(participation)
  - Automatic execution mode recommendation:
      - `ILLIQUID_REJECT` : ADV20 < $20M or participation > 1.0% ADV
      - `twap2`           : order_usd >= $15,000 or participation >= 0.15% ADV
      - `limit`           : liquid standard order (09:35-09:45 ET marketable limit collar)
  - Safe Strategy AUM Capacity at 0.5% ADV cap (estimates max portfolio scale before slippage erodes edge).
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PRICE_CSV = ROOT / "quant_factor_price_history.csv"

MIN_ADV20_USD = 20_000_000.0
MAX_PARTICIPATION_REJECT = 0.01   # 1.0% of daily dollar volume -> illiquid reject
TWAP_PARTICIPATION_TRIG = 0.0015  # 0.15% of ADV -> recommend 2-tranche TWAP
TWAP_NOTIONAL_TRIG = 15_000.0
Y_IMPACT_COEFF = 0.50             # Institutional square-root impact constant (Almgren-Chriss)


def estimate_execution_slippage(
    target_weights: Dict[str, float],
    equity_usd: float = 50_000.0,
    price_csv: Path = DEFAULT_PRICE_CSV,
) -> Dict[str, Any]:
    """Estimate one-way slippage (bps & USD), ADV20 liquidity & execution mode per ticker."""
    clean_w = {
        str(k).strip().upper(): float(v)
        for k, v in (target_weights or {}).items()
        if isinstance(v, (int, float)) and math.isfinite(float(v)) and float(v) > 1e-6
    }
    if not clean_w:
        return {"error": "target_weights must contain at least one positive weight"}
    if not price_csv.exists():
        return {"error": f"price history not found: {price_csv}"}

    df = pd.read_csv(price_csv, usecols=["Date", "Ticker", "Close", "Volume"])
    df["Ticker"] = df["Ticker"].astype(str).str.upper().str.strip()
    df = df[df["Ticker"].isin(clean_w.keys())].copy()
    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    df["Close"] = pd.to_numeric(df["Close"], errors="coerce")
    df["Volume"] = pd.to_numeric(df["Volume"], errors="coerce").fillna(0.0)
    df = df.dropna(subset=["Date", "Close"]).sort_values("Date")

    items: List[Dict[str, Any]] = []
    total_notional = 0.0
    total_slip_usd = 0.0
    bottleneck_cap_usd = float("inf")
    illiquid_flags: List[str] = []

    for tk, w in sorted(clean_w.items(), key=lambda x: -x[1]):
        notional = float(equity_usd) * w
        total_notional += notional
        sub = df[df["Ticker"] == tk].tail(65)
        if len(sub) < 10:
            items.append({
                "ticker": tk, "weight_pct": round(w * 100.0, 2), "order_usd": round(notional, 2),
                "adv20_m_usd": None, "est_slippage_bps": None, "recommended_mode": "UNKNOWN_NO_DATA",
            })
            continue

        dollar_vol = (sub["Close"] * sub["Volume"]).tail(20)
        adv20 = float(dollar_vol.mean())
        rets = sub["Close"].pct_change().dropna()
        sig_d = float(rets.tail(60).std()) if len(rets) >= 10 else 0.015
        if not math.isfinite(sig_d) or sig_d <= 0:
            sig_d = 0.015

        part = (notional / adv20) if adv20 > 1.0 else 1.0
        # Spread floor: ultra-liquid ETFs/mega-caps ~2 bps, smaller names ~5-8 bps
        spread_bps = 2.0 if adv20 >= 250_000_000 else (4.0 if adv20 >= 50_000_000 else 8.0)
        impact_bps = spread_bps + 10_000.0 * Y_IMPACT_COEFF * sig_d * math.sqrt(max(part, 0.0))
        impact_bps = round(min(250.0, impact_bps), 2)
        slip_usd = round(notional * (impact_bps / 10_000.0), 2)
        total_slip_usd += slip_usd

        if adv20 < MIN_ADV20_USD or part > MAX_PARTICIPATION_REJECT:
            rec_mode = "ILLIQUID_REJECT"
            illiquid_flags.append(f"{tk} (ADV20=${adv20/1e6:.1f}M, part={part*100:.2f}%)")
        elif notional >= TWAP_NOTIONAL_TRIG or part >= TWAP_PARTICIPATION_TRIG:
            rec_mode = "twap2"
        else:
            rec_mode = "limit"

        # Max safe portfolio AUM before this single position hits 0.5% ADV participation
        if w > 1e-6 and adv20 > 0:
            cap_for_tk = (0.005 * adv20) / w
            bottleneck_cap_usd = min(bottleneck_cap_usd, cap_for_tk)

        items.append({
            "ticker": tk,
            "weight_pct": round(w * 100.0, 2),
            "order_usd": round(notional, 2),
            "adv20_m_usd": round(adv20 / 1e6, 2),
            "participation_pct": round(part * 100.0, 4),
            "daily_vol_pct": round(sig_d * 100.0, 2),
            "est_slippage_bps": impact_bps,
            "est_slippage_usd": slip_usd,
            "recommended_mode": rec_mode,
        })

    w_avg_bps = round((total_slip_usd / max(total_notional, 1.0)) * 10_000.0, 2)
    safe_cap_m = round(bottleneck_cap_usd / 1e6, 2) if math.isfinite(bottleneck_cap_usd) else None
    return {
        "schema": "ai_liquidity_impact.v1",
        "equity_usd": round(float(equity_usd), 2),
        "total_order_usd": round(total_notional, 2),
        "weighted_est_slippage_bps": w_avg_bps,
        "total_est_slippage_usd": round(total_slip_usd, 2),
        "est_max_safe_aum_m_usd": safe_cap_m,
        "illiquid_warnings": illiquid_flags,
        "orders": items,
    }
