---
name: akshare-ashare-quant
description: Zero-API-key China A-share quantitative data, backtesting, and fund/ETF research skill using AKShare (inspired by Vibe-Trading/agent, faruto/fund-analysis, and JerryLiu369/awesome-quant-skills). Use whenever building, auditing, or migrating strategies for China A-shares (SSE/SZSE/ChiNext/STAR/ETF/mutual funds).
---

# AKShare China A-Share Quantitative Research & Backtest Skill

## Purpose
Standardize zero-cost China A-share & domestic ETF/fund research using `akshare` while enforcing realistic mainland market microstructure rules so backtests never inflate returns.

## 1. Data & Adjustment Discipline
1. **Separate Real Execution Price from Adjusted Signal Price**:
   - Compute momentum/volatility/technical factors on backward-adjusted (`hfq`) or forward-adjusted (`qfq`) series, but simulate integer-lot (`100 股`一手) execution, cash accounting, and dividend cashflows using realistic unadjusted/dividend-aware prices.
   - Preferred AKShare endpoints: `stock_zh_a_hist` (with `adjust="qfq"` / `"hfq"`), `fund_etf_hist_em`, `stock_zh_a_spot_em`, `stock_financial_analysis_indicator`, `stock_hsgt_hist_em` (Northbound flow).
2. **Survivorship & Universe State Machine**:
   - Explicitly handle `ST` / `*ST` warning stocks, trading halts (`volume == 0` -> cannot buy OR sell!), newly listed IPOs (`< 60` trading days), and delisted tickers.
3. **PIT Financial Statement Hygiene**:
   - Anchor quarterly/annual financial metrics to official disclosure date (`公告日期`), never fiscal period end (`报告期`), to eliminate lookahead bias.

## 2. Mandatory A-Share Microstructure & Cost Model
1. **Strict `T+1` Settlement**: Shares bought on day `t` CANNOT be sold until day `t+1` (ETFs with `T+0` cross-border/bond rules must be explicitly whitelisted).
2. **Price Limit Blocking (涨跌停拦截)**:
   - Main board `±10%`, ChiNext/STAR `±20%`, BSE `±30%`, `ST` `±5%`.
   - Reject buys when a stock opens/closes locked at limit-up (`一字涨停`), and delay stop-loss exits when locked at limit-down (`一字跌停`) until the next tradable bar.
3. **Realistic A-Share Transaction Costs**:
   - Sell-side Stamp Duty (`印花税`): `0.05%` (`5 bps`, stocks only; ETFs exempt).
   - Commission (`佣金`): `>= 2–3 bps` each way (minimum `5 RMB` if modeling small accounts).
   - Slippage / Impact: `>= 10–20 bps` one-way depending on daily turnover.
4. **Integer Lot Sizing**: Enforce `100`-share lot multiples (`int(budget / (price * 100)) * 100`).

## 3. Cross-Market Migration Rules (US -> A-Share)
- Replace `^IRX` with China 1Y/3M Shibor or CGB yield (`~1.5%–2.2%`); replace `SHY/UUP/GLD` defensive arsenal with `511010`/`511090` (Treasury ETF), `511880` (Money Market ETF), `518880` (Gold ETF), and `513100`/`513500` (QDII diversification where permitted).
- Always run IS vs single-shot Blind Holdout (e.g., `2017–2021` IS vs `2022–2026` OOS including the 2022–2024 A-share drawdown!) and report Sortino, CVaR 95%, and Ulcer Index.
