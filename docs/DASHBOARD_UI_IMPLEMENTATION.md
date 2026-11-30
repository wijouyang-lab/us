# Dashboard UI Implementation v1

## Delivered

- New top `Daily Terminal` block after runtime strip:
  - `aiStatusCard` / `paperStatusCard`.
- `dashboard_export.build_paper_status()` read-only Paper status:
  - ledger cash math, open positions, pending/expired, latest fill, last EOD,
    observation days; PnL is null because no reliable valuation source.
- `dashboard_export` payload now contains `paper`.
- AI card consumes `ai_snapshot_date`, `ai_generated_at`, `ai_status`,
  `ai_stocks_filled`, `model_usage.scan.model`; never uses `scan_date`.
- Existing 90-day/old AI banner logic replaced with `ai_snapshot_date` and a
  no-data state; no invented day count.
- Desktop/mobile screenshots under `docs/screenshots/`.

## Implemented in 15.1H

- 10 first-level `ia-block` containers: System, Market, AI, Today, Paper,
  Long-Term, News, Review, Options, Research.
- Legacy sections are moved into the containers at runtime; original IDs and
  renderers remain intact.
- Today's Opportunities shows actual `stocks[]` with missing AI clearly marked.
- Research Center is a real DOM grouping (quant, Strategy Lab, dividend quality,
  decision inputs, oversold); Strategy Lab retains its page link.
- No source data file is removed.

## Mobile verification

Playwright viewport checks at 320, 375, 390, 430 and 1280 px:

```text
scrollWidth == innerWidth at every width
document body width == viewport width
10 ia-block containers present
Today card present
```

All 10 blocks stack at mobile widths; the legacy market-indicator tables use
internal horizontal scrolling where necessary, not global page clipping.

## Remaining caveats

- Mobile screenshots are full-page and very tall; use the files directly.
- The UI is a local preview, not deployed.

## Data behavior

- Paper never reads `portfolio_50000_*`.
- Pending/Expired are not treated as positions.
- Missing data shows `暂无可靠数据` / `暂无有效 AI 分析`.
- No Paper ledger write.

## Screenshots

- `docs/screenshots/home-desktop.png`
- `docs/screenshots/home-mobile.png`

These are local preview screenshots from a read-only `--no-network` export;
they are not production deployment evidence.


## Phase 15.1J strict ledger and layout evidence

Paper ledger validation now follows the authoritative `scripts/paper_trading.py`
COLUMNS schema. Missing file, zero bytes, schema mismatch, row-width mismatch,
unknown actions, malformed dates, invalid commissions, oversell, negative cash,
and duplicate records fail closed. An anomalous ledger exposes no cash estimate.

A valid schema with only a header is explicit `ledger_state=initialized_empty`;
it is not silently treated as a normal records ledger.

Playwright viewport evidence: `docs/playwright_layout.json`.

```text
width  inner  scroll  overflow-cards  key-element-overflow  js-errors
320    320    320     []              0                     0
375    375    375     []              0                     0
390    390    390     []              0                     0
430    430    430     []              0                     0
1280   1280   1280    []              0                     0
```

All 10 ia-blocks are present at every viewport. Screenshots are
`home-320.png`, `home-375.png`, `home-mobile.png`, `home-430.png`,
`home-desktop.png`.
