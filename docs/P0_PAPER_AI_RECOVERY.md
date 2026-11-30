# P0 Paper Trading / AI Freshness Recovery

## 1. Root causes

### Paper Trading

- Scheduled runs were delivered **hours late** by GitHub.
- The gate only accepted `America/New_York` hour **16**, so late arrivals at
  22:24 ET returned `run_eod=false`.
- Both `workflow_run` (Scan) runs correctly stayed in `SCAN` mode; no EOD run
  occurred after the pending orders were created.
- Therefore BX/DHR/AMT never reached the fill/expiry path. This was not a
  broker failure and not a market-data failure.

Evidence:

- `docs/P0_PAPER_RUNS_LAST20.csv`
- `docs/PENDING_ORDERS_AUDIT.csv`
- Run 46102672300 and 46100151415:
  `Scheduled EOD gate result: false` at ~02:52/03:24 UTC.

### AI freshness

- Latest Scan 46434227332 called ClawSocket, but configured model
  `claude-fable-5-1` and fallback `gpt-6-astra` are not routes on the gateway.
- Gateway `/v1/models` exposed only `deepseek-flash` and `deepseek-v4-pro`.
- Every AI call failed closed; `ai_snapshot.csv` / `ai_text_cache.csv` stayed
  at **2026-10-26**.
- Current stock AES has Rec_Date `2026-08-24`; there is no matching
  `(Ticker, Rec_Date, Tag)` snapshot. Dashboard showed pending and then used
  `scan_date` for a misleading "70 trading days" banner.

## 2. Changes

- `scripts/paper_trading_schedule.py`: accepts late post-close ET runs on a
  real XNYS session (16:00–23:59), rejects weekends/holidays and pre-close.
- `paper-trading.yml`: adds manual `eod` dispatch input; still requires EOD
  gate for scheduled runs; does not bypass the ledger age/date rules.
- `scan.yml`: routes to the advertised `deepseek-flash` model.
- `scan.py`: writes `Generated_At` (UTC) with new AI snapshots/cache rows.
- `dashboard_export.py`: emits `ai_snapshot_date`, `ai_generated_at` (only real
  timestamp), and `ai_stale_trading_days` from XNYS sessions.
- `app.js`: AI banner uses `ai_snapshot_date`, never `scan_date`; no AI date
  shows "暂无有效 AI 分析" instead of a fabricated day count.

## 3. Expected effect

- Once the fixed workflow runs after a US close, the three old pending orders
  are safely handled by the existing `PENDING_MAX_AGE_CALENDAR_DAYS = 4` rule.
  They will **expire**, not be backfilled at old opens. This is intentional.
- New Scan runs can call `deepseek-flash`; successful text is written with a
  UTC `Generated_At`, and Dashboard can show real AI freshness.
- No AI text is fabricated by dashboard export.

## 4. Tests

`tests/test_p0_paper_ai.py` — 16 tests, all passed:

- normal EOD accepted;
- late cron accepted;
- pre-close rejected;
- weekend, Thanksgiving, Christmas rejected;
- manual EOD input exists;
- model names configured;
- snapshot key remains Ticker|Rec_Date|Tag;
- AI freshness uses ai_snapshot_date, not scan_date;
- no ticker-only snapshot fallback.

## 5. Rollback

Revert this PR. No production data migration is performed. The three pending
orders remain in the ledger until a real EOD run expires them.


## Phase 15.1B safety corrections

- Manual EOD dispatch now uses the same fail-closed `eod_gate()` as schedule.
  No `RUN_EOD=true` bypass remains.
- `session_check()` returns an auditable reason and returns False on any
  exchange-calendar exception. Missing calendar uses the tested holiday fallback.
- Added `scripts/paper_eod_guard.py` + `portfolio_paper_eod_state.json` commit:
  one completed EOD per ET trade date. Same-day retries skip before price/ledger
  work; missing state is the only reason a run can proceed.
- The duplicate guard state is written only after ledger + report succeed and is
  committed with them.

### Safety test evidence

```text
python -m pytest -q tests/test_paper_safety_11b.py tests/test_paper_trading_schedule.py
16 passed
```

```text
python tests/test_p0_paper_ai.py
16 passed
```

No EOD was executed against the production ledger.


## Phase 15.1C workflow safety

- `inputs.eod` is a GitHub Actions Boolean; all workflow conditions now use
  `inputs.eod == true` / `!= true`, never string comparison.
- The minimal `exchange-calendars==4.13.2` dependency is installed and XNYS is
  initialized *before* the gate step. Installation or initialization failure
  fails the job; no EOD step runs.
- Production `paper_trading_schedule.py` is fail-closed if XNYS is unavailable;
  the fallback requires explicit `PAPER_ALLOW_CALENDAR_FALLBACK=1` and is not set
  in the workflow.
- `paper_eod_guard.py` rejects corrupt/non-object/malformed/future state, uses
  atomic temp+replace, and refuses to overwrite a corrupt state.
- `backfill-ohlcv-once.yml` now shares the `us-stock-scan` concurrency group with
  Scan, Paper and Rebuild, because all can write `quant_factor_price_history.csv`.
- Concurrency `cancel-in-progress:false` serializes execution, but GitHub keeps
  only one pending run per group and a newer pending run can replace an older
  one. This is not task-loss protection. Recovery relies on the EOD state file:
  state is written only after ledger+report success and committed with them; an
  interrupted/cancelled/pre-state run leaves no completed-state marker, so the
  next EOD can retry. A second same-day run is skipped.

This is workflow-level idempotency, not a production end-to-end execution.
No production EOD was run in this phase.


## Phase 15.1D final schema and recovery runbook

- `last_completed_et_date` is now strict `YYYY-MM-DD`, valid calendar date,
  no whitespace/slashes/non-zero padding, and not future.
- Optional `completed_at_utc` must be a strict UTC ISO timestamp; optional
  `run_id` must be a string; unknown fields are rejected.
- Corrupt/wrong-shape state exits 2; `--mark-done` never overwrites it.
- Atomic state writes use temp + replace; write failure exits nonzero.
- `docs/PAPER_EOD_RECOVERY_RUNBOOK.md` documents daily checks, missed-EOD
  detection, recovery, and commit/push/cancel/pending-run failure paths.
- Local temporary Git tests cover commit, push rejection, remote state, and
  second-trigger skip. GitHub Actions end-to-end remains unverified.


## Phase 15.1E remote freshness

- Before Guard, EOD-only runs fetch `origin/main`, require a clean workspace and
  a `refs/heads/main` ref, then `reset --hard origin/main`.
- Checkout SHA and synchronized origin/main SHA are logged.
- fetch/reset/origin failures stop the job before Guard.
- Stale checkout and real push/rebase scenarios are tested in temporary Git
  repositories. GitHub Actions end-to-end remains unverified.
