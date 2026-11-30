# Scan Failure Forensics — 2026-11-30

## 1. Latest main Scan runs

`gh run list --workflow=scan.yml --branch main --limit 10` returned **10/10 success**.
There is no failed main Scan run in the requested 10-run window.

```text
latest main: 46434227332  success  2026-11-30T14:00:32Z  SHA 954f5ee61b21
previous:    46012015458  success
...
```

Therefore the premise “latest main Scan failed” is not supported by GitHub
evidence. The latest failed Scan in the broader run history is:

```text
run 46441585498
branch fix/p0-paper-ai-freshness
head a10b5298...
conclusion failure
```

That run failed at the **quant-research commit/push step**, not at Scan execution:
rebase conflict on ai_snapshot.csv / ai_text_cache.csv / candidate_factor_snapshots.csv /
quant_factor_snapshot.csv. This was a branch-validation run, not main.

## 2. Main Scan 46434227332

- Scan job: success.
- AI subtask: failed closed.
- Error: `claude-fable-5-1` HTTP 404/400; fallback `gpt-6-astra` HTTP 400;
  gateway available models: `deepseek-flash`, `deepseek-v4-pro`.
- Quote/pool: 300 names; technical 298; AI inputs 2 (ABNB, GE).
- Both AI scores missing → excluded, no fabricated scores.
- No new pending recommendation; pending write 0.
- Quant price history updated: 429 new rows, total 103,892.
- The Scan job itself did **not** fail.

## 3. Classification

```text
AI_SUBTASK_FAILED_SCAN_MAIN_SUCCEEDED
```

Not:

- Scan main program failure;
- data export failure;
- Git push failure on main;
- concurrency cancellation on main;
- external rate-limit (HTTP 429).

The branch run failure was a separate Git rebase/push conflict.

## 4. Fix status

PR #663 changes Scan to:

```text
GPT_MODEL: deepseek-flash
CLAWSOCKET_LIVE_MODEL: deepseek-flash
```

A branch validation run with that config successfully generated GEN/GE snapshots
with `Generated_At=2026-11-30T14:49:26Z`. This is not merged into main.

## 5. Boundaries

- No failed main run was invented.
- No production Scan was rerun in this phase.
- No main push.
- No Paper EOD.
