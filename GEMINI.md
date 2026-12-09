---
description: Non-negotiable production guardrails for the US Quant Paper-Trading System (wijouyang-lab/us).
---

# Project Production Rules — US Quant Paper-Trading System (`wijouyang-lab/us`)

These rules come directly from `ANTIGRAVITY_HANDOFF.md` Section 2 and are **non-negotiable production guardrails**. Never violate them in any task, refactor, or upgrade.

## Non-Negotiable Production Guardrails (DO NOT VIOLATE)

1. **Paper-Only Ledger**:
   - Never connect live brokerage execution without explicit user authorization.
   - Always preserve `US-50000-001` ledger continuity (`initial_capital = 50000.0`, `cash`, `equity`, and `realized_pnl` history intact).
   - Never mutate legacy `portfolio_50000_*` files from `mom_stop12_5.py`.

2. **\$0 Free Data Only & Zero `sklearn` Dependency**:
   - Exclusively use free `yfinance` / FRED / cached `sp500_constituents.csv` data.
   - Zero paid API keys.
   - Zero `scikit-learn` (`sklearn`) dependency — use pure NumPy/SciPy/Pandas (closed-form Ridge in `x11_apex_engine.py`).

3. **Zero Leverage & Risk Ceiling**:
   - Strictly `<= 1.0x` gross exposure (`MAX_TOTAL = 0.98`, keeping a `2%` cash buffer).
   - Hard rebalance caps: single stock `<= 10%` (`MAX_SINGLE_STOCK = 0.10`), GICS sector `<= 25%` (`MAX_SECTOR = 0.25`).
   - Target `MaxDD <= 25%`.
   - Strictly causal T+1 next-session-open execution (`no look-ahead`).

4. **AI Model Lock**:
   - Keep single model `deepseek-flash` with `CLAWSOCKET_AUTO_FALLBACK="0"` across workflows (`scan.yml`, `review.yml`, registry/dashboard metadata).
   - Never enable multi-model fallback or introduce fallback models (e.g. `claude-fable-5-1`).

5. **Workflow Integrity**:
   - Do **NOT** re-add `.github/workflows/evolve.yml`.
   - Preserve exact execution order in `.github/workflows/scan.yml`:
     `quant_factor_price.py` -> `mom_stop12_5.py --mode scan` -> `mom_stop12_5.py --mode dashboard`.
   - Preserve the shared concurrency lock `group: us-stock-ledger` in `.github/workflows/scan.yml` and `.github/workflows/review.yml`.
   - Never use `git push --force` / `-f` on `main`.

6. **Head-to-Head Benchmark Preservation**:
   - Always keep **`X7_TRIN_ME`** registered in `strategy_registry.json` and displayed in `strategy_lab.html` for ongoing head-to-head comparison against `X11` champions (`X11_APEX`, `X11_PIT`, `X11_DEF`, `X11_ACT80`).
   - Keep `x6_aaa_minvar_engine.py` intact for archive/rollback.

## Disproved Research Dead Ends (Do Not Re-Test)

Per `ANTIGRAVITY_HANDOFF.md` Section 4 (Rounds 1–48), do not re-test:
- Continuous cross-asset macro ramps (`HYG/LQD + IWM/SPY + GLD/TLT`)
- Top-2 concentrated haven routing (always use inverse-vol diversified positive havens; ban `IEF/TLT` in rate-hike regime)
- VIX ratio spike shield (`VIX/SMA60 > 1.35`)
- Pure global ETF-only engines
- Linear walk-forward Ridge without nonlinear `X^2` + interaction terms
- Static 2-tranche staggering (`ME+D15`)
- Standalone Blitz Residual Momentum, Low-Beta BAB, 11-Sector Top-2, Factor Momentum, or S&P 500 Breadth `<45%`
- Kitchen-sink over-stacking (`SECREL + Spline11 + DD_BRAKE` simultaneously)
- Round 49 dead ends: Intraday CLV + Up/Down dollar-volume sleeve (degraded both TORT & PIT Sharpe), 20d cross-sectional average correlation `> 0.55` VolCap tightening (redundant with VolCap), and `PRUNE_FLOOR >= 3.0%` (clips multi-sleeve ML/SECREL alpha; keep `PRUNE_FLOOR = 0.010` + 3-day confirmed Bear-Purge)
