#!/usr/bin/env python3
"""Automated Weekly Quant Health, Attribution & Promotion-Gate Digest Generator.

Read-only on production ledgers. Synthesizes:
  - dashboard/data/mom_stop12_5.json
  - dashboard/data/x11_shadow_race.json
  - dashboard/data/reconcile_audit.json
into dashboard/data/weekly_digest.json for the homepage collapsible digest card and optional weekly push.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Dict, Optional

ROOT = Path(__file__).resolve().parent.parent
SHADOW_INCEPTION_DATE = date(2026, 12, 10)  # X16_THERM R85 shadow inception date
PROMOTION_MIN_DAYS = 90


def build_weekly_digest(root: Path = ROOT, out_path: Optional[Path] = None) -> Dict[str, object]:
    dash_p = root / "dashboard" / "data" / "mom_stop12_5.json"
    race_p = root / "dashboard" / "data" / "x11_shadow_race.json"
    audit_p = root / "dashboard" / "data" / "reconcile_audit.json"
    target = out_path or (root / "dashboard" / "data" / "weekly_digest.json")

    dash = json.loads(dash_p.read_text(encoding="utf-8")) if dash_p.exists() else {}
    race = json.loads(race_p.read_text(encoding="utf-8")) if race_p.exists() else {}
    audit = json.loads(audit_p.read_text(encoding="utf-8")) if audit_p.exists() else {}

    by_id = {s["id"]: s for s in race.get("strategies", []) if isinstance(s, dict) and s.get("id")}
    spy = race.get("spy_benchmark") or {}
    active_id = str((dash.get("strategy") or {}).get("id") or "X16_THERM")
    active_s = by_id.get(active_id) or by_id.get("X16_THERM") or {}
    x15_s = by_id.get("X15_APEX") or {}
    therm_s = by_id.get("X16_THERM") or {}
    ibit_s = by_id.get("X16_THERM_IBIT5") or {}

    asof_str = str(race.get("asof_date") or dash.get("signals", {}).get("asof_date") or date.today().isoformat())
    try:
        asof_d = date.fromisoformat(asof_str[:10])
    except Exception:
        asof_d = date.today()
    days_obs = max(1, (asof_d - SHADOW_INCEPTION_DATE).days + 1)

    active_ytd = active_s.get("ytd_return_pct")
    x15_ytd = x15_s.get("ytd_return_pct")
    spy_ytd = spy.get("ytd_return_pct")
    therm_ytd = therm_s.get("ytd_return_pct")
    ibit_ytd = ibit_s.get("ytd_return_pct")

    cand_id = "X16_THERM_IBIT5" if active_id == "X16_THERM" else "X16_THERM"
    cand_ytd = ibit_ytd if cand_id == "X16_THERM_IBIT5" else therm_ytd

    alpha_vs_spy = round(float(active_ytd) - float(spy_ytd), 2) if (active_ytd is not None and spy_ytd is not None) else None
    cand_edge = round(float(cand_ytd) - float(active_ytd), 2) if (cand_ytd is not None and active_ytd is not None) else None

    sig = dash.get("signals") or {}
    th = sig.get("thermometer") or {}
    ep = audit.get("equity_parity") or {}
    pp = audit.get("position_parity") or {}
    rh = audit.get("rolling_health") or {}

    regime = str(dash.get("regime") or "UNKNOWN")
    th_score = th.get("score_100")
    health_status = str(audit.get("health_status") or "AWAITING_BROKER")
    sessions_tracked = int(rh.get("sessions_tracked") or 0)
    max_drift = float(rh.get("max_abs_equity_diff_pct") or 0.0)
    slip_bps = pp.get("weighted_slippage_bps")

    headline_zh = (
        f"截至 {asof_str}，主策略 {active_id} 处于 {regime} 状态"
        + (f"（5因子温度计 {th_score}/100）" if th_score is not None else "")
        + f"，2026 YTD 收益 {active_ytd:+.2f}%（跑赢大盘 SPY {alpha_vs_spy:+.2f}%）。"
        if (active_ytd is not None and alpha_vs_spy is not None)
        else f"截至 {asof_str}，主策略 {active_id} 处于 {regime} 状态。"
    )
    headline_zh += (
        f" 双账本对账状态 {health_status}（已连续追踪 {sessions_tracked} 交易日，最大偏差 {max_drift:.2f}%）。"
        f" 影子挑战者 {cand_id} 已观察第 {days_obs}/{PROMOTION_MIN_DAYS} 天。"
    )

    payload = {
        "schema": 1,
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "asof_date": asof_str,
        "regime": regime,
        "thermometer_score_100": th_score,
        "implied_corr_10d": th.get("implied_corr_10d"),
        "headline_zh": headline_zh,
        "standings": {
            "active_id": active_id,
            "active_ytd_pct": active_ytd,
            "x15_ytd_pct": x15_ytd,
            "x16_therm_ytd_pct": therm_ytd,
            "x16_ibit5_ytd_pct": ibit_ytd,
            "spy_ytd_pct": spy_ytd,
            "alpha_vs_spy_pct": alpha_vs_spy,
        },
        "promotion_gate": {
            "candidate_id": cand_id,
            "inception_date": SHADOW_INCEPTION_DATE.isoformat(),
            "days_observed": days_obs,
            "min_days_required": PROMOTION_MIN_DAYS,
            "days_remaining": max(0, PROMOTION_MIN_DAYS - days_obs),
            "ytd_edge_pct": cand_edge,
            "eligible_for_review": bool(days_obs >= PROMOTION_MIN_DAYS and (cand_edge or 0.0) > 0.0),
        },
        "reconcile": {
            "health_status": health_status,
            "csv_equity": ep.get("csv_equity"),
            "broker_equity": ep.get("broker_equity"),
            "diff_pct": ep.get("diff_pct"),
            "sessions_tracked": sessions_tracked,
            "max_abs_diff_pct": max_drift,
            "weighted_slippage_bps": slip_bps,
        },
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return payload


def main() -> int:
    res = build_weekly_digest()
    print("[Weekly Digest]", res["headline_zh"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
