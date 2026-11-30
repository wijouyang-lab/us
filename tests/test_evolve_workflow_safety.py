# -*- coding: utf-8 -*-
"""Evolve is permanently retired. These tests protect the retirement contract."""

from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
WORKFLOWS = REPO / ".github" / "workflows"


def test_evolve_workflow_does_not_exist():
    assert not (WORKFLOWS / "evolve.yml").exists()
    assert not (WORKFLOWS / "evolve.yaml").exists()


def test_no_evolve_schedule_or_manual_dispatch():
    for path in WORKFLOWS.glob("*.yml"):
        text = path.read_text(encoding="utf-8")
        assert "python evolve.py" not in text
        assert "evolve.yml" not in text


def test_no_workflow_invokes_evolve():
    for path in WORKFLOWS.glob("*.yml"):
        executable = "\n".join(
            line for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.lstrip().startswith("#")
        )
        assert "python evolve.py" not in executable
        assert "uses: ./.github/workflows/evolve.yml" not in executable


def test_evolve_retirement_not_restored_by_automation():
    for path in WORKFLOWS.glob("*.yml"):
        text = path.read_text(encoding="utf-8")
        assert "git add strategy_evolution.json" not in text
        assert "git add evolved_rules.json" not in text
        assert "python evolve.py" not in text
