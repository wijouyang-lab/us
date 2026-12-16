#!/usr/bin/env python3
"""Zero-dependency pluggable event notifier for X15_APEX (Telegram / Feishu / DingTalk / Discord / Bark).

Graceful no-op when no notification secrets are configured (always exits 0 so CI never breaks).
Only alerts on material events in --check-events mode (zero spam):
  - New PENDING_NEXT_OPEN orders (month-end rebalance / stop-out / bear purge)
  - Live broker order submissions, guardrail blocks, or macro shock pause
  - Dual-ledger reconciliation drift (ATTENTION_DRIFT or |diff| > 1.5%)
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Dict, List, Optional
from urllib.parse import quote

import requests

ROOT = Path(__file__).resolve().parent.parent


def detect_material_events(root: Path = ROOT) -> List[str]:
    """Inspect dashboard JSON snapshots and return plain-Chinese alert lines for material events only."""
    events: List[str] = []
    dash_p = root / "dashboard" / "data" / "mom_stop12_5.json"
    broker_p = root / "dashboard" / "data" / "broker_paper.json"
    audit_p = root / "dashboard" / "data" / "reconcile_audit.json"

    if dash_p.exists():
        d = json.loads(dash_p.read_text(encoding="utf-8"))
        pend = [o for o in (d.get("portfolio", {}).get("pending_orders") or []) if o.get("status") == "PENDING_NEXT_OPEN"]
        if pend:
            syms = ", ".join(f"{o.get('side')} {o.get('ticker')}" for o in pend[:6])
            events.append(f"📋 新挂单待开盘执行 ({len(pend)} 笔)：{syms}")
        th = (d.get("signals") or {}).get("thermometer") or {}
        if th.get("corr_gate_active"):
            events.append(f"🚨 隐含相关性危机门触发：{th.get('implied_corr_10d')} > 0.45（市场进入系统性共振）")

    if broker_p.exists():
        b = json.loads(broker_p.read_text(encoding="utf-8"))
        ks = b.get("kill_switch") or {}
        if ks.get("triggered"):
            ks_reasons = "; ".join(str(x) for x in (ks.get("reasons") or [])[:4])
            events.append(f"🚨 账户级硬熔断（Kill Switch）已触发，全部下单已中止：{ks_reasons}")
        grd = b.get("guardrails") or {}
        if grd.get("macro_shock_active"):
            events.append(f"🛑 宏观黑天鹅熔断触发：SPY {grd.get('spy_change_pct')}% / VIX {grd.get('vix_level')}，暂停所有新买单")
        for act in b.get("last_run_actions") or []:
            st = str(act.get("status") or "").upper()
            if st in ("SUBMITTED", "BLOCKED_GUARDRAIL", "KILL_SWITCH_TRIGGERED"):
                events.append(f"🏦 券商动作 [{st}]：{act.get('side') or ''} {act.get('symbol') or ''} {act.get('qty') or ''} ({act.get('detail') or ''})")

    if audit_p.exists():
        a = json.loads(audit_p.read_text(encoding="utf-8"))
        ep = a.get("equity_parity") or {}
        diff_pct = ep.get("diff_pct")
        if a.get("health_status") == "ATTENTION_DRIFT" or (diff_pct is not None and abs(float(diff_pct)) > 1.5):
            events.append(f"⚠️ 双账本对账漂移预警：状态 {a.get('health_status')}，净值差 {diff_pct}%")

    return events


def dispatch_message(
    title: str,
    body: str,
    env: Optional[Dict[str, str]] = None,
    session: Optional[requests.Session] = None,
    timeout: float = 10.0,
) -> List[str]:
    """Send message to every configured channel. Returns list of channels sent (empty if none configured)."""
    cfg = env if env is not None else os.environ
    sess = session or requests.Session()
    sent: List[str] = []
    full_text = f"{title}\n{body}".strip()

    tg_tok = cfg.get("NOTIFY_TELEGRAM_BOT_TOKEN", "").strip()
    tg_chat = cfg.get("NOTIFY_TELEGRAM_CHAT_ID", "").strip()
    if tg_tok and tg_chat:
        r = sess.post(
            f"https://api.telegram.org/bot{tg_tok}/sendMessage",
            json={"chat_id": tg_chat, "text": full_text, "disable_web_page_preview": True},
            timeout=timeout,
        )
        if r.status_code < 400:
            sent.append("telegram")

    feishu = cfg.get("NOTIFY_FEISHU_WEBHOOK", "").strip()
    if feishu:
        r = sess.post(feishu, json={"msg_type": "text", "content": {"text": full_text}}, timeout=timeout)
        if r.status_code < 400:
            sent.append("feishu")

    ding = cfg.get("NOTIFY_DINGTALK_WEBHOOK", "").strip()
    if ding:
        r = sess.post(ding, json={"msgtype": "text", "text": {"content": full_text}}, timeout=timeout)
        if r.status_code < 400:
            sent.append("dingtalk")

    discord = cfg.get("NOTIFY_DISCORD_WEBHOOK", "").strip()
    if discord:
        r = sess.post(discord, json={"content": full_text[:1900]}, timeout=timeout)
        if r.status_code < 400:
            sent.append("discord")

    bark = cfg.get("NOTIFY_BARK_URL", "").strip().rstrip("/")
    if bark:
        r = sess.get(f"{bark}/{quote(title)}/{quote(body[:400])}", timeout=timeout)
        if r.status_code < 400:
            sent.append("bark")

    return sent


def main() -> int:
    ap = argparse.ArgumentParser(description="Pluggable X15_APEX Event Notifier")
    ap.add_argument("--check-events", action="store_true", help="Send alert only if material trading/risk events occurred")
    ap.add_argument("--weekly", action="store_true", help="Send weekly quant health digest summary")
    ap.add_argument("--test", action="store_true", help="Send a test ping to configured channels")
    args = ap.parse_args()

    if args.test:
        sent = dispatch_message("🧪 X15_APEX 通知测试", "通知通道已连通（仅关键调仓/风控事件推送）。")
        print(f"[Notify] test sent={sent}")
        return 0

    if args.weekly:
        wp = ROOT / "dashboard" / "data" / "weekly_digest.json"
        if not wp.exists():
            print("[Notify] weekly_digest.json not found; skipping.")
            return 0
        w = json.loads(wp.read_text(encoding="utf-8"))
        sent = dispatch_message(f"📋 X15_APEX 每周体检 ({w.get('asof_date')})", str(w.get("headline_zh") or ""))
        print(f"[Notify] weekly sent={sent}")
        return 0

    if args.check_events:
        ev = detect_material_events(ROOT)
        if not ev:
            print("[Notify] No material events; quiet exit 0.")
            return 0
        sent = dispatch_message("⚡ X15_APEX 关键风控/调仓通知", "\n".join(ev))
        print(f"[Notify] events={len(ev)} sent={sent}")
        return 0

    print("[Notify] Specify --check-events, --weekly, or --test.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
