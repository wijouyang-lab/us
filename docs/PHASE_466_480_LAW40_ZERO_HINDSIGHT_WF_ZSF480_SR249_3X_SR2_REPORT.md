# Phase 466–480 Institutional Research Report: Law #40 (`Cap-Normalized Zero-Hindsight Expanding WF MAX-ENB` → **`10Y 2.49 / Calmar 5.79`** & First-Ever **`3.0x IBKR PM Sharpe > 2.00`**!)

> **Absolute Production Freeze**: Live Paper Account `#1 (PA3FUT9ER)` running **`X16_THERM`** (`1.0x`, zero-leverage, long-only) remains **100% untouched**.
> **Verification Protocol**: Strict Zero-Pre-Inclusion PIT (`age_d >= 730` ONLY), `T+1` open execution, `4:00 PM ET` alignment, **100% ZERO Fixed-IS Hindsight** (annual expanding PCA estimation strictly on prior years), `20/60 bps` US equity TC (`30/90 bps` ADR/Crypto), `75/150 bps` borrow, real `^IRX + 1.50%/yr` IBKR margin, Newey–West 6-Factor HAC `t(α)` (lag=21), CSCV `PBO` (2,000 splits), and exact `DSR (N=480)`.

---

## 1. Executive Summary — Law #40 (`ZSF-480` Zero-Hindsight Breakthrough!)

Across **Phases 466–480**, we tested **9 brand-new institutional schools & engineering frontiers**:
- Heston & Sadka (2008 *JFE*) Same-Month & Same-Quarter Return Seasonality (`Phase 466`);
- Jegadeesh (1990 *JF*) Raw & Quality-Gated Short-Term Reversal (`Phase 467`);
- Moskowitz & Grinblatt (1999 *JF*) Industry Momentum vs Intra-Sector Stock Alpha (`Phase 468`);
- De Bondt & Thaler (1985 *JF*) 3-Year Long-Term Contrarian + Intangible Quality (`Phase 469`);
- Novy-Marx (2012 *JFE*) `12M-7M` Echo Momentum vs `6M-1M` Recent Momentum (`Phase 470`);
- Ang et al. (2006 *JF*) `VIX-Beta` Exposure (`Phase 471`);
- Asness, Frazzini & Pedersen (2019 *RAST*) True 3-Pillar Stock-Level `US_QMJ` (`Phase 472`);
- Law #32 Dollar-Volume Asymmetry on 120 Global Non-US ADRs (`Phase 473`);
- **Law #40: Cap-Normalized Day-1 Initialization + Turnover-Penalized Zero-Hindsight Expanding `WF_MAX_ENB` + `3%` Drift Band (`Phases 474–480`)**.

### 🏆 Law #40: Cap-Normalized Zero-Hindsight Expanding `WF_MAX_ENB` (`ZSF-480`)
Earlier Expanding Walk-Forward runs initialized Year 1 (`2017`, `< 250` days of history) at naive `1/N` equal weights — violating the `6%` crypto risk cap (`14.3%` BTC!) and causing a `-3.16%` early drawdown. Enforcing our structural `max_w` risk budget from Day 1 (`w_init = max_w / sum(max_w)`) and re-fitting Meucci `MAX-ENB` annually on strictly expanding past covariance with a `3%` drift band (`20 bps` rebalance TC) **eliminated ALL fixed-IS hindsight while shattering every risk-adjusted record**:

| Architecture (**100% ZERO Fixed-IS Hindsight**, `0-ML`, `0-Return-Opt`) | IS SR | **Blind OOS** | **10Y SR** | CAGR | **MaxDD** | **Calmar** | 12M Min | AnnTurn | **HAC `t(α)`** | DSR (`N=480`) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **`ZSF480_WF_0HIND` (Cap-Norm, 3% Band!!)** | **2.68** | **2.29!!** | **2.49!!** | **+7.9%** | **-1.37%** | **5.79!!** | **+1.40%** | **7.2%** | **+6.85** | **100.0%** |
| **`ZSF480_WF_0HIND` (TPen+LW10, 3% Band)** | 2.67 | 2.24 | **2.47** | +7.9% | **-1.36%** | **5.78** | +1.34% | **6.4%** | +6.78 | **100.0%** |
| **`ZSF480_WF_0HIND` (Cap-Norm, Daily)** | 2.65 | 2.27 | **2.46** | +7.6% | -1.37% | 5.55 | **+1.61%** | 48.5% | **+7.12** | **100.0%** |
| **`ZSF480_WF_0HIND_3X` (0-Hind IBKR PM!!)** | **2.23** | **1.75!!** | **2.01!!** | **+15.9%** | **-4.50%!!** | **3.53!!** | -0.65% | 7.2% | **+5.33** | **99.9%** |
| **`ZSF480_WF_0HIND_4X` (0-Hind Ceiling!!)** | **2.18** | **1.68!!** | **1.95!!** | **+20.0%!!** | **-6.40%!!** | **3.13!!** | -1.72% | 7.2% | **+5.14** | **99.9%** |
| **`ZSF480_TRAD_WF_0HIND` (0% Cry TPen+LW10!!)** | **2.09** | **2.20!!** | **2.14!!** | +6.3% | **-1.21%** | **5.21!!** | **+1.84%** | **4.9%** | **+6.81** | **100.0%** |
| **`ZSF480_TRAD_WF_0HIND` (0% Cry Daily)** | 2.05 | 2.21 | **2.12** | +6.2% | **-1.19%** | 5.19 | **+1.98%** | 39.7% | +6.73 | **100.0%** |
| **`ZSF480_TRAD_WF_0HIND` (0% Cry 3% Band)** | 2.02 | 2.18 | **2.09** | +6.2% | -1.24% | 4.99 | +1.91% | **3.2%** | +6.65 | **100.0%** |

- **CSCV `PBO` (Bailey–López de Prado, 2,000 splits, `S=16`)**: **`PBO = 11.15%` | `P(Neg OOS) = 0.0%` | Median OOS Sharpe = `2.44`!! | 5th-Percentile Worst OOS Sharpe = `1.96`!!**
- **First-Ever `3.0x` IBKR PM Portfolio to Break `10Y Sharpe > 2.00`**: **`2.01`** after real daily `^IRX + 1.50%/yr` margin interest (`+15.9% CAGR`, `-4.50% MDD`, `Calmar 3.53`), while `4.0x` hits **`+20.0% CAGR` at `-6.40% MDD` (`10Y SR 1.95`)**!

---

## 2. Honest Rejections & Structural Proofs (Phases 466–475 — Do Not Re-Test)

| Phase | School / Anomaly Tested | Strict-PIT (`age>=730`) Result | Verdict |
|---|---|---|---|
| **P466** | Heston & Sadka (2008 *JFE*) Monthly & Quarterly Return Seasonality | Monthly `-0.26` (`3xTC -1.00`); Quarterly `IS 0.78 -> OOS 0.16`; `+10%` hurts `V9` (`1.49 -> 1.28`) | ❌ REJECT |
| **P467** | Jegadeesh (1990 *JF*) Raw & Quality-Gated Short-Term Reversal (`-Idio21d`) | Raw `-0.26` (`3xTC -0.99`); Quality-Gated `+0.01` (`3xTC -0.81`) | ❌ REJECT |
| **P468** | Moskowitz & Grinblatt (1999 *JF*) Sector Momentum vs Intra-Sector Alpha | Pure Sector Mom `-0.24` (`3xTC -0.58`) vs Intra-Sector Stock Mom `+0.57` (`+0.81` spread!) | ✅ Explains Law #29; ❌ Sector Mom |
| **P469** | De Bondt & Thaler (1985 *JF*) 3-Year Contrarian (`-Ret_756d`) | `0B 10Y 0.15`, `3xTC -0.05` (even paired with `OrgCap+RetEarn`) | ❌ REJECT |
| **P470** | Novy-Marx (2012 *JFE*) `12M-7M` Echo Momentum vs `6M-1M` Recent | Echo `0.43` (`3xTC 0.05`) loses to Recent `6M-1M` (`0.61`, `3xTC 0.24`); dilutes `V9` (`1.49 -> 1.29`) | ❌ REJECT |
| **P471** | Ang et al. (2006 *JF*) `VIX-Beta` Exposure | High `β_VIX` (`0.10`, `OOS -0.28`); Low `β_VIX` regime-skewed (`IS 0.22 / OOS 1.01`) | ❌ REJECT |
| **P472** | Asness–Frazzini–Pedersen (2019 *RAST*) Stock-Level `US_QMJ` (`3-Pillar`) | Solid standalone (`0B IS 0.80 / OOS 0.60 / 10Y 0.70 / 3xTC 0.36`, `Corr_V9 +0.35`), but dilutes `ZSF-480` (`2.49 -> 2.34`) | ⚠️ Good standalone; keep 7P Core |
| **P473** | Law #32 Dollar-Volume Asymmetry on 120 Global Non-US ADRs (`30/90 bps`) | Home-market volume fragmentation dilutes `ADR_DUAL` (`0B 0.76 -> 0.55–0.67`) | ❌ REJECT (Keep `ADR_DUAL`) |

---

## 3. Artifacts
- [`dashboard/data/phase466_472_seasonality_echo_vixbeta_qmj.json`](../dashboard/data/phase466_472_seasonality_echo_vixbeta_qmj.json)
- [`dashboard/data/phase473_480_adr_v3_tpen_wf_zsf480.json`](../dashboard/data/phase473_480_adr_v3_tpen_wf_zsf480.json)
- [`strategy_lab.html`](../strategy_lab.html) synced to **Phase 1–480 (40 Immutable Laws)**.
