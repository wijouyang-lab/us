from __future__ import annotations

import os, subprocess, sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUARD = ROOT / "scripts/paper_eod_guard.py"

def git(cwd, *args, check=True):
    return subprocess.run(["git", *args], cwd=cwd, check=check, text=True, capture_output=True)

def make_repo(base: Path):
    repo = base / "repo"; repo.mkdir()
    git(repo, "init", "-q"); git(repo, "config", "user.name", "Test"); git(repo, "config", "user.email", "test@example.invalid")
    (repo/"portfolio_paper_transactions.csv").write_text("Txn_ID\n", encoding="utf-8")
    (repo/"docs").mkdir(); (repo/"docs/PAPER_TRADING_REPORT.md").write_text("report\n", encoding="utf-8")
    return repo

def mark(repo: Path):
    env = dict(os.environ); env["GITHUB_RUN_ID"]="sim-1"
    return subprocess.run([sys.executable, str(GUARD), "--state", str(repo/"portfolio_paper_eod_state.json"), "--mark-done"], cwd=repo, env=env, check=True, text=True, capture_output=True)

def test_commit_and_push_then_remote_state_skips(tmp_path):
    repo = make_repo(tmp_path); mark(repo)
    git(repo, "add", "portfolio_paper_transactions.csv", "docs/PAPER_TRADING_REPORT.md", "portfolio_paper_eod_state.json")
    git(repo, "commit", "-qm", "paper eod")
    bare = tmp_path/"remote.git"; git(tmp_path, "init", "--bare", "-q", str(bare))
    git(repo, "remote", "add", "origin", str(bare)); git(repo, "push", "-q", "origin", "HEAD:main")
    clone = tmp_path/"clone"; git(tmp_path, "clone", "-q", "-b", "main", str(bare), str(clone))
    assert (clone/"portfolio_paper_eod_state.json").exists()
    out = subprocess.check_output([sys.executable, str(GUARD), "--state", str(clone/"portfolio_paper_eod_state.json"), "--check"], text=True).strip()
    assert out == "skip"

def test_push_failure_leaves_no_remote_completed_state(tmp_path):
    repo = make_repo(tmp_path); mark(repo)
    git(repo, "add", "portfolio_paper_transactions.csv", "docs/PAPER_TRADING_REPORT.md", "portfolio_paper_eod_state.json")
    git(repo, "commit", "-qm", "paper eod")
    bare = tmp_path/"remote.git"; git(tmp_path, "init", "--bare", "-q", str(bare))
    hook = bare/"hooks/pre-receive"; hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
    hook.chmod(0o755)
    git(repo, "remote", "add", "origin", str(bare))
    r = git(repo, "push", "origin", "HEAD:main", check=False)
    assert r.returncode != 0
    refs = git(bare, "show-ref", check=False)
    assert refs.returncode != 0


def test_commit_failure_keeps_state_local_only(tmp_path):
    repo = make_repo(tmp_path); mark(repo)
    # no staged changes -> commit fails; no local state claim beyond working file
    r = git(repo, "commit", "-m", "nothing", check=False)
    assert r.returncode != 0


def test_workflow_order_and_single_commit_static():
    wf = (ROOT/".github/workflows/paper-trading.yml").read_text(encoding="utf-8")
    order = ["Check scheduled execution window", "Enforce one completed EOD", "Refresh completed", "Update paper ledger", "Generate report", "Mark EOD complete", "Commit and push"]
    positions = [wf.index(x) for x in order]
    assert positions == sorted(positions)
    assert "git add quant_factor_price_history.csv portfolio_paper_transactions.csv docs/PAPER_TRADING_REPORT.md" in wf
    assert "git add portfolio_paper_eod_state.json" in wf
    assert "git add portfolio_paper_eod_state.json" not in wf.split("git add quant_factor_price_history.csv",1)[0]
