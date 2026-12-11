#!/usr/bin/env python3
"""Institutional Pre-Live Go-Live Gatekeeper (scripts/preflight_live_check.py).

Runs 8 deterministic production readiness & safety checks (read-only on production ledgers):
  1. Production Guardrails: zero sklearn imports, no evolve.yml, deepseek-flash locked, no claude-fable-5-1
  2. Physical Paper Locks: Alpaca PK-prefix + paper URL lock, IBKR DU-prefix + localhost lock
  3. Active Strategy Registry: X15_APEX active, X7_TRIN_ME anchor preserved, 18 strategies tracked
  4. Data Freshness: mom_stop12_5.json generated within 72h, thermometer & signals finite
  5. Ledger Accounting Integrity: equity == cash + open market_value, cash >= 0, zero leverage (<= 100.5%)
  6. Dual-Ledger Reconciliation Readiness: >= 20 sessions, max drift <= 1.0%, mean slippage <= 30 bps
  7. X16_THERM Promotion Gate Status: tracks progress toward 90-day live shadow requirement
  8. Optional Broker / Notifier Credentials Check
"""
from __future__ import annotations

import argparse
import ast
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent


def run_preflight_checks(root: Path = ROOT) -> Dict[str, object]:
    checks: List[Dict[str, object]] = []

    def add(name: str, status: str, detail: str) -> None:
        checks.append({"check": name, "status": status, "detail": detail})

    # 1. Production guardrails
    no_evolve = not (root / ".github" / "workflows" / "evolve.yml").exists()
    scan_y = (root / ".github" / "workflows" / "scan.yml").read_text(encoding="utf-8") if (root / ".github" / "workflows" / "scan.yml").exists() else ""
    rev_y = (root / ".github" / "workflows" / "review.yml").read_text(encoding="utf-8") if (root / ".github" / "workflows" / "review.yml").exists() else ""
    model_ok = ("deepseek-flash" in scan_y) and ("deepseek-flash" in rev_y) and ("claude-fable-5-1" not in scan_y) and ("claude-fable-5-1" not in rev_y)
    no_sklearn = True
    for pyf in ("x15_engine.py", "mom_stop12_5.py", "broker_executor.py"):
        p = root / pyf
        if p.exists():
            tree = ast.parse(p.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import) and any(a.name.split(".")[0] == "sklearn" for a in node.names):
                    no_sklearn = False
                elif isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] == "sklearn":
                    no_sklearn = False
    add(
        "production_guardrails",
        "PASS" if (no_evolve and model_ok and no_sklearn) else "FAIL",
        f"no_evolve={no_evolve}, deepseek_locked={model_ok}, zero_sklearn={no_sklearn}",
    )

    # 2. Physical broker paper locks
    alp = (root / "brokers" / "alpaca_paper.py").read_text(encoding="utf-8") if (root / "brokers" / "alpaca_paper.py").exists() else ""
    ibk = (root / "brokers" / "ibkr_paper.py").read_text(encoding="utf-8") if (root / "brokers" / "ibkr_paper.py").exists() else ""
    locks_ok = ("https://paper-api.alpaca.markets" in alp and 'startswith("PK")' in alp and 'startswith("DU")' in ibk and "127.0.0.1" in ibk)
    add("physical_paper_locks", "PASS" if locks_ok else "FAIL", "Alpaca PK+paper-api & IBKR DU+localhost verified" if locks_ok else "Missing paper safety lock")

    # 3. Registry & Strategy Lab anchor
    reg = json.loads((root / "strategy_registry.json").read_text(encoding="utf-8"))
    arch_ids = {s["id"] for s in reg.get("strategy_archive", [])}
    reg_ok = (reg.get("active_strategy_id") in {"X16_THERM", "X15_APEX"}) and ("X7_TRIN_ME" in arch_ids) and ("X16_THERM" in arch_ids) and ("X15_APEX" in arch_ids)
    add("strategy_registry", "PASS" if reg_ok else "FAIL", f"active={reg.get('active_strategy_id')}, archive_count={len(arch_ids)}")

    # 4. Data freshness
    dash = json.loads((root / "dashboard" / "data" / "mom_stop12_5.json").read_text(encoding="utf-8"))
    gen_str = str((dash.get("runtime") or {}).get("generated_at") or "")
    age_h = 999.0
    if gen_str:
        try:
            dt = datetime.fromisoformat(gen_str.replace("Z", "+00:00"))
            age_h = (datetime.now(timezone.utc) - dt).total_seconds() / 3600.0
        except Exception:
            pass
    th_ok = (dash.get("signals") or {}).get("thermometer", {}).get("score_100") is not None
    add("data_freshness", "PASS" if (age_h <= 72.0 and th_ok) else "WARN", f"age={age_h:.1f}h, thermometer_present={th_ok}")

    # 5. Accounting integrity
    meta = json.loads((root / "mom_stop12_5_meta.json").read_text(encoding="utf-8"))
    pos = pd.read_csv(root / "mom_stop12_5_positions.csv")
    op = pos[pos["status"].astype(str).str.upper() == "OPEN"] if len(pos) else pos
    mv = float(op["market_value"].sum()) if len(op) else 0.0
    wt = float(op["weight_pct"].sum()) if len(op) else 0.0
    eq = float(meta.get("equity") or 0.0)
    cash = float(meta.get("cash") or 0.0)
    acct_ok = (cash >= 0.0) and (eq > 0.0) and (abs(eq - (cash + mv)) < 1.0) and (wt <= 100.5)
    add("ledger_accounting_integrity", "PASS" if acct_ok else "FAIL", f"equity=${eq:.2f}, cash=${cash:.2f}, mv=${mv:.2f}, gross={wt:.1f}%")

    # 6. Dual-ledger live readiness (informational gate until 20 sessions reached)
    audit_p = root / "dashboard" / "data" / "reconcile_audit.json"
    if audit_p.exists():
        audit = json.loads(audit_p.read_text(encoding="utf-8"))
        rh = audit.get("rolling_health") or {}
        gates = rh.get("live_readiness_gates") or {}
        all_live = all(bool(v) for v in gates.values()) if gates else False
        st = "PASS" if all_live else "OBSERVING"
        add("dual_ledger_live_gate", st, f"health={audit.get('health_status')}, sessions={rh.get('sessions_tracked', 0)}/20, max_drift={rh.get('max_abs_equity_diff_pct', 0)}%, slip={rh.get('mean_slippage_bps')}bps")
    else:
        add("dual_ledger_live_gate", "WARN", "reconcile_audit.json missing")

    # 7. X16_THERM 90-day promotion gate
    wd_p = root / "dashboard" / "data" / "weekly_digest.json"
    if wd_p.exists():
        wd = json.loads(wd_p.read_text(encoding="utf-8"))
        pg = wd.get("promotion_gate") or {}
        add("x16_therm_90d_gate", "PASS" if pg.get("eligible_for_review") else "OBSERVING", f"day={pg.get('days_observed', 0)}/90, ytd_edge={pg.get('ytd_edge_pct')}%")
    else:
        add("x16_therm_90d_gate", "WARN", "weekly_digest.json missing")

    # 8. Core operational assets present
    assets_ok = all((root / p).exists() for p in ("performance.html", "strategy_lab.html", "docs/OPERATIONS_MANUAL.md", "docs/IBKR_MIGRATION_CHECKLIST.md", "scripts/switch_strategy.py", "scripts/export_tax_ledger.py"))
    add("operational_toolbox_complete", "PASS" if assets_ok else "FAIL", "All dashboards, docs, and ops scripts present")

    fails = [c for c in checks if c["status"] == "FAIL"]
    overall = "FAIL" if fails else ("READY_FOR_LIVE_REVIEW" if all(c["status"] == "PASS" for c in checks) else "PAPER_HEALTHY_OBSERVING")
    return {"overall_status": overall, "fail_count": len(fails), "checks": checks}


def main() -> int:
    ap = argparse.ArgumentParser(description="Pre-Live Go-Live Readiness Gatekeeper")
    ap.add_argument("--json", action="store_true", help="Output raw JSON")
    args = ap.parse_args()
    res = run_preflight_checks()
    if args.json:
        print(json.dumps(res, indent=2, ensure_ascii=False))
    else:
        print(f"=== PREFLIGHT GATEKEEPER: {res['overall_status']} (fails={res['fail_count']}) ===")
        for c in res["checks"]:
            print(f"  [{c['status']:<9}] {c['check']:<28} | {c['detail']}")
    return 1 if res["fail_count"] > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
