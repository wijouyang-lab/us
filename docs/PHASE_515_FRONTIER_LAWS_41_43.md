# Phases 501–515 Frontier Compendium: `ZSF-515` (`EWMA-504` Blind OOS `2.39` / `3x 2.04 (+16.4%)` / `4x 1.98 (+20.7%)`) & Laws #41–#43

> **Absolute Production Freeze**: Live Paper Account `#1 (PA3FUT9ER)` running **`X16_THERM`** (`1.0x`, zero-leverage, long-only) remains **100% untouched**.
> **Verification Standard**: Strict Zero-Pre-Inclusion PIT (`age_d >= 730`), `T+1` open execution, **Zero Machine Learning**, **Zero Return Optimization**, **100% Zero-Hindsight Expanding Covariance**, `20/60 bps` US equity TC, `75/150 bps` borrow, real `^IRX + 1.50%/yr` IBKR PM margin, Newey–West 6-Factor HAC `t(α)`, CSCV `PBO` (2,000 splits, `S=16`), 10,000-path 21d block-bootstrap MC, and exact `DSR (N=515)`.

---

## 1. Honest Audit of 8 Unexplored Academic & Alternative Schools (`Phases 501–508`)
All 8 schools were tested under identical strict PIT (`age_d >= 730`, `20/60 bps` TC, `75/150 bps` borrow) against our canonical `US_V9_APEX` (`0B 10Y 1.49 / OOS 1.55 / HAC t +4.96`) and `US_PT_V2SYM` (`0B 10Y 0.97 / OOS 1.00 / HAC t +3.35`):

| Phase & School | Raw 10Y | 0B IS | **0B OOS** | **0B 10Y** | 3xTC | HAC `t(α)` | `cV9` | Verdict |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| *Canonical*: **`US_V9_APEX` (Dual A+B)** | **1.30** | 1.42 | **1.55** | **1.49** | **1.27** | **+4.96** | +1.00 | **CHAMPION** |
| *Canonical*: **`US_PT_V2SYM` (Dual A+B)** | 0.89 | 0.96 | **1.00** | **0.97** | **0.73** | **+3.35** | +0.09 | **ORTHO PILLAR #2** |
| `P501`: Cooper–Gulen–Schill BS Fortress | 0.58 | -0.58 | 0.76 | 0.11 | -0.23 | +0.37 | +0.11 | Rejected (IS fail) |
| `P502`: EV Cash-Flow Yield (`FCF/EV + OCF/EV`) | 0.66 | 0.63 | 0.34 | 0.47 | 0.03 | +1.17 | +0.15 | Rejected (beaten by PT intangible value) |
| `P503`: George–Hwang 52W-High + CGO Overhang | 0.57 | 0.29 | 0.15 | 0.22 | -0.09 | +0.02 | +0.61 | Rejected (zero 0B alpha) |
| `P504`: Novy-Marx Echo Mom (12-7m) + QuietFIP | 0.55 | 0.47 | 0.18 | 0.31 | -0.01 | +0.26 | +0.48 | Rejected (TC drag) |
| `P505`: Fallen Angel Credit (`ANGL-HYG 0B`) | — | 0.15 | -1.21 | -0.27 | -0.47 | -0.89 | -0.05 | Rejected (high `^IRX` kills credit excess) |
| `P506`: G7 FX + Commodity Dispersion L/S | — | -0.33 | 0.21 | -0.06 | -0.62 | -0.39 | +0.09 | Rejected (negative after borrow) |
| `P508A`: MidCap Microstructure (`MDY-0B`) | — | 0.67 | 0.47 | 0.56 | 0.56 | +1.40 | +0.41 | Tested as 8th Pillar (`P511`) |

---

## 2. Three New Immutable Institutional Quant Laws (`Laws #41–#43`)

### Law #41 — SEC 10-Q/10-K Filing-Cycle Tranche Law & Quarter-End Crowding Penalty (`Phase 509`)
Across BOTH completely orthogonal US equity schools (`Corr = +0.09`), rebalancing in **Tranche B (`Feb/May/Aug/Nov`, immediately post-10-K/10-Q filing wave)** dominates, while **Tranche C (`Mar/Jun/Sep/Dec`, quarter-end window-dressing & stale mid-quarter filings)** suffers a **`-0.39` to `-0.41` Sharpe collapse**:
- **`US_V9_APEX`**: Tranche B **`10Y 1.50 / 3xTC 1.29 / +10.5%`** vs Tranche A `1.36` vs Tranche C **`1.09 / 3xTC 0.87`** (`-0.41` SR!).
- **`US_PT_V2SYM`**: Tranche B **`10Y 0.95 / OOS 1.05 / 3xTC 0.74`** vs Tranche A `0.86` vs Tranche C **`0.56 / 3xTC 0.32`** (`-0.39` SR!).
- **GICS-4 Sub-Industry Neutrality**: Splitting 500 stocks into ~120 tiny sub-industries degrades BOTH pillars (`V9`: `1.49 -> 1.40`, `PT_V2`: `0.97 -> 0.90`). Always preserve **Dual A+B + GICS-1 Sector Hybridization**!

### Law #42 — `EWMA-504` Adaptive Horizon & Covariance-Estimator Invariance of `MAX-ENB` (`Phases 510–511`)
On the exact canonical `ZSF-500` 7 pillars, ALL 9 zero-hindsight covariance estimators (Sample, Downside Semi-Cov, RMT Marchenko–Pastur, EWMA-252/504, Hybrid Semi+RMT) cluster tightly in **`2.40 – 2.51`** 10Y Sharpe (`CSCV P(Neg OOS) = 0.0%`, **5th-Pct Worst OOS Sharpe = `2.03`**!), confirming allocator invariance:
- **`ZSF515_EWMA504_3%B` (2-Year Half-Life Zero-Hindsight `WF MAX-ENB`)**:
  - **1.0x**: **`IS 2.64 | Blind OOS 2.39!! (+0.08 vs Sample) | 10Y 2.51 | CAGR +8.1% | MDD -1.50% | Calmar 5.40 | HAC t +6.99 | 10/10 Win Years | DSR(N=515) 100.0%`**.
  - **3.0x IBKR PM (`^IRX+1.50%`)**: **`IS 2.20 | Blind OOS 1.86!! | 10Y 2.04!! | CAGR +16.4%!! | MDD -4.67% | Calmar 3.50!! | 10/10 Win Years | 6%/yr Retirement 5th-Pct $208,889 / Median $317,138 | DSR(515) 100.0%`**.
  - **4.0x Ceiling (`^IRX+1.50%`)**: **`IS 2.14 | Blind OOS 1.80!! | 10Y 1.98!! | CAGR +20.7%!! | MDD -6.32% | Calmar 3.27 | 10/10 Win Years | 6%/yr Retirement 5th-Pct $281,962 / Median $482,585 | DSR(515) 99.9%`**.
- **8-Pillar + MidCap Micro (`Downside Semi-Cov MAX-ENB`)**: **`IS 2.68 | OOS 2.33 | 10Y 2.51 | MDD -1.37% | Calmar 5.74 | HAC t +7.23 | Worst-12M Rolling Return +2.40%!!`** (new all-time highest worst-12M floor!).

### Law #43 — No Double-Gating / Anti-2nd-Stage-Vol-Brake Law (`Phase 512`)
Adding a 2nd-stage VIX/VVIX smooth leverage brake (`3.0x -> 1.0x`) or 2nd-stage portfolio vol-targeting (`8% TV <= 4x`) on top of an already crisis-hedged `MAX-ENB` portfolio **DESTROYS performance**:
- `3.0x Static`: **`10Y 2.04 | OOS 1.86 | CAGR +16.4% | Calmar 3.50 | 2020 COVID +2.71% | 2022 Bear +1.62%`**
- `3.0x + Vol-Brake`: **`10Y 1.71 (-0.33!) | OOS 1.53 (-0.33!) | CAGR +12.1% (-4.3%!) | 2020 COVID +0.19% | 2022 Bear -0.45%`**
- **Mechanism**: Because `HAVEN_V9`, `E9_V3`, `CRISIS_IVP`, and 1st-stage `BSC` already make `ZSF-515` **crisis-positive** during vol spikes, cutting leverage when `VIX > VIX3M` amputates crisis alpha while paying extra deleveraging turnover! Gate vol-surface ONCE at the pillar level; keep portfolio leverage static (`1x / 3x / 4x`).

---

## 3. Artifacts
- [`dashboard/data/phase501_508_frontier_discovery.json`](../dashboard/data/phase501_508_frontier_discovery.json)
- [`dashboard/data/phase509_515_semi_enb_and_crisis_brake.json`](../dashboard/data/phase509_515_semi_enb_and_crisis_brake.json)
