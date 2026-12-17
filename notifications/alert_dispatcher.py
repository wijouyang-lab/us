#!/usr/bin/env python3
"""$0 Multi-Channel Instant Mobile Push Alert Dispatcher (ntfy / Bark / Telegram / Discord / PushPlus).

Inspired by binwiederhier/ntfy and caronc/apprise, implemented in pure Python stdlib (zero pip bloat).
100% graceful no-op when no notification env secrets are configured; NEVER raises into caller / trading flow.

Supported GitHub Actions Secrets / Environment Variables (configure any 1 or more):
  - NTFY_TOPIC           : e.g. "my-secret-us-quant-topic" (optional NTFY_SERVER, default https://ntfy.sh)
  - BARK_URL             : e.g. "https://api.day.app/<your-bark-key>" (iOS Bark instant push)
  - TELEGRAM_BOT_TOKEN   + TELEGRAM_CHAT_ID
  - DISCORD_WEBHOOK_URL  : Discord channel webhook
  - PUSHPLUS_TOKEN       : WeChat PushPlus token
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.parse
import urllib.request
from typing import Dict, List, Optional


def configured_channels(env: Optional[Dict[str, str]] = None) -> List[str]:
    e = env if env is not None else os.environ
    ch: List[str] = []
    if (e.get("NTFY_TOPIC") or "").strip():
        ch.append("ntfy")
    if (e.get("BARK_URL") or "").strip():
        ch.append("bark")
    if (e.get("TELEGRAM_BOT_TOKEN") or e.get("NOTIFY_TELEGRAM_BOT_TOKEN") or "").strip() and (e.get("TELEGRAM_CHAT_ID") or e.get("NOTIFY_TELEGRAM_CHAT_ID") or "").strip():
        ch.append("telegram")
    if (e.get("DISCORD_WEBHOOK_URL") or "").strip():
        ch.append("discord")
    if (e.get("PUSHPLUS_TOKEN") or "").strip():
        ch.append("pushplus")
    return ch


def _post_raw(url: str, data: bytes, headers: Dict[str, str], timeout: int = 10) -> bool:
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return 200 <= int(resp.status) < 300


def send_alert(
    title: str,
    message: str,
    *,
    priority: str = "default",  # "low" | "default" | "high" | "urgent"
    tags: Optional[List[str]] = None,
    click_url: str = "https://wijouyang-lab.github.io/us/",
    env: Optional[Dict[str, str]] = None,
    timeout: int = 10,
) -> Dict[str, object]:
    """Dispatch an alert to every configured mobile/webhook channel. Fail-safe: never raises."""
    e = env if env is not None else os.environ
    channels = configured_channels(e)
    if not channels:
        return {"sent": 0, "skipped": True, "channels": {}}

    prio_map = {"low": "2", "default": "3", "high": "4", "urgent": "5"}
    ntfy_prio = prio_map.get(priority, "3")
    tag_str = ",".join(tags or ["chart_with_upwards_trend"])
    results: Dict[str, str] = {}

    # 1. ntfy.sh (free open-source iOS/Android/Desktop push)
    topic = (e.get("NTFY_TOPIC") or "").strip().strip("/")
    if topic:
        server = (e.get("NTFY_SERVER") or "https://ntfy.sh").strip().rstrip("/")
        try:
            ok = _post_raw(
                f"{server}/{urllib.parse.quote(topic)}",
                message.encode("utf-8"),
                headers={
                    "Title": title.encode("utf-8").decode("latin-1", "ignore") or "US Quant Alert",
                    "Priority": ntfy_prio,
                    "Tags": tag_str,
                    "Click": click_url,
                    "Content-Type": "text/plain; charset=utf-8",
                },
                timeout=timeout,
            )
            results["ntfy"] = "ok" if ok else "failed"
        except Exception as exc:
            results["ntfy"] = f"error:{exc.__class__.__name__}"

    # 2. Bark (iOS)
    bark = (e.get("BARK_URL") or "").strip().rstrip("/")
    if bark:
        try:
            body = json.dumps({"title": title, "body": message, "url": click_url, "group": "USQuant"}, ensure_ascii=False).encode("utf-8")
            ok = _post_raw(bark, body, {"Content-Type": "application/json; charset=utf-8"}, timeout=timeout)
            results["bark"] = "ok" if ok else "failed"
        except Exception as exc:
            results["bark"] = f"error:{exc.__class__.__name__}"

    # 3. Telegram Bot (supports TELEGRAM_* or NOTIFY_TELEGRAM_* secret names)
    tg_tok = (e.get("TELEGRAM_BOT_TOKEN") or e.get("NOTIFY_TELEGRAM_BOT_TOKEN") or "").strip()
    tg_chat = (e.get("TELEGRAM_CHAT_ID") or e.get("NOTIFY_TELEGRAM_CHAT_ID") or "").strip()
    if tg_tok and tg_chat:
        try:
            text = f"*{title}*\n{message}\n{click_url}"
            body = json.dumps({"chat_id": tg_chat, "text": text, "disable_web_page_preview": True}, ensure_ascii=False).encode("utf-8")
            ok = _post_raw(
                f"https://api.telegram.org/bot{tg_tok}/sendMessage",
                body,
                {"Content-Type": "application/json; charset=utf-8"},
                timeout=timeout,
            )
            results["telegram"] = "ok" if ok else "failed"
        except Exception as exc:
            results["telegram"] = f"error:{exc.__class__.__name__}"

    # 4. Discord Webhook
    disc = (e.get("DISCORD_WEBHOOK_URL") or "").strip()
    if disc:
        try:
            body = json.dumps({"content": f"**{title}**\n{message}\n{click_url}"}, ensure_ascii=False).encode("utf-8")
            ok = _post_raw(disc, body, {"Content-Type": "application/json; charset=utf-8", "User-Agent": "USQuantAlert/1.0"}, timeout=timeout)
            results["discord"] = "ok" if ok else "failed"
        except Exception as exc:
            results["discord"] = f"error:{exc.__class__.__name__}"

    # 5. PushPlus (WeChat)
    pp = (e.get("PUSHPLUS_TOKEN") or "").strip()
    if pp:
        try:
            body = json.dumps({"token": pp, "title": title, "content": message.replace("\n", "<br/>"), "template": "html"}, ensure_ascii=False).encode("utf-8")
            ok = _post_raw("https://www.pushplus.plus/send", body, {"Content-Type": "application/json; charset=utf-8"}, timeout=timeout)
            results["pushplus"] = "ok" if ok else "failed"
        except Exception as exc:
            results["pushplus"] = f"error:{exc.__class__.__name__}"

    sent = sum(1 for v in results.values() if v == "ok")
    return {"sent": sent, "skipped": False, "channels": results}


def notify_kill_switch(reasons: List[str], session_date: str) -> Dict[str, object]:
    body = f"交易日：{session_date}\n触发原因：\n- " + "\n- ".join(reasons or ["Unknown"]) + "\n所有新下单已自动中止，请检查看板与账本。"
    return send_alert(
        "Kill Switch Triggered (US-50000-001)",
        body,
        priority="urgent",
        tags=["rotating_light", "shield"],
    )


def notify_broker_execution(session_date: str, broker: str, actions: List[str], equity: float) -> Dict[str, object]:
    meaningful = [a for a in actions if any(k in a for k in ("BUY ", "SELL ", "STOP", "KILL_SWITCH", "MACRO_SHOCK", "GAP_"))]
    if not meaningful:
        return {"sent": 0, "skipped": True, "channels": {}}
    body = f"账户：{broker} (Paper) · {session_date}\n当前净值：${equity:,.2f}\n执行明细：\n- " + "\n- ".join(meaningful[:10])
    return send_alert(
        f"Paper Trade Update ({session_date})",
        body,
        priority="high",
        tags=["moneybag", "white_check_mark"],
    )


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Test $0 Mobile Push Alert Dispatcher")
    ap.add_argument("--test", action="store_true", help="Send a test alert to all configured channels")
    args = ap.parse_args(argv)
    ch = configured_channels()
    if not args.test:
        print(f"Configured alert channels: {ch or ['none (graceful no-op)']}")
        return 0
    res = send_alert("US Quant Terminal Test", "手机告警通道测试成功！Kill Switch、实盘模拟成交与牛熊变盘将实时推送。")
    print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
