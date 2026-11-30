# Paper EOD local proof (copy of ledger)

Command:

```text
PAPER_EXECUTION_WINDOW=EOD PAPER_RECORD_OBSERVATION=0 python scripts/paper_trading.py
```

Observed:

```text
EXPIRED BX  signal=2026-10-21 age=40 days
EXPIRED DHR signal=2026-10-22 age=39 days
EXPIRED AMT signal=2026-10-26 age=35 days
filled=0  expired=3  pending=0
```

This is a copy-only proof; production ledger is not modified by the test.
The three old orders are correctly expired, never backfilled at stale opens.
