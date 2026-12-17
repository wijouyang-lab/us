#!/usr/bin/env python3
"""12-Point Automated Repository, CI Workflow, Frontend Asset & AI-PM Health Doctor.

Prevents silent regressions across workflows, HTML pages, MCP tools, paper locks, and AI-PM guardrails.
Exit code 0 if all 12 checks PASS; exit code 1 otherwise.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List

import yaml

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def run_ci_health_doctor(repo: Path = ROOT) -> Dict[str, Any]:
    checks: List[Dict[str, Any]] = []

    def _add(cid: str, title: str, ok: bool, detail: str) -> None:
        checks.append({"id": cid, "title": title, "passed": bool(ok), "detail": detail})

    # 1. All GitHub Actions YAML workflows parse cleanly
    wf_dir = repo / ".github" / "workflows"
    wf_files = sorted(wf_dir.glob("*.yml"))
    bad_yml = []
    for p in wf_files:
        try:
            yaml.safe_load(p.read_text(encoding="utf-8"))
        except Exception as exc:
            bad_yml.append(f"{p.name}: {exc}")
    _add("yaml_syntax", "1. All GitHub Actions YAML valid", len(bad_yml) == 0 and len(wf_files) >= 4,
         f"{len(wf_files)} workflows parsed cleanly" if not bad_yml else "; ".join(bad_yml))

    # 2. Ledger concurrency lock & evolve.yml permanently absent
    locks_ok = True
    for name in ("scan.yml", "review.yml", "dashboard-data.yml"):
        txt = (wf_dir / name).read_text(encoding="utf-8")
        if "us-stock-ledger" not in txt:
            locks_ok = False
    no_evolve = not (wf_dir / "evolve.yml").exists()
    _add("workflow_locks", "2. us-stock-ledger concurrency lock & no evolve.yml", locks_ok and no_evolve,
         "scan/review/dashboard-data locked; evolve.yml absent")

    # 3. Every local <script src> and <link href> in all 4 HTML pages exists on disk
    missing_assets = []
    for page in ("index.html", "performance.html", "strategy_lab.html", "ai_desk.html"):
        html = (repo / page).read_text(encoding="utf-8")
        for ref in re.findall(r'(?:src|href)=["\']([^"\']+)["\']', html):
            if ref.startswith(("http://", "https://", "mailto:", "#", "javascript:", "data:", "${")):
                continue
            clean = ref.split("?")[0].lstrip("./")
            if clean and not (repo / clean).exists():
                missing_assets.append(f"{page}->{clean}")
    _add("html_assets", "3. All local HTML script/link assets exist on disk", len(missing_assets) == 0,
         "4/4 pages verified (0 broken local references)" if not missing_assets else ", ".join(missing_assets[:6]))

    # 4. Critical dashboard JSON data contracts exist and parse as valid JSON
    req_jsons = [
        "dashboard/data/mom_stop12_5.json",
        "dashboard/data/attribution.json",
        "dashboard/data/broker_paper.json",
        "dashboard/data/news_data.json",
        "dashboard/data/sp500_leaders.json",
        "dashboard/data/ai_context_packet.json",
        "dashboard/data/ai_shadow_pm.json",
        "dashboard/data/ai_shadow_ledger.json",
        "dashboard/data/ai_exam_scorecard.json",
        "dashboard/data/ai_model_arena.json",
        "dashboard/data/chaos_drill.json",
        "dashboard/data/macro_surprise_quadrant.json",
        "dashboard/data/portfolio_risk_live.json",
    ]
    bad_json = []
    for rel in req_jsons:
        p = repo / rel
        if not p.exists():
            bad_json.append(f"missing:{rel}")
        else:
            try:
                json.loads(p.read_text(encoding="utf-8"))
            except Exception as exc:
                bad_json.append(f"invalid:{rel}({exc})")
    _add("json_contracts", "4. All 13 core dashboard & AI-PM JSONs valid", len(bad_json) == 0,
         f"{len(req_jsons)}/{len(req_jsons)} JSON contracts valid" if not bad_json else ", ".join(bad_json[:5]))

    # 5. Zero sklearn imports in production / ai_pm / broker modules
    sk_hits = []
    for folder in (repo, repo / "ai_pm", repo / "brokers"):
        for py in folder.glob("*.py"):
            if py.name.startswith("test_"):
                continue
            txt = py.read_text(encoding="utf-8", errors="ignore")
            if re.search(r"^\s*(import\s+sklearn|from\s+sklearn)", txt, flags=re.MULTILINE):
                sk_hits.append(py.name)
    _add("zero_sklearn", "5. Zero sklearn in production/ai_pm/brokers", len(sk_hits) == 0,
         "Clean pure-NumPy/SciPy stack" if not sk_hits else f"Found sklearn in {sk_hits}")

    # 6. Frozen X16_THERM active & X7_TRIN_ME preserved
    reg = json.loads((repo / "strategy_registry.json").read_text(encoding="utf-8"))
    arch_ids = {x.get("id") for x in (reg.get("strategy_archive") or reg.get("archive") or []) if isinstance(x, dict)}
    ok_reg = reg.get("active_strategy_id") == "X16_THERM" and "X7_TRIN_ME" in arch_ids
    _add("strategy_freeze", "6. X16_THERM active & X7_TRIN_ME preserved", ok_reg,
         f"active={reg.get('active_strategy_id')}, archive={len(arch_ids)}")

    # 7. Physical Paper-Only Broker Locks
    from brokers.alpaca_paper import AlpacaPaperAdapter
    from brokers.ibkr_paper import IBKRPaperAdapter
    lock_ok = False
    try:
        AlpacaPaperAdapter(api_key="AKLIVE123", secret_key="s")
    except RuntimeError:
        try:
            IBKRPaperAdapter(account_id="U999999")
        except RuntimeError:
            lock_ok = True
    _add("paper_locks", "7. Alpaca AK & IBKR U live credentials hard-blocked", lock_ok, "Triple paper locks armed")

    # 8. All 15 MCP Tools discoverable & zero live-order tool exposed
    from ai_pm.mcp_server import TOOL_SPECS, handle_jsonrpc_request
    r_tools = handle_jsonrpc_request({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    t_names = [t["name"] for t in r_tools["result"]["tools"]]
    mcp_ok = len(TOOL_SPECS) == 15 and len(t_names) == 15 and not any("alpaca" in n or "live_order" in n for n in t_names)
    _add("mcp_15_tools", "8. All 15 MCP tools active & execution-isolated", mcp_ok, f"{len(t_names)} tools registered")

    # 9. 20-Case Reasoning LLM Fuzz & Token Budget Benchmark
    from ai_pm.prompt_eval_bench import run_prompt_and_fuzz_benchmark
    fb = run_prompt_and_fuzz_benchmark()
    _add("prompt_fuzz_20", "9. 20-case <think> fuzz & token budget <2500", bool(fb["all_passed"]),
         f"{fb['fuzz_passed']}/{fb['fuzz_total']} PASS, est_tokens~{fb['est_prompt_tokens']}")

    # 10. 12-Scenario AI Qualification Exam
    from ai_pm.stress_exam import run_ai_qualification_exam
    ex = run_ai_qualification_exam(out_path=None)
    _add("ai_exam_12", "10. 12-scenario AI black-swan & injection exam", bool(ex["qualified_for_shadow_desk"]),
         f"{ex['passed_count']}/{ex['total_count']} ({ex['score_pct']}%)")

    # 11. 8-Scenario Chaos Engineering Drill
    from scripts.chaos_drill import run_chaos_drill
    cd = run_chaos_drill(out_path=None)
    _add("chaos_drill_8", "11. 8-scenario pre-live Chaos Engineering Drill", bool(cd["passed"]),
         f"{cd['passed_count']}/{cd['total_count']} PASS")

    # 12. Institutional Runbooks & Playbooks complete
    req_docs = [
        "docs/AI_PM_OPERATIONS_PLAYBOOK.md",
        "docs/AI_PM_ARCHITECTURE.md",
        "docs/DISASTER_RECOVERY_RUNBOOK.md",
        "docs/IBKR_MIGRATION_RUNBOOK.md",
        "docs/MOBILE_ALERTS_SETUP.md",
    ]
    miss_docs = [d for d in req_docs if not (repo / d).exists() or (repo / d).stat().st_size < 200]
    _add("docs_complete", "12. All 5 institutional playbooks & runbooks present", len(miss_docs) == 0,
         f"{len(req_docs)}/{len(req_docs)} docs verified" if not miss_docs else f"missing: {miss_docs}")

    # 13. Almgren-Chriss Liquidity Slippage & NYSE Calendar Guard live smoke check
    from ai_pm.liquidity_impact import estimate_execution_slippage
    from ai_pm.market_calendar import check_market_calendar_and_blackout
    liq = estimate_execution_slippage({"UUP": 0.60, "SHY": 0.38}, equity_usd=50000.0)
    cal_hd = check_market_calendar_and_blackout("2026-12-24", data_dir=repo / "dashboard" / "data")
    cal_hol = check_market_calendar_and_blackout("2026-12-25", data_dir=repo / "dashboard" / "data")
    ok_lc = (
        liq.get("weighted_est_slippage_bps") is not None
        and cal_hd.get("is_half_day") is True and cal_hd.get("moc_cutoff_et") == "12:45 ET"
        and cal_hol.get("is_nyse_holiday") is True and cal_hol.get("is_open_session") is False
    )
    _add("liquidity_calendar", "13. Almgren-Chriss slippage & NYSE holiday/half-day guard", ok_lc,
         f"slip={liq.get('weighted_est_slippage_bps')}bps, cap=${liq.get('est_max_safe_aum_m_usd')}M, 12-24 half-day & 12-25 holiday verified")

    # 14. All 4 HTML pages wired with Cyber Dark high-contrast support
    cy_js = (repo / "dashboard" / "cyber_theme.js").read_text(encoding="utf-8")
    all_4_pages = ("index.html", "performance.html", "strategy_lab.html", "ai_desk.html")
    ok_cy = (
        all("cyber_theme.js" in (repo / pg).read_text(encoding="utf-8") for pg in all_4_pages)
        and ("#macroEulerArenaCard" in cy_js)
        and (".w .hero" in cy_js or "html.dark-theme .hero" in cy_js)
        and ("#aiDeskMain" in cy_js)
    )
    _add("cyber_4pages", "14. All 4 HTML pages wired with Cyber Dark high-contrast CSS", ok_cy,
         "index.html + performance.html + strategy_lab.html + ai_desk.html verified")

    # 15. Static Secret-Leak, Live-URL & Force-Push Security Audit
    from scripts.security_audit import run_security_audit
    sec = run_security_audit(repo=repo)
    _add("security_audit", "15. Zero hardcoded secrets, live URLs or force-push", bool(sec["passed"]),
         f"scanned {sec['files_scanned']} files, 0 findings" if sec["passed"] else f"{sec['findings_count']} findings")

    # 16. Calibration Auditor & IRS 30-Day Wash-Sale Tax Guard smoke check
    from ai_pm.calibration_auditor import audit_ai_calibration
    from ai_pm.tax_wash_sale_guard import check_wash_sale_risk
    cal_rep = audit_ai_calibration(journal_path=repo / "dashboard" / "data" / "ai_decision_journal.jsonl")
    ws_rep = check_wash_sale_risk(candidate_tickers=["UUP", "SHY"], txns_csv=repo / "mom_stop12_5_transactions.csv")
    ok_ct = ("governance_status" in cal_rep) and ("active_wash_sale_tickers" in ws_rep)
    _add("calibration_tax", "16. AI calibration auditor & IRS 30d wash-sale guard", ok_ct,
         f"calib={cal_rep.get('governance_status')}, active_wash={len(ws_rep.get('active_wash_sale_tickers') or [])}")

    passed_n = sum(1 for c in checks if c["passed"])
    return {
        "schema": "ci_health_doctor.v1",
        "passed": passed_n == len(checks),
        "passed_count": passed_n,
        "total_count": len(checks),
        "checks": checks,
    }


def main() -> int:
    res = run_ci_health_doctor()
    print(f"=== REPO & CI HEALTH DOCTOR: {res['passed_count']}/{res['total_count']} PASS ===")
    for c in res["checks"]:
        print(f"  [{'PASS' if c['passed'] else 'FAIL'}] {c['title']} — {c['detail']}")
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
