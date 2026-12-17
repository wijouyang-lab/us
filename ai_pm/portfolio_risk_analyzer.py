#!/usr/bin/env python3
"""Pure-NumPy Quantitative Portfolio Risk, VaR, Beta & Euler Risk Contribution Analyzer (MCP Tool #11).

Allows any AI Portfolio Manager to quantitatively audit ANY proposed `target_weights` dict BEFORE
submitting a proposal (100% local, $0 free, reads quant_factor_price_history.csv):
  - Realized 60-day annualized portfolio volatility (%)
  - Historical 95% 1-day VaR and CVaR (% and USD)
  - Causal 60-day Portfolio Beta to SPY
  - Pairwise correlation scan (warns on any pair with 60d corr >= 0.75)
  - Exact Euler Marginal & Percentage Risk Contribution per position (sum = 100%)
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PRICE_CSV = ROOT / "quant_factor_price_history.csv"


def analyze_portfolio_risk(
    target_weights: Dict[str, float],
    equity_usd: float = 50000.0,
    lookback_days: int = 60,
    price_csv: Path = DEFAULT_PRICE_CSV,
) -> Dict[str, Any]:
    """Compute covariance vol, 95% VaR/CVaR, SPY beta, high-corr pairs & Euler risk contributions."""
    clean_w = {
        str(k).strip().upper(): float(v)
        for k, v in (target_weights or {}).items()
        if isinstance(v, (int, float)) and math.isfinite(float(v)) and float(v) > 1e-6
    }
    if not clean_w:
        return {"error": "target_weights must contain at least one positive weight"}
    if not price_csv.exists():
        return {"error": f"price history not found: {price_csv}"}

    need_tks = sorted(set(clean_w.keys()) | {"SPY"})
    df = pd.read_csv(price_csv, usecols=["Date", "Ticker", "Close"])
    df["Ticker"] = df["Ticker"].astype(str).str.upper().str.strip()
    df = df[df["Ticker"].isin(need_tks)].copy()
    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    df["Close"] = pd.to_numeric(df["Close"], errors="coerce")
    piv = df.dropna().pivot_table(index="Date", columns="Ticker", values="Close", aggfunc="last").sort_index().ffill()
    rets = piv.pct_change().dropna(how="all").tail(max(20, int(lookback_days)))

    present = [t for t in clean_w.keys() if t in rets.columns and rets[t].dropna().shape[0] >= 20]
    missing = [t for t in clean_w.keys() if t not in present]
    if not present:
        return {"error": "none of the proposed tickers have >=20d local price history", "missing_tickers": missing}

    sub = rets[present].fillna(0.0)
    w_vec = np.array([clean_w[t] for t in present], dtype=float)
    port_r = sub.values @ w_vec

    # Volatility & Euler Risk Decomposition
    cov_d = np.cov(sub.values.T) if len(present) > 1 else np.array([[float(np.var(sub.values, ddof=1))]])
    if cov_d.ndim == 0:
        cov_d = np.array([[float(cov_d)]])
    cov_ann = cov_d * 252.0
    port_var_ann = max(float(w_vec @ cov_ann @ w_vec), 1e-12)
    port_vol_ann = math.sqrt(port_var_ann)

    # Marginal Contribution to Risk: (Sigma @ w) / sigma_p ; Risk Contrib_i = w_i * MCR_i
    mcr = (cov_ann @ w_vec) / port_vol_ann
    rc_abs = w_vec * mcr
    rc_pct = (rc_abs / max(float(np.sum(rc_abs)), 1e-12)) * 100.0

    # Historical 95% 1-day VaR & CVaR
    q05 = float(np.percentile(port_r, 5))
    tail = port_r[port_r <= q05]
    cvar05 = float(tail.mean()) if len(tail) else q05

    # Causal Beta to SPY
    beta_spy: Optional[float] = None
    if "SPY" in rets.columns:
        spy_r = rets["SPY"].reindex(sub.index).fillna(0.0).values
        var_spy = float(np.var(spy_r, ddof=1))
        if var_spy > 1e-12:
            beta_spy = round(float(np.cov(port_r, spy_r)[0, 1] / var_spy), 3)

    # High-Correlation Concentration Scan (>= 0.75)
    high_corr_pairs: List[Dict[str, Any]] = []
    if len(present) >= 2:
        corr_m = np.corrcoef(sub.values.T)
        for i in range(len(present)):
            for j in range(i + 1, len(present)):
                c = float(corr_m[i, j])
                if math.isfinite(c) and c >= 0.75:
                    high_corr_pairs.append({
                        "pair": f"{present[i]}-{present[j]}",
                        "corr_60d": round(c, 3),
                        "combined_weight_pct": round((w_vec[i] + w_vec[j]) * 100.0, 2),
                    })
        high_corr_pairs.sort(key=lambda x: -x["corr_60d"])

    euler_breakdown = [
        {
            "ticker": tk,
            "weight_pct": round(float(w_vec[idx]) * 100.0, 2),
            "risk_contrib_pct": round(float(rc_pct[idx]), 2),
            "asset_vol_ann_pct": round(math.sqrt(max(float(cov_ann[idx, idx]), 0.0)) * 100.0, 2),
        }
        for idx, tk in enumerate(present)
    ]
    euler_breakdown.sort(key=lambda x: -x["risk_contrib_pct"])

    return {
        "schema": "ai_portfolio_risk_analysis.v1",
        "lookback_days": int(len(sub)),
        "equity_usd": round(float(equity_usd), 2),
        "gross_exposure_pct": round(float(np.sum(w_vec)) * 100.0, 2),
        "ann_vol_pct": round(port_vol_ann * 100.0, 2),
        "var_95_1d_pct": round(q05 * 100.0, 3),
        "var_95_1d_usd": round(q05 * float(equity_usd), 2),
        "cvar_95_1d_pct": round(cvar05 * 100.0, 3),
        "cvar_95_1d_usd": round(cvar05 * float(equity_usd), 2),
        "beta_vs_spy": beta_spy,
        "high_correlation_warnings": high_corr_pairs,
        "euler_risk_contributions": euler_breakdown,
        "missing_tickers": missing,
    }
