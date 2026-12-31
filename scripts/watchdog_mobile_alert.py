#!/usr/bin/env python3
"""Independent Server-Side Dead-Man's Switch & Mobile Push Alert Watchdog.

Runs on GitHub native schedule (completely independent of cron-job.org) so if an external
cron trigger disconnects, expires, or a scan/review/Alpaca workflow fails or triggers Kill Switch,
the user receives an immediate mobile push notification across ANY configured channel:
  - BARK_URL            : iPhone native APNs push (Bark App, free, supports timeSensitive)
  - PUSHPLUS_TOKEN      : WeChat instant push (PushPlus, iPhone & Android)
  - SERVERCHAN_SENDKEY  : WeChat instant push (ServerChan Turbo)
  - NTFY_TOPIC          : Zero-signup open-source push (ntfy App, iPhone & Android)
  - TG_BOT_TOKEN + TG_CHAT_ID : Telegram Bot push
  - ALERT_WEBHOOK_URL   : Auto-formatted Feishu / DingTalk / WeCom / Discord / Slack webhook

Strictly read-only on production data & ledgers. Zero SMTP/Email dependencies.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "dashboard" / "data"
NY_TZ = ZoneInfo("America/New_York")

FIXED_NYSE_HOLIDAYS = {"01-01", "01-02", "06-19", "07-03", "07-04", "07-05", "12-24", "12-25", "12-26"}


def is_ny_market_closed_day(dt_ny: datetime) -> bool:
    """Return True for NY Saturday/Sunday and major fixed/floating NYSE holidays."""
    wd = dt_ny.weekday()  # Mon=0 .. Sun=6
    if wd >= 5:
        return True
    md = dt_ny.strftime("%m-%d")
    if md in FIXED_NYSE_HOLIDAYS:
        return True
    mo, d = dt_ny.month, dt_ny.day
    if wd == 0:  # Monday floating NYSE holidays: MLK, Presidents, Memorial, Labor
        if mo == 1 and 15 <= d <= 21:
            return True
        if mo == 2 and 15 <= d <= 21:
            return True
        if mo == 5 and d >= 25:
            return True
        if mo == 9 and d <= 7:
            return True
    if wd == 3 and mo == 11 and 22 <= d <= 28:  # Thanksgiving (4th Thu Nov)
        return True
    return False


def eff_market_hours(ts_dt: Optional[datetime], now_dt: datetime) -> float:
    """Elapsed hours excluding NY weekends & major NYSE holidays (matches ops_health_and_theme.js)."""
    if ts_dt is None or now_dt <= ts_dt:
        return 0.0
    total_h = (now_dt - ts_dt).total_seconds() / 3600.0
    if total_h <= 24.0:
        return total_h
    scan_h = min(total_h, 720.0)
    whole_h = int(scan_h)
    mkt_h = 0.0
    for h in range(whole_h):
        mid = (ts_dt + timedelta(hours=h + 0.5)).astimezone(NY_TZ)
        if not is_ny_market_closed_day(mid):
            mkt_h += 1.0
    rem = scan_h - whole_h
    if rem > 0:
        mid_rem = (now_dt - timedelta(hours=rem * 0.5)).astimezone(NY_TZ)
        if not is_ny_market_closed_day(mid_rem):
            mkt_h += rem
    if total_h > 720.0:
        mkt_h += (total_h - 720.0) * (5.0 / 7.0)
    return round(mkt_h, 2)


def _parse_iso(ts_str: Any) -> Optional[datetime]:
    if not ts_str:
        return None
    s = str(ts_str).strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s)
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
    except Exception:
        return None


def _load_json(path: Path) -> Optional[Dict[str, Any]]:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def evaluate_watchdog(data_dir: Path = DATA_DIR, now_dt: Optional[datetime] = None) -> Dict[str, Any]:
    """Evaluate all 4 critical dead-man's switch probes against NYSE market-day thresholds."""
    now = now_dt or datetime.now(timezone.utc)
    last_run = _load_json(data_dir / "last_run.json")
    dash = _load_json(data_dir / "dashboard_data.json")
    broker = _load_json(data_dir / "broker_paper.json")

    checks: List[Dict[str, Any]] = []

    def _check_runtime(pid: str, name: str, rt_key: str, crit_h: float) -> None:
        if not last_run:
            checks.append({"id": pid, "name": name, "state": "err", "reason": "missing_file", "detail": "last_run.json 缺失"})
            return
        rt = (last_run.get("runtimes") or {}).get(rt_key) or {}
        lat = rt.get("latest") or {}
        suc = rt.get("last_success") or {}
        ts_raw = lat.get("updated_at") or lat.get("completed_at") or lat.get("created_at") or suc.get("completed_at")
        ts_dt = _parse_iso(ts_raw)
        st = str(lat.get("status") or "").lower()
        conc = str(lat.get("conclusion") or "").lower()
        eff_h = eff_market_hours(ts_dt, now) if ts_dt else 999.0
        if st not in ("in_progress", "queued") and conc and conc != "success":
            checks.append({"id": pid, "name": name, "state": "err", "reason": "workflow_failed", "eff_h": eff_h, "crit_h": crit_h,
                           "detail": f"运行失败 ({conc.upper()})"})
        elif eff_h > crit_h:
            checks.append({"id": pid, "name": name, "state": "err", "reason": "deadman_timeout", "eff_h": eff_h, "crit_h": crit_h,
                           "detail": f"外部触发疑断连 · 已静默 {eff_h:.1f}h 交易日（红线 {crit_h:.0f}h）"})
        else:
            checks.append({"id": pid, "name": name, "state": "ok", "reason": "ok", "eff_h": eff_h, "crit_h": crit_h,
                           "detail": f"正常（{eff_h:.1f}h / 红线 {crit_h:.0f}h）"})

    _check_runtime("scan_cron", "SCAN 定时扫描", "scan", crit_h=32.0)
    _check_runtime("review_cron", "REVIEW 盘后复盘", "review", crit_h=38.0)

    # Dashboard 15-min refresh dead-man check
    if not dash:
        checks.append({"id": "dash", "name": "行情与看板刷新", "state": "err", "reason": "missing_file", "detail": "dashboard_data.json 缺失"})
    else:
        ts_d = _parse_iso(dash.get("generated_at") or dash.get("updated_at"))
        eff_h = eff_market_hours(ts_d, now) if ts_d else 999.0
        if eff_h > 18.0:
            checks.append({"id": "dash", "name": "行情与看板刷新", "state": "err", "reason": "deadman_timeout", "eff_h": eff_h, "crit_h": 18.0,
                           "detail": f"行情刷新疑断连 · 已静默 {eff_h:.1f}h 交易日（红线 18h）"})
        else:
            checks.append({"id": "dash", "name": "行情与看板刷新", "state": "ok", "reason": "ok", "eff_h": eff_h, "crit_h": 18.0,
                           "detail": f"正常（{eff_h:.1f}h / 红线 18h）"})

    # Alpaca paper sync + Kill Switch check
    if not broker:
        checks.append({"id": "broker", "name": "Alpaca 模拟盘", "state": "err", "reason": "missing_file", "detail": "broker_paper.json 缺失"})
    else:
        ks = broker.get("kill_switch") or {}
        ts_b = _parse_iso(broker.get("generated_at"))
        eff_h = eff_market_hours(ts_b, now) if ts_b else 999.0
        if ks.get("triggered"):
            checks.append({"id": "broker", "name": "Alpaca 模拟盘", "state": "err", "reason": "kill_switch", "eff_h": eff_h, "crit_h": 52.0,
                           "detail": "Kill Switch 熔断触发: " + "; ".join(ks.get("reasons") or [])})
        elif eff_h > 52.0:
            checks.append({"id": "broker", "name": "Alpaca 模拟盘", "state": "err", "reason": "deadman_timeout", "eff_h": eff_h, "crit_h": 52.0,
                           "detail": f"Alpaca 同步超时 · 已静默 {eff_h:.1f}h 交易日（红线 52h）"})
        else:
            checks.append({"id": "broker", "name": "Alpaca 模拟盘", "state": "ok", "reason": "ok", "eff_h": eff_h, "crit_h": 52.0,
                           "detail": f"正常（{eff_h:.1f}h / 红线 52h）"})

    alerts = [c for c in checks if c["state"] == "err"]
    return {
        "checked_at_utc": now.replace(microsecond=0).isoformat(),
        "alert_count": len(alerts),
        "status": "ALERT" if alerts else "OK",
        "checks": checks,
        "alerts": alerts,
    }


def _http_post(url: str, data: bytes, headers: Dict[str, str], timeout: int = 12) -> tuple[bool, str]:
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return (200 <= resp.status < 300), f"HTTP {resp.status}"
    except Exception as exc:
        return False, str(exc)


def send_mobile_alerts(title: str, body: str, env: Optional[Dict[str, str]] = None, dry_run: bool = False) -> List[Dict[str, Any]]:
    """Fan out alert to every configured mobile push channel in env."""
    e = env if env is not None else dict(os.environ)
    results: List[Dict[str, Any]] = []
    dashboard_url = "https://wijouyang-lab.github.io/us/"

    # 1) Bark (iPhone native APNs push)
    bark = (e.get("BARK_URL") or "").strip().rstrip("/")
    if bark:
        payload = json.dumps({
            "title": title, "body": body, "group": "美股量化看门狗",
            "level": "timeSensitive", "sound": "alarm", "url": dashboard_url,
        }).encode("utf-8")
        ok, msg = (True, "DRY_RUN") if dry_run else _http_post(bark, payload, {"Content-Type": "application/json; charset=utf-8"})
        results.append({"channel": "Bark (iPhone)", "ok": ok, "detail": msg})

    # 2) PushPlus (WeChat instant push - verifies JSON code == 200, since PushPlus returns HTTP 200 on token errors!)
    pp = (e.get("PUSHPLUS_TOKEN") or "").strip()
    if pp:
        payload = json.dumps({
            "token": pp, "title": title, "content": body.replace("\n", "<br/>") + f'<br/><a href="{dashboard_url}">打开看板</a>',
            "template": "html",
        }).encode("utf-8")
        if dry_run:
            ok, msg = True, "DRY_RUN"
        else:
            req = urllib.request.Request("https://www.pushplus.plus/send", data=payload, headers={"Content-Type": "application/json"}, method="POST")
            try:
                with urllib.request.urlopen(req, timeout=12) as resp:
                    raw = resp.read().decode("utf-8", errors="replace")
                    j = json.loads(raw) if raw.strip().startswith("{") else {}
                    ok = (200 <= resp.status < 300) and (int(j.get("code", 200)) == 200)
                    msg = f"HTTP {resp.status} code={j.get('code')} msg={j.get('msg', 'ok')}"
            except Exception as exc:
                ok, msg = False, str(exc)
        results.append({"channel": "PushPlus (微信)", "ok": ok, "detail": msg})

    # 3) ServerChan Turbo (WeChat instant push)
    sc = (e.get("SERVERCHAN_SENDKEY") or "").strip()
    if sc:
        form = urllib.parse.urlencode({"title": title, "desp": body + f"\n\n[打开看板]({dashboard_url})"}).encode("utf-8")
        ok, msg = (True, "DRY_RUN") if dry_run else _http_post(
            f"https://sctapi.ftqq.com/{sc}.send", form, {"Content-Type": "application/x-www-form-urlencoded"}
        )
        results.append({"channel": "ServerChan (微信)", "ok": ok, "detail": msg})

    # 4) ntfy.sh (Zero-signup open-source mobile push)
    ntfy = (e.get("NTFY_TOPIC") or "").strip()
    if ntfy:
        url = ntfy if ntfy.startswith("http") else f"https://ntfy.sh/{ntfy}"
        headers = {
            "Title": title.encode("ascii", "ignore").decode("ascii") or "US Quant Watchdog Alert",
            "Priority": "urgent",
            "Tags": "rotating_light,chart_with_upwards_trend",
            "Click": dashboard_url,
        }
        ok, msg = (True, "DRY_RUN") if dry_run else _http_post(url, f"{title}\n{body}".encode("utf-8"), headers)
        results.append({"channel": "ntfy.sh", "ok": ok, "detail": msg})

    # 5) Telegram Bot
    tg_tok = (e.get("TG_BOT_TOKEN") or "").strip()
    tg_cid = (e.get("TG_CHAT_ID") or "").strip()
    if tg_tok and tg_cid:
        payload = json.dumps({"chat_id": tg_cid, "text": f"{title}\n\n{body}\n\n{dashboard_url}"}).encode("utf-8")
        ok, msg = (True, "DRY_RUN") if dry_run else _http_post(
            f"https://api.telegram.org/bot{tg_tok}/sendMessage", payload, {"Content-Type": "application/json"}
        )
        results.append({"channel": "Telegram", "ok": ok, "detail": msg})

    # 6) Generic Webhook (auto-detects Feishu / DingTalk / WeCom / Discord / Slack)
    wh = (e.get("ALERT_WEBHOOK_URL") or "").strip()
    if wh:
        text_all = f"{title}\n{body}\n{dashboard_url}"
        low = wh.lower()
        if "feishu" in low or "larksuite" in low:
            obj = {"msg_type": "text", "content": {"text": text_all}}
        elif "dingtalk" in low or "qyapi.weixin" in low:
            obj = {"msgtype": "text", "text": {"content": text_all}}
        elif "discord" in low:
            obj = {"content": text_all}
        else:
            obj = {"text": text_all}
        ok, msg = (True, "DRY_RUN") if dry_run else _http_post(wh, json.dumps(obj).encode("utf-8"), {"Content-Type": "application/json"})
        results.append({"channel": "Webhook", "ok": ok, "detail": msg})

    return results


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Independent US Quant Dead-Man's Switch & 23/5 Overnight Sentinel Watchdog")
    ap.add_argument("--test-push", action="store_true", help="Send a test notification to all configured mobile channels")
    ap.add_argument("--check-overnight", action="store_true", help="Also run read-only US 23/5 overnight & extended-hours black-swan sentinel")
    ap.add_argument("--test-overnight", action="store_true", help="Force a read-only 23/5 overnight snapshot and push a test message")
    ap.add_argument("--dry-run", action="store_true", help="Evaluate without firing HTTP push requests")
    ap.add_argument("--json-out", type=str, default="", help="Optional path to write evaluation JSON for workflow steps")
    args = ap.parse_args(argv)

    res = evaluate_watchdog()
    for c in res["checks"]:
        ico = "OK" if c["state"] == "ok" else "ALERT"
        print(f"  [{ico:5s}] {c['name']}: {c['detail']}")

    if args.test_push:
        title = "✅ 美股量化看门狗 · 手机推送测试成功"
        body = "\n".join([f"• {c['name']}：{c['detail']}" for c in res["checks"]])
        pushed = send_mobile_alerts(title, body, dry_run=args.dry_run)
        res["pushed"] = pushed
        print(f"[TEST_PUSH] channels={len(pushed)}: {pushed}")
    elif res["alert_count"] > 0:
        title = f"🚨 美股量化扫描断连/异常警报 ({res['alert_count']}项)"
        body = "\n".join([f"• {a['name']}：{a['detail']}" for a in res["alerts"]])
        body += "\n请检查 cron-job.org 外部定时触发器、GitHub PAT 令牌或 Actions 日志。"
        pushed = send_mobile_alerts(title, body, dry_run=args.dry_run)
        res["pushed"] = pushed
        print(f"[ALERT_SENT] channels={len(pushed)}: {pushed}")
    else:
        res["pushed"] = []
        print("[WATCHDOG] All 4 critical heartbeats healthy (0 mobile alerts needed).")

    if args.check_overnight or args.test_overnight:
        try:
            from scripts.overnight_23h_sentinel import (
                evaluate_overnight_sentinel,
                format_overnight_push_message,
            )
        except ImportError:
            sys.path.insert(0, str(ROOT))
            from scripts.overnight_23h_sentinel import (
                evaluate_overnight_sentinel,
                format_overnight_push_message,
            )
        ov_res = evaluate_overnight_sentinel(DATA_DIR, force_check=bool(args.test_overnight))
        res["overnight_sentinel"] = ov_res
        print(
            f"  [23H ] {ov_res['session_zh']} | status={ov_res['status']} "
            f"| checked={ov_res.get('tickers_checked', 0)} | alerts={ov_res['alert_count']}"
        )
        for a in ov_res.get("alerts") or []:
            print(f"    [23H-ALERT] {a['detail']}")
        if args.test_overnight:
            ov_title, ov_body = format_overnight_push_message(ov_res, is_test=True)
            ov_pushed = send_mobile_alerts(ov_title, ov_body, dry_run=args.dry_run)
            ov_res["pushed"] = ov_pushed
            print(f"[TEST_OVERNIGHT_PUSH] channels={len(ov_pushed)}: {ov_pushed}")
        elif ov_res["alert_count"] > 0:
            ov_title, ov_body = format_overnight_push_message(ov_res, is_test=False)
            ov_pushed = send_mobile_alerts(ov_title, ov_body, dry_run=args.dry_run)
            ov_res["pushed"] = ov_pushed
            res["alerts"].extend(ov_res["alerts"])
            res["alert_count"] = len(res["alerts"])
            res["status"] = "ALERT"
            print(f"[OVERNIGHT_ALERT_SENT] channels={len(ov_pushed)}: {ov_pushed}")

    if args.json_out:
        Path(args.json_out).write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
