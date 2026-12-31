# Phase 401–415 Institutional Research Report: Law #36 (`Meucci 2009 MAX-ENB` Breaks Blind OOS > 2.00!), Econophysics, Wall Street StatArb Pairs, Short-Book & Seasonality Audits

> **Absolute Production Freeze**: Live Paper Account `#1 (PA3FUT9ER)` running **`X16_THERM`** (`1.0x`, zero-leverage, long-only) remains **100% untouched**.
> **Verification Protocol**: Strict Zero-Pre-Inclusion PIT (`age_d >= 730` ONLY), `T+1` open execution, `4:00 PM ET` alignment, IS `2017–2021` frozen → Blind OOS `2022–2026`, US equity `20/60 bps` TC (`30/90 bps` ADR/Crypto, `10/30 bps` liquid ETF), `75/150 bps` borrow, real `^IRX + 1.50%/yr` IBKR margin, Newey–West HAC `t(α)` (lag=21), and exact `DSR (N=410)`.

---

## 1. Executive Summary — Historic Breakthrough (Law #36)

Across **Phases 401–415**, we explored 10 distinct, previously untested quantitative schools: Econophysics (Hurst Exponent & Spectral Entropy), Correlation-Network Eigenvector Centrality, Quiet-Period Microstructure Dip-Buying, Macro-Beta Orthogonalization, Hou–Moskowitz Price Delay (`D1`), 20-Pair Wall Street Cointegrated StatArb Pairs Trading, Hard-Asset 3-Leg Diversification, **Exotic Zero-Return Risk Allocators (`Choueifaty MDP`, `Meucci MAX-ENB`, `Varadi MCA`, `Min-CVaR95`)**, True `V8_APEX` Short-Book vs `RSP`, Sovereign Country ETF Rotation, Halloween / Sell-in-May Seasonality, `HAVEN` SemiVol/CVaR Weighting, and `Quiet-Period Omega Ratio`.

**Nine schools were honestly rejected** under Strict-PIT OOS testing — while **ONE mathematical breakthrough shattered the Blind OOS `2.00` barrier for the first time in 415 phases**:

### 🏆 Law #36 (`Meucci 2009 MAX-ENB` — Direct Principal-Component Entropy Maximization)
Instead of equalizing risk across raw correlated pillars (`ERC`/`SEMI-ERC`) or hierarchical tree leaves (`HRP`/`HERC`), **Attilio Meucci's (2009) Maximum Effective Number of Bets (`MAX-ENB`)** maximizes the Shannon entropy of **orthogonal Principal Component risk contributions** (`ENB = exp(-Σ p_k ln p_k)` where `p_k = (w_tilde_k^2 * λ_k) / (w^T Σ w)`), using **100% covariance eigenvectors from `2017–2021` IS with ZERO return optimization and ZERO ML**:

| Portfolio (Strict-PIT `age>=730`, 0-ML, 0-Return-Opt) | IS SR | **Blind OOS SR** | **10Y SR** | CAGR | MaxDD | Calmar | 12M Min | HAC `t(α)` | DSR (`N=410`) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **`ZSF410_MAX_ENB` (1.0x Daily)** | 2.35 | **2.02** | **2.19** | +7.91% | -1.78% | 4.45 | **+2.35%** | **+6.46** | **99.99%** |
| **`ZSF410_MAX_ENB` (1.0x, 3% Drift Band)** | 2.38 | **2.02** | **2.21** | +8.23% | -1.83% | **4.51** | **+2.23%** | **+6.22** | **99.99%** |
| **`WF_EXPAND_410_MAX_ENB` (0-Hindsight Expanding WF)** | 2.47 | **2.02** | **2.25** | +8.99% | -2.69% | 3.34 | **+2.14%** | +5.63 | **100.0%** |
| **`ZSF410_MAX_ENB_3X` (3% Band, IBKR PM)** | 2.00 | **1.59** | **1.80** | **+16.80%** | **-5.63%** | **2.98** | -0.25% | +4.81 | **99.60%** |
| **`ZSF410_MAX_ENB_4X` (3% Band, IBKR Ceiling)** | 1.95 | **1.53** | **1.75** | **+21.22%** | **-7.49%** | 2.83 | -1.66% | +4.63 | **99.37%** |
| **`ZSF410_TRAD_MAX_ENB` (0% Crypto, Daily)** | 1.82 | **2.08!!** | **1.94** | +6.79% | -1.71% | 3.97 | **+1.70%** | **+5.83** | **99.88%** |
| **`ZSF410_TRAD_MAX_ENB` (0% Crypto, 3% Band)** | 1.81 | **2.04!!** | 1.92 | +6.82% | -1.74% | 3.92 | **+1.82%** | +5.71 | **99.86%** |
| **`WF_EXPAND_410_TRAD_MAX_ENB` (0% Crypto, 0-Hind)** | 1.88 | **2.08!!** | **1.97** | +6.92% | -1.87% | 3.69 | **+1.51%** | +5.67 | **99.91%** |
| *Benchmark*: `ZSF400_HERC_CVAR95` (Daily) | 2.40 | 1.90 | 2.16 | +7.97% | -1.74% | 4.57 | +2.03% | +6.25 | 99.99% |
| *Benchmark*: `ZSF400_TRAD_HRP` (0% Crypto) | 1.98 | 1.91 | 1.94 | +6.88% | -1.53% | 4.50 | +2.04% | +5.62 | 99.88% |

**Why `MAX-ENB` crushed Blind OOS (`+0.12` on All-Asset, `+0.17` on 0%-Crypto)**:
- Purely from `2017–2021` covariance eigenvectors (zero return lookahead), `MAX-ENB` detected that `P96A_AW` (All-Weather ETF) and `QMJ_IDX` share overlapping macro principal-component risk with the equity/bond sleeves and **automatically compressed `P96A_AW` to `1.0%`** and `QMJ_IDX` to `7.03%` (`1.29%` in 0%-Crypto), re-allocating risk budget into truly orthogonal PCA bets:
  - **All-Asset `MAX-ENB` Weights**: `US_V8_APEX 22.0%`, `ADR_DUAL 16.0%`, `QMJ_IDX 7.03%`, `HAVEN_V7B 26.0%`, `P96A_AW 1.0%`, `E9_V2B 12.0%`, `CRISIS_IVP 12.0%`, `CR1_BTC 3.97%` (`3%` Drift-Band Annual Turnover = **`3.4%/yr`**).
  - **0%-Crypto `TRAD_MAX_ENB` Weights**: `US_V8_APEX 24.0%`, `ADR_DUAL 18.0%`, `QMJ_IDX 1.29%`, `HAVEN_V7B 28.0%`, `P96A_AW 1.0%`, `E9_V2B 13.71%`, `CRISIS_IVP 14.0%` (`3%` Drift-Band Annual Turnover = **`1.7%/yr`**!).
- **Honest Scope Caveat**: On the long-only `CASH_ALL_SEMI_V8` sleeve (`0 Short / 0 Opt / 0 Margin`), `SEMI-ERC` (`10Y 1.56 / OOS 1.42`) remains superior to `MAX-ENB` (`10Y 1.46 / OOS 1.18`), because equity sleeves share a common market PC1 and `MAX-ENB` strips `US_V8_3T` & `ADR_LO` down to `1%` each (cutting MDD `-8.56% -> -5.80%` at the expense of equity growth). Therefore: **use `MAX-ENB` for Market-Neutral / Multi-Pillar ZSF (`0B`), and retain `SEMI-ERC` for Long-Only Cash portfolios!**

---

## 2. Phase-by-Phase Audit Results (Phases 401–415)

### A. Exotic Zero-Return Allocator Tournament (Phases 408–410 — `dashboard/data/phase408_exotic_allocators_and_micro.json`)
- **All-Asset 8-Pillar**: `Meucci MAX-ENB` (**`10Y 2.19 / OOS 2.02`**) > `HERC_CVAR95` (`2.16 / 1.90`) > `Choueifaty MDP` (`2.15 / 1.84`) > `Varadi MCA` (`2.13 / 1.89`) > `Empirical Min-CVaR95` (`2.06 / 1.89`).
- **0%-Crypto 7-Pillar**: `Meucci MAX-ENB` (**`10Y 1.94 / OOS 2.08`**) > `HRP_WARD` (`1.94 / 1.91`) ≈ `Varadi MCA` (`1.94 / 1.89`) > `Min-CVaR95` (`1.91 / 1.91`) > `Choueifaty MDP` (`1.88 / 1.85`).

### B. Structural & Calendar Audits (Phases 411 & 413)
- **Phase 411 — True `V8_APEX` Short-Book vs `RSP` (Re-Confirmed Law #10)**:
  - Even using our strongest `V8_APEX` cross-sectional signal to short Bottom-30 or Bottom-50 single stocks (`75 bps/yr` borrow + `20 bps` TC), shorting **`100% RSP`** (`0B 10Y 1.38 / OOS 1.50 / 3xTC 1.17`) **cleanly beats** Short `V8-Bot30` (`1.25 / 1.37 / 1.12`), Short `V8-Bot50` (`1.20 / 1.31 / 1.07`), and `50/50` (`1.29 / 1.39 / 1.12`). Law #10 remains absolute.
- **Phase 413 — Halloween / "Sell in May and Go Away" Seasonality Audit**:
  - **ALL-SEASON IMMUNE!** Neither `ZSF` nor `V8_APEX` suffers from summer alpha decay:
    - `ZSF400_HERC`: Nov–Apr **`2.23`** vs May–Oct **`2.10`**.
    - `V8_APEX 0-Beta`: Nov–Apr **`1.22`** vs May–Oct **`1.54`** (stronger in summer!).
    - `V8_APEX Raw LO`: Nov–Apr **`1.06`** vs May–Oct **`1.51`**.

### C. Honest Rejections (Phases 401–407, 412, 414, 415 — Do Not Re-Test)
| Phase | School / Factor Tested | Strict-PIT (`age>=730`) Result | Verdict |
|---|---|---|---|
| **P401** | Econophysics: Rolling Hurst Exponent (`R/S`) & Spectral Entropy | Standalone `0B < 0.45`; dilutes `V8_APEX` OOS | ❌ REJECT |
| **P402** | Graph Theory: Correlation-Matrix Eigenvector Centrality (`1 - Centrality`) | Fails OOS robustness; noisy sector proxy | ❌ REJECT |
| **P403** | Microstructure: Quiet `VolRetCorr` (`0B 0.49 / OOS 0.20`) & `RedOpenDipBuy` (`0.37 / 0.14`) | Adding 10% to `V8` cuts `0B OOS` `1.50 -> 1.45 / 1.35` (`3xTC 1.17 -> 1.12 / 1.08`) | ❌ REJECT |
| **P404** | Macro-Beta Orthogonalization (`1 - R²_macro` & Macro-Trend Alignment) | Weak standalone & dilutes `V8_APEX` | ❌ REJECT |
| **P405** | Hou–Moskowitz (2005) Price Delay `D1` | Classic regime collapse: `IS 1.01 -> Blind OOS 0.01`! | ❌ REJECT |
| **P406** | 20-Pair Wall Street StatArb Cointegrated Pairs Trading (`KO/PEP`, `XOM/CVX`, `V/MA`, etc.) | Brutal after-TC failure (`-0.15` to `-1.41` Sharpe across thresholds) | ❌ REJECT |
| **P407** | Hard-Asset 3-Leg (`BTC + GLD + TIP`) replacing `CR1_BTC` | Dilutes convexity & lowers ZSF Sharpe | ❌ REJECT |
| **P412** | 8-Country Sovereign ETF Rotation (`EWJ/EWG/EWU/EWC/EWA/EWY/EWT/EWZ`) | Lower risk-adjusted edge than `ADR_DUAL` stock-level engine | ❌ REJECT |
| **P414** | `1/SemiVol126` & `1/CVaR95_126` weighting inside `HAVEN_V8` | No improvement over clean `HAVEN_V8` vol-surface gate | ❌ REJECT |
| **P415** | `Quiet-Period Omega Ratio (126d)` blended 10% into `V8_APEX` | Nudged `0B OOS 1.50 -> 1.53` (`10Y 1.39`), but slipped IS (`1.26 -> 1.23`) & `3xTC` (`1.17 -> 1.13`) | ❌ REJECT (Parsimony) |

---

## 3. Artifacts & Production Verification
- Data exports:
  - [`dashboard/data/phase408_exotic_allocators_and_micro.json`](../dashboard/data/phase408_exotic_allocators_and_micro.json)
  - [`dashboard/data/zsf410_max_enb_breakthrough.json`](../dashboard/data/zsf410_max_enb_breakthrough.json)
- Dashboard sync: [`strategy_lab.html`](../strategy_lab.html) updated to **Phase 1–415 (36 Immutable Laws + `ZSF-410 Meucci MAX-ENB`)**.
- Production safety: `ops_master.py --check` (`4/4`), targeted unit `pytest` (`20/20`), and standalone `tests/test_dashboard_data_stability.py` (`34/34`) verified green.
