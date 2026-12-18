# Phase 28：永恒超级主线引擎（零硬编码自动发现各时代景气/紧缺周期）研究报告

> **核心设计原则**：代码里**绝不写死任何题材或股票名单**（不写死 AI、不写死 NVDA/MU/VST），纯粹通过 4 条跨时代通用经济指纹（行业集群广度领涨 + 官方 SEC PIT 财报加速 + 放量新高突破 + 集中 6 股宽止损），让算法自动在 2022 发现能源紧缺、在 2023–2026 发现 AI 算力/存储/电力、在未来 2030 自动发现下一个超级主线！

## 一、IS (2017–2021) vs 锁死留出集 (2022–2026) 单次终考对比

| 策略 | 与 X16 相关性 | IS 年化 / 夏普 / 回撤 | **Holdout 年化 / 夏普 / 回撤 / Calmar** | 2022 熊市 | **10 年累计 / 年化 / 夏普 / 回撤** |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **X16_THERM** | 1.00 | +13.1% / 1.314 / -8.1% | **+14.5% / 1.051 / -8.2% / 1.78** | -0.1% | **+261.6% / +13.8% / 1.178 / -8.8%** |
| **X16_ENTROPY20** | 0.98 | +13.2% / 1.462 / -8.4% | **+13.1% / 1.023 / -8.3% / 1.57** | -1.4% | **+241.5% / +13.2% / 1.237 / -8.4%** |
| **SUPERTHEME_SOLO** | 0.50 | +10.6% / 0.544 / -28.0% | **+6.0% / 0.197 / -34.2% / 0.17** | -7.0% | **+119.8% / +8.2% / 0.355 / -34.2%** |
| **X16_SUPERTHEME25** | 0.89 | +12.7% / 1.081 / -11.3% | **+12.8% / 0.762 / -12.6% / 1.01** | -1.4% | **+229.9% / +12.8% / 0.916 / -12.6%** |
| **ENTROPY_SUPERTHEME25** | 0.86 | +12.8% / 1.144 / -10.3% | **+11.7% / 0.713 / -12.0% / 0.98** | -2.4% | **+216.1% / +12.3% / 0.921 / -12.0%** |
| **X16_SUPERTHEME40** | 0.78 | +12.4% / 0.933 / -13.6% | **+11.6% / 0.589 / -17.4% / 0.67** | -2.3% | **+209.0% / +12.0% / 0.753 / -17.4%** |
| **SPY_BuyHold** | 0.27 | +18.4% / 0.934 / -33.7% | **+8.8% / 0.339 / -25.4% / 0.34** | -19.5% | **+251.5% / +13.5% / 0.647 / -33.7%** |

## 二、零硬编码历年自动捕获的主线行业与龙头（2017–2026 实录）

| 年份 | 自动识别出的领涨主线行业 Top 3 | 自动重仓捕获的年度超级龙头 Top 6 |
| :---: | :--- | :--- |
| **2017** | Information Technology (306d), Health Care (190d), Financials (180d) | MU (93d), LRCX (82d), VRTX (60d), XYZ (60d), ALGN (40d), CAT (31d) |
| **2018** | Health Care (220d), Real Estate (177d), Information Technology (174d) | CSGP (70d), DXCM (63d), COP (40d), VLO (40d), DOC (40d), FTNT (39d) |
| **2019** | Financials (240d), Real Estate (223d), Information Technology (208d) | SO (80d), CINF (70d), EQIX (60d), CSGP (57d), GNRC (50d), VMRK (48d) |
| **2020** | Information Technology (395d), Industrials (243d), Consumer Discretionary (217d) | PWR (80d), AMD (56d), COHR (47d), ADSK (46d), QCOM (46d), DDOG (40d) |
| **2021** | Information Technology (359d), Energy (339d), Financials (170d) | TRGP (73d), DVN (70d), ON (62d), IT (60d), AMD (60d), FANG (50d) |
| **2022** | Energy (453d), Industrials (211d), Utilities (140d) | DVN (90d), COP (90d), OXY (43d), EXC (40d), SLB (40d), VLO (35d) |
| **2023** | Information Technology (352d), Consumer Discretionary (168d), Industrials (130d) | SMCI (69d), NVDA (59d), PLTR (46d), APP (40d), UBER (40d), PANW (40d) |
| **2024** | Financials (280d), Information Technology (245d), Industrials (245d) | HOOD (70d), NRG (64d), AXON (60d), APP (52d), VRT (50d), COIN (50d) |
| **2025** | Information Technology (250d), Industrials (190d), Health Care (172d) | STX (60d), WDC (60d), INCY (51d), HOOD (40d), DASH (40d), JCI (40d) |
| **2026** | Energy (318d), Health Care (279d), Information Technology (206d) | VLO (100d), MPC (67d), APA (56d), MRNA (50d), ALB (40d), FCX (40d) |
