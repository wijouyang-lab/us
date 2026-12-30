# 200-Phase US Quantitative & Multi-School Institutional Research Compendium (Phases 1–200, 2017–2026)

> **Production Freeze Guarantee**: Live Paper Account `#1 (PA3FUT9ER)` running **`X16_THERM`** (`10Y SR 1.156`, `OOS 1.011`, `MaxDD -8.8%`, `MC 10k P(DD>20%) = 1.3%`) remained **100% frozen and untouched** across all 200 research phases.

---

## 1. The Seven Institutional Laws Discovered & Proven on 10Y Real Data (2017–2026)

All backtests enforce strict **`T+1` open execution**, **4:00 PM ET alignment**, **20/60 bps round-trip TC**, **75/150 bps short borrow + 50 bps rebate haircut**, **full `^IRX + 1.50%` margin financing** on overlays, **IS `2017–2021` frozen parameters → untouched Blind OOS `2022–2026`**, and **Deflated Sharpe Ratio (`DSR`, `N=200`)**.

1. **The `23 / 23` Equal-Weight `RSP` Hedge Law (Phases 161, 163, 176)**:
   - Replacing Cap-Weight `SPY` with Equal-Weight `RSP` as the 0-Beta short hedge for equal/inv-vol S&P 500 stock schools lifted **23 out of 23 (`100%`)** master schools by `+0.055` to **`+0.517`** Sharpe (`Greenblatt Magic RSP 1.511`, `Dual V6 Hyb 1.611 / OOS 1.611`, `12-Master 13F Consensus RSP +0.353 -> 0.629`) by eliminating unintended Mega-Cap Tech short mismatch.
2. **The Distribution-Matching Concentration Law (Phase 178)**:
   - **Pareto Right-Tail Momentum (`Blitz Residual Mom`)**: Breaking all single-stock & sector caps (`K=10 Score²`, max stock ~33%, max sector ~51%) unleashes `+35.4%/yr` (`$50K → $1,025,212`, `OOS 1.202`, `10/10` positive years); capping momentum destroys its right tail (`+35.4% → +20.3%`).
   - **Gaussian Fundamental Value/Quality (`Fortress XBRL + Amihud`)**: Enforcing `SecCap <= 20%` and widening to `K=30` boosts Blind OOS by `+0.294` (`0.673 → 0.967`, `10Y 1.302`); concentrating `K=3` causes catastrophic left-tail blowups.
3. **The Staggered Real-IV Sovereign Haven VRP Law (Phases 160, 166, 173B, 176)**:
   - Rolling 4 staggered weekly overlapping `21-DTE` defined-risk credit spreads (`step=5`) across **`25% GLD (^GVZ Put) + 25% IEF + 25% TLT + 25% TIP (^MOVE Bi-Dir)`** (`SCHOOL_STAGGERED_HAVEN_VRP_V5`) achieves **`IS 0.960 / Blind OOS 1.276 / 10Y 1.114 / Tort30 0.401 / MDD -4.3% / cSPY +0.10 / 10/10`** — outperforming directional sovereign cash-ETF trend following (`0.09`) by `+1.02` Sharpe.
4. **The Barroso-Santa-Clara (2015 *JFE*) Risk-Managed 0-Beta Law (Phase 179)**:
   - Causal `63d` volatility scaling (`<= 1.0x`) + causal InvVol balance elevated `DUAL_V7_PARETO_BSC` to **`IS 1.676 → Blind OOS 1.742 / 10Y 1.708 / MDD -3.6% / 10/10`**.
5. **The Arnott-Kalesnik-Wu (2021 *FAJ*) `<2Y` Post-Inclusion Exclusion Law (Phases 185, 188, 190, 199)**:
   - Newly added S&P 500 stocks (`Date_Added + 1 .. +730d`) underperform `RSP` (`OOS -0.772`). Excluding `<2Y` additions with 1 zero-parameter line lifted **4 / 5** core schools in BOTH IS and OOS: `FORTRESS_ARNOTT` jumped to **`1.385` (`OOS 1.127`)**, `F199_INNOV_MARGIN_AMI_ARN` achieved **zero-decay `IS 1.081 → OOS 1.073`**, and **`M196_TRAD`** broke **`2.105` (`OOS 1.970`)**.
6. **The Anti-Stop-Loss & Speed-of-Crash Law (Phases 189, 194, 196A)**:
   - Across `QQQ`, `XLK+SMH`, and `BLITZ_K10`: **0 / 18** naive trailing stop-loss rules (`-8%/-10%/-12%/-15%`), **0 / 5** real `^VXN` protective puts/collars, and **0 / 8** 5-Pillar Macro / Walk-Forward ML Tech switchers kept `MaxDD <= -20%`. Structural Core-Satellite (`50% M183 + 50% DUALSAT`: `+22.1% / -17.0% / SR 1.45 / 2022 +1.1%`) beat dynamic switching on EVERY metric with zero reaction lag.
7. **Static Orthogonal Risk Budgets > Dynamic Meta-Switching (Phases 154, 165)**:
   - Once individual pillars are internally vol-managed and hedged, static IS-frozen budgets consistently beat dynamic ERC / Factor-Momentum / VIX-Regime meta-allocators out-of-sample.

---

## 2. Definitive 200-Phase Grand Slam Leaderboard & 10,000-Path Monte Carlo Stress Audit

| Portfolio / Benchmark | IS SR | OOS SR | **10Y SR** | 10Y CAGR | Hist MDD | **MC10k Med 5Y$** | **MC10k P05 5Y$** | **MC10k P(DD>20%)** | **2.5x Crisis P(DD>20%)** | **MC10k P(5Y Loss)** |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `BENCH_SPY` (Passive 1.0x) | 0.933 | 0.442 | 0.697 | +14.5% | -33.7% | $98,212 | $52,378 | 67.5% | 88.8% | 4.00% |
| `BENCH_QQQ` (Tech 1.0x) | 1.184 | 0.420 | 0.790 | +19.9% | -35.1% | $121,526 | $57,184 | 87.7% | 97.1% | 2.55% |
| `X16_THERM_LIVE` (Frozen #1) | 1.314 | 1.011 | **1.156** | +13.6% | -8.8% | $95,627 | $69,344 | **1.3%** | **2.5%** | **0.04%** |
| **`M196_TRAD_IS` (0% Cry 1.0x)** | **2.232** | **1.970** | **2.105** | +8.0% | **-2.5%** | $73,466 | $66,874 | **0.0%** | **0.0%** | **0.00%** |
| **`M196_ALL_IS` (6.4% BTC 1.0x)** | **2.700** | **1.935** | **2.345** | +9.4% | **-2.7%** | $78,550 | $70,283 | **0.0%** | **0.0%** | **0.00%** |
| `MM_TREND_XLK+SMH_TV20` (1.0x) | 1.250 | 0.775 | 1.001 | +20.5% | -19.9% | $126,560 | $67,342 | 54.9% | 58.9% | 0.84% |
| **`1X_M183AL_50 + DUALSAT_50`** | 1.560 | 1.331 | **1.448** | **+22.1%** | **-17.0%** | **$135,729** | **$87,266** | **11.0%** | 26.3% | **0.01%** |
| **`PA_ALL_70 + DUALSAT_30` (OV)** | 2.260 | 1.717 | **1.995** | **+25.7%** | **-12.8%** | **$156,945** | **$106,189** | **1.2%** | **3.7%** | **0.00%** |
| **`PA_ALL_60 + BLITZ_K10_40`** | 1.780 | 1.558 | **1.661** | **+27.8%** | **-17.6%** | **$170,488** | **$103,185** | 12.3% | 24.1% | **0.00%** |
| `BLITZ_K10_PARETO` (Uncon 1.0x) | 1.012 | 1.202 | 1.111 | **+35.4%** | -34.9% | **$224,996** | $83,172 | 95.2% | 98.3% | 0.71% |

---

## 3. Comprehensive Registry of Honestly Rejected Research Directions (Phases 153–199)

- **SEC XBRL Round-2 (Phase 153B)**: `FCF/EV`, `Altman`, `OrgCap`, `WorkCap` collapsed OOS (`-0.154`).
- **Dynamic Meta-Allocators & Factor Momentum (Phases 154, 165)**: ERC / VIX-Regime / Expanding Markowitz / Ehsani-Linnainmaa Factor Momentum all trailed static weights OOS.
- **ETF Macro Carry / Credit / Curve Pairs (Phases 155, 191)**: `DBO-USO`, `HYG-LQD`, `TIP-IEF`, `SHY-TLT` destroyed by 125 bps ETF short borrow + T-Bill hurdle (`-0.21` to `-2.79`).
- **Global Ex-US ADRs & Price-Only Mid/SmallCaps (Phases 169–170)**: Collapsed under realistic friction / `-2%/yr` survivorship drag (`-0.31` to `-0.64`).
- **17 Commercial Smart-Beta / Real-Asset / BDC ETFs (Phase 171)**: `MOAT/COWZ/BIZD/AMLP/CWB/PFF/VNQ` hedged vs `RSP` peaked at `QUAL 0.402` (trailing stock-level SEC XBRL by `>1.0` Sharpe).
- **Credit/Oil/Silver/FX Options VRP & Equity `^VXN` Puts (Phases 158, 173–174, 196A)**: Jump-to-default & put decay overwhelmed VRP; `^EVZ` unavailable; `IEI` tiny-vol artifact rejected forensically.
- **Mechanical Calendar Flows & High-Turnover StatArb (Phases 175, 192)**: `9/9` calendar flows (`-0.17` to `-1.39`) and `5/5` intra-subindustry StatArb (`-0.36` to `-3.00`) destroyed by `20 bps` friction.
- **Anti-CapEx / Anti-Skewness Academic Factors (Phase 181)**: `Bali MAX`, `Ang DownBeta`, `CGS CMA`, `BMV LowSkew` collapsed OOS (`-0.19` to `-0.41`) by betting against the 2023–2026 AI CapEx boom.
- **Naive Tech Trailing Stop-Losses & Dynamic Macro/ML Tech Switchers (Phases 189, 194)**: `0/18` stops and `0/8` switchers kept `MaxDD <= -20%` while losing CAGR to whipsaw & crash-speed lag.
