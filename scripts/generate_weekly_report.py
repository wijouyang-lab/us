#!/usr/bin/env python3
"""Automated Weekly Quant Performance & Risk Digest Generator (Strictly Read-Only).

Reads existing dashboard telemetry JSONs and generates:
  1. docs/LATEST_WEEKLY_REPORT.md  (Human-readable Chinese institutional weekly review)
  2. dashboard/data/weekly_report.json
  3. Optional mobile push notification via notifications/alert_dispatcher.py (--notify)
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DATA_DIR = ROOT / "dashboard" / "data"
OUT_MD = ROOT / "docs" / "LATEST_WEEKLY_REPORT.md"
OUT_JSON = DATA_DIR / "weekly_report.json"


def _load(name: str) -> Dict[str, Any]:
    p = DATA_DIR / name
    if not p.exists():
        return {}
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def build_weekly_report(
    out_md: Path = OUT_MD,
    out_json: Path = OUT_JSON,
    notify: bool = False,
) -> Dict[str, Any]:
    mom = _load("mom_stop12_5.json")
    race = _load("x11_shadow_race.json")
    attr = _load("attribution.json")
    bp = _load("broker_paper.json")
    ea = _load("execution_audit.json")
    risk = _load("macro_risk_radar.json")
    cat = _load("catalyst_timeline.json")

    asof = str(race.get("asof_date") or (mom.get("signals") or {}).get("asof_date") or datetime.now(timezone.utc).date().isoformat())
    strats = {s.get("id"): s for s in (race.get("strategies") or []) if isinstance(s, dict)}
    x16 = strats.get("X16_THERM") or {}
    x16_ar = strats.get("X16_THERM_AR") or {}
    spy = race.get("spy_benchmark") or {}

    acct = bp.get("account") or {}
    rc = attr.get("reconcile_summary") or {}
    rh = rc.get("rolling_health") or {}
    ep = rc.get("equity_parity") or {}
    ks = (ea.get("kill_switch_audit") or {})
    eq_qual = (ea.get("execution_quality") or {})

    pos_lines: List[str] = []
    for p in (bp.get("positions") or []):
        pos_lines.append(f"- **{p.get('symbol')}**：`{p.get('qty')} 股`（均价 `${p.get('avg_entry_price')}` / 现价 `${p.get('current_price')}` / 占比 `{p.get('weight_pct')}%`）")

    next_events = (cat.get("events") or [])[:5]
    ev_lines = [f"- `{e.get('date')}`（T-{e.get('days_until')}天）：{e.get('title')}" for e in next_events]

    ytd_x16 = float(x16.get("ytd_return_pct") or 0.0)
    ytd_spy = float(spy.get("ytd_return_pct") or 0.0)
    alpha = round(ytd_x16 - ytd_spy, 2)

    hy_val = (risk.get("hy_oas") or {}).get("latest")
    yc_val = (risk.get("yield_curve_10y2y") or {}).get("latest")
    vt_val = (risk.get("vix_term_structure") or {}).get("latest")

    md = "\n".join([
        f"# 📊 美股量化周报 · X16_THERM（截至 {asof}）",
        "",
        f"> 生成时间：`{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}` · 账户：`US-50000-001 (Alpaca Paper 1.0x 零杠杆)`",
        "",
        "## 1. 核心绩效与样本外进度",
        f"- **主策略 `X16_THERM`（当前状态：`{mom.get('regime', '—')}`）**：2026 YTD **`{ytd_x16:+.2f}%`** · 夏普 **`{x16.get('ytd_sharpe', '—')}`** · 最大回撤 **`{x16.get('ytd_mdd_pct', '—')}%`**",
        f"- **标普 500 基准 `SPY`**：2026 YTD `{ytd_spy:+.2f}%`（超额 Alpha **`{alpha:+.2f}%`**）",
        f"- **影子对照 `X16_THERM_AR`（吸收率减仓）**：2026 YTD `{float(x16_ar.get('ytd_return_pct') or 0.0):+.2f}%` · 夏普 `{x16_ar.get('ytd_sharpe', '—')}`",
        f"- **OOS 实盘放行门控**：已追踪 **`{rh.get('sessions_tracked', 0)} / 20` 交易日** · 最大净值漂移 **`{rh.get('max_abs_equity_diff_pct', '—')}%`** (<1.0%) · 均滑点 **`{rh.get('mean_slippage_bps', '—')} bps`** (<30bps)",
        "",
        "## 2. Alpaca Paper 真实整股持仓与执行审计",
        f"- **券商净值**：`${acct.get('equity', '—')}` vs CSV 理论 `${ep.get('csv_equity', '—')}`（差值 `{ep.get('diff_pct', '—')}%`）",
        f"- **限价执行质量**：成交率 `{eq_qual.get('limit_fill_rate_pct', '—')}%` · 限价保护改善 `{eq_qual.get('mean_collar_improvement_bps', '—')} bps` · Kill Switch 历史触发 `{ks.get('triggers_total', 0)}` 次",
        *(pos_lines or ["- 当前空仓现金"]),
        "",
        "## 3. 宏观风险预警快照（只读）",
        f"- **综合状态**：{(risk.get('overall') or {}).get('label_zh', '—')}",
        f"- **高收益债信用利差 HY OAS**：`{hy_val}%` · **美债曲线 10Y−2Y**：`{yc_val}%` · **波动率期限结构 VIX/VIX3M**：`{vt_val}x`",
        "",
        "## 4. 下阶段重点市场催化日程",
        *(ev_lines or ["- 近期暂无重大催化事件"]),
        "",
    ])

    payload = {
        "schema": 1,
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "asof_date": asof,
        "regime": mom.get("regime"),
        "x16_ytd_pct": ytd_x16,
        "spy_ytd_pct": ytd_spy,
        "alpha_vs_spy_pct": alpha,
        "sessions_tracked": rh.get("sessions_tracked", 0),
        "broker_equity": acct.get("equity"),
        "overall_risk": (risk.get("overall") or {}).get("label_zh"),
        "markdown": md,
    }
    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_md.write_text(md, encoding="utf-8")
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    if notify:
        try:
            from notifications.alert_dispatcher import send_alert
            short_msg = (
                f"截至 {asof} · 状态 {mom.get('regime', '—')}\n"
                f"X16_THERM YTD {ytd_x16:+.2f}% vs SPY {ytd_spy:+.2f}% (Alpha {alpha:+.2f}%)\n"
                f"Alpaca 净值 ${acct.get('equity', '—')} · OOS {rh.get('sessions_tracked', 0)}/20天\n"
                f"宏观预警：{(risk.get('overall') or {}).get('label_zh', '—')}"
            )
            send_alert(f"Weekly Quant Digest ({asof})", short_msg, priority="default", tags=["bar_chart"])
        except Exception:
            pass

    print(f"[OK] Weekly Quant Report -> {out_md} & {out_json}")
    return payload


def main(argv: List[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Generate Weekly Quant Digest")
    ap.add_argument("--notify", action="store_true", help="Always push summary to configured ntfy/Bark/Telegram channels")
    ap.add_argument(
        "--friday-notify",
        action="store_true",
        help="Push summary automatically only on Fridays (US market week close; UTC Friday/Saturday early AM)",
    )
    args = ap.parse_args(argv)
    should_notify = bool(args.notify)
    if args.friday_notify and not should_notify:
        # review.yml runs after NY close (Fri 16:00-22:00 ET = Fri 21:00..Sat 03:00 UTC)
        now_utc = datetime.now(timezone.utc)
        if (now_utc.weekday() == 4 and now_utc.hour >= 20) or (now_utc.weekday() == 5 and now_utc.hour <= 6):
            should_notify = True
    build_weekly_report(notify=should_notify)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
