# Phase 381–390 Institutional Research Report: Law #34 (CBOE Triple Volatility-Surface Gate), Empirical Kelly / IBKR PM Leverage Cliff, Zero-Tuning Equal-Weight `V8` Proof & `ZSF-390`

- **Audit Date**: `2026-12-31` (100% US/Global USD-Traded Markets, Strict `T+1` Open, `4:00 PM ET`, **100% Strict Zero-Pre-Inclusion PIT `age_d >= 730` ONLY**, `IS 2017–2021` frozen → `Blind OOS 2022–2026`, `20/60 bps` TC, `75/150 bps` borrow, real `^IRX + 1.50%/yr` IBKR margin)
- **Production Freeze Guarantee**: Live Paper Account `#1 (PA3FUT9ER)` running **`X16_THERM`** (`1.0x`, zero-leverage, long-only), `x15_engine.py`, `broker_executor.py`, and all production CSV ledgers remain **100% UNTOUCHED**.
- **Exported Artifacts**:
  - [phase384_385_vix_term_vrp_and_kelly.json](file:///c:/Users/ouyan/Desktop/us-work/us/dashboard/data/phase384_385_vix_term_vrp_and_kelly.json)
  - [zsf390_triple_vol_apex.json](file:///c:/Users/ouyan/Desktop/us-work/us/dashboard/data/zsf390_triple_vol_apex.json)

---

## 1. Law #34 — CBOE Triple Volatility-Surface Gate (`^SKEW >= 125 & ^VVIX <= 120 & ^VIX/^VIX3M <= 1.00`, Staggered 21-DTE, Phase 384)

Adding the **CBOE Volatility Term-Structure Contango Condition (`^VIX / ^VIX3M <= 1.00`)** to Law #21 simultaneously upgraded **BOTH** Sovereign VRP (`HAVEN_V8`) and Equity VRP (`E9_V3`) across EVERY single metric (IS, Blind OOS, 10Y, 3x Torture, AND MaxDD):
- **`HAVEN_V8_TRIPLE` (4-Leg `GLD/IEF/TLT/TIP` 63d IVP)**:
  - Normal: **`IS 1.10 | Blind OOS 1.59 | 10Y 1.34 | MDD -3.54%`** (slashed from `-4.10%`!)
  - Torture (`3x` Bid-Ask): **`IS 0.47 | Blind OOS 0.72 | 10Y 0.59`**
- **`E9_V3_TRIPLE` (SPY Equity Put-Spread VRP)**: **`IS 1.20 | Blind OOS 0.29 | 10Y 0.81 | MDD -5.56%`** (slashed from `-6.20%`!)
- **Listed Options-Income ETF Reality Check (Phase 384B)**: Retail covered-call/put-write ETFs (`PBP 0.39 / -33.3%`, `XYLD 0.44 / -33.5%`, `QYLD 0.47 / -24.8%`, `JEPI OOS 0.28 / -13.7%`) suffer full equity crash beta, confirming why our defined-risk Sovereign `HAVEN_V8` (`1.34 / -3.54%`) is structurally superior.

---

## 2. `ZSF-390` Leaderboard & Empirical Kelly / IBKR PM Leverage Cliff (Phases 385, 389–390)

### A. `ZSF-390` Apex Architectures (Zero Return Opt, Zero ML, `DSR(N=390)`)
| Portfolio Architecture (Strict PIT `age >= 730`) | IS SR | Blind OOS SR | 10Y SR | CAGR | MaxDD | Calmar | 12M Floor | DSR (`N=390`) | 2026 YTD |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **👑 `ZSF390_HERC_CVAR95` (Law #34 Triple, 1.0x)** | **2.40** | **1.90** | **2.16** | **+8.0%** | **-1.74%** | **4.57** | **+2.01%** | **100.0%** | **+6.40%** |
| **👑 `WF_EXPAND_390_ALL_SEMI` (0-Hindsight WF)** | **2.49** | **1.89** | **2.21** | **+8.9%** | **-2.69%** | **3.32** | **+1.71%** | **100.0%** | **+6.31%** |
| **🏦 `ZSF390_HERC_3X` (IBKR PM)** | **2.00** | **1.47** | **1.74** | **+16.0%** | **-6.04%** | **2.64** | `-1.61%` | **99.3%** | **+8.28%** |
| **🏦 `ZSF390_HERC_4X` (IBKR PM Sweet-Spot)** | **1.95** | **1.41** | **1.69** | **+20.1%** | **-8.67%** | **2.31** | `-3.59%` | **98.9%** | **+9.15%** |
| **🛡️ `ZSF390_TRAD_HRP` (`0% Crypto`, 1.0x)** | **1.98** | **1.91** | **1.94** | **+6.9%** | **-1.53%** | **4.50** | **+1.98%** | **99.9%** | **+6.66%** |
| **🛡️ `WF_EXPAND_390_TRAD_HRP` (`0% Crypto` WF)** | **2.02** | **1.89** | **1.96** | **+7.0%** | **-1.47%** | **4.76** | **+1.67%** | **99.9%** | **+6.50%** |
| **📦 `UPG9A_TRIPLE_6ACCT` (Acct #1 `X16` Frozen)** | **2.21** | **1.50** | **1.88** | **+12.4%** | **-4.48%** | **2.76** | **+1.56%** | **99.9%** | **+6.45%** |

### B. Phase 385 — Exact Empirical Kelly & Nonlinear IBKR PM Margin-Call Cliff (`1.0x .. 6.0x`)
- `1.0x .. 3.5x`: `P(MaxDD > 20%) = 0.0%`, `P(Margin Call) = 0.00%` (`3.5x` earns `+18.0% / -7.11%`).
- **`4.0x` (Institutional Ceiling)**: **`+20.0% CAGR | -8.61% MDD | P(>20%) = 0.7% | P(Margin Call) = 0.00%`**.
- **`6.0x` (Nonlinear Cliff!)**: `P(Margin Call)` jumps abruptly from **`0.00% → 16.55%`** (`P(>20%) = 18.7%`). **Rule**: Never exceed `3.0x–4.0x` on IBKR Portfolio Margin!

---

## 3. Phase 388 — Zero-Tuning Equal-Weight `V8` Proof (`1/6` per Economic Block!)
- Giving **exact `1/6` (`16.67%`) equal weight** to all 6 economic blocks (`RD/A`, `NetCash/A`, `GP/SGA`, `DuPont Velocity`, `ResidIR126`, `Quiet-ID+DVol`) with **ZERO weight tuning** achieves **`Raw IS 1.23 / Blind OOS 1.20 / 10Y 1.21 (+30.5%)`** and **`0-Beta IS 1.26 / Blind OOS 1.33 / 10Y 1.29 / 3xTC 1.08`**! This proves `V8_APEX`'s alpha is structural (`~50%` SEC fundamentals + `~50%` market microstructure), NOT weight-overfit!

---

## 4. Honest Rejections (Phases 381, 382, 383, 386, 387 — NEVER Re-Test!)
1. **Phase 381 (Hou 2007 Industry-Leader Spillover & Leader-Laggard Catch-Up)**: Degraded `V8` (`0B 1.38 → 1.23–1.30`, standalone `-0.31`). **REJECTED.**
2. **Phase 382 (SEC `REDFLAG_8K`, `DILUTION`, `EXEC_502`, `INSIDER_144` Filters)**: Hard ban hurt (`1.38 → 1.12`); `-10% INSIDER_144` was flat (`1.39` vs `1.38`, `3xTC 1.16` vs `1.17`). **REJECTED on parsimony.**
3. **Phase 383 (George–Hwang 2004 52-Week High Anchoring `P / High252`)**: Degraded `V8` (`0B 1.38 → 1.19–1.24`, standalone `-0.04`). **REJECTED.**
4. **Phase 386 (9-Sector SPDR ETF Rotation Twin `SEC1..SEC3`)**: `LO 0.63` (trailed SPY `0.70`), `L/S -0.19`. Coarse sector ETFs cannot replicate intra-sector single-stock alpha. **REJECTED.**
5. **Phase 387 (Weekly Residual Hit-Rate & Vol-Compression `-log(RV21/RV126)`)**: Both diluted `V8` (`0B 1.38 → 1.26–1.32`). **REJECTED.**
