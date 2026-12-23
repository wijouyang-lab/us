#!/usr/bin/env python3
"""Proactive Human-in-the-Loop Risk & AI Proposal Alert Monitor (Strictly Read-Only).

Checks 5 high-signal operational & market conditions and dispatches deduplicated `$0` mobile alerts
(via notifications/alert_dispatcher.py) + persists dashboard/data/risk_alerts.json:
  1. Regime Boundary Proximity: SPY within ±1.2% of SMA200*0.985 (bear) or SMA200*1.015 (bull)
  2. Near Stop-Loss Warning: any open position within 3.0% of its active GTC or trailing stop
  3. Macro Crisis Resonance: 3-in-1 crisis radar in DANGER or Kritzman Absorption Ratio >= 85%
  4. AI Shadow PM Material Proposal: AI proposes >= 5% weight deviation or ticker veto (Human-in-the-Loop!)
  5. Kill Switch / Pipeline Health Breach: broker Kill Switch triggered or critical feed failure
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DATA_DIR = ROOT / "dashboard" / "data"
OUT_JSON = DATA_DIR / "risk_alerts.json"
STATE_JSON = DATA_DIR / "risk_alert_state.json"
PRICE_CSV = ROOT / "quant_factor_price_history.csv"


def _load(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _spy_regime_proximity(price_csv: Path) -> Optional[Dict[str, Any]]:
    if not price_csv.exists():
        return None
    try:
        df = pd.read_csv(price_csv, usecols=["Date", "Ticker", "Close"])
        spy = df[df["Ticker"].astype(str).str.upper() == "SPY"].copy()
        spy["Date"] = pd.to_datetime(spy["Date"], errors="coerce")
        spy["Close"] = pd.to_numeric(spy["Close"], errors="coerce")
        spy = spy.dropna().sort_values("Date")
        if len(spy) < 200:
            return None
        px = float(spy["Close"].iloc[-1])
        sma200 = float(spy["Close"].tail(200).mean())
        bull_line = sma200 * 1.015
        bear_line = sma200 * 0.985
        dist_bull_pct = (px / bull_line - 1.0) * 100.0
        dist_bear_pct = (px / bear_line - 1.0) * 100.0
        return {
            "spy_close": round(px, 2),
            "sma200": round(sma200, 2),
            "bull_line": round(bull_line, 2),
            "bear_line": round(bear_line, 2),
            "dist_to_bull_pct": round(dist_bull_pct, 2),
            "dist_to_bear_pct": round(dist_bear_pct, 2),
            "near_bull_flip": abs(dist_bull_pct) <= 1.2,
            "near_bear_flip": abs(dist_bear_pct) <= 1.2,
        }
    except Exception:
        return None


def evaluate_proactive_alerts(
    data_dir: Path = DATA_DIR,
    price_csv: Path = PRICE_CSV,
    out_json: Optional[Path] = OUT_JSON,
    state_json: Optional[Path] = STATE_JSON,
    dispatch: bool = False,
) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    today_utc = now.date().isoformat()
    alerts: List[Dict[str, Any]] = []

    bp = _load(data_dir / "broker_paper.json")
    mom = _load(data_dir / "mom_stop12_5.json")
    risk = _load(data_dir / "macro_risk_radar.json")
    sec = _load(data_dir / "sector_rotation.json")
    ai_pm = _load(data_dir / "ai_shadow_pm.json")

    # 1. Regime boundary proximity
    prox = _spy_regime_proximity(price_csv)
    if prox:
        if prox["near_bull_flip"]:
            alerts.append({
                "key": f"regime_near_bull_{today_utc}",
                "severity": "warn",
                "category": "regime_boundary",
                "title": "牛熊临界预警：SPY 逼近 200日线+1.5% 转牛线",
                "detail": f"SPY ${prox['spy_close']} vs 转牛线 ${prox['bull_line']} (仅差 {prox['dist_to_bull_pct']:+.2f}%)，关注潜在转牛入场切换",
            })
        if prox["near_bear_flip"]:
            alerts.append({
                "key": f"regime_near_bear_{today_utc}",
                "severity": "warn",
                "category": "regime_boundary",
                "title": "牛熊临界预警：SPY 逼近 200日线-1.5% 转熊线",
                "detail": f"SPY ${prox['spy_close']} vs 转熊线 ${prox['bear_line']} (仅差 {prox['dist_to_bear_pct']:+.2f}%)，关注潜在转熊清仓切换",
            })

    # 2. Near Stop-Loss (< 3.0% cushion) across Broker or CSV positions
    for p in (bp.get("positions") or []):
        cush = p.get("stop_cushion_pct")
        if cush is not None and float(cush) <= 3.0:
            sym = str(p.get("symbol") or "").upper()
            alerts.append({
                "key": f"near_stop_{sym}_{today_utc}",
                "severity": "high",
                "category": "stop_proximity",
                "title": f"临近硬止损预警：{sym} 安全垫仅剩 {float(cush):.2f}%",
                "detail": f"现价 ${p.get('current_price')} vs 券商 GTC 止损价 ${p.get('open_stop_price')}（{p.get('stop_policy')}）",
            })

    raw_mom_pos = (mom.get("portfolio") or {}).get("positions") or mom.get("positions") or []
    for p in raw_mom_pos:
        if str(p.get("status", "OPEN")).upper() != "OPEN":
            continue
        sp = float(p.get("stop_price") or 0.0)
        lp = float(p.get("last_price") or 0.0)
        if sp > 0 and lp > 0:
            cush = (lp - sp) / lp * 100.0
            if cush <= 3.0:
                sym = str(p.get("ticker") or "").upper()
                alerts.append({
                    "key": f"near_trail_{sym}_{today_utc}",
                    "severity": "high",
                    "category": "stop_proximity",
                    "title": f"临近移动止损预警：{sym} 距 20日止损仅 {cush:.2f}%",
                    "detail": f"现价 ${lp:.2f} vs 移动止损线 ${sp:.2f}",
                })

    # 3. Macro Crisis Resonance or Kritzman AR >= 85%
    ov = risk.get("overall") or {}
    ar_pct = ((sec.get("absorption_ratio") or {}).get("latest") or {}).get("ar_pct")
    if str(ov.get("level") or "").lower() == "danger":
        alerts.append({
            "key": f"macro_crisis_danger_{today_utc}",
            "severity": "high",
            "category": "macro_crisis",
            "title": f"华尔街危机三合一红灯共振：{ov.get('label_zh', '高危')}",
            "detail": f"HY OAS {(risk.get('hy_oas') or {}).get('latest')}% · 10Y-2Y {(risk.get('yield_curve_10y2y') or {}).get('latest')}% · VIX/3M {(risk.get('vix_term_structure') or {}).get('latest')}x",
        })
    if ar_pct is not None and float(ar_pct) >= 85.0:
        alerts.append({
            "key": f"kritzman_ar_high_{today_utc}",
            "severity": "warn",
            "category": "macro_crisis",
            "title": f"系统性风险高度聚集：Kritzman 吸收率 {float(ar_pct):.1f}% (≥85%)",
            "detail": "标普 10 大行业高度同涨同跌，注意尾部流动性风险",
        })

    # 4. AI Shadow PM Human-in-the-Loop Proposal Notification
    ld = ai_pm.get("latest_decision") or {}
    dev = float(ld.get("deviation_vs_x16_pct") or 0.0)
    vetoes = ld.get("vetoed_tickers") or []
    if dev >= 5.0 or vetoes:
        alerts.append({
            "key": f"ai_pm_proposal_{ld.get('asof_date', today_utc)}",
            "severity": "info",
            "category": "ai_pm_approval",
            "title": f"🤖 AI 影子操盘手提出偏离建议（偏离度 {dev:.1f}%）",
            "detail": f"模式 {ld.get('mode')} · 否决 {vetoes or '无'} · 置信度 {ld.get('confidence')} · {str(ld.get('thesis') or '')[:120]}",
        })

    # 5. Kill Switch Active Breach
    ks = bp.get("kill_switch") or {}
    if ks.get("triggered"):
        alerts.append({
            "key": f"kill_switch_{today_utc}",
            "severity": "critical",
            "category": "kill_switch",
            "title": "🚨 账户级 Kill Switch 已触发熔断",
            "detail": " | ".join(str(r) for r in (ks.get("reasons") or [])) or "Kill Switch triggered",
        })

    # Deduplicated mobile push dispatch (never spams the same alert key twice!)
    sent_keys: List[str] = []
    state = _load(state_json) if state_json is not None else {}
    already_sent = set(state.get("sent_keys") or [])
    if dispatch and alerts:
        try:
            from notifications.alert_dispatcher import send_alert
            for al in alerts:
                if al["key"] in already_sent:
                    continue
                prio = "urgent" if al["severity"] in ("critical", "high") else "default"
                res = send_alert(al["title"], al["detail"], priority=prio, tags=["rotating_light" if prio == "urgent" else "bell"])
                if res.get("dispatched"):
                    sent_keys.append(al["key"])
                    already_sent.add(al["key"])
        except Exception:
            pass
        if sent_keys and state_json is not None:
            state_json.parent.mkdir(parents=True, exist_ok=True)
            state_json.write_text(
                json.dumps({"updated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "sent_keys": sorted(already_sent)[-200:]}, indent=2) + "\n",
                encoding="utf-8",
            )

    payload = {
        "schema": 1,
        "generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "spy_regime_proximity": prox,
        "alert_count": len(alerts),
        "dispatched_count": len(sent_keys),
        "alerts": alerts,
    }
    if out_json is not None:
        out_json.parent.mkdir(parents=True, exist_ok=True)
        out_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Run proactive read-only risk & AI-PM alert monitor")
    ap.add_argument("--dispatch", action="store_true", help="Send deduplicated mobile notifications via configured channels")
    args = ap.parse_args(argv)
    rep = evaluate_proactive_alerts(dispatch=bool(args.dispatch))
    print(f"[OK] Proactive Risk Monitor -> alerts={rep['alert_count']}, dispatched={rep['dispatched_count']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
