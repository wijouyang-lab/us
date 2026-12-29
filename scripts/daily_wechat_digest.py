#!/usr/bin/env python3
"""Daily US Market-Close War-Room WeChat Digest (PushPlus / Multi-Channel Mobile Push).

Compiles a crisp 1-screen mobile digest combining:
  1. Alpaca 6-Account Isolated Live Paper Leaderboard (rank, equity, total return %, status)
  2. M132 (1.0x SR 2.007) & EW8 Live Signal Snapshot (VIX term structure, IBIT trend state, hedge beta)
  3. Multimodal Quant x Bigdata.com NLP Radar (Forensic RED Traps & GREEN Resonance Alerts)
  4. AI Event-Catalyst Dual-Lock Highlights

Strictly read-only on production ledgers. Zero Email/SMTP dependencies.
Reuses `scripts.watchdog_mobile_alert.send_mobile_alerts` (PUSHPLUS_TOKEN, etc.).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.watchdog_mobile_alert import send_mobile_alerts

DATA_DIR = ROOT / "dashboard" / "data"


def _load_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def build_daily_warroom_digest(data_dir: Path = DATA_DIR) -> Dict[str, Any]:
    """Build concise, mobile-ready title & body summarizing all live accounts, M132/EW8, and Bigdata NLP alerts."""
    arena = _load_json(data_dir / "multi_school_broker_arena.json")
    m132 = _load_json(data_dir / "m132_apex_execution_sheet.json")
    ew6 = _load_json(data_dir / "ew6_allweather_execution_sheet.json")
    mm = _load_json(data_dir / "bigdata_multimodal_alpha_radar.json")
    ev = _load_json(data_dir / "ai_event_catalyst_radar.json")

    asof = (
        str(m132.get("asof_date") or "")
        or str(arena.get("asof_date") or "")
        or str(ew6.get("asof_date") or "")
        or str(datetime.now(timezone.utc).date())
    )

    lines: List[str] = []

    # 1. Alpaca 6-Account Live Paper Leaderboard
    accts = arena.get("accounts") or []
    if accts:
        def _ret_of(a: Dict[str, Any]) -> float:
            for k in ("total_return_pct", "return_pct", "pnl_pct"):
                if a.get(k) is not None:
                    return float(a[k])
            eq = float(a.get("equity_usd") or 0.0)
            return ((eq / 50000.0) - 1.0) * 100.0 if eq > 0 else 0.0

        ranked = sorted(accts, key=_ret_of, reverse=True)
        lines.append("【1. Alpaca 6账户实盘赛马】")
        for idx, a in enumerate(ranked, 1):
            raw_nm = str(a.get("name_zh") or a.get("short_name_zh") or a.get("account_id") or "")
            nm = raw_nm.split("·")[-1].strip()[:14] if "·" in raw_nm else raw_nm[:14]
            eq = float(a.get("equity_usd") or 0.0)
            ret = _ret_of(a)
            medal = "🥇" if idx == 1 else ("🥈" if idx == 2 else ("🥉" if idx == 3 else f"#{idx}"))
            lines.append(f"{medal} {nm}: ${eq:,.0f} ({ret:+.2f}%)")
        top1 = ranked[0]
        t_raw = str(top1.get("name_zh") or top1.get("account_id") or "")
        t_nm = t_raw.split("·")[-1].strip()[:10] if "·" in t_raw else t_raw[:10]
        top_str = f"领跑 {t_nm} {_ret_of(top1):+.2f}%"
    else:
        top_str = "6账户待同步"

    # 2. M132 (SR 2.007) & Macro Regime Snapshot
    mr = m132.get("market_regime") or {}
    ib = mr.get("ibit_signal") or {}
    if mr:
        lines.append("")
        lines.append("【2. M132 (夏普2.007) 与宏观温度】")
        lines.append(
            f"• VIX {mr.get('vix', '—')} / VIX3M {mr.get('vix3m', '—')} (比值 {mr.get('vix_ratio', '—')}) · 短债 {mr.get('irx_pct', '—')}%"
        )
        lines.append(
            f"• IBIT 趋势仓位: {float(ib.get('scale', 0))*100:.0f}% ({ib.get('regime_zh', '—')})"
        )
        lines.append(
            f"• 零贝塔对冲 β: 动量 {mr.get('live_beta_mom', '—')} / 零动量 {mr.get('live_beta_0mom', '—')}"
        )
        hv = mr.get("haven_vrp_gate") or {}
        if hv:
            lines.append(
                f"• 避险实波VRP: 激活 {hv.get('active_legs', '—')} 腿 · ^GVZ {hv.get('gvz_gold_iv', '—')} / ^MOVE {hv.get('move_bond_iv', '—')}"
            )

    # 3. Multimodal Quant x Bigdata.com NLP Traps & Resonance
    mm_rows = mm.get("records") or mm.get("holdings") or []
    traps = [
        r for r in mm_rows
        if "TRAP" in str(r.get("verdict_code", "")).upper()
    ]
    if len(traps) < 4:
        traps += [
            r for r in mm_rows
            if r not in traps
            and "SPILLOVER" not in str(r.get("verdict_code", "")).upper()
            and float(r.get("bigdata_sentiment") or 0) <= -0.30
        ]
    traps.sort(key=lambda r: float(r.get("bigdata_sentiment") or 0))
    res = [
        r for r in mm_rows
        if "RESONANCE" in str(r.get("verdict_code", "")).upper() or float(r.get("bigdata_sentiment") or 0) >= 0.35
    ]
    res.sort(key=lambda r: float(r.get("bigdata_sentiment") or 0), reverse=True)
    if traps or res:
        lines.append("")
        lines.append("【3. Bigdata 多模态 NLP 排雷/共振】")
        if res:
            res_txt = ", ".join(f"{r.get('ticker')}({float(r.get('bigdata_sentiment') or 0):+.2f})" for r in res[:4])
            lines.append(f"• 🟢 共振增强: {res_txt}")
        if traps:
            tr_txt = ", ".join(f"{r.get('ticker')}({float(r.get('bigdata_sentiment') or 0):+.2f})" for r in traps[:4])
            lines.append(f"• 🔴 财报/舆情预警: {tr_txt}")

    # 4. Dual-Lock Event Catalysts
    cats = ev.get("catalysts") or []
    dual_locks = [c for c in cats if c.get("verdict_code") == "DUAL_LOCK_RESONANCE"]
    if dual_locks:
        lines.append("")
        lines.append("【4. AI 事件催化双锁共振】")
        dl_txt = " · ".join(f"{c.get('ticker')}(${float(c.get('close_usd') or 0):.1f})" for c in dual_locks[:5])
        lines.append(f"• ⚡ {dl_txt}")

    title = f"📊 美股量化盘后战报 ({asof}) · {top_str}"
    body = "\n".join(lines) if lines else f"截至 {asof} 数据已同步，请打开看板查看明细。"
    return {"asof_date": asof, "title": title, "body": body, "accounts_count": len(accts), "trap_count": len(traps), "resonance_count": len(res)}


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Send daily US Quant War-Room WeChat Digest via PushPlus")
    ap.add_argument("--dry-run", action="store_true", help="Print digest without sending HTTP push")
    ap.add_argument("--send", action="store_true", help="Actually fire PushPlus/mobile push if secrets are configured")
    args = ap.parse_args(argv)

    digest = build_daily_warroom_digest()
    print("=" * 72)
    print(digest["title"])
    print("-" * 72)
    print(digest["body"])
    print("=" * 72)

    if args.send and not args.dry_run:
        pushed = send_mobile_alerts(
            title=digest["title"],
            body=digest["body"],
            dry_run=False,
        )
        print(f"[WECHAT_DIGEST] Sent to {len(pushed)} channel(s): {pushed}")
    else:
        print("[WECHAT_DIGEST] Dry-run mode (pass --send with PUSHPLUS_TOKEN to push).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
