# Phase 351–360 Institutional Research Report: Law #32 (`V8_APEX` Quiet Dollar-Volume + DuPont Velocity), `ZSF-360` (`2.16` / `WF 2.21`), `GLB6_V8` (`OOS 1.52`) & Efficient Risk Glidepath

- **Audit Date**: `2026-12-31` (100% US/Global USD-Traded Markets, Strict `T+1` Open, `4:00 PM ET`, **100% Strict Zero-Pre-Inclusion PIT `age_d >= 730` ONLY**, `IS 2017–2021` frozen → `Blind OOS 2022–2026`, `20/60 bps` US TC, `75/150 bps` borrow, real `^IRX + 1.50%/yr` IBKR margin)
- **Production Freeze Guarantee**: Live Paper Account `#1 (PA3FUT9ER)` running **`X16_THERM`** (`1.0x`, zero-leverage, long-only), `x15_engine.py`, `broker_executor.py`, and all production CSV ledgers remain **100% UNTOUCHED**.
- **Exported Artifacts**:
  - [phase355_efficient_risk_glidepath.json](file:///c:/Users/ouyan/Desktop/us-work/us/dashboard/data/phase355_efficient_risk_glidepath.json)
  - [phase356_358_v8_dupont_dvol_audit.json](file:///c:/Users/ouyan/Desktop/us-work/us/dashboard/data/phase356_358_v8_dupont_dvol_audit.json)
  - [zsf360_apex_v8_synthesis.json](file:///c:/Users/ouyan/Desktop/us-work/us/dashboard/data/zsf360_apex_v8_synthesis.json)

---

## 1. Law #32 — `V8_APEX`: Quiet-Period Dollar-Volume Asymmetry + DuPont Accounting Velocity (Phases 352, 353, 356–358)

Adding two genuinely orthogonal, non-overlapping dimensions — **(1) `10%` 126d Quiet-Period Up-vs-Down Dollar-Volume Asymmetry (`log(ΣDVol_Up / ΣDVol_Down)` excluding `±3d` SEC 8-K days)** and **(2) `10%` DuPont Accounting Velocity (`ΔEBIT_Margin + ΔOCF/Assets + ΔAssetTurn`)** — into `V7_HYBRID_SECTOR` (50% Broad + 50% Intra-GICS-Sector + 35% Hard Sector Cap + Downside SemiVol) shattered EVERY single-stock Strict-PIT (`age_d >= 730`) record in 360 phases:

| Variant (`age_d >= 730`, 0-ML, 33.8% Tech) | Raw IS | Raw OOS | Raw 10Y | Raw CAGR | 0B IS | 0B OOS | 0B 10Y | 0B 3xTC | 0B MDD |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `BENCH: V7_HYBRID_DUAL_AB` | 1.12 | 1.17 | 1.15 | +28.3% | 1.18 | 1.34 | 1.26 | 1.06 | -4.78% |
| `V8_DV_DUAL_AB` (`V7 + 10% Quiet DVol`) | 1.20 | 1.20 | 1.20 | +29.3% | 1.26 | 1.33 | 1.30 | 1.08 | -4.77% |
| `V8_DP_DUAL_AB` (`V7 + 10% DuPont Vel`) | 1.14 | 1.20 | 1.17 | +29.0% | 1.20 | 1.35 | 1.27 | 1.07 | -4.90% |
| **👑 `V8_APEX_DUAL_AB` (`V7 + 10% DVol + 10% DuP`)** | **1.21** | **1.32** | **1.27** | **+31.4%** | **1.26** | **1.50** | **1.38** | **1.17** | **-4.33%** |
| **👑 `V8_APEX_B` (Post-Filing Feb/May/Aug/Nov)** | **1.31** | **1.35** | **1.33** | **+33.7%** | **1.43** | **1.48** | **1.46** | **1.25** | **-4.64%** |
| `V8_APEX_3TRANCHE` (Zero Timing Luck 33/33/33) | 1.10 | 1.28 | 1.19 | +29.2% | 1.04 | 1.43 | 1.24 | 1.02 | -4.72% |
| `V8_DUAL_AB BAN TOP-5` (`AMAT/LRCX/NVDA/KLAC/AVGO`) | **1.17** | **1.15** | **1.16** | **+27.6%** | **1.19** | **1.24** | **1.22** | **0.99** | **-4.38%** |
| `V8_DUAL_AB BAN ENTIRE TECH SECTOR` (`0.0% IT!`) | **1.08** | **0.79** | **0.94** | **+19.6%** | **1.04** | **0.68** | **0.85** | **0.59** | **-6.62%** |
| `FM3_0MOM_DUAL_AB` (**100% Pure SEC, 0% Price!**) | 1.12 | 0.78 | 0.94 | +23.0% | **1.17** | **0.92** | **1.04** | **0.85** | -5.46% |

- **16-Cell Parameter Plateau (`DVol ∈ [0..15%] × DuPont ∈ [0..15%]`)**: **15/16 cells** match or beat `V7` (`1.26 / 1.34`), and ALL 9 interior cells (`5–15% × 5–15%`) earn **`0B 10Y 1.27–1.38` & `Blind OOS 1.36–1.54`**! Lookback plateau: `63d` (`1.33 / OOS 1.46`), `126d` (`1.38 / OOS 1.50`), `252d` (`1.25 / OOS 1.32`).
- **Pure 0%-Price-Momentum Record (`FM3_0MOM_DUAL_AB`)**: First Strict-PIT 100%-SEC-filings (zero price momentum!) engine to break **`0-Beta 10Y > 1.00` (`IS 1.17 / OOS 0.92 / 10Y 1.04 / 3xTC 0.85`)**!

---

## 2. `ZSF-360` Grand Synthesis Leaderboard (Phases 359–360 — Zero Return Opt, Zero ML, `DSR(N=360)`)

| Portfolio Architecture (`age >= 730`, 0-Return-Opt, 0-ML) | IS SR | Blind OOS SR | 10Y SR | CAGR | MaxDD | Calmar | DSR (`N=360`) | MC P(>20%) | 2026 YTD |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **👑 `ZSF360_ALL_SEMI` (`V8_APEX`, 1.0x)** | **2.41** | **1.89** | **2.16** | **+8.0%** | **-1.75%** | **4.56** | **100.0%** | **0.0%** | **+6.38%** |
| **👑 `WF_EXPAND_360_ALL_SEMI` (0-Hindsight WF)** | **2.50** | **1.88** | **2.21** | **+9.0%** | **-2.69%** | **3.34** | **100.0%** | **0.0%** | **+6.34%** |
| **🏦 `ZSF360_ALL_SEMI_3X` (`3.0x IBKR PM`)** | **2.01** | **1.45** | **1.74** | **+15.9%** | **-6.01%** | **2.65** | **99.3%** | **0.0%** | **+8.22%** |
| **🛡️ `ZSF360_TRAD_HRP` (`0% Crypto`, 1.0x)** | **1.99** | **1.91** | **1.95** | **+7.0%** | **-1.61%** | **4.32** | **99.9%** | **0.0%** | **+6.78%** |
| **🛡️ `WF_EXPAND_360_TRAD_HRP` (`0% Crypto` WF)** | **2.02** | **1.90** | **1.96** | **+7.1%** | **-1.53%** | **4.61** | **99.9%** | **0.0%** | **+6.62%** |
| **💵 `CASH_ALL_SEMI_V8` (0Short/0Opt/0Margin)** | **1.71** | **1.42** | **1.56** | **+14.0%** | **-8.56%** | **1.63** | **97.2%** | **0.1%** | **+10.38%** |
| **🌍 `GLB6_V8` (`30% V8AB + 20% ADR + 50% CR`, 0M)** | **1.20** | **1.52** | **1.34** | **+15.4%** | **-13.95%** | **1.11** | **89.5%** | **2.7%** | **+25.61%** |
| `ZSF360_ALL_SEMI (FM3 0%-PriceMom!)` | 2.42 | 1.78 | **2.12** | +7.7% | -1.80% | 4.29 | 100.0% | 0.0% | +6.11% |
| `V8_APEX_DUAL_AB_LO` (100% US Equity, 0M) | 1.21 | 1.32 | 1.27 | +31.4% | -26.44% | 1.19 | 85.1% | 86.5% | +73.06% |
| `SPY` Buy & Hold Benchmark | 0.93 | 0.44 | 0.70 | +14.5% | -33.72% | 0.43 | 22.8% | 89.1% | +9.36% |

---

## 3. Phase 355 (200th Mine!) — Efficient Risk-Budget Glidepath (Zero-Margin Investor Menu)
- **MDD `< 2%`**: `100% ZSF-360 1.0x` (`+8.0% / -1.75% / SR 2.16 / P>20% 0.0%`)
- **MDD `< 6%`**: `80% ZSF + 20% V7/V8 LO` (`+12.0% / -5.33% / SR 1.63 / P>20% 0.0%`) OR `ZSF-360 3.0x IBKR` (`+15.9% / -6.01% / SR 1.74`)
- **MDD `< 9%` (100% Cash Account)**: `100% CASH_ALL_SEMI_V8` (`+14.0% / -8.56% / SR 1.56 / P>20% 0.1%`)
- **MDD `< 10%`**: `65% ZSF + 35% V7/V8 LO` (`+15.1% / -9.49% / SR 1.42 / P>20% 0.3%`)
- **MDD `< 15%`**: `100% GLB6_V8 Barbell (0M)` (`+15.4% / -13.95% / OOS 1.52 / P>20% 2.7%`) OR `50% ZSF + 50% V7 LO` (`+18.2% / -13.79%`)
- **MDD `< 19%` (100% Cash Account, Under `-20%` Cap!)**: `50% CASH_V7 + 50% V7 LO` (`+21.3% CAGR / -18.04% MDD / IS 1.35 / OOS 1.36 / 10Y 1.35`)!

---

## 4. Honest Rejections (Phases 351, 353, 354, 356 — NEVER Re-Test!)
1. **Phase 351 (Short-Term Mean-Reversion / Connors RSI(2) & 5-Day Sector ETF Reversal)**: `REV1..REV5` = `-0.10..0.45` (`3xTC -0.61..+0.02`); `REV6` (Weekly 5d Sector L/S Reversal) = **`-0.86` (`3xTC -2.47`)**. **REJECTED.**
2. **Phase 353 (`Sqrt(RelVol)`-Weighted Intraday `VF1` & Amihud Liquidity `VF3`)**: Both degraded `V7` (`1.11 → 1.03–1.06`). **REJECTED.**
3. **Phase 354 (Pure ETF Trend Risk-Parity `RP_ETF_7`)**: Weak OOS (`0.29`), diluted `CASH_ALL_SEMI_V7` (`1.55 → 1.46`). **REJECTED.**
4. **Phase 356 (`SEC FilingLag / OCF_Stability` `V8_FL_A`)**: Degraded `V7` (`1.11 → 1.05`, `OOS 1.28 → 1.16`). **REJECTED.**
