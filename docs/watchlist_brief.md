# Watchlist Brief — 24 只

> 生成：`scripts/ticker_brief.py --watchlist ... --md`　仓库：us　日期：latest

- 共 **24** 只票（LLY, GEN, AMGN, CSX, UNP, FAST, CSCO, FOXA, VZ, HSY, AAPL, MSFT, NVDA, GOOGL, AMZN, META, TSLA, AVGO, TSM, BRK-B, JPM, V, UNH, XOM）：**3** 只有 AI 快照记录，**8** 只有交易记录

## 宏观环境（结论化，仅打印一次）

- 恐惧贪婪指数：**39.46（恐惧）**　时间戳：2026-12-07T13:42:32+00:00
- FedWatch（会议 2026-12-09，目标区间 3.75%-4.00%）：加息 25bp **98.7%**
- 宏观指标：
  - 10Y国债：**5.01%**（前值 5.02%，2026-12-07，N/A）
  - 5Y国债：**4.84%**（前值 4.86%，2026-12-07，N/A）
  - 13周国债：**4.22%**（前值 4.22%，2026-12-07，N/A）
  - CPI：**指数 337.51**（前值 指数 336.94，2026-10-01，N/A）
  - 核心CPI：**指数 339.90**（前值 指数 338.90，2026-10-01，N/A）
  - 失业率：**4.00%**（前值 4.10%，2026-11-01，N/A）
- 美联储讲话：最近一次 **N/A**（12-06 16:00，Japan Today）：U.S. Federal Reserve expected to raise rates as inflation bites - Japan Today　立场：**N/A**

---

## 1. `LLY`

### 1. AI 历史（ai_snapshot.csv）

- 记录数：2

| Rec_Date | Tag | Snapshot_Type | Final_Score | AI_Score |
|---|---|---|---|---|
| 2026-10-26 | Core_Dragon | scan | N/A | N/A |
| 2026-10-21 | Core_Dragon | scan | N/A | N/A |

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-07（该日共 299 只；全表 43 个日期 / 12565 行）
- Sector：Healthcare　Price：1424.07

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | 2.2760 | 71 |
| Momentum_20D_Pct | 4.3481 | 70 |
| Momentum_60D_Pct | 26.8094 | 96 |
| Realized_Volatility_20D_Pct | 28.7751 | 41 |
| Volume_Ratio_20D | 0.9390 | 63 |
| ZScore_20D | 0.9174 | 66 |
| Beta_60D_SPY | 0.2947 | 39 |
| Stock_RS_20D_vs_SPY | 5.0193 | 70 |
| Quant_Score | 83.0000 | 100 |
| MA20 | 1399.4100 | 100 |
| MA50 | 1310.2800 | 100 |
| ATR_Pct | 2.9400 | 44 |
| KDJ_J | 90.6000 | 71 |

### 3. 交易明细（portfolio_50000_transactions.csv）

- 已启用侧车精确时刻（portfolio_50000_txn_time.csv）
- 该 ticker 无成交记录 → 退化为 同 Sector（Healthcare）
- N/A（无成交记录）

---

## 2. `GEN`

### 1. AI 历史（ai_snapshot.csv）

- N/A（无 AI 快照记录）

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-07（该日共 299 只；全表 43 个日期 / 12565 行）
- Sector：Other　Price：32.27

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | 5.9075 | 87 |
| Momentum_20D_Pct | 5.4575 | 76 |
| Momentum_60D_Pct | 7.6743 | 69 |
| Realized_Volatility_20D_Pct | 34.6336 | 55 |
| Volume_Ratio_20D | 0.8676 | 49 |
| ZScore_20D | 3.7379 | 99 |
| Beta_60D_SPY | 0.2909 | 39 |
| Stock_RS_20D_vs_SPY | 6.1287 | 76 |
| Quant_Score | 82.0000 | 99 |
| MA20 | 30.3100 | 10 |
| MA50 | 26.8400 | 6 |
| ATR_Pct | 3.4000 | 58 |
| KDJ_J | 104.1100 | 94 |

### 3. 交易明细（portfolio_50000_transactions.csv）

- 已启用侧车精确时刻（portfolio_50000_txn_time.csv）
- 该 ticker 无成交记录 → 退化为 同 Sector（Other）
- 样本数：10（按日期倒序展示最近 10 笔）
- **历史同类交易汇总**：共 5 笔，胜率 60.0%，平均盈利 +$248.47，平均亏损 -$310.52，盈亏比 0.80

| 时间 | Ticker | 操作 | 价格 | 股数 | 金额 | 已实现盈亏 |
|---|---|---|---|---|---|---|
| 2026-10-22 11:30:00 | APA | 卖出 | 48.14 | 200 | 9628.00 | -324.00 |
| 2026-10-19 18:26:47 | APA | 买入 | 49.76 | 200 | 9952.00 | 0.00 |
| 2026-10-16 18:26:27 | ADSK | 卖出 | 237.81 | 43 | 10225.83 | 274.77 |
| 2026-10-14 18:27:00 | ISRG | 卖出 | 414.81 | 24 | 9955.44 | 233.76 |
| 2026-10-13 18:26:54 | ANET | 卖出 | 204.98 | 47 | 9634.06 | -297.04 |
| 2026-10-13 18:26:54 | KR | 卖出 | 60.68 | 168 | 10194.24 | 236.88 |
| 2026-10-07 21:44:58 | ADSK | 买入 | 231.42 | 43 | 9951.06 | 0.00 |
| 2026-10-07 21:44:58 | ANET | 买入 | 211.30 | 47 | 9931.10 | 0.00 |
| 2026-10-07 21:44:58 | ISRG | 买入 | 405.07 | 24 | 9721.68 | 0.00 |
| 2026-10-07 21:44:58 | KR | 买入 | 59.27 | 168 | 9957.36 | 0.00 |

---

## 3. `AMGN`

### 1. AI 历史（ai_snapshot.csv）

- N/A（无 AI 快照记录）

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-07（该日共 299 只；全表 43 个日期 / 12565 行）
- Sector：Healthcare　Price：485.35

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | 2.3772 | 72 |
| Momentum_20D_Pct | 5.4467 | 75 |
| Momentum_60D_Pct | 26.8988 | 96 |
| Realized_Volatility_20D_Pct | 31.0289 | 46 |
| Volume_Ratio_20D | 0.8116 | 38 |
| ZScore_20D | 1.8553 | 89 |
| Beta_60D_SPY | 0.4581 | 51 |
| Stock_RS_20D_vs_SPY | 6.1179 | 75 |
| Quant_Score | 81.0000 | 98 |
| MA20 | 463.7500 | 95 |
| MA50 | 445.0500 | 95 |
| ATR_Pct | 2.6000 | 33 |
| KDJ_J | 101.0600 | 90 |

### 3. 交易明细（portfolio_50000_transactions.csv）

- 已启用侧车精确时刻（portfolio_50000_txn_time.csv）
- 该 ticker 无成交记录 → 退化为 同 Sector（Healthcare）
- N/A（无成交记录）

---

## 4. `CSX`

### 1. AI 历史（ai_snapshot.csv）

- 记录数：2

| Rec_Date | Tag | Snapshot_Type | Final_Score | AI_Score |
|---|---|---|---|---|
| 2026-09-28 | Observation | scan | N/A | N/A |
| N/A | N/A | legacy | N/A | N/A |

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-07（该日共 299 只；全表 43 个日期 / 12565 行）
- Sector：Other　Price：52.36

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | 1.9074 | 68 |
| Momentum_20D_Pct | 3.0100 | 65 |
| Momentum_60D_Pct | 6.7700 | 65 |
| Realized_Volatility_20D_Pct | 25.2823 | 33 |
| Volume_Ratio_20D | 0.7374 | 21 |
| ZScore_20D | 1.1479 | 74 |
| Beta_60D_SPY | 0.3640 | 45 |
| Stock_RS_20D_vs_SPY | 3.6812 | 65 |
| Quant_Score | 81.0000 | 98 |
| MA20 | 51.2000 | 23 |
| MA50 | 49.8900 | 21 |
| ATR_Pct | 2.1100 | 14 |
| KDJ_J | 95.3200 | 79 |

### 3. 交易明细（portfolio_50000_transactions.csv）

- 已启用侧车精确时刻（portfolio_50000_txn_time.csv）
- 该 ticker 无成交记录 → 退化为 同 Sector（Other）
- 样本数：10（按日期倒序展示最近 10 笔）
- **历史同类交易汇总**：共 5 笔，胜率 60.0%，平均盈利 +$248.47，平均亏损 -$310.52，盈亏比 0.80

| 时间 | Ticker | 操作 | 价格 | 股数 | 金额 | 已实现盈亏 |
|---|---|---|---|---|---|---|
| 2026-10-22 11:30:00 | APA | 卖出 | 48.14 | 200 | 9628.00 | -324.00 |
| 2026-10-19 18:26:47 | APA | 买入 | 49.76 | 200 | 9952.00 | 0.00 |
| 2026-10-16 18:26:27 | ADSK | 卖出 | 237.81 | 43 | 10225.83 | 274.77 |
| 2026-10-14 18:27:00 | ISRG | 卖出 | 414.81 | 24 | 9955.44 | 233.76 |
| 2026-10-13 18:26:54 | ANET | 卖出 | 204.98 | 47 | 9634.06 | -297.04 |
| 2026-10-13 18:26:54 | KR | 卖出 | 60.68 | 168 | 10194.24 | 236.88 |
| 2026-10-07 21:44:58 | ADSK | 买入 | 231.42 | 43 | 9951.06 | 0.00 |
| 2026-10-07 21:44:58 | ANET | 买入 | 211.30 | 47 | 9931.10 | 0.00 |
| 2026-10-07 21:44:58 | ISRG | 买入 | 405.07 | 24 | 9721.68 | 0.00 |
| 2026-10-07 21:44:58 | KR | 买入 | 59.27 | 168 | 9957.36 | 0.00 |

---

## 5. `UNP`

### 1. AI 历史（ai_snapshot.csv）

- N/A（无 AI 快照记录）

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-07（该日共 299 只；全表 43 个日期 / 12565 行）
- Sector：Other　Price：302.24

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | 1.4603 | 62 |
| Momentum_20D_Pct | 1.4398 | 54 |
| Momentum_60D_Pct | 5.7597 | 62 |
| Realized_Volatility_20D_Pct | 24.1550 | 29 |
| Volume_Ratio_20D | 0.8101 | 38 |
| ZScore_20D | 0.8070 | 63 |
| Beta_60D_SPY | 0.2762 | 37 |
| Stock_RS_20D_vs_SPY | 2.1110 | 54 |
| Quant_Score | 81.0000 | 98 |
| MA20 | 298.0800 | 88 |
| MA50 | 291.8100 | 86 |
| ATR_Pct | 2.0400 | 13 |
| KDJ_J | 91.6200 | 73 |

### 3. 交易明细（portfolio_50000_transactions.csv）

- 已启用侧车精确时刻（portfolio_50000_txn_time.csv）
- 该 ticker 无成交记录 → 退化为 同 Sector（Other）
- 样本数：10（按日期倒序展示最近 10 笔）
- **历史同类交易汇总**：共 5 笔，胜率 60.0%，平均盈利 +$248.47，平均亏损 -$310.52，盈亏比 0.80

| 时间 | Ticker | 操作 | 价格 | 股数 | 金额 | 已实现盈亏 |
|---|---|---|---|---|---|---|
| 2026-10-22 11:30:00 | APA | 卖出 | 48.14 | 200 | 9628.00 | -324.00 |
| 2026-10-19 18:26:47 | APA | 买入 | 49.76 | 200 | 9952.00 | 0.00 |
| 2026-10-16 18:26:27 | ADSK | 卖出 | 237.81 | 43 | 10225.83 | 274.77 |
| 2026-10-14 18:27:00 | ISRG | 卖出 | 414.81 | 24 | 9955.44 | 233.76 |
| 2026-10-13 18:26:54 | ANET | 卖出 | 204.98 | 47 | 9634.06 | -297.04 |
| 2026-10-13 18:26:54 | KR | 卖出 | 60.68 | 168 | 10194.24 | 236.88 |
| 2026-10-07 21:44:58 | ADSK | 买入 | 231.42 | 43 | 9951.06 | 0.00 |
| 2026-10-07 21:44:58 | ANET | 买入 | 211.30 | 47 | 9931.10 | 0.00 |
| 2026-10-07 21:44:58 | ISRG | 买入 | 405.07 | 24 | 9721.68 | 0.00 |
| 2026-10-07 21:44:58 | KR | 买入 | 59.27 | 168 | 9957.36 | 0.00 |

---

## 6. `FAST`

### 1. AI 历史（ai_snapshot.csv）

- N/A（无 AI 快照记录）

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-07（该日共 299 只；全表 43 个日期 / 12565 行）
- Sector：Other　Price：54.33

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | 1.7225 | 65 |
| Momentum_20D_Pct | 2.7032 | 63 |
| Momentum_60D_Pct | 10.8549 | 76 |
| Realized_Volatility_20D_Pct | 25.6923 | 34 |
| Volume_Ratio_20D | 0.9378 | 63 |
| ZScore_20D | 0.5637 | 56 |
| Beta_60D_SPY | 0.5073 | 54 |
| Stock_RS_20D_vs_SPY | 3.3744 | 63 |
| Quant_Score | 80.0000 | 98 |
| MA20 | 53.6800 | 24 |
| MA50 | 52.2900 | 23 |
| ATR_Pct | 2.3000 | 22 |
| KDJ_J | 103.5100 | 93 |

### 3. 交易明细（portfolio_50000_transactions.csv）

- 已启用侧车精确时刻（portfolio_50000_txn_time.csv）
- 该 ticker 无成交记录 → 退化为 同 Sector（Other）
- 样本数：10（按日期倒序展示最近 10 笔）
- **历史同类交易汇总**：共 5 笔，胜率 60.0%，平均盈利 +$248.47，平均亏损 -$310.52，盈亏比 0.80

| 时间 | Ticker | 操作 | 价格 | 股数 | 金额 | 已实现盈亏 |
|---|---|---|---|---|---|---|
| 2026-10-22 11:30:00 | APA | 卖出 | 48.14 | 200 | 9628.00 | -324.00 |
| 2026-10-19 18:26:47 | APA | 买入 | 49.76 | 200 | 9952.00 | 0.00 |
| 2026-10-16 18:26:27 | ADSK | 卖出 | 237.81 | 43 | 10225.83 | 274.77 |
| 2026-10-14 18:27:00 | ISRG | 卖出 | 414.81 | 24 | 9955.44 | 233.76 |
| 2026-10-13 18:26:54 | ANET | 卖出 | 204.98 | 47 | 9634.06 | -297.04 |
| 2026-10-13 18:26:54 | KR | 卖出 | 60.68 | 168 | 10194.24 | 236.88 |
| 2026-10-07 21:44:58 | ADSK | 买入 | 231.42 | 43 | 9951.06 | 0.00 |
| 2026-10-07 21:44:58 | ANET | 买入 | 211.30 | 47 | 9931.10 | 0.00 |
| 2026-10-07 21:44:58 | ISRG | 买入 | 405.07 | 24 | 9721.68 | 0.00 |
| 2026-10-07 21:44:58 | KR | 买入 | 59.27 | 168 | 9957.36 | 0.00 |

---

## 7. `CSCO`

### 1. AI 历史（ai_snapshot.csv）

- N/A（无 AI 快照记录）

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-07（该日共 299 只；全表 43 个日期 / 12565 行）
- Sector：Other　Price：109.46

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | 12.7988 | 97 |
| Momentum_20D_Pct | 14.3544 | 94 |
| Momentum_60D_Pct | 1.8801 | 52 |
| Realized_Volatility_20D_Pct | 55.6225 | 78 |
| Volume_Ratio_20D | 0.9643 | 67 |
| ZScore_20D | 2.9549 | 97 |
| Beta_60D_SPY | 1.5371 | 81 |
| Stock_RS_20D_vs_SPY | 15.0256 | 94 |
| Quant_Score | 78.0000 | 98 |
| MA20 | 98.1500 | 50 |
| MA50 | 104.7100 | 53 |
| ATR_Pct | 3.6400 | 65 |
| KDJ_J | 105.9900 | 96 |

### 3. 交易明细（portfolio_50000_transactions.csv）

- 已启用侧车精确时刻（portfolio_50000_txn_time.csv）
- 该 ticker 无成交记录 → 退化为 同 Sector（Other）
- 样本数：10（按日期倒序展示最近 10 笔）
- **历史同类交易汇总**：共 5 笔，胜率 60.0%，平均盈利 +$248.47，平均亏损 -$310.52，盈亏比 0.80

| 时间 | Ticker | 操作 | 价格 | 股数 | 金额 | 已实现盈亏 |
|---|---|---|---|---|---|---|
| 2026-10-22 11:30:00 | APA | 卖出 | 48.14 | 200 | 9628.00 | -324.00 |
| 2026-10-19 18:26:47 | APA | 买入 | 49.76 | 200 | 9952.00 | 0.00 |
| 2026-10-16 18:26:27 | ADSK | 卖出 | 237.81 | 43 | 10225.83 | 274.77 |
| 2026-10-14 18:27:00 | ISRG | 卖出 | 414.81 | 24 | 9955.44 | 233.76 |
| 2026-10-13 18:26:54 | ANET | 卖出 | 204.98 | 47 | 9634.06 | -297.04 |
| 2026-10-13 18:26:54 | KR | 卖出 | 60.68 | 168 | 10194.24 | 236.88 |
| 2026-10-07 21:44:58 | ADSK | 买入 | 231.42 | 43 | 9951.06 | 0.00 |
| 2026-10-07 21:44:58 | ANET | 买入 | 211.30 | 47 | 9931.10 | 0.00 |
| 2026-10-07 21:44:58 | ISRG | 买入 | 405.07 | 24 | 9721.68 | 0.00 |
| 2026-10-07 21:44:58 | KR | 买入 | 59.27 | 168 | 9957.36 | 0.00 |

---

## 8. `FOXA`

### 1. AI 历史（ai_snapshot.csv）

- N/A（无 AI 快照记录）

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-07（该日共 299 只；全表 43 个日期 / 12565 行）
- Sector：Other　Price：68.37

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | 4.1908 | 83 |
| Momentum_20D_Pct | 1.0344 | 52 |
| Momentum_60D_Pct | 4.8941 | 60 |
| Realized_Volatility_20D_Pct | 30.9028 | 45 |
| Volume_Ratio_20D | 0.7167 | 16 |
| ZScore_20D | 1.2128 | 77 |
| Beta_60D_SPY | 0.4795 | 52 |
| Stock_RS_20D_vs_SPY | 1.7057 | 52 |
| Quant_Score | 77.0000 | 97 |
| MA20 | 66.4300 | 30 |
| MA50 | 65.0800 | 30 |
| ATR_Pct | 3.3200 | 55 |
| KDJ_J | 92.7600 | 76 |

### 3. 交易明细（portfolio_50000_transactions.csv）

- 已启用侧车精确时刻（portfolio_50000_txn_time.csv）
- 该 ticker 无成交记录 → 退化为 同 Sector（Other）
- 样本数：10（按日期倒序展示最近 10 笔）
- **历史同类交易汇总**：共 5 笔，胜率 60.0%，平均盈利 +$248.47，平均亏损 -$310.52，盈亏比 0.80

| 时间 | Ticker | 操作 | 价格 | 股数 | 金额 | 已实现盈亏 |
|---|---|---|---|---|---|---|
| 2026-10-22 11:30:00 | APA | 卖出 | 48.14 | 200 | 9628.00 | -324.00 |
| 2026-10-19 18:26:47 | APA | 买入 | 49.76 | 200 | 9952.00 | 0.00 |
| 2026-10-16 18:26:27 | ADSK | 卖出 | 237.81 | 43 | 10225.83 | 274.77 |
| 2026-10-14 18:27:00 | ISRG | 卖出 | 414.81 | 24 | 9955.44 | 233.76 |
| 2026-10-13 18:26:54 | ANET | 卖出 | 204.98 | 47 | 9634.06 | -297.04 |
| 2026-10-13 18:26:54 | KR | 卖出 | 60.68 | 168 | 10194.24 | 236.88 |
| 2026-10-07 21:44:58 | ADSK | 买入 | 231.42 | 43 | 9951.06 | 0.00 |
| 2026-10-07 21:44:58 | ANET | 买入 | 211.30 | 47 | 9931.10 | 0.00 |
| 2026-10-07 21:44:58 | ISRG | 买入 | 405.07 | 24 | 9721.68 | 0.00 |
| 2026-10-07 21:44:58 | KR | 买入 | 59.27 | 168 | 9957.36 | 0.00 |

---

## 9. `VZ`

### 1. AI 历史（ai_snapshot.csv）

- N/A（无 AI 快照记录）

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-07（该日共 299 只；全表 43 个日期 / 12565 行）
- Sector：Communication　Price：48.45

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | 1.9142 | 68 |
| Momentum_20D_Pct | 5.0520 | 74 |
| Momentum_60D_Pct | -3.0418 | 37 |
| Realized_Volatility_20D_Pct | 16.0645 | 8 |
| Volume_Ratio_20D | 1.1569 | 85 |
| ZScore_20D | 2.9798 | 98 |
| Beta_60D_SPY | -0.2701 | 4 |
| Stock_RS_20D_vs_SPY | 5.7233 | 74 |
| Quant_Score | 77.0000 | 97 |
| MA20 | 46.7200 | 20 |
| MA50 | 45.6100 | 19 |
| ATR_Pct | 2.2300 | 20 |
| KDJ_J | 79.2000 | 51 |

### 3. 交易明细（portfolio_50000_transactions.csv）

- 已启用侧车精确时刻（portfolio_50000_txn_time.csv）
- 该 ticker 无成交记录 → 退化为 同 Sector（Communication）
- N/A（无成交记录）

---

## 10. `HSY`

### 1. AI 历史（ai_snapshot.csv）

- N/A（无 AI 快照记录）

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-07（该日共 299 只；全表 43 个日期 / 12565 行）
- Sector：Other　Price：178.56

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | -2.3034 | 25 |
| Momentum_20D_Pct | 0.6369 | 47 |
| Momentum_60D_Pct | 2.4206 | 54 |
| Realized_Volatility_20D_Pct | 25.0691 | 32 |
| Volume_Ratio_20D | 0.8902 | 55 |
| ZScore_20D | 0.8453 | 64 |
| Beta_60D_SPY | -0.3669 | 2 |
| Stock_RS_20D_vs_SPY | 1.3081 | 47 |
| Quant_Score | 76.0000 | 95 |
| MA20 | 176.2600 | 73 |
| MA50 | 169.9100 | 70 |
| ATR_Pct | 2.9100 | 43 |
| KDJ_J | 48.5200 | 22 |

### 3. 交易明细（portfolio_50000_transactions.csv）

- 已启用侧车精确时刻（portfolio_50000_txn_time.csv）
- 该 ticker 无成交记录 → 退化为 同 Sector（Other）
- 样本数：10（按日期倒序展示最近 10 笔）
- **历史同类交易汇总**：共 5 笔，胜率 60.0%，平均盈利 +$248.47，平均亏损 -$310.52，盈亏比 0.80

| 时间 | Ticker | 操作 | 价格 | 股数 | 金额 | 已实现盈亏 |
|---|---|---|---|---|---|---|
| 2026-10-22 11:30:00 | APA | 卖出 | 48.14 | 200 | 9628.00 | -324.00 |
| 2026-10-19 18:26:47 | APA | 买入 | 49.76 | 200 | 9952.00 | 0.00 |
| 2026-10-16 18:26:27 | ADSK | 卖出 | 237.81 | 43 | 10225.83 | 274.77 |
| 2026-10-14 18:27:00 | ISRG | 卖出 | 414.81 | 24 | 9955.44 | 233.76 |
| 2026-10-13 18:26:54 | ANET | 卖出 | 204.98 | 47 | 9634.06 | -297.04 |
| 2026-10-13 18:26:54 | KR | 卖出 | 60.68 | 168 | 10194.24 | 236.88 |
| 2026-10-07 21:44:58 | ADSK | 买入 | 231.42 | 43 | 9951.06 | 0.00 |
| 2026-10-07 21:44:58 | ANET | 买入 | 211.30 | 47 | 9931.10 | 0.00 |
| 2026-10-07 21:44:58 | ISRG | 买入 | 405.07 | 24 | 9721.68 | 0.00 |
| 2026-10-07 21:44:58 | KR | 买入 | 59.27 | 168 | 9957.36 | 0.00 |

---

## 11. `AAPL`

### 1. AI 历史（ai_snapshot.csv）

- N/A（无 AI 快照记录）

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-07（该日共 299 只；全表 43 个日期 / 12565 行）
- Sector：Technology　Price：345.87

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | -3.5338 | 17 |
| Momentum_20D_Pct | 0.4939 | 46 |
| Momentum_60D_Pct | 5.9099 | 63 |
| Realized_Volatility_20D_Pct | 18.8029 | 13 |
| Volume_Ratio_20D | 0.7717 | 31 |
| ZScore_20D | -1.1520 | 14 |
| Beta_60D_SPY | 0.4947 | 53 |
| Stock_RS_20D_vs_SPY | 1.1651 | 46 |
| Quant_Score | 22.0000 | 6 |
| MA20 | 351.1700 | 92 |
| MA50 | 344.7000 | 91 |
| ATR_Pct | 2.1700 | 17 |
| KDJ_J | 12.7300 | 6 |

### 3. 交易明细（portfolio_50000_transactions.csv）

- 已启用侧车精确时刻（portfolio_50000_txn_time.csv）
- 该 ticker 无成交记录 → 退化为 同 Sector（Technology）
- N/A（无成交记录）

---

## 12. `MSFT`

### 1. AI 历史（ai_snapshot.csv）

- N/A（无 AI 快照记录）

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-07（该日共 299 只；全表 43 个日期 / 12565 行）
- Sector：Technology　Price：450.00

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | -8.6943 | 3 |
| Momentum_20D_Pct | -16.0338 | 2 |
| Momentum_60D_Pct | -8.6183 | 30 |
| Realized_Volatility_20D_Pct | 26.1881 | 36 |
| Volume_Ratio_20D | 1.0002 | 72 |
| ZScore_20D | -2.4538 | 1 |
| Beta_60D_SPY | 0.8630 | 69 |
| Stock_RS_20D_vs_SPY | -15.3626 | 2 |
| Quant_Score | 18.0000 | 2 |
| MA20 | 501.0000 | 96 |
| MA50 | 516.7400 | 96 |
| ATR_Pct | 3.4800 | 61 |
| KDJ_J | 1.0600 | 2 |

### 3. 交易明细（portfolio_50000_transactions.csv）

- 已启用侧车精确时刻（portfolio_50000_txn_time.csv）
- 该 ticker 无成交记录 → 退化为 同 Sector（Technology）
- N/A（无成交记录）

---

## 13. `NVDA`

### 1. AI 历史（ai_snapshot.csv）

- N/A（无 AI 快照记录）

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-07（该日共 299 只；全表 43 个日期 / 12565 行）
- Sector：Technology　Price：138.81

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | -7.7613 | 4 |
| Momentum_20D_Pct | -23.5628 | 0 |
| Momentum_60D_Pct | -36.4307 | 3 |
| Realized_Volatility_20D_Pct | 137.2881 | 99 |
| Volume_Ratio_20D | 0.9012 | 56 |
| ZScore_20D | -1.4423 | 10 |
| Beta_60D_SPY | 3.0803 | 95 |
| Stock_RS_20D_vs_SPY | -22.8916 | 0 |
| Quant_Score | 9.0000 | 0 |
| MA20 | 157.0800 | 68 |
| MA50 | 194.7100 | 74 |
| ATR_Pct | 8.3200 | 94 |
| KDJ_J | 23.1400 | 13 |

### 3. 交易明细（portfolio_50000_transactions.csv）

- 已启用侧车精确时刻（portfolio_50000_txn_time.csv）
- 该 ticker 无成交记录 → 退化为 同 Sector（Technology）
- N/A（无成交记录）

---

## 14. `GOOGL`

### 1. AI 历史（ai_snapshot.csv）

- N/A（无 AI 快照记录）

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-07（该日共 299 只；全表 43 个日期 / 12565 行）
- Sector：Communication　Price：285.39

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | 3.7933 | 80 |
| Momentum_20D_Pct | 0.9980 | 52 |
| Momentum_60D_Pct | -14.1942 | 18 |
| Realized_Volatility_20D_Pct | 46.6428 | 70 |
| Volume_Ratio_20D | 0.7476 | 24 |
| ZScore_20D | 0.0267 | 40 |
| Beta_60D_SPY | 1.1568 | 75 |
| Stock_RS_20D_vs_SPY | 1.6692 | 52 |
| Quant_Score | 66.0000 | 76 |
| MA20 | 285.2800 | 87 |
| MA50 | 311.3500 | 88 |
| ATR_Pct | 3.9200 | 69 |
| KDJ_J | 76.1100 | 46 |

### 3. 交易明细（portfolio_50000_transactions.csv）

- 已启用侧车精确时刻（portfolio_50000_txn_time.csv）
- 该 ticker 无成交记录 → 退化为 同 Sector（Communication）
- N/A（无成交记录）

---

## 15. `AMZN`

### 1. AI 历史（ai_snapshot.csv）

- N/A（无 AI 快照记录）

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-07（该日共 299 只；全表 43 个日期 / 12565 行）
- Sector：Consumer Discretionary　Price：254.52

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | 0.1574 | 46 |
| Momentum_20D_Pct | -2.1867 | 30 |
| Momentum_60D_Pct | 1.0441 | 48 |
| Realized_Volatility_20D_Pct | 40.0185 | 64 |
| Volume_Ratio_20D | 0.7931 | 36 |
| ZScore_20D | -0.7410 | 21 |
| Beta_60D_SPY | 1.1630 | 75 |
| Stock_RS_20D_vs_SPY | -1.5155 | 30 |
| Quant_Score | 35.0000 | 50 |
| MA20 | 259.4100 | 84 |
| MA50 | 255.8000 | 83 |
| ATR_Pct | 3.7900 | 67 |
| KDJ_J | 74.8800 | 45 |

### 3. 交易明细（portfolio_50000_transactions.csv）

- 已启用侧车精确时刻（portfolio_50000_txn_time.csv）
- 该 ticker 无成交记录 → 退化为 同 Sector（Consumer Discretionary）
- N/A（无成交记录）

---

## 16. `META`

### 1. AI 历史（ai_snapshot.csv）

- N/A（无 AI 快照记录）

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-07（该日共 299 只；全表 43 个日期 / 12565 行）
- Sector：Communication　Price：625.70

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | -0.5183 | 40 |
| Momentum_20D_Pct | 3.4078 | 66 |
| Momentum_60D_Pct | -2.8989 | 38 |
| Realized_Volatility_20D_Pct | 47.8327 | 71 |
| Volume_Ratio_20D | 0.8721 | 51 |
| ZScore_20D | 0.2762 | 49 |
| Beta_60D_SPY | 1.3992 | 79 |
| Stock_RS_20D_vs_SPY | 4.0790 | 66 |
| Quant_Score | 76.0000 | 95 |
| MA20 | 620.6500 | 98 |
| MA50 | 661.6600 | 97 |
| ATR_Pct | 3.9000 | 69 |
| KDJ_J | 77.9000 | 48 |

### 3. 交易明细（portfolio_50000_transactions.csv）

- 已启用侧车精确时刻（portfolio_50000_txn_time.csv）
- 该 ticker 无成交记录 → 退化为 同 Sector（Communication）
- N/A（无成交记录）

---

## 17. `TSLA`

### 1. AI 历史（ai_snapshot.csv）

- N/A（无 AI 快照记录）

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-07（该日共 299 只；全表 43 个日期 / 12565 行）
- Sector：Consumer Discretionary　Price：410.65

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | 2.6625 | 72 |
| Momentum_20D_Pct | 19.4827 | 95 |
| Momentum_60D_Pct | 12.9525 | 80 |
| Realized_Volatility_20D_Pct | 63.7664 | 82 |
| Volume_Ratio_20D | 0.9051 | 57 |
| ZScore_20D | 1.0252 | 70 |
| Beta_60D_SPY | 2.1118 | 88 |
| Stock_RS_20D_vs_SPY | 20.1539 | 95 |
| Quant_Score | 53.0000 | 61 |
| MA20 | 390.3400 | 94 |
| MA50 | 382.2800 | 93 |
| ATR_Pct | 4.3800 | 73 |
| KDJ_J | 88.0300 | 66 |

### 3. 交易明细（portfolio_50000_transactions.csv）

- 已启用侧车精确时刻（portfolio_50000_txn_time.csv）
- 该 ticker 无成交记录 → 退化为 同 Sector（Consumer Discretionary）
- N/A（无成交记录）

---

## 18. `AVGO`

### 1. AI 历史（ai_snapshot.csv）

- N/A（无 AI 快照记录）

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-07（该日共 299 只；全表 43 个日期 / 12565 行）
- Sector：Technology　Price：317.18

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | 1.5496 | 63 |
| Momentum_20D_Pct | 8.7984 | 84 |
| Momentum_60D_Pct | -12.0971 | 23 |
| Realized_Volatility_20D_Pct | 80.5940 | 90 |
| Volume_Ratio_20D | 0.8729 | 51 |
| ZScore_20D | -0.4810 | 29 |
| Beta_60D_SPY | 2.1530 | 89 |
| Stock_RS_20D_vs_SPY | 9.4696 | 84 |
| Quant_Score | 20.0000 | 3 |
| MA20 | 328.8700 | 91 |
| MA50 | 337.4000 | 91 |
| ATR_Pct | 5.9500 | 86 |
| KDJ_J | 81.5100 | 56 |

### 3. 交易明细（portfolio_50000_transactions.csv）

- 已启用侧车精确时刻（portfolio_50000_txn_time.csv）
- 该 ticker 无成交记录 → 退化为 同 Sector（Technology）
- N/A（无成交记录）

---

## 19. `TSM`

### 1. AI 历史（ai_snapshot.csv）

- N/A（无 AI 快照记录）

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-07（该日共 299 只；全表 43 个日期 / 12565 行）
- Sector：N/A　Price：N/A
- 提示：该 ticker 在 2026-12-07 无因子快照

### 3. 交易明细（portfolio_50000_transactions.csv）

- 已启用侧车精确时刻（portfolio_50000_txn_time.csv）
- N/A（无成交记录）

---

## 20. `BRK-B`

### 1. AI 历史（ai_snapshot.csv）

- 记录数：1

| Rec_Date | Tag | Snapshot_Type | Final_Score | AI_Score |
|---|---|---|---|---|
| 2026-10-02 | Observation | scan | N/A | N/A |

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-07（该日共 299 只；全表 43 个日期 / 12565 行）
- Sector：Other　Price：581.95

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | 0.1997 | 47 |
| Momentum_20D_Pct | 1.6808 | 56 |
| Momentum_60D_Pct | 14.7830 | 83 |
| Realized_Volatility_20D_Pct | 13.3944 | 3 |
| Volume_Ratio_20D | 0.7688 | 31 |
| ZScore_20D | 0.4124 | 52 |
| Beta_60D_SPY | 0.0886 | 24 |
| Stock_RS_20D_vs_SPY | 2.3521 | 56 |
| Quant_Score | 66.0000 | 76 |
| MA20 | 579.3300 | 97 |
| MA50 | 548.9000 | 96 |
| ATR_Pct | 1.5200 | 1 |
| KDJ_J | 77.4300 | 47 |

### 3. 交易明细（portfolio_50000_transactions.csv）

- 已启用侧车精确时刻（portfolio_50000_txn_time.csv）
- 该 ticker 无成交记录 → 退化为 同 Sector（Other）
- 样本数：10（按日期倒序展示最近 10 笔）
- **历史同类交易汇总**：共 5 笔，胜率 60.0%，平均盈利 +$248.47，平均亏损 -$310.52，盈亏比 0.80

| 时间 | Ticker | 操作 | 价格 | 股数 | 金额 | 已实现盈亏 |
|---|---|---|---|---|---|---|
| 2026-10-22 11:30:00 | APA | 卖出 | 48.14 | 200 | 9628.00 | -324.00 |
| 2026-10-19 18:26:47 | APA | 买入 | 49.76 | 200 | 9952.00 | 0.00 |
| 2026-10-16 18:26:27 | ADSK | 卖出 | 237.81 | 43 | 10225.83 | 274.77 |
| 2026-10-14 18:27:00 | ISRG | 卖出 | 414.81 | 24 | 9955.44 | 233.76 |
| 2026-10-13 18:26:54 | ANET | 卖出 | 204.98 | 47 | 9634.06 | -297.04 |
| 2026-10-13 18:26:54 | KR | 卖出 | 60.68 | 168 | 10194.24 | 236.88 |
| 2026-10-07 21:44:58 | ADSK | 买入 | 231.42 | 43 | 9951.06 | 0.00 |
| 2026-10-07 21:44:58 | ANET | 买入 | 211.30 | 47 | 9931.10 | 0.00 |
| 2026-10-07 21:44:58 | ISRG | 买入 | 405.07 | 24 | 9721.68 | 0.00 |
| 2026-10-07 21:44:58 | KR | 买入 | 59.27 | 168 | 9957.36 | 0.00 |

---

## 21. `JPM`

### 1. AI 历史（ai_snapshot.csv）

- N/A（无 AI 快照记录）

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-07（该日共 299 只；全表 43 个日期 / 12565 行）
- Sector：Financials　Price：317.85

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | -1.5822 | 29 |
| Momentum_20D_Pct | -5.7776 | 18 |
| Momentum_60D_Pct | -10.1001 | 27 |
| Realized_Volatility_20D_Pct | 23.3666 | 26 |
| Volume_Ratio_20D | 0.9072 | 58 |
| ZScore_20D | -1.0027 | 16 |
| Beta_60D_SPY | 0.7277 | 65 |
| Stock_RS_20D_vs_SPY | -5.1063 | 18 |
| Quant_Score | 22.0000 | 6 |
| MA20 | 327.8900 | 90 |
| MA50 | 332.6500 | 90 |
| ATR_Pct | 2.3100 | 22 |
| KDJ_J | 59.3700 | 29 |

### 3. 交易明细（portfolio_50000_transactions.csv）

- 已启用侧车精确时刻（portfolio_50000_txn_time.csv）
- 该 ticker 无成交记录 → 退化为 同 Sector（Financials）
- N/A（无成交记录）

---

## 22. `V`

### 1. AI 历史（ai_snapshot.csv）

- N/A（无 AI 快照记录）

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-07（该日共 299 只；全表 43 个日期 / 12565 行）
- Sector：Financials　Price：430.97

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | 0.3282 | 48 |
| Momentum_20D_Pct | 1.9830 | 60 |
| Momentum_60D_Pct | 17.3634 | 87 |
| Realized_Volatility_20D_Pct | 21.5374 | 20 |
| Volume_Ratio_20D | 0.6760 | 12 |
| ZScore_20D | 1.1507 | 75 |
| Beta_60D_SPY | 0.3934 | 46 |
| Stock_RS_20D_vs_SPY | 2.6542 | 60 |
| Quant_Score | 75.0000 | 93 |
| MA20 | 421.5100 | 95 |
| MA50 | 404.7700 | 94 |
| ATR_Pct | 2.0000 | 12 |
| KDJ_J | 98.9800 | 86 |

### 3. 交易明细（portfolio_50000_transactions.csv）

- 已启用侧车精确时刻（portfolio_50000_txn_time.csv）
- 该 ticker 无成交记录 → 退化为 同 Sector（Financials）
- N/A（无成交记录）

---

## 23. `UNH`

### 1. AI 历史（ai_snapshot.csv）

- N/A（无 AI 快照记录）

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-07（该日共 299 只；全表 43 个日期 / 12565 行）
- Sector：Healthcare　Price：362.16

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | 3.0591 | 75 |
| Momentum_20D_Pct | -8.4807 | 11 |
| Momentum_60D_Pct | -6.7271 | 32 |
| Realized_Volatility_20D_Pct | 50.7322 | 73 |
| Volume_Ratio_20D | 0.7724 | 32 |
| ZScore_20D | -0.3327 | 34 |
| Beta_60D_SPY | 0.2157 | 34 |
| Stock_RS_20D_vs_SPY | -7.8095 | 11 |
| Quant_Score | 27.0000 | 26 |
| MA20 | 370.0000 | 93 |
| MA50 | 384.3400 | 93 |
| ATR_Pct | 3.6000 | 64 |
| KDJ_J | 105.2800 | 95 |

### 3. 交易明细（portfolio_50000_transactions.csv）

- 已启用侧车精确时刻（portfolio_50000_txn_time.csv）
- 该 ticker 无成交记录 → 退化为 同 Sector（Healthcare）
- N/A（无成交记录）

---

## 24. `XOM`

### 1. AI 历史（ai_snapshot.csv）

- N/A（无 AI 快照记录）

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-07（该日共 299 只；全表 43 个日期 / 12565 行）
- Sector：Energy　Price：162.30

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | 1.3235 | 60 |
| Momentum_20D_Pct | -1.8149 | 32 |
| Momentum_60D_Pct | -1.7733 | 41 |
| Realized_Volatility_20D_Pct | 22.0830 | 21 |
| Volume_Ratio_20D | 0.7593 | 28 |
| ZScore_20D | -0.2079 | 36 |
| Beta_60D_SPY | -0.1783 | 7 |
| Stock_RS_20D_vs_SPY | -1.1437 | 32 |
| Quant_Score | 76.0000 | 95 |
| MA20 | 162.9700 | 69 |
| MA50 | 168.9100 | 70 |
| ATR_Pct | 2.2300 | 20 |
| KDJ_J | 71.6100 | 40 |

### 3. 交易明细（portfolio_50000_transactions.csv）

- 已启用侧车精确时刻（portfolio_50000_txn_time.csv）
- 该 ticker 无成交记录 → 退化为 同 Sector（Energy）
- N/A（无成交记录）

---

说明：只读简报；缺失项统一 N/A。宏观环境在头部统一展示，不重复。
