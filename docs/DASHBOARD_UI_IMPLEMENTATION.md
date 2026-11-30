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

## Remaining caveats

- Mobile legacy market-indicator internals still require a follow-up responsive
  pass; new IA cards are stacked and width-constrained.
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
