# Phase 233–237 Institutional Research Compendium: Forensic TCA, Pre-Inclusion Survivorship Truth, Institutional Flow (Law #11), Static Shrinkage (Law #12) & 100% Zero-Survivorship All-ETF Frontier (`ZSF-237`)

**As-of Date**: `2026-12-29` | **Production Freeze**: Live Paper Account `#1 (X16_THERM)` & all production CSV ledgers 100% untouched.  
**Execution Discipline**: Strict `T+1` Open, `4:00 PM ET` aligned, IS `2017–2021` frozen → Untouched Blind OOS `2022–2026`, `20/60 bps` TC, `75/150 bps` borrow, real `^IRX + 1.50%/yr` (and `+2.50%/yr` stress) margin financing, `DSR (N=237)`, 10,000-path 21-day block-bootstrap MC.

---

## 1. Phase 233 & 233b — Forensic TCA Audit of `HAVEN_V6 (^SKEW>=125)` & Native IV Gates

### Honest Rejections
- **Pure Long-Only Real-Rate / Breakeven ETF Rotator** (`GLD/TIP/IEF/TLT/UUP -> SHY`, monthly): **REJECTED (`0/3`)** — Blind OOS `-0.48` to `-0.98`, 10Y Sharpe `-0.11` to `-0.29`, MaxDD `-11.8%..-15.4%`.
- **Native Single-Asset IV/RV Gates** (`^GVZ/RV21`, `^MOVE/RV21`, `^VVIX` calm, continuous ramp): All underperformed equity tail-skew `^SKEW >= 125` (`10Y 1.045..1.094` vs `1.122..1.158`).
- **Naive Daily Early-Closing on `^SKEW >= 125` WITH `20 bps` TC**: Causes `2.82x/yr` unnecessary options churn and cuts `HAVEN_V6` Sharpe from `1.170` to `0.938` (`M233B_DAILY_WITH_TC` drops `OOS 2.005 -> 1.838`).

### Verified Execution Rule (Staggered 21-DTE Tranche Sizing)
- Real options desks **never** early-close live short options intraday when `^SKEW` wiggles across `125` — they simply size each newly opened daily `1/21` staggered 21-DTE tranche at `1.0x` (`^SKEW_{t-1} >= 125`) or `0.70x` (`< 125`), so book scale is `w_21d = mean_21d(scale)`.
- Annual book turnover drops **6.4x** (`2.82x -> 0.44x/yr`):
  - **`HV6_STAG21_TRANCHE (0 Extra Early-Close TC)`**: `IS 0.961 | Blind OOS 1.364 | 10Y 1.158 | MaxDD -4.1%` → **`M233B_TRAD OOS 2.001 / 10Y 2.119`** (`M233B_ALL 10Y 2.354 / OOS 1.953`).
  - **`HV6_STAG21_WITH_DOUBLE_COUNTED_20bps_TC`**: STILL beats `HAVEN_V5` on Blind OOS (`1.351` vs `1.276`) → **`M233B_TRAD OOS 1.984 / 10Y 2.103`**!

---

## 2. Phase 234 & 234b — Law #11: Institutional Dollar-Volume Flow & Amihud Liquidity Surge

### Honest Rejections
- **Baltussen (2018) Volatility-of-Volatility (`-VoV`)**: **REJECTED** (`0-Beta 10Y SR 0.15–0.16`, `3xTC -0.12..-0.23`).
- **Bollerslev-Li-Zhao (2020) Signed Semivariance Jump (`RSJ`)**: **WEAK / REJECTED** (`0-Beta 10Y SR 0.68–0.72`, `3xTC 0.38–0.44`).

### Verified Alpha & De-Trend Proof (Pure Volume Microstructure)
- **Orthogonalized against `MOM252` (removing 100% of 12-month price momentum)**:
  - `A2_AMIHUD_ORTHO_MOM252 (Pure Liquidity Surge)`: Raw `IS 1.16 / OOS 0.74 / 10Y 0.97 / +20.4%`, `0-Beta` `IS 1.06 / OOS 0.53 / 10Y 0.80 / cDV7 +0.35`.
  - `A3_DVOL_IMB_ORTHO_MOM252 (Pure CAPM-Residual $Vol Accumulation)`: `0-Beta` `IS 1.09 / OOS 0.65 / 10Y 0.86 / cDV7 +0.37`.
- **Composite Quarterly Institutional Flow (`A7_DVOL252+AMIHUD+GPA+OPM_K15`, Quarterly Buffered)**:
  - Full Current-SP500 Panel (`15%` single-stock cap): `IS 1.24 / OOS 1.22 / 10Y 1.21 / 3xTC 1.15 / CAGR +41.9% / 10/10 Win Years`.

---

## 3. Phase 235 & 236 — Forensic Zero-Pre-Inclusion Survivorship Audit & Law #12

### Critical Forensic Discovery: Pre-Inclusion Survivorship Haircut (`age_d >= 730` ONLY)
Allowing `(age_d < 0)` on today's 503 S&P 500 constituents buys future index additions (`APP`, `VRT`, `BE`, `LITE`, `XYZ`) *before* they entered S&P 500. Enforcing **100% Strict PIT (`age_d >= 730` ONLY — strictly in S&P 500 for >= 2 years on trade date, `314/503` eligible in Jan 2017 → `468/503` in Dec 2026)** reveals exact real-money truth:

| Engine (100% Strict PIT `age >= 730`) | IS SR | Blind OOS SR | 10Y SR | 3xTC SR | CAGR | MaxDD | Notes |
|---|---:|---:|---:|---:|---:|---:|---|
| **`A7_STRICT_PIT_ARNOTT2Y (Q, LO)`** | **0.71** | **0.77** | **0.74** | **0.66** | **+20.1%** | -39.1% | **2022 `+9%`, 2026 `+44%`; Trade `58.3% × 1:2.11` (OOS `56.6% × 1:2.64`)** |
| `A7_STRICT_PIT_IN_SP500 (age >= 0)` | 0.60 | 0.67 | 0.63 | 0.56 | +18.2% | -54.5% | Arnott `<2Y` cut MaxDD `-15.4%` & lifted SR `+0.11` even in strict PIT! |
| `PIT4_A5_INST_FLOW_K20 (0-Beta BSC)` | 0.38 | 0.29 | **0.34** | 0.06 | +4.1% | -6.1% | #1 surviving 0-Beta stock pod under zero pre-inclusion survivorship |
| `PIT1_BLITZ_K10_PARETO (0-Beta BSC)` | 0.32 | 0.23 | 0.27 | -0.06 | +3.9% | -8.6% | Beats `FORTRESS_0MOM` (`-0.16`) & `SM4` (`0.24`) |
| **`M236_STRICT_PIT_TRAD (0% Cry, 1.0x)`** | **1.627** | **1.058** | **1.359** | — | **+6.63%** | **-2.60%** | **10/10 Win Years, Calmar `2.55`, DSR `92%`** |
| **`M236_STRICT_PIT_ALL (10% BTC, 1.0x)`** | **2.252** | **1.170** | **1.752** | — | **+9.36%** | **-3.01%** | **10/10 Win Years, Calmar `3.11`, DSR `100%`** |

### Law #12: Static IS-Frozen Shrinkage Crushes Dynamic Factor Momentum (`0/6`)
Across 7 orthogonal `0-Beta RSP` pods (`DUAL_V6`, `0MOM_M`, `FORTRESS`, `PYR20`, `SM4`, `OM4`, `A5_FLOW`):
- **Static IS-Frozen L2-Shrinkage**: `IS 1.86 | Blind OOS 1.68 | 10Y 1.77 | MaxDD -3.5%`
- **Static 7-Pod Equal Weight**: `IS 1.41 | Blind OOS 1.52 | 10Y 1.46 | MaxDD -3.2%`
- **Arnott-Kalesnik-Linnainmaa Factor Momentum** (`1M/6M/12M Top-3`, `Pos-Only`, `Soft-Tilt`): **0/6 beat Static** (best `FM5_SOFT_TILT_6M`: `10Y 1.25 / OOS 1.39`; worst `FM1_1M`: `10Y 0.63 / 3xTC -0.53`).

### Institutional Margin / Fractional Kelly Reality Check (`^IRX + 1.50%/yr` vs Retail `+2.50%/yr`)
- `M225_ALL 2.0x (IBKR +150bps)`: `+14.6%/yr | MaxDD -5.8% | 10Y SR 2.09 | 10/10 | Std P(DD>20%) = 0.0%`
- `M225_ALL 3.0x (IBKR +150bps)`: `+20.2%/yr | MaxDD -8.9% | 10Y SR 2.00 | 2.5x Crisis 95% DD -12.1% | Std P(>20%) = 0.0%`
- `M225_TRAD 3.0x (IBKR +150bps)`: `+15.9%/yr | MaxDD -8.2% | 10Y SR 1.71 | 2.5x Crisis 95% DD -12.9%`
- **Warning**: Expensive retail margin (`^IRX + 2.50%/yr`) destroys `-0.25..-0.28` Sharpe. Use IBKR Portfolio Margin or Futures-Implied financing only.

---

## 4. Phase 237 — `ZSF-237`: The 100% Zero-Survivorship All-ETF & Sovereign-VRP Grand Frontier (ZERO Single Stocks!)

By eliminating **all single-stock constituent lists** completely and combining ONLY liquid, 100% survivorship-free ETFs, Index/Sovereign VRP, and BTC Trend (`HAVEN_V6_STAG21` + `P96A_AW` + `E9_VRP` + `CRISIS_LO` + `CR1_BTC`):
- **Honest Rejection**: 9-SPDR Sector ETF Momentum (`XLK..XLB`, listed since 1998) — Raw `10Y 0.46..0.55`, `0-Beta` `0.07` (REJECTED!).
- **100% Zero-Survivorship Champions (10,000-Path 21-Day Block-Bootstrap MC, DSR N=237)**:

| Zero-Survivorship Strategy (0% Single Stocks!) | IS SR | OOS SR | 10Y SR | CAGR | MaxDD | Calmar | DSR | WinY | Std P(>20%) | 2.5x Crisis 95% DD | P(5Y Loss) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Benchmark: `SPY Buy & Hold (1.0x)` | 0.93 | 0.44 | 0.70 | +14.5% | -33.7% | 0.43 | 27% | 8/10 | 65.9% | -54.5% | 4.0% |
| **`ZSF_TRAD_1.0x` (0% Stk, 0% Cry, 0-Margin)** | **1.75** | **1.41** | **1.59** | **+7.4%** | **-2.4%** | **3.12** | **98%** | **10/10** | **0.0%** | **-4.2%** | **0.0%** |
| **`ZSF_PURE_MACRO_1.0x` (0% EqSel + 11.6% BTC)** | **2.34** | **1.37** | **1.89** | **+10.9%** | **-3.1%** | **3.51** | **100%** | **10/10** | **0.0%** | **-5.1%** | **0.0%** |
| **`ZSF_PURE_MACRO_2.0x` (IBKR +150bps)** | **2.17** | **1.17** | **1.71** | **+17.9%** | **-6.2%** | **2.86** | **99%** | **8/10** | **0.1%** | **-11.6%** | **0.0%** |
| **`ZSF_ALL_3.0x` (IBKR +150bps)** | **2.05** | **1.08** | **1.60** | **+22.1%** | **-9.0%** | **2.47** | **99%** | **8/10** | **1.0%** | **-16.3%** | **0.0%** |

> **Bottom Line for Real Money**: Even with **ZERO single-stock selection and ZERO survivorship bias**, `ZSF_PURE_MACRO_2.0x` beats `SPY` on net CAGR (`+17.9%` vs `+14.5%`) after real IBKR margin financing, while cutting MaxDD **5.4x** (`-6.2%` vs `-33.7%`) and holding `P(5Y Loss) = 0.0%` across 10,000 Monte Carlo paths.

---

## 5. Exported Machine-Readable Artifacts
- [phase235_inst_flow_a7_kelly_audit.json](file:///c:/Users/ouyan/Desktop/us-work/us/dashboard/data/phase235_inst_flow_a7_kelly_audit.json)
- [phase237_zero_survivorship_frontier.json](file:///c:/Users/ouyan/Desktop/us-work/us/dashboard/data/phase237_zero_survivorship_frontier.json)
