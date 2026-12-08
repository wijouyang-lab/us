# Watchlist Brief — 24 只

> 生成：`scripts/ticker_brief.py --watchlist ... --md`　仓库：us　日期：latest

- 共 **24** 只票（DIS, CSCO, CVNA, IBM, NDAQ, OKE, ABNB, FOXA, AMGN, CSX, AAPL, MSFT, NVDA, GOOGL, AMZN, META, TSLA, AVGO, TSM, BRK-B, JPM, V, UNH, XOM）：**3** 只有 AI 快照记录，**9** 只有交易记录

## 宏观环境（结论化，仅打印一次）

- 恐惧贪婪指数：**31.74（恐惧）**　时间戳：2026-12-08T13:44:21+00:00
- FedWatch（会议 2026-12-09，目标区间 3.75%-4.00%）：加息 25bp **95.3%**
- 宏观指标：
  - 10Y国债：**5.00%**（前值 5.00%，2026-12-08，N/A）
  - 5Y国债：**4.84%**（前值 4.84%，2026-12-08，N/A）
  - 13周国债：**4.26%**（前值 4.23%，2026-12-08，N/A）
  - CPI：**指数 337.51**（前值 指数 336.94，2026-10-01，N/A）
  - 核心CPI：**指数 339.90**（前值 指数 338.90，2026-10-01，N/A）
  - 失业率：**4.00%**（前值 4.10%，2026-11-01，N/A）
- 美联储讲话：最近一次 **N/A**（12-08 07:36，Quartz）：Federal Reserve is poised to hike rates again as inflation worsens - Quartz　立场：**N/A**

---

## 1. `DIS`

### 1. AI 历史（ai_snapshot.csv）

- N/A（无 AI 快照记录）

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-08（该日共 299 只；全表 44 个日期 / 12864 行）
- Sector：Communication　Price：132.94

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | 3.3828 | 87 |
| Momentum_20D_Pct | 13.8672 | 97 |
| Momentum_60D_Pct | 24.7677 | 96 |
| Realized_Volatility_20D_Pct | 26.6645 | 38 |
| Volume_Ratio_20D | 0.8782 | 36 |
| ZScore_20D | 1.9886 | 96 |
| Beta_60D_SPY | 0.3969 | 47 |
| Stock_RS_20D_vs_SPY | 15.7916 | 97 |
| Quant_Score | 83.0000 | 100 |
| MA20 | 123.5400 | 60 |
| MA50 | 115.1100 | 57 |
| ATR_Pct | 2.1800 | 17 |
| KDJ_J | 99.7700 | 96 |

### 3. 交易明细（portfolio_50000_transactions.csv）

- 已启用侧车精确时刻（portfolio_50000_txn_time.csv）
- 该 ticker 无成交记录 → 退化为 同 Sector（Communication）
- N/A（无成交记录）

---

## 2. `CSCO`

### 1. AI 历史（ai_snapshot.csv）

- 记录数：1

| Rec_Date | Tag | Snapshot_Type | Final_Score | AI_Score |
|---|---|---|---|---|
| 2026-12-08 | Core_Dragon | scan | N/A | N/A |

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-08（该日共 299 只；全表 44 个日期 / 12864 行）
- Sector：Other　Price：110.64

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | 12.7484 | 99 |
| Momentum_20D_Pct | 17.8903 | 97 |
| Momentum_60D_Pct | -1.3288 | 45 |
| Realized_Volatility_20D_Pct | 54.7156 | 78 |
| Volume_Ratio_20D | 1.0628 | 68 |
| ZScore_20D | 2.5819 | 99 |
| Beta_60D_SPY | 1.4881 | 80 |
| Stock_RS_20D_vs_SPY | 19.8147 | 97 |
| Quant_Score | 79.0000 | 99 |
| MA20 | 98.9900 | 51 |
| MA50 | 104.7900 | 52 |
| ATR_Pct | 3.6900 | 63 |
| KDJ_J | 99.1300 | 95 |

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

## 3. `CVNA`

### 1. AI 历史（ai_snapshot.csv）

- N/A（无 AI 快照记录）

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-08（该日共 299 只；全表 44 个日期 / 12864 行）
- Sector：Other　Price：74.48

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | 4.9162 | 94 |
| Momentum_20D_Pct | 1.2369 | 57 |
| Momentum_60D_Pct | 7.6923 | 73 |
| Realized_Volatility_20D_Pct | 53.6090 | 76 |
| Volume_Ratio_20D | 0.9753 | 54 |
| ZScore_20D | 1.2104 | 83 |
| Beta_60D_SPY | 1.5083 | 81 |
| Stock_RS_20D_vs_SPY | 3.1613 | 57 |
| Quant_Score | 79.0000 | 99 |
| MA20 | 70.9400 | 34 |
| MA50 | 66.3900 | 31 |
| ATR_Pct | 4.7300 | 77 |
| KDJ_J | 106.4700 | 99 |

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

## 4. `IBM`

### 1. AI 历史（ai_snapshot.csv）

- N/A（无 AI 快照记录）

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-08（该日共 299 只；全表 44 个日期 / 12864 行）
- Sector：Other　Price：268.08

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | 9.3133 | 98 |
| Momentum_20D_Pct | 9.4204 | 92 |
| Momentum_60D_Pct | 10.1895 | 78 |
| Realized_Volatility_20D_Pct | 44.5276 | 69 |
| Volume_Ratio_20D | 1.1681 | 79 |
| ZScore_20D | 1.8802 | 95 |
| Beta_60D_SPY | 0.6276 | 61 |
| Stock_RS_20D_vs_SPY | 11.3448 | 92 |
| Quant_Score | 78.0000 | 98 |
| MA20 | 244.9500 | 83 |
| MA50 | 240.6900 | 82 |
| ATR_Pct | 3.2800 | 53 |
| KDJ_J | 86.2700 | 81 |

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

## 5. `NDAQ`

### 1. AI 历史（ai_snapshot.csv）

- N/A（无 AI 快照记录）

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-08（该日共 299 只；全表 44 个日期 / 12864 行）
- Sector：Other　Price：112.36

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | 2.7245 | 84 |
| Momentum_20D_Pct | 4.8917 | 83 |
| Momentum_60D_Pct | 23.2153 | 94 |
| Realized_Volatility_20D_Pct | 21.6634 | 20 |
| Volume_Ratio_20D | 0.9346 | 46 |
| ZScore_20D | 1.5776 | 90 |
| Beta_60D_SPY | 0.4615 | 52 |
| Stock_RS_20D_vs_SPY | 6.8161 | 83 |
| Quant_Score | 78.0000 | 98 |
| MA20 | 108.4100 | 54 |
| MA50 | 102.2400 | 51 |
| ATR_Pct | 2.2100 | 18 |
| KDJ_J | 89.7700 | 85 |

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

## 6. `OKE`

### 1. AI 历史（ai_snapshot.csv）

- N/A（无 AI 快照记录）

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-08（该日共 299 只；全表 44 个日期 / 12864 行）
- Sector：Other　Price：92.00

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | 4.6644 | 93 |
| Momentum_20D_Pct | 7.9939 | 90 |
| Momentum_60D_Pct | -4.7816 | 40 |
| Realized_Volatility_20D_Pct | 21.7098 | 21 |
| Volume_Ratio_20D | 1.1554 | 78 |
| ZScore_20D | 1.8339 | 95 |
| Beta_60D_SPY | 0.1316 | 28 |
| Stock_RS_20D_vs_SPY | 9.9183 | 90 |
| Quant_Score | 78.0000 | 98 |
| MA20 | 88.1000 | 45 |
| MA50 | 89.9500 | 45 |
| ATR_Pct | 2.4200 | 26 |
| KDJ_J | 99.8600 | 96 |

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

## 7. `ABNB`

### 1. AI 历史（ai_snapshot.csv）

- N/A（无 AI 快照记录）

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-08（该日共 299 只；全表 44 个日期 / 12864 行）
- Sector：Other　Price：184.18

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | 3.4080 | 88 |
| Momentum_20D_Pct | -3.0581 | 30 |
| Momentum_60D_Pct | 8.2202 | 75 |
| Realized_Volatility_20D_Pct | 34.7025 | 55 |
| Volume_Ratio_20D | 0.7768 | 18 |
| ZScore_20D | 0.5799 | 70 |
| Beta_60D_SPY | 0.6887 | 63 |
| Stock_RS_20D_vs_SPY | -1.1337 | 30 |
| Quant_Score | 77.0000 | 97 |
| MA20 | 180.4600 | 73 |
| MA50 | 172.9800 | 71 |
| ATR_Pct | 3.3200 | 55 |
| KDJ_J | 96.7200 | 93 |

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

- 快照日期：2026-12-08（该日共 299 只；全表 44 个日期 / 12864 行）
- Sector：Other　Price：69.80

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | 4.4441 | 93 |
| Momentum_20D_Pct | 4.7419 | 82 |
| Momentum_60D_Pct | 5.8538 | 66 |
| Realized_Volatility_20D_Pct | 31.0959 | 48 |
| Volume_Ratio_20D | 0.4729 | 0 |
| ZScore_20D | 2.0233 | 96 |
| Beta_60D_SPY | 0.4519 | 50 |
| Stock_RS_20D_vs_SPY | 6.6663 | 82 |
| Quant_Score | 77.0000 | 97 |
| MA20 | 66.5800 | 30 |
| MA50 | 65.2200 | 30 |
| ATR_Pct | 3.2700 | 52 |
| KDJ_J | 95.7600 | 91 |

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

## 9. `AMGN`

### 1. AI 历史（ai_snapshot.csv）

- N/A（无 AI 快照记录）

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-08（该日共 299 只；全表 44 个日期 / 12864 行）
- Sector：Healthcare　Price：481.26

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | 3.1596 | 85 |
| Momentum_20D_Pct | 4.5263 | 81 |
| Momentum_60D_Pct | 27.5368 | 98 |
| Realized_Volatility_20D_Pct | 31.2771 | 49 |
| Volume_Ratio_20D | 0.9477 | 48 |
| ZScore_20D | 1.3150 | 84 |
| Beta_60D_SPY | 0.4864 | 53 |
| Stock_RS_20D_vs_SPY | 6.4507 | 81 |
| Quant_Score | 76.0000 | 96 |
| MA20 | 464.7900 | 96 |
| MA50 | 446.3900 | 96 |
| ATR_Pct | 2.6000 | 34 |
| KDJ_J | 92.8700 | 89 |

### 3. 交易明细（portfolio_50000_transactions.csv）

- 已启用侧车精确时刻（portfolio_50000_txn_time.csv）
- 该 ticker 无成交记录 → 退化为 同 Sector（Healthcare）
- N/A（无成交记录）

---

## 10. `CSX`

### 1. AI 历史（ai_snapshot.csv）

- 记录数：2

| Rec_Date | Tag | Snapshot_Type | Final_Score | AI_Score |
|---|---|---|---|---|
| 2026-09-28 | Observation | scan | N/A | N/A |
| N/A | N/A | legacy | N/A | N/A |

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-08（该日共 299 只；全表 44 个日期 / 12864 行）
- Sector：Other　Price：51.68

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | 0.8194 | 64 |
| Momentum_20D_Pct | 5.2117 | 84 |
| Momentum_60D_Pct | 5.5771 | 64 |
| Realized_Volatility_20D_Pct | 22.3570 | 23 |
| Volume_Ratio_20D | 0.7294 | 13 |
| ZScore_20D | 0.4325 | 66 |
| Beta_60D_SPY | 0.3798 | 45 |
| Stock_RS_20D_vs_SPY | 7.1361 | 84 |
| Quant_Score | 76.0000 | 96 |
| MA20 | 51.3300 | 23 |
| MA50 | 49.9800 | 21 |
| ATR_Pct | 2.1200 | 14 |
| KDJ_J | 75.6500 | 68 |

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

- 快照日期：2026-12-08（该日共 299 只；全表 44 个日期 / 12864 行）
- Sector：Technology　Price：349.46

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | -1.2825 | 41 |
| Momentum_20D_Pct | 2.0709 | 65 |
| Momentum_60D_Pct | 5.1735 | 63 |
| Realized_Volatility_20D_Pct | 19.0079 | 14 |
| Volume_Ratio_20D | 0.7062 | 10 |
| ZScore_20D | -0.3882 | 42 |
| Beta_60D_SPY | 0.4710 | 52 |
| Stock_RS_20D_vs_SPY | 3.9953 | 65 |
| Quant_Score | 59.0000 | 70 |
| MA20 | 351.5200 | 93 |
| MA50 | 344.8700 | 92 |
| ATR_Pct | 2.1400 | 15 |
| KDJ_J | 19.2300 | 14 |

### 3. 交易明细（portfolio_50000_transactions.csv）

- 已启用侧车精确时刻（portfolio_50000_txn_time.csv）
- 该 ticker 无成交记录 → 退化为 同 Sector（Technology）
- N/A（无成交记录）

---

## 12. `MSFT`

### 1. AI 历史（ai_snapshot.csv）

- N/A（无 AI 快照记录）

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-08（该日共 299 只；全表 44 个日期 / 12864 行）
- Sector：Technology　Price：458.57

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | -5.8764 | 9 |
| Momentum_20D_Pct | -13.5768 | 4 |
| Momentum_60D_Pct | -7.4774 | 34 |
| Realized_Volatility_20D_Pct | 27.9489 | 41 |
| Volume_Ratio_20D | 0.8023 | 23 |
| ZScore_20D | -1.7323 | 7 |
| Beta_60D_SPY | 0.8380 | 69 |
| Stock_RS_20D_vs_SPY | -11.6524 | 4 |
| Quant_Score | 71.0000 | 90 |
| MA20 | 497.4000 | 97 |
| MA50 | 515.5900 | 96 |
| ATR_Pct | 3.3300 | 55 |
| KDJ_J | 13.5200 | 11 |

### 3. 交易明细（portfolio_50000_transactions.csv）

- 已启用侧车精确时刻（portfolio_50000_txn_time.csv）
- 该 ticker 无成交记录 → 退化为 同 Sector（Technology）
- N/A（无成交记录）

---

## 13. `NVDA`

### 1. AI 历史（ai_snapshot.csv）

- N/A（无 AI 快照记录）

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-08（该日共 299 只；全表 44 个日期 / 12864 行）
- Sector：Technology　Price：130.87

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | -14.2117 | 0 |
| Momentum_20D_Pct | -29.8811 | 0 |
| Momentum_60D_Pct | -40.0476 | 2 |
| Realized_Volatility_20D_Pct | 137.4865 | 99 |
| Volume_Ratio_20D | 0.8626 | 32 |
| ZScore_20D | -1.8966 | 4 |
| Beta_60D_SPY | 3.1220 | 95 |
| Stock_RS_20D_vs_SPY | -27.9567 | 0 |
| Quant_Score | 12.0000 | 0 |
| MA20 | 154.2900 | 68 |
| MA50 | 192.8300 | 74 |
| ATR_Pct | 8.8700 | 95 |
| KDJ_J | 7.6300 | 8 |

### 3. 交易明细（portfolio_50000_transactions.csv）

- 已启用侧车精确时刻（portfolio_50000_txn_time.csv）
- 该 ticker 无成交记录 → 退化为 同 Sector（Technology）
- N/A（无成交记录）

---

## 14. `GOOGL`

### 1. AI 历史（ai_snapshot.csv）

- N/A（无 AI 快照记录）

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-08（该日共 299 只；全表 44 个日期 / 12864 行）
- Sector：Communication　Price：287.75

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | -2.5105 | 30 |
| Momentum_20D_Pct | 1.0429 | 56 |
| Momentum_60D_Pct | -14.9926 | 19 |
| Realized_Volatility_20D_Pct | 46.6519 | 70 |
| Volume_Ratio_20D | 0.6880 | 9 |
| ZScore_20D | 0.2638 | 62 |
| Beta_60D_SPY | 1.1292 | 74 |
| Stock_RS_20D_vs_SPY | 2.9673 | 56 |
| Quant_Score | 61.0000 | 74 |
| MA20 | 285.4300 | 87 |
| MA50 | 310.2300 | 88 |
| ATR_Pct | 3.7600 | 64 |
| KDJ_J | 71.0200 | 61 |

### 3. 交易明细（portfolio_50000_transactions.csv）

- 已启用侧车精确时刻（portfolio_50000_txn_time.csv）
- 该 ticker 无成交记录 → 退化为 同 Sector（Communication）
- N/A（无成交记录）

---

## 15. `AMZN`

### 1. AI 历史（ai_snapshot.csv）

- N/A（无 AI 快照记录）

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-08（该日共 299 只；全表 44 个日期 / 12864 行）
- Sector：Consumer Discretionary　Price：255.26

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | -1.3450 | 40 |
| Momentum_20D_Pct | -1.5580 | 37 |
| Momentum_60D_Pct | -0.5919 | 48 |
| Realized_Volatility_20D_Pct | 40.0259 | 65 |
| Volume_Ratio_20D | 0.6683 | 7 |
| ZScore_20D | -0.5864 | 36 |
| Beta_60D_SPY | 1.1434 | 75 |
| Stock_RS_20D_vs_SPY | 0.3664 | 37 |
| Quant_Score | 64.0000 | 80 |
| MA20 | 259.2100 | 85 |
| MA50 | 255.9100 | 84 |
| ATR_Pct | 3.6100 | 62 |
| KDJ_J | 70.8000 | 61 |

### 3. 交易明细（portfolio_50000_transactions.csv）

- 已启用侧车精确时刻（portfolio_50000_txn_time.csv）
- 该 ticker 无成交记录 → 退化为 同 Sector（Consumer Discretionary）
- N/A（无成交记录）

---

## 16. `META`

### 1. AI 历史（ai_snapshot.csv）

- N/A（无 AI 快照记录）

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-08（该日共 299 只；全表 44 个日期 / 12864 行）
- Sector：Communication　Price：650.60

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | 2.7042 | 83 |
| Momentum_20D_Pct | 6.6295 | 87 |
| Momentum_60D_Pct | 0.3966 | 52 |
| Realized_Volatility_20D_Pct | 49.6448 | 72 |
| Volume_Ratio_20D | 1.0633 | 68 |
| ZScore_20D | 1.3745 | 86 |
| Beta_60D_SPY | 1.3593 | 79 |
| Stock_RS_20D_vs_SPY | 8.5539 | 87 |
| Quant_Score | 76.0000 | 96 |
| MA20 | 622.6700 | 98 |
| MA50 | 659.6400 | 98 |
| ATR_Pct | 3.8500 | 66 |
| KDJ_J | 89.6100 | 84 |

### 3. 交易明细（portfolio_50000_transactions.csv）

- 已启用侧车精确时刻（portfolio_50000_txn_time.csv）
- 该 ticker 无成交记录 → 退化为 同 Sector（Communication）
- N/A（无成交记录）

---

## 17. `TSLA`

### 1. AI 历史（ai_snapshot.csv）

- N/A（无 AI 快照记录）

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-08（该日共 299 只；全表 44 个日期 / 12864 行）
- Sector：Consumer Discretionary　Price：368.12

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | -11.0241 | 1 |
| Momentum_20D_Pct | 2.7637 | 70 |
| Momentum_60D_Pct | 0.7334 | 54 |
| Realized_Volatility_20D_Pct | 74.0650 | 88 |
| Volume_Ratio_20D | 2.2936 | 100 |
| ZScore_20D | -1.0459 | 22 |
| Beta_60D_SPY | 2.2051 | 90 |
| Stock_RS_20D_vs_SPY | 4.6881 | 70 |
| Quant_Score | 28.0000 | 39 |
| MA20 | 390.8400 | 95 |
| MA50 | 382.2000 | 93 |
| ATR_Pct | 5.5600 | 84 |
| KDJ_J | 32.3400 | 20 |

### 3. 交易明细（portfolio_50000_transactions.csv）

- 已启用侧车精确时刻（portfolio_50000_txn_time.csv）
- 该 ticker 无成交记录 → 退化为 同 Sector（Consumer Discretionary）
- N/A（无成交记录）

---

## 18. `AVGO`

### 1. AI 历史（ai_snapshot.csv）

- N/A（无 AI 快照记录）

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-08（该日共 299 只；全表 44 个日期 / 12864 行）
- Sector：Technology　Price：310.22

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | -4.3417 | 15 |
| Momentum_20D_Pct | 5.6284 | 85 |
| Momentum_60D_Pct | -14.3015 | 22 |
| Realized_Volatility_20D_Pct | 81.1722 | 90 |
| Volume_Ratio_20D | 0.7239 | 12 |
| ZScore_20D | -0.9280 | 26 |
| Beta_60D_SPY | 2.1683 | 89 |
| Stock_RS_20D_vs_SPY | 7.5528 | 85 |
| Quant_Score | 20.0000 | 3 |
| MA20 | 329.7000 | 91 |
| MA50 | 336.5500 | 91 |
| ATR_Pct | 6.0300 | 87 |
| KDJ_J | 62.2400 | 49 |

### 3. 交易明细（portfolio_50000_transactions.csv）

- 已启用侧车精确时刻（portfolio_50000_txn_time.csv）
- 该 ticker 无成交记录 → 退化为 同 Sector（Technology）
- N/A（无成交记录）

---

## 19. `TSM`

### 1. AI 历史（ai_snapshot.csv）

- N/A（无 AI 快照记录）

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-08（该日共 299 只；全表 44 个日期 / 12864 行）
- Sector：N/A　Price：N/A
- 提示：该 ticker 在 2026-12-08 无因子快照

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

- 快照日期：2026-12-08（该日共 299 只；全表 44 个日期 / 12864 行）
- Sector：Other　Price：576.28

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | 0.3762 | 60 |
| Momentum_20D_Pct | 0.9441 | 54 |
| Momentum_60D_Pct | 12.9142 | 82 |
| Realized_Volatility_20D_Pct | 13.8736 | 4 |
| Volume_Ratio_20D | 0.7241 | 12 |
| ZScore_20D | -0.4136 | 40 |
| Beta_60D_SPY | 0.0953 | 24 |
| Stock_RS_20D_vs_SPY | 2.8685 | 54 |
| Quant_Score | 25.0000 | 17 |
| MA20 | 579.6000 | 98 |
| MA50 | 550.3100 | 97 |
| ATR_Pct | 1.5900 | 2 |
| KDJ_J | 59.9200 | 44 |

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

- 快照日期：2026-12-08（该日共 299 只；全表 44 个日期 / 12864 行）
- Sector：Financials　Price：314.78

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | -2.3363 | 32 |
| Momentum_20D_Pct | -5.8926 | 20 |
| Momentum_60D_Pct | -11.6357 | 27 |
| Realized_Volatility_20D_Pct | 23.4088 | 27 |
| Volume_Ratio_20D | 0.8001 | 22 |
| ZScore_20D | -1.1856 | 19 |
| Beta_60D_SPY | 0.7265 | 65 |
| Stock_RS_20D_vs_SPY | -3.9681 | 20 |
| Quant_Score | 22.0000 | 13 |
| MA20 | 326.9000 | 90 |
| MA50 | 332.0900 | 91 |
| ATR_Pct | 2.2700 | 21 |
| KDJ_J | 37.1000 | 25 |

### 3. 交易明细（portfolio_50000_transactions.csv）

- 已启用侧车精确时刻（portfolio_50000_txn_time.csv）
- 该 ticker 无成交记录 → 退化为 同 Sector（Financials）
- N/A（无成交记录）

---

## 22. `V`

### 1. AI 历史（ai_snapshot.csv）

- N/A（无 AI 快照记录）

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-08（该日共 299 只；全表 44 个日期 / 12864 行）
- Sector：Financials　Price：433.56

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | 1.1219 | 67 |
| Momentum_20D_Pct | 2.5813 | 68 |
| Momentum_60D_Pct | 17.0360 | 90 |
| Realized_Volatility_20D_Pct | 21.6045 | 20 |
| Volume_Ratio_20D | 0.5968 | 3 |
| ZScore_20D | 1.3598 | 85 |
| Beta_60D_SPY | 0.3850 | 46 |
| Stock_RS_20D_vs_SPY | 4.5057 | 68 |
| Quant_Score | 32.0000 | 55 |
| MA20 | 422.0600 | 95 |
| MA50 | 406.1000 | 95 |
| ATR_Pct | 1.9700 | 10 |
| KDJ_J | 94.9500 | 91 |

### 3. 交易明细（portfolio_50000_transactions.csv）

- 已启用侧车精确时刻（portfolio_50000_txn_time.csv）
- 该 ticker 无成交记录 → 退化为 同 Sector（Financials）
- N/A（无成交记录）

---

## 23. `UNH`

### 1. AI 历史（ai_snapshot.csv）

- N/A（无 AI 快照记录）

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-08（该日共 299 只；全表 44 个日期 / 12864 行）
- Sector：Healthcare　Price：358.60

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | 0.9771 | 65 |
| Momentum_20D_Pct | -9.0194 | 12 |
| Momentum_60D_Pct | -5.4050 | 39 |
| Realized_Volatility_20D_Pct | 50.7757 | 74 |
| Volume_Ratio_20D | 0.6482 | 5 |
| ZScore_20D | -0.4057 | 40 |
| Beta_60D_SPY | 0.2456 | 35 |
| Stock_RS_20D_vs_SPY | -7.0950 | 12 |
| Quant_Score | 27.0000 | 36 |
| MA20 | 368.2200 | 94 |
| MA50 | 383.9800 | 93 |
| ATR_Pct | 3.5200 | 60 |
| KDJ_J | 92.3300 | 88 |

### 3. 交易明细（portfolio_50000_transactions.csv）

- 已启用侧车精确时刻（portfolio_50000_txn_time.csv）
- 该 ticker 无成交记录 → 退化为 同 Sector（Healthcare）
- N/A（无成交记录）

---

## 24. `XOM`

### 1. AI 历史（ai_snapshot.csv）

- N/A（无 AI 快照记录）

### 2. 因子位置（quant_factor_snapshot.csv）

- 快照日期：2026-12-08（该日共 299 只；全表 44 个日期 / 12864 行）
- Sector：Energy　Price：162.15

| 因子 | 值 | 当日百分位 |
|---|---|---|
| Momentum_5D_Pct | 0.4025 | 60 |
| Momentum_20D_Pct | -2.2427 | 34 |
| Momentum_60D_Pct | -2.3134 | 43 |
| Realized_Volatility_20D_Pct | 22.0253 | 22 |
| Volume_Ratio_20D | 0.6794 | 8 |
| ZScore_20D | -0.2095 | 47 |
| Beta_60D_SPY | -0.1823 | 7 |
| Stock_RS_20D_vs_SPY | -0.3183 | 34 |
| Quant_Score | 27.0000 | 36 |
| MA20 | 162.7900 | 68 |
| MA50 | 168.9500 | 70 |
| ATR_Pct | 2.2000 | 18 |
| KDJ_J | 70.0000 | 59 |

### 3. 交易明细（portfolio_50000_transactions.csv）

- 已启用侧车精确时刻（portfolio_50000_txn_time.csv）
- 该 ticker 无成交记录 → 退化为 同 Sector（Energy）
- N/A（无成交记录）

---

说明：只读简报；缺失项统一 N/A。宏观环境在头部统一展示，不重复。
