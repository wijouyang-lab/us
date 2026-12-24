---
name: quant-ops-ci-and-reconcile
description: Production quantitative operations, paper-to-broker reconciliation, CRSP ex-dividend gap healing, GitHub Actions concurrency safety, and dual-theme dashboard QA skill. Use whenever deploying quant dashboard updates, troubleshooting GitHub Actions workflows, or verifying paper-broker parity.
---

# Quant Production Operations, Reconciliation & Live QA Skill

## 1. Non-Negotiable Production Guardrails
1. **Frozen Live Strategy Boundary**: Never mutate frozen live strategy code/parameters (`X16_THERM`, `x15_engine.py`, `broker_executor.py`) or production ledger CSVs during research or UI feature work.
2. **Paper-Only & Zero-Force-Push**: Enforce paper-only prefixes (`PK`/`DU` + `localhost`), never run `git push --force`, and preserve shared GitHub Actions concurrency locks (`us-stock-ledger`, `cancel-in-progress: false`).
3. **Lean Production Dependencies**: Keep `requirements-production.txt` minimal and Python 3.12 / pandas 3.0 compatible; never pull heavy research frameworks (`OpenBB`, `qlib`, `vectorbt`, `sklearn`) into nightly CI.

## 2. Broker Reconciliation & Dividend Accounting
- **Ex-Dividend Gap Awareness**: When an ETF/stock goes ex-dividend (`UUP`, `SHY`, etc.), broker mark-to-market equity drops by the dividend until `pay_date` while Yahoo Finance may lag 1–3 days on historical back-adjustment:
  - Track pending payouts in `holding_dividends.json` so Kill Switch & dashboard equity display **Real Equity = Broker Equity + Pending Dividends**.
  - Apply anti-double-counting CRSP backward healing (`obs_ret <= -0.55 * div_yield`) in shadow total-return engines so healing automatically turns off once Yahoo back-adjusts.
- **20-Session Live Readiness Gate**: Require `>= 20` reconciled sessions, max equity drift `< 1.0%`, and mean execution slippage `< 30 bps` before considering real-money migration.

## 3. Pre-Push & Live Dual-Theme QA Checklist
1. Run full automated doctor & tests before every push:
   - `python scripts/ops_master.py --check` (Security Audit + CI Health Doctor + Preflight Gate + Quant Guard AST).
   - `python -m pytest` + `python tests/test_dashboard_data_stability.py`.
2. Verify zero `#anchor` suffixes on local `<a href="...">` links (keeps CI Health Doctor link checks green) and never commit large local research caches (`research_*_cache.csv`, `backups/`).
3. After pushing to `origin/main`, wait for GitHub Pages propagation (~45s) and visually test modified pages in **BOTH Light Mode and Cyber Dark Mode** (`0` console errors, `0` HTTP 404/500, `0` `NaN`/`undefined`, `0` horizontal overflow).
