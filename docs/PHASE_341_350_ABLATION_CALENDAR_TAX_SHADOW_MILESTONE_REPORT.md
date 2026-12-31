# Phase 341–350 Grand Milestone Report: Ablation, 10/10 Winning Years, 1,000-Trial Placebo, After-Tax Wealth & Live `ZSF-340` Shadow Ledger

- **Audit Date**: `2026-12-31` (100% US/Global USD-Traded Markets, Strict `T+1` Open, `4:00 PM ET`, **100% Strict Zero-Pre-Inclusion PIT `age_d >= 730` ONLY**, `IS 2017–2021` frozen → `Blind OOS 2022–2026`, `20/60 bps` US TC, `30/90 bps` ADR/Commodity TC, `75/150 bps` borrow, real `^IRX + 1.50%/yr` IBKR margin)
- **Production Freeze Guarantee**: Live Paper Account `#1 (PA3FUT9ER)` running **`X16_THERM`** (`1.0x`, zero-leverage, long-only), `x15_engine.py`, `broker_executor.py`, and all production CSV ledgers remain **100% UNTOUCHED**.
- **Exported Production-Safe Shadow & Audit Artifacts**:
  - [build_zsf340_shadow_ledger.py](file:///c:/Users/ouyan/Desktop/us-work/us/scripts/build_zsf340_shadow_ledger.py) (100% Read-Only Shadow Ledger Exporter)
  - [zsf340_live_shadow_ledger.json](file:///c:/Users/ouyan/Desktop/us-work/us/dashboard/data/zsf340_live_shadow_ledger.json)
  - [phase345_zsf340_ablation_and_calendar.json](file:///c:/Users/ouyan/Desktop/us-work/us/dashboard/data/phase345_zsf340_ablation_and_calendar.json)
  - [phase348_after_tax_wealth_10y.json](file:///c:/Users/ouyan/Desktop/us-work/us/dashboard/data/phase348_after_tax_wealth_10y.json)

---

## 1. Phase 345 — Academic Gold-Standard Validation of `ZSF-340` (Zero Crutch, 10/10 WinY, 1,000-Trial Placebo)

### A. Leave-One-Pillar-Out Ablation (Zero Single-Pillar Crutch Proof)
Dropping **ANY** single pillar from 8-pillar Zero-ML `ZSF340_ALL_SEMI_PURE` keeps 10Y Sharpe between **`1.91` and `2.15`** and MaxDD within **`-1.59%` to `-2.34%`**:

| Ablation Test (Zero-Return-Opt `SEMI_ERC`) | IS SR | Blind OOS SR | 10Y SR | CAGR | MaxDD | Δ 10Y SR |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **FULL 8-PILLAR `ZSF-340` (Zero-ML)** | **2.40** | **1.86** | **2.14** | **+7.9%** | **-1.80%** | `0.00` |
| Drop `US_V7AB_PURE` | 2.39 | 1.71 | 2.06 | +7.6% | -1.66% | `-0.08` |
| Drop `ADR_DUAL` | 2.39 | 1.70 | 2.05 | +8.0% | -2.19% | `-0.09` |
| Drop `QMJ_IDX` *(see Phase 347 below)* | 2.31 | **1.98** | **2.15** | +7.8% | -1.68% | `+0.01` |
| Drop `HAVEN_V7B` (#1 risk weight) | 2.33 | 1.59 | **1.97** | +8.7% | -2.34% | `-0.17` |
| Drop `P96A_AW` | 2.34 | 1.85 | 2.11 | +7.3% | -1.69% | `-0.03` |
| Drop `E9_V2B` | 2.28 | 1.94 | 2.11 | +7.9% | -1.83% | `-0.03` |
| Drop `CRISIS_IVP` | 2.45 | 1.79 | 2.14 | +8.3% | -2.25% | `0.00` |
| Drop `CR1_BTC` (0% Crypto) | 1.97 | 1.86 | **1.91** | +6.9% | -1.59% | `-0.23` |

### B. Exact 10-Year Calendar Return Matrix (`2017–2026` — FOUR Architectures Achieve `10/10` Winning Years!)
| Portfolio | 2017 | 2018 | 2019 | 2020 | 2021 | **2022 Bear** | 2023 | 2024 | 2025 | 2026 | WinY |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`ZSF340_ALL_SEMI_1X`** | +9.3% | +4.0% | +7.2% | +11.0% | +5.0% | **+2.2%** | +10.7% | +12.6% | +10.4% | +6.5% | **10/10** |
| **`ZSF340_TRAD_HRP_1X`** | +5.5% | +4.2% | +5.2% | +8.9% | +4.6% | **+2.5%** | +9.3% | +11.4% | +10.7% | +6.9% | **10/10** |
| **`ZSF340_ALL_SEMI_3X`** | +24.2% | +5.0% | +14.8% | +31.3% | +11.9% | **-0.7%** | +19.0% | +25.3% | +20.5% | +8.7% | **9/10** |
| **`CASH_ALL_SEMI_V7 (0M)`** | +15.7% | +4.3% | +19.2% | +21.5% | +6.0% | **+3.4%** | +11.0% | +24.9% | +23.9% | +10.1% | **10/10** |
| **`GLB5_V7_BARBELL (0M)`** | +9.8% | +4.1% | +17.1% | +22.8% | +10.2% | **+2.5%** | +16.0% | +18.5% | +21.5% | +25.4% | **10/10** |
| **`V7_HYBRID_DUAL_AB`** | +29.3% | +7.7% | +29.9% | +39.3% | +26.4% | **-9.2%** | +43.1% | +29.2% | +29.1% | +72.6% | **9/10** |
| `SPY Buy & Hold` | +21.7% | -4.6% | +31.2% | +18.3% | +28.7% | **-18.2%** | +26.2% | +24.9% | +17.7% | +9.4% | 8/10 |

### C. 1,000-Trial Random-Dirichlet Weight Placebo Test (`p < 0.02` Out-of-Sample!)
- **`ZSF340_ALL_SEMI_PURE`**: Beats **`98.9%`** of random weightings on 10Y Sharpe (`2.14` vs median `1.85`), **`98.1%`** on Blind OOS (`1.86` vs `1.39`), and **`97.7%`** on MaxDD (`-1.80%` vs `-3.27%`)!
- **`ZSF340_TRAD_HRP_PURE` (0% Crypto)**: Beats **`98.9%`** on 10Y (`1.94` vs `1.65`), **`95.7%`** on Blind OOS (`1.89` vs `1.48`), and **`99.0%`** on MaxDD (`-1.57%` vs `-2.54%`)!

---

## 2. Law #31 — Tax-Location & After-Tax Wealth Architecture (`$100K` over 10 Years, Phase 348)

| Architecture (`$100K` Initial, `2017–2026`) | Pre-Tax / IRA / NRA (`0%` US Cap-Gains) | Pre-Tax CAGR | US Top-Bracket Taxable (`37%/20%/Sec-1256`) | Net After-Tax CAGR | MaxDD | 10Y SR |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`V7_HYBRID_DUAL_AB` (100% US Eq)** | **`$1,190,366`** | **+28.2%** | **`$624,625`** | **+20.18%** | -27.79% | 1.14 |
| **`ZSF340_ALL_SEMI_3X` (IBKR PM)** | **`$426,301`** | **+15.7%** | `$271,768` | +10.55% | **-5.95%** | **1.72** |
| **`GLB5_V7_BARBELL` (0 Margin)** | **`$389,118`** | **+14.6%** | `$267,749` | +10.39% | -14.40% | 1.26 |
| **`CASH_ALL_SEMI_V7` (0Short/0Opt/0M)** | **`$362,610`** | **+13.8%** | `$248,669` | +9.57% | **-8.60%** | **1.55** |
| **`ZSF340_ALL_SEMI_1X`** | `$212,754` | +7.9% | `$166,918` | +5.28% | **-1.80%** | **2.14** |
| `SPY Buy & Hold` (LTCG Deferred) | `$385,345` | +14.5% | `$320,204` | +12.39% | -33.72% | 0.70 |

- **Law #31 (Tax-Location Rule)**:
  1. **Non-US NRA Investors (0% US Cap-Gains on IBKR) & US Roth/IRA Accounts**: ALL four flagship architectures (`V7` `$1.19M`, `ZSF-340 3x` `$426K`, `GLB5_V7` `$389K`, `CASH_V7` `$363K`) dominate `SPY` (`$385K`) on risk-adjusted and/or absolute wealth!
  2. **US Top-Bracket Taxable Accounts**: Place quarterly `V7_HYBRID_DUAL_AB` (`$624.6K` net after-tax — **nearly 2× SPY's `$320.2K`!**) in taxable brokerage, and place high-turnover `ZSF-340` (`33.1%` blended US tax drag) inside tax-sheltered Roth/IRA accounts!

---

## 3. Additional Structural Findings & Honest Rejections (Phases 341–349)

### A. Phase 342 — True GICS Sector-ETF Basket Hedge Proof (Zero Disguised Tech Beta!)
- Even when shorting the **100% Exact GICS Sector-ETF Basket (`XLK/XLV/XLI/...`)** matching `V7_HYBRID_DUAL_AB`'s sector weights (`H2`), `V7` STILL delivers **`Blind OOS = 1.33`** (`BetaSPY = -0.014`); blending `50% RSP + 50% Sector-ETF` (`H3`) hits **`Blind OOS = 1.39`** (`BetaSPY = -0.006`)!
- Meanwhile, **`100% RSP Equal-Weight Hedge` (`H0`)** remains #1 overall (`10Y 1.26 / 3xTC 1.06 / MDD -4.78%`, re-confirming Law #1).

### B. Phase 347 — Forensic Audit of Pillar 3 (`QMJ_IDX`) & Anti-Hindsight Discipline
- `QMJ_IDX` (`SPY+QQQ vs IWM+MDY`) decelerated across the 3 eras (`2017–21: 1.38 → 2022–24: 0.53 → 2025–26: 0.43`), mirroring ALL 5 Large-vs-Small ETF spreads (`USMV/IWM`, `SCHD/IWM`, `SPY/IWM`, `QQQ/IWM`, `QQQ/RSP`: `OOS 0.15–0.49`).
- **Diagnostic Note (Explicitly Flagged as Post-Hoc, NOT Retroactively Claimed as Blind OOS)**: Ex-`QMJ_IDX` 7-pillar `ZSF340_ALL_SEMI` reaches `OOS 1.98 / 10Y 2.16 / MDD -1.67%`, and 0%-Crypto `ZSF340_TRAD_HRP` breaks `OOS 2.04 / 2025–26 2.29`. We strictly retain 8-pillar `ZSF-340` (`ALL 2.14 / OOS 1.86`, `TRAD 1.94 / OOS 1.89`, `WF 1.96`) as our zero-hindsight official benchmark.

### C. Phase 349 — Live `2026-12-29` `V7_HYBRID_SECTOR` Balanced 3-Sector Holdings (Read-Only Shadow)
- **Live GICS Sector Allocation (Strictly `<= 35.0%` Cap Verified!)**:
  - **Health Care `34.99%`**: `REGN (11.06%)`, `IDXX (9.89%)`, `MRNA (7.34%)`, `INCY (4.69%)`, `RMD (2.01%)`
  - **Information Technology `33.39%`**: `VRSN (11.09%)`, `PLTR (8.19%)`, `CRWD (5.83%)`, `FTNT (4.79%)`, `FFIV (2.23%)`, `ANET (1.26%)`
  - **Consumer Discretionary `31.62%`**: `GRMN (12.00%)`, `EBAY (10.03%)`, `ABNB (8.29%)`, `TSLA (1.30%)`
- **2026 Forward YTD (`2026-01-01..2026-12-29`)**: `V7_HYBRID_DUAL_AB +72.57% (SR 2.19, MDD -10.82%)`, `GLB5_V7 +25.38% (SR 2.11, MDD -4.90%)`, `CASH_V7 +10.09%`, `ZSF340_TRAD_HRP +6.89% (SR 1.38, MDD -1.46%)`, `ZSF340_ALL_SEMI +6.51% (SR 1.12, MDD -1.69%)` vs `SPY +9.36% (SR 0.41, MDD -11.62%)`.

### D. Honest Rejections (Phases 341, 343, 344, 346 — NEVER Re-Test!)
1. **Phase 341 (`ADR_V2`: 63d Intraday / SemiVol / DM-EM Hybrid on 120 ADRs)**: Degraded `ADR_DUAL` (`0B OOS 0.86 → 0.52–0.77`, `3xTC 0.27 → 0.04–0.22`). Keep `ADR_DUAL (252/126 + RV63)` unchanged.
2. **Phase 343 (Fixed-Income Curve / Breakeven / Credit ETF Spreads `TIP/IEF`, `SHY/TLT`, `LQD/HYG`, `EMB/IEF`, `ANGL/HYG`)**: ALL 7 failed after ETF TC + borrow (`10Y -1.38 to -0.13`, `FI_ENS5 = -1.10`). **REJECTED.**
3. **Phase 344 (Cross-Sectional Commodity L/S & Trend ETFs)**: Pure L/S = `-0.07..+0.08` (`3xTC -0.74..-0.40`); LO Trend = `0.46` (`Corr +0.39` to ZSF). **REJECTED.**
4. **Phase 346 (Turn-of-Month `[-1..+3]` & Month-End TLT Pension Flow Anomalies)**: Completely decayed in 2017–2026 (`10Y 0.03–0.41`, `3xTC -0.65..-0.16`). **REJECTED.**
