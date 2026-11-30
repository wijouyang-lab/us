from __future__ import annotations

import json, os, shutil, subprocess, sys
import pytest
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
GUARD = ROOT / "scripts/paper_eod_guard.py"
NY = ZoneInfo("America/New_York")
STATE = "portfolio_paper_eod_state.json"

def git(cwd, *args, check=True):
    return subprocess.run(["git", *args], cwd=cwd, check=check, text=True, capture_output=True)

def setup(tmp_path):
    bare = tmp_path/"remote.git"; git(tmp_path, "init", "--bare", "-q", str(bare))
    git(bare, "symbolic-ref", "HEAD", "refs/heads/main")
    seed = tmp_path/"seed"; git(tmp_path, "clone", "-q", str(bare), str(seed))
    git(seed, "config", "user.name", "Test"); git(seed, "config", "user.email", "test@example.invalid")
    (seed/"base.txt").write_text("base\n", encoding="utf-8")
    git(seed, "add", "."); git(seed, "commit", "-qm", "base"); git(seed, "branch", "-M", "main"); git(seed, "push", "-q", "origin", "main")
    return bare, seed

def clone_runner(tmp_path, bare, name):
    r=tmp_path/name; git(tmp_path, "clone", "-q", "-b", "main", str(bare), str(r))
    git(r, "config", "user.name", "Test"); git(r, "config", "user.email", "test@example.invalid")
    return r

def mark(repo):
    env=dict(os.environ); env["GITHUB_RUN_ID"]="sync-test"
    return subprocess.run([sys.executable,str(GUARD),"--state",str(repo/STATE),"--mark-done"],cwd=repo,env=env,text=True,capture_output=True)

def commit_eod(repo):
    mark(repo)
    (repo/"portfolio_paper_transactions.csv").write_text("Txn_ID\nA\n",encoding="utf-8")
    (repo/"docs").mkdir(exist_ok=True); (repo/"docs/PAPER_TRADING_REPORT.md").write_text("report\n",encoding="utf-8")
    git(repo,"add",STATE,"portfolio_paper_transactions.csv","docs/PAPER_TRADING_REPORT.md")
    git(repo,"commit","-qm","EOD A"); git(repo,"push","-q","origin","main")

def sync_remote(repo):
    if git(repo,"status","--porcelain").stdout.strip():
        raise RuntimeError("dirty workspace")
    git(repo,"fetch","--prune","origin","main")
    git(repo,"rev-parse","--verify","origin/main")
    git(repo,"reset","--hard","origin/main")

def test_stale_checkout_sync_sees_remote_state_and_skips(tmp_path):
    bare, seed=setup(tmp_path); a=clone_runner(tmp_path,bare,"A"); b=clone_runner(tmp_path,bare,"B")
    commit_eod(a)
    # B was cloned before A's commit: stale checkout
    sync_remote(b)
    out=subprocess.check_output([sys.executable,str(GUARD),"--state",str(b/STATE),"--check"],text=True).strip()
    assert out=="skip"
    assert (b/"portfolio_paper_transactions.csv").read_text(encoding="utf-8") == "Txn_ID\nA\n"

def test_fetch_failure_fails_closed(tmp_path):
    bare, seed=setup(tmp_path); r=clone_runner(tmp_path,bare,"R")
    git(r,"remote","set-url","origin",str(tmp_path/"missing.git"))
    assert git(r,"fetch","origin","main",check=False).returncode != 0

def test_missing_origin_main_fails_closed(tmp_path):
    empty=tmp_path/"empty.git"; git(tmp_path,"init","--bare","-q",str(empty)); r=tmp_path/"r"; git(tmp_path,"init","-q",str(r))
    git(r,"remote","add","origin",str(empty))
    assert git(r,"fetch","origin","main",check=False).returncode != 0

def test_dirty_workspace_sync_refused(tmp_path):
    bare, seed=setup(tmp_path); r=clone_runner(tmp_path,bare,"R")
    (r/"untracked.txt").write_text("x",encoding="utf-8")
    with pytest.raises(RuntimeError, match="dirty workspace"):
        sync_remote(r)
    assert (r/"untracked.txt").exists()

def test_remote_corrupt_state_fails_closed(tmp_path):
    bare, seed=setup(tmp_path); a=clone_runner(tmp_path,bare,"A"); b=clone_runner(tmp_path,bare,"B")
    (a/STATE).write_text("{bad",encoding="utf-8"); git(a,"add",STATE); git(a,"commit","-qm","bad state"); git(a,"push","-q","origin","main")
    sync_remote(b)
    r=subprocess.run([sys.executable,str(GUARD),"--state",str(b/STATE),"--check"],text=True,capture_output=True)
    assert r.returncode != 0

def test_sync_is_before_guard_in_workflow():
    wf=(ROOT/".github/workflows/paper-trading.yml").read_text(encoding="utf-8")
    assert wf.index("Sync clean EOD workspace") < wf.index("Enforce one completed EOD")
    assert "git reset --hard origin/main" in wf
    assert "refusing to overwrite data" in wf

# --- real push_with_retry.sh behavior ---
pytestmark_bash = pytest.mark.skipif(shutil.which("bash") is None, reason="bash not available on this runner")

@pytest.mark.skipif(shutil.which("bash") is None, reason="bash not available on this runner")
def test_push_retry_real_rebase(tmp_path):
    bare, seed=setup(tmp_path); runner=clone_runner(tmp_path,bare,"runner")
    other=clone_runner(tmp_path,bare,"other")
    (runner/"ledger.txt").write_text("runner\n",encoding="utf-8"); (runner/STATE).write_text(json.dumps({"last_completed_et_date":datetime.now(NY).date().isoformat()}),encoding="utf-8"); (runner/"report.txt").write_text("r\n",encoding="utf-8")
    git(runner,"add","."); git(runner,"commit","-qm","runner eod")
    (other/"other.txt").write_text("other\n",encoding="utf-8"); git(other,"add","."); git(other,"commit","-qm","other advanced"); git(other,"push","-q","origin","main")
    # runner is behind; this must reject then rebase successfully
    r=git(runner,"push","origin","HEAD:main",check=False); assert r.returncode != 0
    p=subprocess.run(["bash",str(ROOT/"tools/ci/push_with_retry.sh"),"2","0"],cwd=runner,text=True,capture_output=True)
    assert p.returncode == 0, p.stdout+p.stderr
    check=tmp_path/"check"; git(tmp_path,"clone","-q","-b","main",str(bare),str(check))
    assert (check/"other.txt").exists() and (check/"ledger.txt").exists() and (check/STATE).exists() and (check/"report.txt").exists()


@pytest.mark.skipif(shutil.which("bash") is None, reason="bash not available on this runner")
def test_push_retry_real_conflict_fails_nonzero(tmp_path):
    bare, seed=setup(tmp_path); runner=clone_runner(tmp_path,bare,"runner"); other=clone_runner(tmp_path,bare,"other")
    (runner/"base.txt").write_text("runner change\n",encoding="utf-8"); git(runner,"add","base.txt"); git(runner,"commit","-qm","runner")
    (other/"base.txt").write_text("other change\n",encoding="utf-8"); git(other,"add","base.txt"); git(other,"commit","-qm","other"); git(other,"push","-q","origin","main")
    p=subprocess.run(["bash",str(ROOT/"tools/ci/push_with_retry.sh"),"1","0"],cwd=runner,text=True,capture_output=True)
    assert p.returncode != 0
    remote=git(bare,"rev-parse","main").stdout.strip(); assert remote
