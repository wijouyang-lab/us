# Dashboard Homepage Information Architecture Audit

Date: 2026-11-30  
Scope: audit and implementation plan only. No production deployment.

## 1. Current inventory

`index.html` contains 104 DOM ids. There are **18 decision-oriented top-level sections** (DOM ids are not sections):

| Section | DOM id | Data source | Renderer |
|---|---|---|---|
| Runtime strip | runtimeStrip | runtimes | renderRuntime |
| Global market bar | gmBar | market / market_indicators | renderGlobalMarket |
| Market indicators | marketIndicatorsCard | market_indicators | renderMarketIndicators |
| Decision inputs | decisionInputsCard | decision_inputs | renderDecisionInputs |
| News | newsCard | news_data/news_translations | renderNews |
| Macro | macroCard | macro_* | renderMacro |
| Skill serenity | skillSerenityCard | skill_serenity/serenity_verified | renderSkill |
| Long-term portfolio | portfolioSec | portfolio_50000_* | renderPortfolio |
| Stopped trades | stoppedCard | portfolio transactions | renderStopped |
| Profit taken | profitCard | portfolio transactions | renderProfit |
| Oversold | oversoldCard | oversold_candidates | renderOversold |
| Strategy lab link | strategyLabLink | static link | - |
| Quant | quantSec | quant | renderQuant |
| Dividend quality | dividendQualitySection | dividend_quality | renderDividend |
| Review | review (revSubHome, reviewTiles) | review | renderReview |
| Options | tradeCard / optSubHome | options | renderOptions |
| History | histList | history | renderHistory |
| Stock detail | detail | stocks[] | openDetail |

Additional: `boot`, `pfSummary`, `pfCurve`, `pfTarget`, `pfPositions`, `pfTxns`, chart/detail ids.

## 2. Proposed home structure (10 first-level blocks)

### ① System Status
- runtimeStrip + AI status header.

### ② Market Overview
- merge `gmBar` + `marketIndicatorsCard` + `macroCard` + `skillSerenityCard` into one top block.
- keep `macro` event content as a collapsed subpanel.

### ③ AI Research
- new independent card.

### ④ Today's Opportunities
- existing stock decision cards.

### ⑤ Paper Trading
- new independent card.

### ⑥ Long-Term $50,000 Account
- merge `portfolioSec` + `stoppedCard` + `profitCard` into one account block.
- keep PnL, cash, positions, open orders, closed trades.

### ⑦ Market News

### ⑧ Strategy Performance & Review
- merge `review` + `histList` + observation log.
- move detailed event ledger into Research Center.

- keep `newsCard`; add macro event items as a collapsed section.
- no duplicate news in macro card.

### ⑨ Options Summary
- home shows count, active strategies and latest expiry only.
- full option chain/strategy detail stays in stock detail.

### ⑩ Research Center
- move `quantSec`, `strategyLabLink`, `dividendQualitySection`, `decisionInputsCard` out of the daily home.
- preserve all source data and routes.

### New home status blocks
1. **AI Research Status** — `ai_generated_at`, `ai_snapshot_date`, success count, failure count, model, cache count, latest failure reason.
2. **Paper Trading** — cash, positions, pending/expired, latest fill, last EOD, observation days, PnL only when real data exists.

## 3. Mapping / counts

| Current | New |
|---|---|
| gmBar, marketIndicatorsCard, macroCard, skillSerenityCard | Market Overview |
| portfolioSec, stoppedCard, profitCard | Long-Term Account |
| review, histList, observation log | Strategy Performance & Review |
| newsCard + macro events | Market News |
| tradeCard / optSubHome | Options Summary |
| quantSec, strategyLabLink, dividendQualitySection, decisionInputsCard | Research Center |
| detail | Stock Detail (unchanged) |

```text
current decision sections: 18
home blocks: 10
moved to Research Center: 4
new home status blocks: 2
duplicated representations removed: market/macro/news repetition
underlying data files deleted: 0
```

## 4. Data contracts

AI block must use only:

```text
meta.ai_generated_at
meta.ai_snapshot_date
meta.ai_stale_trading_days
meta.ai_status
meta.ai_stocks_filled
model_usage.scan.model
```

No `scan_date`, no price timestamp, no generated fallback text.

Paper block must use only:

```text
portfolio_paper_transactions.csv
portfolio_paper_observation_dates.csv
portfolio_paper_eod_state.json
```

It must never read `portfolio_50000_*` or `portfolio` from dashboard_data.

## 5. Implementation plan

1. Add `dashboard/ia_contract.json` schema for the two status blocks.
2. Add read-only `dashboard_ia_status.py` that maps existing files to the contract.
3. Add `aiStatusCard` / `paperStatusCard` containers to index.html.
4. Move research blocks behind a Research Center route; keep IDs/data intact.
5. Keep legacy DOM ids as hidden compatibility anchors until a separate cleanup PR.
6. Add contract and empty-state tests; no data mutation.

## 6. Non-goals / safety

- no deletion of data files;
- no change to Scan/Review/Evolve decisions;
- no change to capital, fills, or ledger;
- no simulated values where data is absent;
- no production deployment in this PR.
