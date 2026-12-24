---
name: quant-tca-and-backtest-audit
description: Institutional quantitative backtest, transaction-cost analysis (TCA), anti-lookahead, and QuantStats tail-risk auditing skill inspired by quantstats, skill-quant-execution-microstructure, and agent-skills-hub/quant-analyst. Use before promoting any new US or A-share quant strategy or modifying backtest/execution logic.
---

# Quantitative TCA, Anti-Lookahead & Tail-Risk Audit Skill

## 1. Hard Production Freeze Guardrail
- Never modify the frozen live paper strategy (`X16_THERM`), its parameters, `x15_engine.py`, `broker_executor.py`, or production CSV ledgers without explicit user authorization and full walk-forward proof.

## 2. Mandatory Backtest Realism Checklist (Reject If Any Fails)
1. **Strict Causal Execution (`T+1` Open)**: Signals computed at session `t` close may execute no earlier than session `t+1` open.
2. **Zero Lookahead AST Scan**: Run `python scripts/ops_master.py --check` (Quant Guard AST) to guarantee zero `.shift(-k)`, zero `center=True`, and zero `yfinance.info` in historical loops.
3. **Realistic TCA & Financing Drag**:
   - Standard equity/ETF friction: `>= 20 bps` round-trip (or VIX-tiered `20/40/80/100 bps`).
   - Shorting research: charge realistic borrow (`>= 75 bps/yr`) and rebate (`max(0, rf - 50 bps)`).
   - Margin research (`gross > 1.0x`): charge `^IRX + 1.50%/yr` daily financing.
   - Non-US dividends: apply realistic dividend withholding (`30%` US / local stamp duty `0.05%` on A-share sells).
4. **Single-Shot Holdout Discipline**:
   - Freeze all weights, thresholds, and hyper-parameters strictly on the In-Sample (IS) window (e.g., `2017–2021`).
   - Evaluate ONCE on the untouched Blind Holdout window (`2022–2026`). Report IS, OOS, and Full-period metrics honestly — never hide failed experiments.
5. **Overfitting & Tail-Risk Gate (QuantStats Standard)**:
   - Audit **Sortino Ratio**, **Omega Ratio**, **Tail Ratio (`P95/|P5|`)**, **Monthly CVaR 95%**, **Ulcer Index**, **Profit Factor**, **Deflated Sharpe Ratio (DSR)**, and **2020 COVID / 2022 Rate-Bear** crisis drawdowns + recovery days.
   - Refresh the 30-strategy institutional risk matrix via `python scripts/build_quantstats_metrics.py`.

## 3. Output Standard
Always summarize new strategy experiments with a side-by-side table comparing against the frozen live benchmark (`X16_THERM`) and passive market index (`SPY` / `CSI 300`):
`IS Sharpe | OOS Sharpe | Full Sharpe | CAGR | MaxDD | Calmar | Sortino | CVaR95 | Corr vs Live | Verdict`.
