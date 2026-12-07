# Paper Trading EOD Recovery Runbook

## 1. Daily check (after the US close)

Run these checks in order:

```text
1. ET date = date in America/New_York
2. XNYS session? (not weekend/holiday)
3. ET time >= 16:00
4. Paper Trading workflow today: success?
5. remote portfolio_paper_eod_state.json exists and date == today?
6. ledger/report changed in the same remote commit?
7. any pending run replaced/cancelled/failed, or push rejection?
```

Important:

- Scan success is **not** EOD success.
- A successful workflow job is **not** proof that the ledger changed.
- Local state is **not** remote state.
- A price refresh is not a fill.

## 2. Detect a missed EOD

On a valid XNYS session after 16:00 ET, mark `EOD_MISSED` when:

```text
remote state date != today
AND no remote commit can prove ledger/report/state updated today
```

If the state is absent but a remote commit contains ledger/report/state for
today, investigate before treating it as missed.

Do not use a local runner file as evidence.

## 3. Remote HEAD rule

EOD guard must run only after the workflow has fetched and reset a clean
workspace to the latest `origin/main`. A stale checkout is not acceptable
evidence of the remote state.

- fetch failure → stop; never run EOD.
- origin/main missing → stop.
- dirty workspace → stop; do not overwrite user data.
- reset/rebase failure → stop.
- guard must read the synced `portfolio_paper_eod_state.json`.

## 4. Manual recovery

1. Fetch remote main and inspect `portfolio_paper_eod_state.json`.
2. Inspect the latest commits and diff for:
   - `portfolio_paper_transactions.csv`
   - `docs/PAPER_TRADING_REPORT.md`
   - `portfolio_paper_eod_state.json`
3. Confirm they are in the **same** commit.
4. If no completion record exists, manually dispatch Paper Trading with
   `eod=true`.
5. The manual run still passes the same XNYS + 16:00 ET gate.
6. Observe the guard output:
   - `run` → EOD allowed;
   - `skip` → already completed;
   - error → fail-closed, inspect.
7. Verify actual ledger/report changes.
8. Verify the commit was pushed.
9. Verify remote state date == ledger/report date.

## 5. Forbidden recovery actions

- Do not edit the ledger to invent fills.
- Do not backfill old prices.
- Do not change the state date to today by hand.
- Do not bypass the gate.
- Do not fake EOD completion to clear pending orders.
- Do not create a state-only commit.

## 6. Failure playbook

### Calendar dependency failure

- Job should fail before gate.
- Do not run EOD.
- Fix/install `exchange-calendars==4.13.2`; rerun.

### Guard state corrupt / schema error

- Guard exits non-zero.
- Do not delete or edit the corrupt state.
- Preserve it for audit; restore from the last known good remote commit only
  with explicit review.
- Do not mark done.

### Git commit failure

- Ledger/report/state may exist in the runner workspace.
- Remote is unchanged.
- Do not claim completion; rerun after fixing.
- Next run reads remote state, not the lost workspace.

### Git push rejection

- Commit exists locally on the runner, but remote has no completed state.
- Do not force-push.
- Use the normal retry path; verify remote refs afterward.

### Workflow cancelled

- No state commit.
- Next run may run EOD from scratch.
- If partial ledger changes were committed, investigate before rerun.

### Pending run replaced

- GitHub keeps only one pending run per concurrency group; a newer pending run
  can replace an older pending run.
- No state is marked by a replaced run.
- Next real EOD run is allowed; verify no duplicate ledger rows.

### Same-day duplicate trigger

- Guard checks remote state date.
- `skip` → no price refresh, ledger, report, or commit.
- Do not force a second run.

## 7. Unverified GitHub boundaries

The local tests simulate commit/push and guard behavior, but they do not execute
GitHub Actions end-to-end. Not verified here:

- actual runner checkout/push race under concurrency;
- artifact/log retention after a cancelled run;
- remote branch protection behavior;
- pending-run replacement timing in production.

These require a controlled production EOD run and are **not** claimed as tested.
