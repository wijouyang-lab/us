# -*- coding: utf-8 -*-
"""Evolve has been retired. These tests protect the retirement, not the old schedule."""
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
WORKFLOWS = REPO / ".github" / "workflows"
WORKFLOW = WORKFLOWS / "evolve.yml"


def _active_workflow_text():
    out = []
    for path in WORKFLOWS.glob("*.yml"):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip() and not line.lstrip().startswith("#"):
                out.append((path.name, line))
    return out


def test_evolve_workflow_does_not_exist():
    assert not WORKFLOW.exists(), "Evolve must remain retired; do not restore evolve.yml"


def test_no_active_workflow_runs_evolve():
    offenders = [
        (name, line) for name, line in _active_workflow_text()
        if "python evolve.py" in line or "evolve.yml" in line
    ]
    assert offenders == [], f"active Evolve entry points: {offenders}"


def test_scan_does_not_inject_evolved_rules():
    scan = (REPO / "scan.py").read_text(encoding="utf-8")
    assert "return \"\"  # Evolve disabled" in scan
    assert "import evolve" not in scan
    assert "from evolve import" not in scan


def test_no_automated_evolve_schedule():
    evolution = []
    for path in WORKFLOWS.glob("*.yml"):
        lines = path.read_text(encoding="utf-8").splitlines()
        active = "\n".join(l for l in lines if l.strip() and not l.lstrip().startswith("#"))
        if "evolve" in active.lower() and "cron:" in active:
            evolution.append(path.name)
    assert evolution == [], f"unexpected Evolve schedules: {evolution}"


def test_evolve_code_is_manual_only_and_keeps_approval_gate():
    source = (REPO / "evolve.py").read_text(encoding="utf-8")
    assert "if __name__" in source or "argparse" in source
    assert "approve" in source
    assert "OOS" in source or "oos" in source
