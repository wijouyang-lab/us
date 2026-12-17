#!/usr/bin/env python3
"""Static Secret-Leak, Live-Broker-URL & Dangerous-Command Security Auditor.

Scans tracked repository source files (.py, .js, .html, .yml) to guarantee:
  1. ZERO hardcoded live/paper credentials (PK.../AK... 20-char Alpaca keys, sk-..., AIza..., ghp_...)
  2. ZERO live-money Alpaca endpoints (`https://api.alpaca.markets` without `paper-api`)
  3. ZERO `git push --force` / `git push -f` inside GitHub Actions workflows
  4. ZERO dangerous dynamic `eval(` / `exec(` in production `ai_pm/` or `brokers/` modules
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

ROOT = Path(__file__).resolve().parent.parent

SECRET_PATTERNS: Tuple[Tuple[str, re.Pattern[str]], ...] = (
    ("alpaca_key_literal", re.compile(r"\b(?:PK|AK)[A-Z0-9]{18}\b")),
    ("openai_sk_literal", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{24,}\b")),
    ("google_aiza_literal", re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b")),
    ("github_pat_literal", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b")),
    ("live_alpaca_url", re.compile(r"https://api\.alpaca\.markets")),
)

SCAN_DIRS = ("ai_pm", "brokers", "notifications", "data_providers", "scripts", "dashboard", ".github/workflows")
TOP_FILES = ("broker_executor.py", "mom_stop12_5.py", "x15_engine.py", "index.html", "performance.html", "strategy_lab.html", "ai_desk.html", "app.js")
SCAN_EXTS = {".py", ".js", ".html", ".yml", ".yaml"}


def run_security_audit(repo: Path = ROOT) -> Dict[str, Any]:
    findings: List[Dict[str, Any]] = []
    files_scanned = 0

    targets: List[Path] = []
    for rel in TOP_FILES:
        p = repo / rel
        if p.exists():
            targets.append(p)
    for drel in SCAN_DIRS:
        dp = repo / drel
        if not dp.exists():
            continue
        for p in dp.rglob("*"):
            if not p.is_file() or p.suffix.lower() not in SCAN_EXTS:
                continue
            if "vendor" in p.parts or "__pycache__" in p.parts or "data" in p.parts:
                continue
            targets.append(p)

    seen: set[Path] = set()
    for p in targets:
        rp = p.resolve()
        if rp in seen:
            continue
        seen.add(rp)
        rel_str = str(p.relative_to(repo)).replace("\\", "/")
        if rel_str == "scripts/security_audit.py":
            continue
        txt = p.read_text(encoding="utf-8", errors="ignore")
        files_scanned += 1

        for rule_name, pat in SECRET_PATTERNS:
            for m in pat.finditer(txt):
                # Allow documented safety block checks or test fixtures explicitly naming fake keys
                line_start = txt.rfind("\n", 0, m.start()) + 1
                line_end = txt.find("\n", m.end())
                line = txt[line_start : (line_end if line_end != -1 else len(txt))]
                if rule_name == "live_alpaca_url" and ("SAFETY" in line or "reject" in line.lower() or "never" in line.lower() or "禁止" in line):
                    continue
                findings.append({"file": rel_str, "rule": rule_name, "snippet": line.strip()[:100]})

        if rel_str.startswith(".github/workflows/"):
            for ln in txt.splitlines():
                s = ln.strip()
                if s.startswith("#"):
                    continue
                if re.search(r"\bgit\s+push\b[^\n]*(\s--force\b|\s-f\b)", s):
                    findings.append({"file": rel_str, "rule": "force_push_forbidden", "snippet": s[:100]})

        if rel_str.startswith(("ai_pm/", "brokers/")) and p.suffix == ".py":
            if re.search(r"(?<!\.)\b(eval|exec)\s*\(", txt):
                findings.append({"file": rel_str, "rule": "dynamic_eval_exec", "snippet": "eval()/exec() call detected"})

    return {
        "schema": "repo_security_audit.v1",
        "passed": len(findings) == 0,
        "files_scanned": files_scanned,
        "findings_count": len(findings),
        "findings": findings,
    }


def main() -> int:
    res = run_security_audit()
    print(f"=== REPO SECURITY AUDIT: {'PASS' if res['passed'] else 'FAIL'} (scanned={res['files_scanned']} files, findings={res['findings_count']}) ===")
    for f in res["findings"][:10]:
        print(f"  [ALERT] {f['file']} | {f['rule']} | {f['snippet']}")
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
