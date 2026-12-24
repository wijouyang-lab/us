---
name: sec-edgar-deep-research
description: Zero-cost official SEC EDGAR filings research skill (10-K, 10-Q, 8-K, Form 4, 13F, XBRL companyfacts) inspired by dgunning/edgartools and OneWave-AI/sec-filing-puller. Use whenever auditing US stock fundamentals, checking earnings quality, verifying insider buying/selling, or scanning material 8-K disclosures without paid APIs.
---

# SEC EDGAR Official Filings & XBRL Deep Research Skill

## Purpose
Pull authoritative, point-in-time (PIT) U.S. corporate filings directly from official SEC EDGAR REST APIs (`https://www.sec.gov` & `https://data.sec.gov`) at **\$0 cost** with zero HTML scraping and strict filing-date anti-lookahead discipline.

## Mandatory Compliance & Rate-Limit Rules
1. Always send a descriptive HTTP `User-Agent` header (e.g., `USQuantResearchDesk/2.0 (admin@usquantresearch.org)`).
2. Throttle requests to `<= 7 requests/second` (`time.sleep(0.14)` between calls).
3. Never use `yfinance.info` trailing ratios for historical backtests; always anchor fundamental metrics to SEC **`filed`** dates (Point-in-Time).

## Official Endpoint Workflow
1. **Ticker → 10-digit CIK Resolution**:
   - Endpoint: `https://www.sec.gov/files/company_tickers.json` (cache locally up to 7 days).
2. **Recent Filings, 8-K Material Items & Form 4 Activity**:
   - Endpoint: `https://data.sec.gov/submissions/CIK{cik10}.json`
   - Parse `filings.recent`: `form`, `filingDate`, `reportDate`, `items`, `accessionNumber`.
   - Flag high-severity 8-K items immediately: `1.02` (termination of material agreement), `2.05` (restructuring/layoffs), `2.06` (impairment), `3.01` (delisting notice), `4.01` (auditor change), `4.02` (non-reliance/restatement).
3. **Structured XBRL Financial Statements (`companyfacts`)**:
   - Endpoint: `https://data.sec.gov/api/xbrl/companyfacts/CIK{cik10}.json`
   - Extract `facts["us-gaap"]`:
     - Revenue: `RevenueFromContractWithCustomerExcludingAssessedTax` -> fallback `Revenues` / `SalesRevenueNet`.
     - Profitability: `NetIncomeLoss`, `OperatingIncomeLoss`, `GrossProfit`.
     - Cash Flow: `NetCashProvidedByUsedInOperatingActivities` minus `PaymentsToAcquirePropertyPlantAndEquipment` = **Free Cash Flow (FCF)**.
     - Balance Sheet: `CashAndCashEquivalentsAtCarryingValue` vs `LongTermDebtNoncurrent` / `LongTermDebt`.
   - Always separate **standalone ~90-day quarterly flows** (`70 <= (end - start).days <= 110`) from YTD cumulative flows (`160–280` days) and annual flows (`330–390` days) before calculating YoY growth!

## Repository Integration
- Run `python scripts/build_sec_edgar_deep.py` to refresh `dashboard/data/sec_edgar_deep.json` and feed official SEC fundamentals into `ai_pm/context_builder.py` -> AI Committee.
- For ETF holdings (`UUP`, `SHY`, `GLD`, `SPY`, etc.), mark them `ETF_EXEMPT` instead of treating missing 10-Q data as an error.
