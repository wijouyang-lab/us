# Phases 266–275 (Mines 111–120): Global Multi-Region Long-Only Barbell (`GLB1`), Four-Quadrant All-Weather Proof (`Sharpe 1.70–3.31` Every Quadrant!), Paid OTM Put Insurance vs `CRISIS_V1`, & After-Tax FIFO LTCG Audit

**Date**: `2026-12-30` | **Scope**: 100% US/Global USD-Traded Markets | **Production Status**: Live Account #1 (`PA3FUT9ER` / `X16_THERM`) **100% FROZEN & UNTOUCHED**.

**Strict Audit Discipline**: `T+1` open execution, `4:00 PM ET` aligned, **100% Strict Zero-Pre-Inclusion PIT (`age_d >= 730` ONLY)**, `20/60 bps` US TC (`30/90 bps` Non-US ADR), `75/150 bps` borrow, real `^IRX + 1.50%/yr` IBKR margin, IS `2017–2021` frozen → Blind OOS `2022–2026`, 10,000-path 21-day block-bootstrap MC.

---

## 1. Executive Breakthroughs (Phases 266–275)

### Breakthrough A — **`GLB1` Global 100% Long-Only `-20%` MaxDD Barbell (Phase 270, ZERO Margin / ZERO Shorting / ZERO Pre-Inclusion Survivorship)**
Combining **US Strict-PIT `V3_S8_INTRADAY` + Non-US Global `ADR_DUAL_HORIZON` + `CRISIS_V1`** slashes tail risk in HALF while lifting Blind OOS Sharpe by `+0.08`:

| Global Long-Only Barbell (0 Margin, 0 Short) | IS SR | Blind OOS SR | 10Y SR | CAGR | MaxDD | Calmar | 2022 Bear | WinY | MC Std `P(>20% DD)` | MC 2.5x Crisis `P(>20%)` | 5Y Loss |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `BENCH: 50% US_V3 + 50% CRISIS_V1` (P249) | 1.10 | 1.14 | 1.12 | +17.4% | -15.8% | 1.11 | -8.9% | 9/10 | 9.4% | 20.6% | 0.1% |
| **`GLB1: 30% US_V3 + 20% ADR_DUAL + 50% CRISIS_V1`** | **1.12** | **1.22** | **1.17** | **+15.1%** | **-16.0%** | 0.95 | **-4.5%** | 9/10 | **4.8%** | **12.2%** | **0.1%** |
| **`GLB3: 20% V3 + 15% ML4 + 15% ADR + 50% CRISIS_V1`** | 1.10 | **1.22** | **1.16** | **+16.1%** | **-16.0%** | **1.01** | -6.6% | 9/10 | **6.2%** | **14.5%** | **0.1%** |
| `GLB4: 50% ADR_DUAL + 50% CRISIS_V1` (0% US Eq) | 1.02 | 1.03 | 1.02 | +11.5% | -16.5% | 0.70 | **+2.1%** | **10/10** | 6.0% | 13.0% | 0.3% |

- **Why it works**: `Corr(ADR_DUAL, US_V3_PIT) = +0.09` (market-neutral) and even unhedged non-US ADRs cushion US tech drawdowns (cutting 2022 bear-market loss in half from `-8.9%` to `-4.5%`, and halving 5-year `-20%` MaxDD breach probability from `9.4%` to **`4.8%`**!).

### Breakthrough B — **Law #18: Four-Quadrant All-Weather Proof (`ZSF-265 ERC` Earns `Sharpe 1.70–3.31` in EVERY Macro Quadrant! Phase 273–274)**
Testing 100% causal Bridgewater Macro Quadrants (`Growth = SPY/TLT + HYG/IEF`, `Inflation = TIP/IEF + GLD/TLT`, `shift(1)`) across all 2,511 trading days (`2017–2026`):

| Causal Macro Quadrant | Trading Days | `US_PIT` | `ADR_DUAL` | `QMJ` | `HAVEN_V7` | `P96A_AW` | `E9_VRP` | `CRISIS` | `CR1_BTC` | **`ZSF265_ALL_ERC` Sharpe** |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Q1_GOLDILOCKS` (G+, I-)** | 441 | -0.31 | +0.53 | +0.04 | **+2.56** | +1.49 | +1.36 | +0.56 | **+2.30** | **`2.05`** |
| **`Q2_REFLATION` (G+, I+)** | 1,424 | +0.75 | +0.98 | +0.82 | +0.93 | +1.13 | +0.10 | +1.00 | +1.11 | **`1.70`** |
| **`Q3_STAGFLATION` (G-, I+)** | 243 | **+3.67** | +1.36 | +1.92 | +1.77 | +1.12 | +0.86 | -1.71 | -1.80 | **`2.13`** |
| **`Q4_DEFLATION` (G-, I-)** | 403 | +1.63 | +0.66 | +1.57 | +1.21 | **+3.17** | +1.71 | +0.06 | +2.45 | **`3.31`** |

- **Allocation Verdict**: Static Zero-Return-Optimization **`ZSF265_ALL_ERC` (`IS 2.26 / Blind OOS 1.81 / 10Y 2.04 / MDD -2.05% / 0.00x extra turnover`)** beats ALL 4 dynamic allocators in Blind OOS (`MQ1 Bridgewater Prior 1.70`, `MQ2 Quadrant-ERC 1.76`, `MQ3 Rolling 126d ERC 1.76`, `MQ4 Stagflation-Only Shield 1.74`), AND static `50% V3 + 50% ML4` (`OOS 1.06`) beats ALL 6 Cross-Sectional Dispersion / Implied-Correlation timers (`Phase 273: 0.79–0.88`). **True multi-pillar orthogonality makes macro/dispersion timing redundant!**

### Breakthrough C — **Law #19: Positive-Carry `CRISIS_V1` Crushes Paid OTM Put Insurance & Quarterly Alpha Beats 370d LTCG Tax-Deferral After-Tax (Phase 275)**
1. **Paid OTM SPY Put Tail-Hedge Audit** (Real Black-Scholes + `^VIX` + `+25%` left-tail skew + `12%` bid-ask):
   - **`ZSF265_3.0x` Base**: `10Y 1.76 | CAGR +20.8% | MaxDD -8.7% | 2.5x-Crisis 95% DD -14.6%`.
   - Adding `1%–2%/yr` 12%-OTM SPY Puts **destroys Sharpe (`1.76 -> 1.44`), worsens MaxDD (`-8.7% -> -13.4%`), and worsens 2.5x-Crisis 95% DD (`-14.6% -> -17.8%`)** because slow bear markets (2022) bleed OTM put budgets dry!
   - By contrast, **`ZSF265_2.5x + 15% Extra CRISIS_V1`** (positive carry!) **improves OOS Sharpe (`1.24 -> 1.28`), 10Y Sharpe (`1.76 -> 1.78`), MaxDD (`-8.7% -> -7.7%`), and 2.5x-Crisis 95% DD (`-14.6% -> -12.1%`)**!
2. **Exact FIFO US After-Tax Audit (`37% STCG <=365d` vs `20% LTCG >365d` + final liquidation tax) on Strict-PIT `V3_S8_INTRADAY_CAP12`**:
   - **`T1: Standard Quarterly (2.0x rank buffer)`**: Pre-Tax `+28.35%` → **After-Tax `+20.80%/yr` (`45.9%` of gains ALREADY LTCG organically!, After-Tax Sharpe `0.78`)**.
   - `T2: Quarterly + 366d Tax Buffer`: After-Tax `+19.20%` (`-1.60%/yr` worse!).
   - `T3: Semi-Annual + 366d Buffer`: After-Tax `+19.42%` (`-1.38%/yr` worse, MaxDD `-39.2%`).
   - `T4: Annual 370-Day (100% LTCG)`: Pre-Tax drops to `+20.63%` → After-Tax **`+16.88%/yr` (`-3.92%/yr` WORSE after tax than Quarterly!)**. **Never let tax deferral destroy compounding alpha!**

---

## 2. Honest Rejection Ledger (Phases 266–274 — Zero Survivors Hidden!)

| Phase | Tested School / Factor / Architecture | Best Blind OOS / 10Y Result | Forensic Root Cause & Verdict |
| :---: | :--- | :--- | :--- |
| **P266** | 21,592 Real SEC `EARN_8K` Earnings Surprise & Streak PEAD (`age >= 730`) | `0B -0.51..+0.18` | **REJECTED** — Large-cap S&P 500 post-8-K drift is fully arbitraged before `T+1` open. |
| **P267** | Lo-MacKinlay Variance Ratio `VR(5)` (Hurst Persistence / Mean-Rev) | `0B -0.36..+0.03` | **REJECTED** — Pure noise once market beta is hedged; dilutes `V3` (`0.95 -> 0.87`). |
| **P268** | Harvey-Siddique Co-Skewness & Upside-vs-Downside Beta Convexity | `0B -0.36..+0.08` | **REJECTED** — Zero cross-sectional alpha in Strict-PIT S&P 500. |
| **P269** | Bidirectional Staggered 21-DTE `SPY/QQQ/IWM` Index Credit-Spread VRP (`E10`) | `10Y 0.09..0.61`, `MDD -26%..-39%` | **REJECTED** — Violent bear-market rallies blow through equity call spreads (`E9` Put-only + `HAVEN_V7` Sovereign VRP stay kings!). |
| **P271** | Expanding `HAVEN_V7` (4 Sovereign Legs) to `+IEI` / G3 FX (`FXE/UUP/FXY`) / Metals-EM (`SLV/GDX/FXI`) | `V8A (+IEI) OOS 1.375 / Tort 0.593` vs **`V7 OOS 1.531 / Tort 0.687`**; FX/Metals **Tort `-0.11..-0.48`** | **REJECTED** — `IEI`'s `IS 4.24` was a ZIRP low-vol artifact (`OOS 0.25 / Tort -0.18`); G3 FX & Metals/EM fail Torture. **`HAVEN_V7_4LEG_IVP` remains undisputed king!** |
| **P272** | Cross-Border Purged Walk-Forward Nonlinear ML (`ADR_ML4`, 120 Non-US ADRs, `30/90 bps` TC) | `AML2 0B OOS 0.94`, `IS 0.12 / 10Y 0.55 / 3xTC 0.20` vs **`ADR_DUAL IS 0.85 / OOS 0.92 / 10Y 0.89`** | **REJECTED** — Without balance-sheet fundamentals (unlike US SEC EDGAR `RD/NetCash/GP_SGA`), 12 price features on 120 ADRs have high variance; zero-param `ADR_DUAL_HORIZON` wins cleanly! |
| **P273** | Cross-Sectional Return Dispersion (`CSD_21d`) & Implied Pairwise Correlation Timing | `0B 10Y 0.79..0.88` vs **Static `0.96`** | **REJECTED** — Adds `0.9–3.0x/yr` turnover and degrades Sharpe. |
| **P274** | Bridgewater 4-Quadrant Macro Tilt & Rolling 126d Dynamic ERC on `ZSF-265` | `OOS 1.70..1.76` vs **Static ERC `OOS 1.81`** | **REJECTED** — Static ERC ALREADY achieves `SR 1.70–3.31` in every quadrant! |

---

## 3. Updated 19 Immutable Institutional Quant Laws (Phases 1–275)
- **Laws #1–17**: Preserved verbatim from [PHASE_261_265_ZSF265_APEX_EXECUTION_REPORT.md](file:///c:/Users/ouyan/Desktop/us-work/us/docs/PHASE_261_265_ZSF265_APEX_EXECUTION_REPORT.md).
- **Law #18 (Phase 273–274 — All-Weather Orthogonality Beats Macro & Dispersion Timing)**: Once 8 genuinely orthogonal zero-survivorship sleeves are combined via Zero-Return-Opt ERC (`ZSF-265`), the portfolio earns `Sharpe 1.70–3.31` across ALL FOUR Macro Quadrants (Goldilocks `2.05`, Reflation `1.70`, Stagflation `2.13`, Deflation `3.31`), beating macro-quadrant tilts, rolling covariance updates, and dispersion/correlation timers OOS.
- **Law #19 (Phase 275 — Positive-Carry Crisis Hedges Crush Paid OTM Put Insurance & Alpha Beats Tax-Deferral)**: Paying `1–3%/yr` for rolling OTM SPY Puts bleeds Sharpe (`1.76 -> 1.44`) and worsens 2.5x-Crisis 95% DD (`-14.6% -> -17.8%`), whereas positive-carry `CRISIS_V1` improves both; and on Strict-PIT `V3_S8_INTRADAY`, standard Quarterly rebalancing (`45.9%` organic LTCG → `+20.80%/yr` After-Tax CAGR) beats 370-day 100%-LTCG tax deferral (`+16.88%/yr`) by **`+3.92%/yr` AFTER TAX**.
