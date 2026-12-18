#!/usr/bin/env python3
"""Unified Institutional Operations Master CLI (scripts/ops_master.py).

One-stop Windows-friendly command center for daily monitoring, security/health
auditing, and refreshing the read-only AI-PM Shadow Desk (strictly Paper-Only,
never modifies frozen X16_THERM parameters or executes live broker orders):

  python scripts/ops_master.py --status   (default: 1-screen Chinese status dashboard)
  python scripts/ops_master.py --check    (security audit + 16/16 Health Doctor + preflight gate)
  python scripts/ops_master.py --ai-desk  (SEC 8-K radar + daily AI desk + sandbox demo console)
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DATA_DIR = ROOT / "dashboard" / "data"


def _read_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
        return obj if isinstance(obj, dict) else {}
    except Exception:
        return {}


def get_status_snapshot(repo: Path = ROOT) -> Dict[str, Any]:
    dd = repo / "dashboard" / "data"
    reg = _read_json(repo / "strategy_registry.json")
    meta = _read_json(repo / "mom_stop12_5_meta.json")
    broker = _read_json(dd / "broker_paper.json")
    rec = _read_json(dd / "reconcile_audit.json")
    halt = _read_json(dd / "ai_emergency_halt.json")
    queue = _read_json(dd / "ai_approval_queue.json")
    ledger = _read_json(dd / "ai_shadow_ledger.json")
    quad = _read_json(dd / "macro_surprise_quadrant.json")
    risk = _read_json(dd / "portfolio_risk_live.json")
    sec8k = _read_json(dd / "sec_8k_alerts.json")
    exam = _read_json(dd / "ai_exam_scorecard.json")

    pending_tickets = [
        t for t in (queue.get("tickets") or [])
        if isinstance(t, dict) and t.get("status") == "PENDING_HUMAN_APPROVAL"
    ]
    rh = rec.get("rolling_health") or {}
    return {
        "schema": "ops_master_status.v1",
        "active_strategy": reg.get("active_strategy_id", "UNKNOWN"),
        "csv_equity": meta.get("equity"),
        "broker_equity": (broker.get("account") or {}).get("equity"),
        "reconcile_health": rec.get("health_status", "UNKNOWN"),
        "reconcile_sessions": rh.get("sessions_tracked", 0),
        "ai_halted": bool(halt.get("halted", False)),
        "pending_approval_count": len(pending_tickets),
        "ai_shadow_equity": ledger.get("equity"),
        "ai_shadow_return_pct": ledger.get("return_pct"),
        "macro_quadrant": quad.get("quadrant", "—"),
        "macro_quadrant_zh": quad.get("quadrant_label_zh", "—"),
        "var_95_1d_usd": risk.get("var_95_1d_usd"),
        "ann_vol_pct": risk.get("ann_vol_pct"),
        "sec_8k_critical": sec8k.get("critical_count", 0),
        "sec_8k_high": sec8k.get("high_count", 0),
        "exam_passed": exam.get("passed_count", 0),
        "exam_total": exam.get("total_count", 0),
    }


def print_status_dashboard(repo: Path = ROOT) -> int:
    s = get_status_snapshot(repo=repo)
    eq_b = f"${float(s['broker_equity']):,.2f}" if s["broker_equity"] is not None else "—"
    eq_c = f"${float(s['csv_equity']):,.2f}" if s["csv_equity"] is not None else "—"
    eq_a = f"${float(s['ai_shadow_equity']):,.2f}" if s["ai_shadow_equity"] is not None else "—"
    ret_a = f"{float(s['ai_shadow_return_pct']):+.2f}%" if s["ai_shadow_return_pct"] is not None else "—"
    var_s = f"${float(s['var_95_1d_usd']):,.2f}" if s["var_95_1d_usd"] is not None else "—"
    halt_lbl = "🔴 已紧急熔断（锁死 X16_THERM）" if s["ai_halted"] else "🟢 正常运转（沙盒隔离）"

    print("=" * 74)
    print("🎛️  US Quant · 统一运维指挥台 (scripts/ops_master.py)")
    print("=" * 74)
    print(f"  主策略（冻结） : {s['active_strategy']} | 券商净值 {eq_b} | 本地账本 {eq_c}")
    print(f"  双账本对账     : {s['reconcile_health']} | 已验收 {s['reconcile_sessions']}/20 交易日")
    print(f"  AI 操盘指挥塔  : {halt_lbl} | 待人工审批工单 {s['pending_approval_count']} 笔")
    print(f"  AI 影子账本    : {eq_a} ({ret_a}) | 上岗大考 {s['exam_passed']}/{s['exam_total']} PASS")
    print(f"  宏观四象限     : {s['macro_quadrant']} ({s['macro_quadrant_zh']})")
    print(f"  实时组合风险   : 60D年化波动 {s['ann_vol_pct']}% | 1D 95% VaR {var_s}")
    print(f"  SEC 8-K 雷达   : 严重 {s['sec_8k_critical']} 条 · 高危 {s['sec_8k_high']} 条")
    print("-" * 74)
    print("  常用命令：--check (一键全套体检) | --ai-desk (刷新AI投委会) | ai_desk.html")
    print("=" * 74)
    return 0


def run_full_check(repo: Path = ROOT) -> Dict[str, Any]:
    from scripts.ci_health_doctor import run_ci_health_doctor
    from scripts.preflight_live_check import run_preflight_checks
    from scripts.quant_guard_auditor import run_quant_guard_audit
    from scripts.security_audit import run_security_audit

    sec = run_security_audit(repo=repo)
    doc = run_ci_health_doctor(repo=repo)
    pre = run_preflight_checks(root=repo)
    qg = run_quant_guard_audit(repo=repo, write_json=False)

    all_ok = bool(sec["passed"]) and bool(doc["passed"]) and int(pre["fail_count"]) == 0 and bool(qg["passed"])
    return {
        "schema": "ops_master_check.v1",
        "passed": all_ok,
        "security_audit": sec,
        "ci_health_doctor": doc,
        "preflight_live_check": pre,
        "quant_guard_audit": qg,
    }


def run_ai_desk_refresh(repo: Path = ROOT) -> int:
    print("[1/3] 扫描 SEC EDGAR 8-K 重大突发公告（$0 官方一手源）...")
    try:
        from ai_pm.sec_filing_reader import scan_sec_8k_alerts
        rep_8k = scan_sec_8k_alerts(data_dir=repo / "dashboard" / "data")
        print(f"      -> 扫描 {rep_8k.get('tickers_scanned', 0)} 只标的：严重 {rep_8k.get('critical_count', 0)} / 高危 {rep_8k.get('high_count', 0)}")
    except Exception as exc:
        print(f"      -> [WARN] SEC EDGAR 在线拉取跳过（保留现有缓存）：{exc}")

    print("[2/3] 运行每日 AI 投委会 + 10 条硬风控笼 + 多模型赛马 + 欧拉风险...")
    from ai_pm.run_daily_ai_desk import run_daily_ai_desk
    desk = run_daily_ai_desk(data_dir=repo / "dashboard" / "data")
    print(f"      -> 状态：{desk.get('status')} | 截面：{desk.get('asof_date')}")

    print("[3/3] 运行只读沙盒演练台验证 15 个 MCP 工具...")
    from scripts.ai_pm_demo_console import run_demo_console
    return int(run_demo_console())


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="US Quant Unified Institutional Ops Master CLI")
    ap.add_argument("--status", action="store_true", help="Print 1-screen Chinese operational status dashboard")
    ap.add_argument("--check", action="store_true", help="Run security_audit + ci_health_doctor + preflight_live_check")
    ap.add_argument("--ai-desk", action="store_true", help="Refresh SEC 8-K + daily AI desk + sandbox demo console")
    args = ap.parse_args(argv)

    if args.check:
        res = run_full_check()
        sec = res["security_audit"]
        doc = res["ci_health_doctor"]
        pre = res["preflight_live_check"]
        qg = res["quant_guard_audit"]
        print("=" * 74)
        print(f"🩺 OPS MASTER FULL CHECK: {'ALL PASS ✅' if res['passed'] else 'ATTENTION REQUIRED ❌'}")
        print("=" * 74)
        print(f"  [1/4] Security Audit   : {'PASS' if sec['passed'] else 'FAIL'} (scanned={sec['files_scanned']} files, findings={sec['findings_count']})")
        print(f"  [2/4] CI Health Doctor : {'PASS' if doc['passed'] else 'FAIL'} ({doc['passed_count']}/{doc['total_count']} PASS)")
        for c in doc["checks"]:
            if not c["passed"]:
                print(f"        [FAIL] {c['title']} — {c['detail']}")
        print(f"  [3/4] Preflight Gate   : {pre['overall_status']} (fail_count={pre['fail_count']})")
        for c in pre["checks"]:
            if c["status"] == "FAIL":
                print(f"        [FAIL] {c['check']} — {c['detail']}")
        ic_cnt = len((qg.get("factor_ic_decay") or {}).get("factors") or [])
        print(f"  [4/4] Quant Guard AST  : {'PASS' if qg['passed'] else 'FAIL'} (files={qg['ast_scanned_files']}, critical={qg['critical_findings']}, ic_factors={ic_cnt})")
        for f in qg.get("findings") or []:
            print(f"        [FAIL] {f['file']}:{f['line']} {f['rule']} — {f['detail']}")
        print("=" * 74)
        return 0 if res["passed"] else 1

    if args.ai_desk:
        return run_ai_desk_refresh()

    return print_status_dashboard()


if __name__ == "__main__":
    raise SystemExit(main())
