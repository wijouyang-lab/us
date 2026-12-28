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


def _read_json(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def detect_material_events(root: Path = ROOT) -> List[str]:
    """Inspect dashboard JSON snapshots and return plain-Chinese alert lines for material events only."""
    events: List[str] = []
    data_dir = root / "dashboard" / "data"
    dash_p = data_dir / "mom_stop12_5.json"
    broker_p = data_dir / "broker_paper.json"
    audit_p = data_dir / "reconcile_audit.json"
    sec_p = data_dir / "sec_8k_alerts.json"
    evo_p = data_dir / "ai_cio_dynamic.json"

    if dash_p.exists():
        d = _read_json(dash_p)
        pend = [o for o in (d.get("portfolio", {}).get("pending_orders") or []) if o.get("status") == "PENDING_NEXT_OPEN"]
        if pend:
            syms = ", ".join(f"{o.get('side')} {o.get('ticker')}" for o in pend[:6])
            events.append(f"📋 新挂单待开盘执行 ({len(pend)} 笔)：{syms}")
        th = (d.get("signals") or {}).get("thermometer") or {}
        if th.get("corr_gate_active"):
            events.append(f"🚨 隐含相关性危机门触发：{th.get('implied_corr_10d')} > 0.45（市场进入系统性共振）")

    if broker_p.exists():
        b = _read_json(broker_p)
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
        a = _read_json(audit_p)
        ep = a.get("equity_parity") or {}
        diff_pct = ep.get("diff_pct")
        if a.get("health_status") == "ATTENTION_DRIFT" or (diff_pct is not None and abs(float(diff_pct)) > 1.5):
            events.append(f"⚠️ 双账本对账漂移预警：状态 {a.get('health_status')}，净值差 {diff_pct}%")

    if sec_p.exists():
        s = _read_json(sec_p)
        severe = [
            x for x in (s.get("alerts") or s.get("filings") or [])
            if str(x.get("severity") or x.get("risk_level") or "").upper() in ("HIGH", "CRITICAL", "SEVERE")
        ]
        if severe:
            top = ", ".join(f"{x.get('ticker')}({x.get('item') or x.get('form') or '8-K'})" for x in severe[:4])
            events.append(f"🏛️ SEC 8-K 高危公告预警 ({len(severe)} 条)：{top}")

    if evo_p.exists():
        ev_d = _read_json(evo_p)
        dec = ev_d.get("latest_decision") or {}
        scouts = dec.get("right_side_scouts") or [
            {"ticker": r.get("ticker"), "weight_pct": None}
            for r in (ev_d.get("dynamic_stop_rules") or [])
            if str(r.get("asset_type") or "").upper() == "STOCK"
        ]
        if scouts:
            stxt = ", ".join(
                f"{x.get('ticker')}({float(x['weight_pct']):.1f}%)" if x.get("weight_pct") is not None else str(x.get("ticker"))
                for x in scouts[:4]
            )
            events.append(f"🧠 AI_CIO_DYNAMIC 启用右侧侦察仓 (Playbook v{ev_d.get('playbook_version', 1)})：{stxt}")

    return events


def build_daily_morning_brief(root: Path = ROOT) -> tuple[str, str]:
    """Assemble a crisp 15-second Chinese morning/EOD executive briefing from live dashboard JSONs."""
    data_dir = root / "dashboard" / "data"
    dash = _read_json(data_dir / "mom_stop12_5.json")
    div = _read_json(data_dir / "holding_dividends.json")
    evo = _read_json(data_dir / "ai_cio_dynamic.json")
    vrp = _read_json(data_dir / "options_vrp_shadow_ledger.json")
    bp = _read_json(data_dir / "path3_ibkr_blueprint.json")
    sec = _read_json(data_dir / "sec_8k_alerts.json")

    asof = (
        evo.get("asof_date")
        or vrp.get("asof_date")
        or (dash.get("portfolio") or {}).get("last_trade_date")
        or "latest"
    )
    title = f"☀️ 美股量化晨报 · X16_THERM & AI进化引擎 ({asof})"
    lines: List[str] = []

    # 1. Frozen X16_THERM Reconciled Equity & Regime
    pf = dash.get("portfolio") or {}
    div_sum = div.get("summary") or {}
    reconciled_eq = div_sum.get("broker_equity_with_pending_div")
    pending_div = div_sum.get("pending_payout_broker_usd")
    paper_eq = pf.get("equity")
    eq_str = f"${float(reconciled_eq):,.2f} (含待付股息 ${float(pending_div or 0):,.2f})" if reconciled_eq else (
        f"${float(paper_eq):,.2f}" if paper_eq else "N/A"
    )
    regime = dash.get("regime") or (dash.get("signals") or {}).get("regime") or "UNKNOWN"
    pos_cnt = len(pf.get("positions") or [])
    pend_cnt = len([o for o in (pf.get("pending_orders") or []) if o.get("status") == "PENDING_NEXT_OPEN"])
    lines.append(f"1️⃣ 主盘 X16_THERM（冻结 1.0x）：对账净值 {eq_str} | 状态 {regime} | 持仓 {pos_cnt} 只 | 待开盘挂单 {pend_cnt} 笔")

    # 2. Self-Evolving AI_CIO_DYNAMIC
    if evo:
        pb_v = evo.get("playbook_version", 1)
        led = evo.get("ledger") or evo.get("shadow_ledger") or {}
        cmp_x16 = evo.get("vs_x16_comparison") or {}
        dec = evo.get("latest_decision") or {}
        alpha = cmp_x16.get("live_alpha_pct")
        alpha_str = f"{float(alpha):+.2f}%" if alpha is not None else "0.00%"
        stock_rules = [r for r in (evo.get("dynamic_stop_rules") or []) if str(r.get("asset_type") or "").upper() == "STOCK"]
        pos_map = {str(k).upper(): v for k, v in (led.get("positions") or {}).items()} if isinstance(led.get("positions"), dict) else {}
        eq_ai = float(led.get("equity") or 50000.0)
        scout_parts = []
        for r in stock_rules[:4]:
            tk = str(r.get("ticker") or "")
            pinfo = pos_map.get(tk.upper()) or {}
            mv = float(pinfo.get("market_value") or 0.0)
            wt_s = f" {mv / eq_ai * 100:.1f}%" if (mv > 0 and eq_ai > 0) else ""
            sp = r.get("dynamic_stop_pct")
            sp_s = f"(止损{float(sp):.1f}%)" if sp is not None else ""
            scout_parts.append(f"{tk}{wt_s}{sp_s}")
        scout_txt = ", ".join(scout_parts) or "防守观察"
        verdict = (dec.get("risk_envelope") or {}).get("status") or "APPROVED"
        lines.append(
            f"2️⃣ 自我进化 AI_CIO_DYNAMIC：Playbook v{pb_v} | 影子净值 ${eq_ai:,.2f} (Alpha {alpha_str}) | 10道风控 {verdict} | 右侧侦察：{scout_txt}"
        )

    # 3. 3-Index Options VRP Desk
    if vrp:
        grk = vrp.get("portfolio_greeks") or {}
        open_cnt = len(vrp.get("open_spreads") or [])
        theta = grk.get("net_theta_usd_day")
        delta = grk.get("net_delta")
        pop = grk.get("avg_pop_pct")
        walls = []
        for idx_row in (vrp.get("index_diagnostics") or [])[:3]:
            tk = idx_row.get("symbol") or idx_row.get("ticker")
            pw = idx_row.get("put_wall")
            cw = idx_row.get("call_wall")
            if tk and pw and cw:
                walls.append(f"{tk} ${float(pw):.0f}/${float(cw):.0f}")
        wall_str = " | ".join(walls) if walls else "—"
        lines.append(
            f"3️⃣ 三指数期权 VRP（影子盘）：持仓 {open_cnt} 组 | Δ={delta} Θ=+${theta}/日 POP={pop}% | Put/Call 墙：{wall_str}"
        )

    # 4. Phase 42 TWAP Execution Blueprint & SEC 8-K
    twap = bp.get("execution_microstructure_plan") or {}
    if twap:
        sched = twap.get("schedule_et") or "10:05–11:05 ET"
        if isinstance(sched, list):
            sched = " / ".join(str(x) for x in sched[:3])
        lines.append(
            f"4️⃣ 盘中 TWAP 省滑点建议：{twap.get('algo') or 'TWAP'} ({sched})，预计单次调仓省 ${float(twap.get('est_usd_saved_this_rebalance') or 0):.2f} (+{twap.get('phase42_empirical_bps_saved_vs_0930') or 28.8} bps)"
        )
    severe = [
        x for x in (sec.get("alerts") or sec.get("filings") or [])
        if str(x.get("severity") or x.get("risk_level") or "").upper() in ("HIGH", "CRITICAL", "SEVERE")
    ]
    lines.append(f"5️⃣ SEC 8-K 高危预警：{len(severe)} 条" + (f" ({', '.join(str(x.get('ticker')) for x in severe[:3])})" if severe else "（安全绿灯）"))
    lines.append("🔗 看板直达：https://wijouyang-lab.github.io/us/ai_desk.html")
    return title, "\n".join(lines)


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
    ap.add_argument("--daily-brief", action="store_true", help="Send crisp 15-second morning/EOD executive briefing")
    ap.add_argument("--dry-run", action="store_true", help="Print formatted message without sending HTTP webhooks")
    ap.add_argument("--weekly", action="store_true", help="Send weekly quant health digest summary")
    ap.add_argument("--test", action="store_true", help="Send a test ping to configured channels")
    args = ap.parse_args()

    if args.test:
        sent = dispatch_message("🧪 X15_APEX 通知测试", "通知通道已连通（仅关键调仓/风控事件推送）。")
        print(f"[Notify] test sent={sent}")
        return 0

    if args.daily_brief:
        title, body = build_daily_morning_brief(ROOT)
        if args.dry_run:
            print(f"{title}\n{body}")
            return 0
        sent = dispatch_message(title, body)
        print(f"[Notify] daily_brief sent={sent}")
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
        if args.dry_run:
            print("⚡ X15_APEX 关键风控/调仓通知\n" + "\n".join(ev))
            return 0
        sent = dispatch_message("⚡ X15_APEX 关键风控/调仓通知", "\n".join(ev))
        print(f"[Notify] events={len(ev)} sent={sent}")
        return 0

    print("[Notify] Specify --daily-brief, --check-events, --weekly, or --test.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
