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

## Not yet delivered

- Full 10-block DOM reordering of all legacy sections.
- Research Center route (only an anchor link to the existing Quant section).
- Today's Opportunities redesign.
- Options summary-only home card.
- The legacy page still contains all old sections; no data files deleted.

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
