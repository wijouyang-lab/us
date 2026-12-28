# Phase 50 Grand Apex Tournament: All-50-Phase Strongest Strategy Crowns & Torture Audit

- **Generated**: `2026-12-28T10:45:47.646923+00:00` | **Elapsed**: `10.76s`
- **Daily Window**: `2017-01-03 .. 2026-12-24` (IS `2017–2021` Locked -> Blind OOS `2022–2026`)
- **Global Dual-Cycle Window**: `2017-08-31 .. 2026-12-31` (113 months, OOS Corr US vs CN = `+0.411`)
- **Hard Realism**: T+1 Causal Open, 20 bps equity/ETF slippage, 35 bps crypto, 75 bps/yr borrow, daily `^IRX`, `^IRX + 1.50%/yr` margin on CPPI tracks, 1,000-path Stationary Block Bootstrap, `DSR(50)`.

## The 4 Undefeated Champions (All 50 Phases)

| Crown | Champion ID | Mode | IS SR | OOS SR | Full SR | Full CAGR | OOS CAGR | MaxDD | 2022 Bear | DSR(50) | Boot P5 SR |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Crown #1 · US 1.0x Max-Sharpe | `C1_US_1X_ONLINE_WF_ERC` | `1.0x` | 2.258 | **1.116** | **1.711** | **+16.06%** | +12.31% | -6.58% | -4.21% | 0.999 | 1.125 |
| Crown #2 · US 1.0x Pure-Trad (0 Crypto/Short) | `C2_TRAD_1X_ONLINE_WF_ERC` | `1.0x` | 1.377 | **1.130** | **1.255** | **+13.07%** | +13.49% | -8.07% | +1.06% | 0.949 | 0.739 |
| Crown #3A · MaxDD<=25% High-CAGR (1.0x) | `C3A_1X_MDD25_CLENOW45_CRY45_HM10` | `1.0x` | 2.187 | **1.044** | **1.607** | **+34.51%** | +23.72% | -16.79% | -6.52% | 0.998 | 1.032 |
| Crown #3B · MaxDD<=25% High-CAGR (CPPI Margin) | `C3B_CPPI_C3A_MILD_VOL26_15X` | `1.5x` | 2.174 | **0.915** | **1.557** | **+38.62%** | +22.78% | -18.51% | -9.83% | 0.996 | 0.931 |
| Crown #4A · Global Dual-Cycle 1.0x (FX-Hedged) | `C4_GLOBAL_1X_WF_ERC_ISOPT_H` | `1.0x` | 2.102 | **1.277** | **1.697** | **+10.35%** | +9.35% | -3.05% | +0.48% | 0.998 | 1.251 |
| Crown #4B · Global Dual-Cycle 1.0x (Unhedged Spot) | `C4_GLOBAL_1X_APEX6_55_CN45_U` | `1.0x` | 1.887 | **1.073** | **1.478** | **+14.63%** | +12.08% | -5.19% | -3.97% | 0.991 | 1.027 |
| Crown #4C · Global Dual-Cycle CPPI (<=2.8x) | `C4_GLOBAL_CPPI_H_VOL20_28X` | `2.8x` | 1.789 | **1.094** | **1.429** | **+29.50%** | +23.39% | -10.45% | -6.14% | 0.988 | 1.005 |

## Full Daily Arena Leaderboard

| Strategy | Track | IS SR | OOS SR | 10Y SR | 10Y CAGR | OOS CAGR | MaxDD | Sortino | 2022 | DSR(50) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `BENCH_SPY_BH` | BENCHMARK | 0.934 | 0.447 | 0.699 | +14.55% | +10.84% | -33.72% | 0.85 | -18.18% | 0.472 |
| `BENCH_X16_THERM_LIVE` | BENCHMARK | 1.314 | 1.012 | 1.157 | +13.61% | +14.11% | -8.82% | 1.50 | -0.07% | 0.910 |
| `BENCH_P38_M8_PURE_TRAD` | BENCHMARK | 1.470 | 0.947 | 1.198 | +16.14% | +15.09% | -12.31% | 1.53 | -4.38% | 0.929 |
| `BENCH_P38_M12_ELITE5_1X` | BENCHMARK | 2.223 | 1.140 | 1.684 | +19.43% | +15.17% | -10.03% | 2.35 | -7.48% | 0.999 |
| `P49_E1_CLENOW_R2_1X` | BENCHMARK | 1.260 | 0.975 | 1.079 | +30.04% | +32.10% | -27.61% | 1.35 | -7.48% | 0.867 |
| `P49_E7_CRYPTO_DONCH_1X` | BENCHMARK | 1.946 | 0.540 | 1.335 | +41.95% | +14.65% | -23.72% | 1.76 | -11.20% | 0.979 |
| `P49_E10_HARD_MONEY_1X` | BENCHMARK | 0.112 | 0.757 | 0.480 | +7.76% | +14.25% | -16.40% | 0.56 | +19.86% | 0.228 |
| `C1_US_1X_IS_OPT_7POD` | CROWN1_US_1X_SHARPE | 2.351 | 1.046 | 1.724 | +18.99% | +13.31% | -8.81% | 2.40 | -6.24% | 0.999 |
| `C1_US_1X_IS_ERC_7POD` | CROWN1_US_1X_SHARPE | 1.941 | 1.089 | 1.486 | +13.79% | +12.74% | -6.81% | 1.99 | -3.17% | 0.991 |
| `C1_US_1X_ONLINE_WF_ERC` | CROWN1_US_1X_SHARPE | 2.258 | 1.116 | 1.711 | +16.06% | +12.31% | -6.58% | 2.35 | -4.21% | 0.999 |
| `C1_US_1X_APEX_6PILLAR` | CROWN1_US_1X_SHARPE | 2.156 | 1.106 | 1.603 | +19.87% | +16.29% | -9.36% | 2.17 | -3.20% | 0.997 |
| `C1_US_1X_APEX_5PILLAR_NOSHORT` | CROWN1_US_1X_SHARPE | 2.212 | 1.110 | 1.651 | +21.50% | +16.66% | -9.04% | 2.28 | -2.60% | 0.998 |
| `C2_TRAD_1X_IS_OPT_5POD` | CROWN2_PURE_TRAD_1X | 1.524 | 1.001 | 1.250 | +13.80% | +13.42% | -9.69% | 1.56 | -2.95% | 0.948 |
| `C2_TRAD_1X_IS_ERC_5POD` | CROWN2_PURE_TRAD_1X | 1.270 | 1.093 | 1.175 | +12.34% | +13.77% | -9.19% | 1.46 | +2.37% | 0.918 |
| `C2_TRAD_1X_ONLINE_WF_ERC` | CROWN2_PURE_TRAD_1X | 1.377 | 1.130 | 1.255 | +13.07% | +13.49% | -8.07% | 1.59 | +1.06% | 0.949 |
| `C2_TRAD_1X_BALANCED_4PILLAR` | CROWN2_PURE_TRAD_1X | 1.361 | 1.084 | 1.200 | +15.95% | +17.45% | -12.40% | 1.52 | +0.06% | 0.931 |
| `C2_TRAD_1X_GROWTH_CLENOW50` | CROWN2_PURE_TRAD_1X | 1.296 | 1.056 | 1.148 | +20.01% | +22.23% | -16.85% | 1.45 | -1.08% | 0.907 |
| `C3A_1X_MDD25_CLENOW55_CRY35_HM10` | CROWN3A_MDD25_1X_CAGR | 2.116 | 1.067 | 1.550 | +33.25% | +25.43% | -18.17% | 2.13 | -6.16% | 0.995 |
| `C3A_1X_MDD25_CLENOW45_CRY45_HM10` | CROWN3A_MDD25_1X_CAGR | 2.187 | 1.044 | 1.607 | +34.51% | +23.72% | -16.79% | 2.28 | -6.52% | 0.998 |
| `C3A_1X_MDD25_CLENOW50_CRY40_ENT10` | CROWN3A_MDD25_1X_CAGR | 2.206 | 1.039 | 1.596 | +34.45% | +24.31% | -17.66% | 2.22 | -8.18% | 0.997 |
| `C3A_1X_MDD25_TRAD_CLENOW75_HM25` | CROWN3A_MDD25_1X_CAGR | 1.198 | 1.038 | 1.090 | +24.57% | +28.17% | -22.38% | 1.38 | -1.23% | 0.874 |
| `C3A_1X_MDD25_TRAD_CLENOW70_HM15_ENT15` | CROWN3A_MDD25_1X_CAGR | 1.255 | 1.029 | 1.111 | +24.24% | +26.95% | -21.56% | 1.40 | -2.83% | 0.887 |
| `C3B_CPPI_APEX6_VOL22_25X` | CROWN3B_MDD25_CPPI_MARGIN | 1.989 | 0.991 | 1.497 | +32.22% | +22.25% | -16.32% | 1.98 | -7.81% | 0.992 |
| `C3B_CPPI_APEX6_VOL26_28X` | CROWN3B_MDD25_CPPI_MARGIN | 1.964 | 0.974 | 1.477 | +35.87% | +24.15% | -17.90% | 1.93 | -7.61% | 0.991 |
| `C3B_CPPI_APEX5_VOL24_26X` | CROWN3B_MDD25_CPPI_MARGIN | 2.054 | 0.972 | 1.526 | +35.28% | +22.89% | -16.85% | 2.04 | -6.26% | 0.994 |
| `C3B_CPPI_ISOPT_VOL24_26X` | CROWN3B_MDD25_CPPI_MARGIN | 2.170 | 0.959 | 1.591 | +35.92% | +21.67% | -17.04% | 2.12 | -8.14% | 0.997 |
| `C3B_CPPI_WF_ERC_VOL24_28X` | CROWN3B_MDD25_CPPI_MARGIN | 2.096 | 0.946 | 1.554 | +33.24% | +20.22% | -16.84% | 2.07 | -10.18% | 0.995 |
| `C3B_CPPI_WF_ERC_VOL28_30X` | CROWN3B_MDD25_CPPI_MARGIN | 2.095 | 0.921 | 1.548 | +36.35% | +20.96% | -18.05% | 2.05 | -11.09% | 0.995 |
| `C3B_CPPI_C3A_MILD_VOL26_15X` | CROWN3B_MDD25_CPPI_MARGIN | 2.174 | 0.915 | 1.557 | +38.62% | +22.78% | -18.51% | 2.19 | -9.83% | 0.996 |
| `C3B_CPPI_TRAD4_VOL20_22X` | CROWN3B_MDD25_CPPI_MARGIN | 1.227 | 0.978 | 1.093 | +20.91% | +21.42% | -16.93% | 1.36 | -5.72% | 0.874 |
| `C3B_CPPI_TRAD4_VOL24_25X` | CROWN3B_MDD25_CPPI_MARGIN | 1.172 | 0.944 | 1.047 | +22.29% | +22.96% | -19.00% | 1.28 | -7.52% | 0.843 |

## Global Cross-Monetary-Cycle Leaderboard (Monthly 2017-08..2026-12)

| Strategy | Track | IS SR | OOS SR | 9.5Y SR | CAGR | OOS CAGR | MaxDD | Sortino | 2022 | DSR(50) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `BENCH_P45_GLOBAL_M12_CN_H` | GLOBAL_BENCH | 2.046 | 1.233 | 1.647 | +13.95% | +11.55% | -2.70% | 4.16 | -2.15% | 0.999 |
| `C4_GLOBAL_1X_APEX6_50_CN50_H` | CROWN4_GLOBAL_1X_HEDGED | 2.043 | 1.244 | 1.640 | +13.88% | +12.08% | -3.52% | 3.54 | +0.08% | 0.998 |
| `C4_GLOBAL_1X_WF_ERC_ISOPT_H` | CROWN4_GLOBAL_1X_HEDGED | 2.102 | 1.277 | 1.697 | +10.35% | +9.35% | -3.05% | 3.44 | +0.48% | 0.998 |
| `C4_GLOBAL_1X_WF_ERC_WF36_H` | CROWN4_GLOBAL_1X_HEDGED | 1.927 | 1.145 | 1.556 | +8.99% | +7.33% | -2.75% | 3.16 | +1.13% | 0.996 |
| `C4_GLOBAL_1X_APEX6_55_CN45_U` | CROWN4_GLOBAL_1X_UNHEDGED | 1.887 | 1.073 | 1.478 | +14.63% | +12.08% | -5.19% | 3.32 | -3.97% | 0.991 |
| `C4_GLOBAL_1X_WF_ERC_ISOPT_U` | CROWN4_GLOBAL_1X_UNHEDGED | 1.923 | 1.015 | 1.478 | +12.19% | +9.85% | -5.40% | 3.34 | -4.24% | 0.989 |
| `C4_GLOBAL_1X_PURE_TRAD_50_50_H` | CROWN4_GLOBAL_1X_PURE_TRAD | 1.603 | 1.254 | 1.423 | +12.32% | +12.66% | -4.46% | 2.57 | +1.74% | 0.982 |
| `C4_GLOBAL_CPPI_H_VOL16_25X` | CROWN4_GLOBAL_CPPI_HEDGED | 1.794 | 1.106 | 1.436 | +25.81% | +21.18% | -9.29% | 2.89 | -5.08% | 0.989 |
| `C4_GLOBAL_CPPI_H_VOL20_28X` | CROWN4_GLOBAL_CPPI_HEDGED | 1.789 | 1.094 | 1.429 | +29.50% | +23.39% | -10.45% | 2.93 | -6.14% | 0.988 |
| `C4_GLOBAL_CPPI_U_VOL16_25X` | CROWN4_GLOBAL_CPPI_UNHEDGED | 1.622 | 0.908 | 1.258 | +24.31% | +18.45% | -13.03% | 2.56 | -11.78% | 0.954 |
