#!/usr/bin/env python3
"""QuantStats-Grade Institutional Risk & Reward Analytics Engine (Pure NumPy/Pandas, Zero Bloat).

Inspired by `ranaroussi/quantstats` (8,000+ GitHub stars), implemented cleanly with pure NumPy/Math
so it remains 100% compatible with Python 3.12 + pandas 3.0 and adds zero CI overhead.

Computes 16 hedge-fund tearsheet metrics across ALL 30 strategies in
`dashboard/data/strategy_history_tearsheets.json`:
  - Sharpe, Sortino, Calmar, Recovery Factor
  - Omega Ratio, Tail Ratio (P95 / |P5|), Common Sense Ratio (Tail * Profit Factor)
  - Monthly VaR 95%, Monthly CVaR 95% (Expected Shortfall)
  - Ulcer Index & Ulcer Performance Index (UPI)
  - Profit Factor, Payoff Ratio (Avg Win / |Avg Loss|), Monthly Win Rate
  - Skewness, Excess Kurtosis, Best/Worst Month, Max Consecutive Losing Months

Output: `dashboard/data/quantstats_tearsheet_metrics.json` (read by `strategy_lab.html`
for the QuantStats Risk Matrix & 1-Click Standalone Institutional HTML Tearsheet Exporter).
"""
from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "dashboard" / "data"
TEARSHEETS_PATH = DATA_DIR / "strategy_history_tearsheets.json"
OUT_PATH = DATA_DIR / "quantstats_tearsheet_metrics.json"

RF_ANN = 0.026  # 2017-2026 mean 3M T-bill (^IRX) ~2.6%/yr
RF_MONTHLY = (1.0 + RF_ANN) ** (1.0 / 12.0) - 1.0


def compute_quantstats_metrics(monthly_returns: List[float], overall: Dict[str, Any]) -> Dict[str, Any]:
    r = np.asarray(monthly_returns, dtype=float)
    r = r[np.isfinite(r)]
    n = len(r)
    if n < 6:
        return {}

    excess = r - RF_MONTHLY
    mean_m = float(np.mean(r))
    std_m = float(np.std(r, ddof=1)) if n > 1 else 0.0
    ann_ret = float(overall.get("cagr_pct") or ((np.prod(1.0 + r) ** (12.0 / n) - 1.0) * 100.0)) / 100.0
    tot_ret = float(overall.get("return_pct") or ((np.prod(1.0 + r) - 1.0) * 100.0)) / 100.0
    mdd_daily = float(overall.get("mdd_pct") or 0.0) / 100.0

    # Downside deviation (Sortino, MAR = RF_MONTHLY)
    down = np.minimum(0.0, excess)
    down_dev_ann = float(np.sqrt(np.mean(down ** 2)) * math.sqrt(12.0))
    sortino = (ann_ret - RF_ANN) / down_dev_ann if down_dev_ann > 1e-8 else 0.0

    # Omega Ratio (threshold = RF_MONTHLY)
    gains_ex = float(np.sum(np.maximum(0.0, excess)))
    losses_ex = float(np.sum(np.maximum(0.0, -excess)))
    omega = gains_ex / losses_ex if losses_ex > 1e-8 else 9.99

    # Tail Ratio (P95 / |P5|)
    p95 = float(np.percentile(r, 95))
    p05 = float(np.percentile(r, 5))
    tail_ratio = p95 / abs(p05) if abs(p05) > 1e-8 else 5.0

    # Monthly Historical VaR 95% & CVaR 95% (Expected Shortfall)
    var_95 = p05
    tail_slice = r[r <= p05]
    cvar_95 = float(np.mean(tail_slice)) if len(tail_slice) else p05

    # Ulcer Index (RMS of monthly drawdowns) & Ulcer Performance Index (UPI)
    eq = np.cumprod(1.0 + r)
    peaks = np.maximum.accumulate(eq)
    dds = eq / peaks - 1.0
    ulcer_idx = float(np.sqrt(np.mean(dds ** 2)))
    upi = (ann_ret - RF_ANN) / ulcer_idx if ulcer_idx > 1e-8 else 0.0

    # Profit Factor, Payoff Ratio, Win Rate, Common Sense Ratio
    pos = r[r > 0]
    neg = r[r < 0]
    sum_pos = float(np.sum(pos)) if len(pos) else 0.0
    sum_neg = float(abs(np.sum(neg))) if len(neg) else 0.0
    profit_factor = sum_pos / sum_neg if sum_neg > 1e-8 else 9.99
    avg_win = float(np.mean(pos)) if len(pos) else 0.0
    avg_loss = float(abs(np.mean(neg))) if len(neg) else 0.0
    payoff_ratio = avg_win / avg_loss if avg_loss > 1e-8 else 5.0
    win_rate = float(len(pos) / n)
    common_sense = tail_ratio * profit_factor

    # Skewness & Excess Kurtosis
    if std_m > 1e-8:
        z = (r - mean_m) / std_m
        skew = float(np.mean(z ** 3))
        kurt = float(np.mean(z ** 4) - 3.0)
    else:
        skew, kurt = 0.0, 0.0

    # Max consecutive losing months
    max_streak = 0
    cur_streak = 0
    for v in r:
        if v < 0:
            cur_streak += 1
            if cur_streak > max_streak:
                max_streak = cur_streak
        else:
            cur_streak = 0

    recovery_factor = tot_ret / abs(mdd_daily) if abs(mdd_daily) > 1e-6 else 0.0

    # Composite Institutional Grade
    sharpe_val = float(overall.get("sharpe") or 0.0)
    if sharpe_val >= 1.45 and sortino >= 2.0 and ulcer_idx <= 0.04:
        grade = "S · 顶级机构"
    elif sharpe_val >= 1.10 and sortino >= 1.5 and ulcer_idx <= 0.055:
        grade = "A+ · 卓越稳健"
    elif sharpe_val >= 0.85 and sortino >= 1.1:
        grade = "A · 优秀"
    elif sharpe_val >= 0.60:
        grade = "B · 合格"
    else:
        grade = "C · 偏波动"

    return {
        "months": n,
        "cagr_pct": round(ann_ret * 100.0, 2),
        "total_return_pct": round(tot_ret * 100.0, 2),
        "sharpe": round(sharpe_val, 3),
        "sortino": round(sortino, 3),
        "calmar": round(float(overall.get("calmar") or 0.0), 2),
        "mdd_pct": round(mdd_daily * 100.0, 2),
        "omega": round(min(omega, 9.99), 2),
        "tail_ratio": round(min(tail_ratio, 9.99), 2),
        "common_sense_ratio": round(min(common_sense, 25.0), 2),
        "var_95_monthly_pct": round(var_95 * 100.0, 2),
        "cvar_95_monthly_pct": round(cvar_95 * 100.0, 2),
        "ulcer_index_pct": round(ulcer_idx * 100.0, 2),
        "upi": round(upi, 2),
        "profit_factor": round(min(profit_factor, 9.99), 2),
        "payoff_ratio": round(min(payoff_ratio, 9.99), 2),
        "win_rate_pct": round(win_rate * 100.0, 1),
        "recovery_factor": round(recovery_factor, 2),
        "skew": round(skew, 2),
        "kurtosis": round(kurt, 2),
        "best_month_pct": round(float(np.max(r)) * 100.0, 2),
        "worst_month_pct": round(float(np.min(r)) * 100.0, 2),
        "max_consec_loss_months": int(max_streak),
        "grade_zh": grade,
    }


def build_quantstats_json(in_path: Path = TEARSHEETS_PATH, out_path: Path = OUT_PATH) -> Dict[str, Any]:
    raw = json.loads(in_path.read_text(encoding="utf-8"))
    rows: List[Dict[str, Any]] = []
    for s in raw.get("strategies") or []:
        m_rets = [float(m.get("return_pct") or 0.0) / 100.0 for m in (s.get("monthly_detail") or [])]
        metrics = compute_quantstats_metrics(m_rets, s.get("overall") or {})
        if not metrics:
            continue
        rows.append({
            "id": s.get("id"),
            "role": s.get("role") or "",
            "start_date": s.get("start_date"),
            "end_date": s.get("end_date"),
            **metrics,
        })
    rows.sort(key=lambda x: (-float(x.get("sortino") or 0.0), -float(x.get("sharpe") or 0.0)))
    payload = {
        "schema": "quantstats_tearsheet_metrics.v1",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "window_start": raw.get("window_start"),
        "window_end": raw.get("window_end"),
        "rf_annual_pct": round(RF_ANN * 100.0, 2),
        "strategy_count": len(rows),
        "strategies": rows,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload


def main() -> int:
    res = build_quantstats_json()
    top = res["strategies"][0] if res["strategies"] else {}
    print(
        f"[OK] QuantStats 30-Strategy Risk Matrix -> {OUT_PATH} "
        f"(count={res['strategy_count']}, top_sortino={top.get('id')} {top.get('sortino')})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
