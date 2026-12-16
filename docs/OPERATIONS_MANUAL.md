# 美股量化模拟交易系统 · 策略与运维总手册 (`US-50000-001`)

- **在线看板**：https://wijouyang-lab.github.io/us/
- **策略实验室（18 策略实时赛马）**：https://wijouyang-lab.github.io/us/strategy_lab.html
- **当前活跃主策略**：`X15_APEX`（`1.0x` 零杠杆，全现金模拟盘 `US-50000-001` + 物理隔离 Alpaca Paper 券商模拟盘）
- **生产红线**：见仓库根目录 [GEMINI.md](../GEMINI.md)（只跑模拟盘、零 `sklearn`、零付费数据、`deepseek-flash` 锁定、绝不 `git push --force`、绝不建 `evolve.yml`）

---

## 1. 系统总架构图

```mermaid
flowchart TD
    A["数据源 (免费 $0)<br/>Yahoo Finance OHLCV<br/>S&P 500 + 宏观/避险 ETF + ^VIX + ^IRX + IBIT"] --> B["quant_factor_price.py<br/>写入 quant_factor_price_history.csv"]
    B --> C["策略大脑<br/>x15_engine.py (X15_APEX 主策略)<br/>+ 5因子温度计 & 隐含相关性遥测"]
    B --> D["18 策略影子实验室<br/>shadow_race.py<br/>X16_THERM / X16_THERM_IBIT5 / X15_LEV14..."]
    C --> E["CSV 理论模拟账本<br/>mom_stop12_5.py (US-50000-001)<br/>次日开盘价 T+1 成交"]
    E --> F["统一券商执行与 4 道防黑天鹅护栏<br/>broker_executor.py (100% 券商无关)"]
    F --> G1["Alpaca Paper 适配器<br/>brokers/alpaca_paper.py<br/>PK 密钥 + paper-api 硬锁"]
    F --> G2["IBKR Paper 适配器<br/>brokers/ibkr_paper.py<br/>DU 账号 + 127.0.0.1 硬锁"]
    E --> H["对账审计引擎<br/>scripts/reconcile_audit.py<br/>滑点 / 净值差 / 历史双曲线"]
    G1 --> H
    H --> I["GitHub Pages 前端看板<br/>index.html + strategy_lab.html"]
    D --> I
```

---

## 2. 每日自动运行时间表（美东 ET / 北京时间）

> **触发原则（方案 B · 全部业务工作流外部单源调度）**：所有业务工作流（`scan.yml`、`alpaca-paper.yml`、`review.yml`、`dashboard-data.yml`、`paper-trading.yml`、`watchlist-brief.yml`、`market-ai-commentary.yml`、`skill-weekly.yml`）均已移除 GitHub 原生 `schedule:`，统一由外部调度器按 **`America/New_York`（美东时区，自动适配冬/夏令时）** 通过 `workflow_dispatch` 精准触发；仓库仅保留 `scan-watchdog.yml` 与 `paper-observation-watchdog.yml` 两个轻量化看门狗防外部调度器失灵。

| 工作流 | 外部触发时间（`America/New_York` 周一至周五） | POST Body (`workflow_dispatch`) | 核心职责 |
|---|---|---|---|
| `scan.yml` | 美东 `09:00`（开盘前 30 分钟） | `{"ref":"main"}` | 更新日线历史 -> `mom_stop12_5.py --mode scan` 生成下个交易日开盘挂单（并级联 `news-fetch.yml` 与看板刷新） |
| `alpaca-paper.yml` | 美东 `09:40`（开盘后 10 分钟） | `{"ref":"main","inputs":{"mode":"execute"}}` | 执行 Kill Switch 4 项熔断 + 避开前 5 分钟高滑点 + 限价下单 + 个股宽止损自动同步 |
| `alpaca-paper.yml` | 美东 `16:15`（收盘后 15 分钟） | `{"ref":"main","inputs":{"mode":"sync_only"}}` | 只读同步 Alpaca 真实持仓、净值、`reconcile_audit.py` 与 `execution_audit.py` |
| `review.yml` | 美东 `16:30`（收盘后 30 分钟） | `{"ref":"main"}` | 更新收盘价 -> CSV 账本 `execute`/`mark`/`scan`/`dashboard` -> 19 策略 `shadow_race.py` -> 双账本对账落盘 |
| `dashboard-data.yml` | 盘中 `09:45–16:00`（按需每 15–30 分钟或早/中/尾盘） | `{"ref":"main"}` | 刷新首页全球行情、K 线、宏观指标与美联储净流动性只读曲线 |

---

## 3. 核心主策略 `X15_APEX` 速查

1. **牛熊双轨开关（`±1.5%` 滞后带防反复打脸）**：
   - `SPY` 跌破 `SMA200 × 0.985` 且连续 3 个交易日确认 → 进入 **`BEAR_DEFENSIVE`**（清空个股，全仓转入趋势过线的宏观避险 ETF：`GLD / SLV / DBC / UUP`，非加息期叠加 `TLT / IEF / TIP`，否则泊入 `SHY` 短债）。
   - `SPY` 站回 `SMA200 × 1.015` → 切回 **`BULL`**（`COMP_PEAD` 14 只质量动量龙头 + `CTA_MinVar` 宏观趋势动态切线配比 `25%–55%`）。
2. **加息禁债开关**：`^IRX > 3.5%` 且 `TLT < SMA150` 时自动禁止买入中长债（`TLT/IEF`），防 2022 式股债双杀。
3. **信用利差预警 & VIX 闲置现金回收**：
   - `SPY < SMA50` 且 `LQD/IEF` 63 日跌破 `-1.5%` → 自动增配宏观避险 `+25%`；
   - 非加息且 `VIX < 19.5` 时，宏观端闲置 `SHY` 自动回收 `80%` 到低波高质蓝筹 `BAB_MV`。
4. **风控与调仓纪律**：
   - 单股上限 `10%`、单 GICS 行业上限 `25%`、总仓位上限 `98%`（`1.0x` 零杠杆，留 `2%` 现金缓冲）；
   - 月末收盘调仓 + `2%` 换手死区（避免微小权重变化频繁交手续费）；
   - 每日盘后检查个股波动率自适应移动止损（牛市 `14%–28%`、熊市 `10%–20%`），止损后触发 `20` 个交易日冷静期；券商端同时挂 **`-15%` GTC 硬止损** 防盘中闪崩（宏观/避险 ETF 豁免）。

---

## 4. 策略实验室（18 策略）与晋升主策略的 5 条硬门槛

目前首页与 [strategy_lab.html](https://wijouyang-lab.github.io/us/strategy_lab.html) 每天因果追踪 **18 条策略**，重点观察两位影子挑战者：
- **`X16_THERM`**：在 `X15_APEX` 上叠加 R82 五因子牛熊温度计 + R85 Pollet-Wilson 隐含相关性危机门（`>0.45` 增配宏观避险），20 年全折磨夏普 **`1.270`**、双十年全胜（`1.29/1.27`）、2026 YTD 暂列 1.0x 第 1 名。
- **`X16_THERM_IBIT5`**：在 `X16_THERM` 上叠加 **`5% IBIT` 趋势卫星**（`IBIT > SMA100 & r63 > 0` 才买，否则 0%），12 年正交相关性仅 `r = 0.085`、夏普 **`1.358`**（12/12 参数高原全胜）。

**何时才允许把影子策略晋升为主策略？（必须同时满足 5 条，杜绝追高换策略）**：
1. **实盘影子观察期 ≥ 90 个自然日**（至少经历 3 个完整月末调仓周期）；
2. **同期实盘影子夏普与最大回撤均优于 `X15_APEX`**（或收益高出 `> 1.5%` 且最大回撤不劣化超过 `0.5%`）；
3. **无新增脆弱外部依赖**（100% 现有免费数据源、零 `sklearn`）；
4. **单测全绿且保留 `X15_APEX` 在策略实验室继续对照**；
5. **切换时只在月末调仓窗口执行**，不打断月中持仓周期。

---

## 5. 双账本对账审计与 IBKR Paper 切换

- **一键运行对账健康审计**：
  ```powershell
  python scripts/reconcile_audit.py --summary
  ```
  自动核对 CSV 理论账本与券商真实模拟盘的**净值差（美元/%）、持仓标的对齐度、逐只成交滑点（bps）**，并更新 `dashboard/data/reconcile_audit.json` 与首页双曲线数据源 `dashboard/data/broker_paper_history.json`。
- **未来实盘前 3 条放行门控**（`reconcile_audit.json` 自动计算）：
  1. 连续双账本追踪 `≥ 20` 个交易日；
  2. 历史最大净值偏差 `≤ 1.0%`；
  3. 平均成交滑点 `≤ 30 bps`。
- **切换到 IBKR Paper（零改动策略与护栏）**：详见 [docs/IBKR_MIGRATION_CHECKLIST.md](./IBKR_MIGRATION_CHECKLIST.md)。
- **可选手机事件推送（零依赖，仅关键事件触发）**：在 GitHub Repo → `Settings → Secrets and variables → Actions` 中任选填以下密钥之一即可自动开启（不填则静默跳过，绝不影响运行）：
  - Telegram：`NOTIFY_TELEGRAM_BOT_TOKEN` + `NOTIFY_TELEGRAM_CHAT_ID`
  - 飞书机器人：`NOTIFY_FEISHU_WEBHOOK` / 钉钉机器人：`NOTIFY_DINGTALK_WEBHOOK` / Discord：`NOTIFY_DISCORD_WEBHOOK` / iOS Bark：`NOTIFY_BARK_URL`

---

## 6. 常见故障 30 秒排错速查表

| 现象 | 原因 | 解决方法 |
|---|---|---|
| 本地 `git push` 或 `gh` 报连接重置/超时 | 本机直连 GitHub 间歇阻断 | 走本机代理：`git -c http.proxy=http://127.0.0.1:57777 -c https.proxy=http://127.0.0.1:57777 -c http.curloptresolve= push origin main` |
| 本地 `pytest` 报 Windows 临时目录 `PermissionError` | 系统 `%TEMP%` 权限受限 | 加上仓库内临时目录参数：`pytest --basetemp=.pytest_tmp/run tests/ -q` |
| `alpaca-paper.yml` 报 `SAFETY_BLOCK` | 误填了实盘密钥（`AK...`）或非 `DU` 账号 | 物理安全锁生效——请确认仅使用 `PK...`（Alpaca 纸账户）或 `DU...`（IBKR 纸账户） |
| 盘中 Alpaca 已成交但 CSV 还是 0 持仓 | 正常结算时差：Alpaca 美东 `09:40` 成交，CSV 在美东 `16:30` 盘后 `review.yml` 入账 | 等待收盘后 `review.yml` 自动运行即可 100% 对齐 |
| `review.yml` 日志显示旧版 `review.py` 被跳过 | 未配置 `CLAWSOCKET_API_KEY/BASE_URL` | **正常行为**：已做安全隔离，不影响 `X15_APEX`、`shadow_race.py` 与 Alpaca 同步 |
| 某日新买股票被 Alpaca 护栏拦截 | 触发 4 道防黑天鹅护栏之一（大盘跌超 `-3%` / VIX `≥ 35` / 个股跳空 `>+3%` 或 `<-7%`） | 查看首页「最近券商委托记录」或 `dashboard/data/broker_paper.json` 的 `last_run_actions` 明细 |
| `alpaca-paper.yml` 报 `KILL_SWITCH` | 触发账户级硬熔断（核心数据缺失/陈旧、单日跳变 `> ±45%`、同日重复单、双账本净值漂移 `> 1.5%`） | 核查 `dashboard/data/broker_paper.json` 的 `kill_switch.checks`，排除数据异常或对账漂移后再手动重跑 |

---

## 7. 机构级执行优化、账户级熔断与盘中黑天鹅止损（Phase 1）

1. **账户级硬熔断（`brokers/kill_switch.py`）**：在所有下单动作之前独立执行 4 项检查，任一命中即中止当日全部下单并输出 `::error::[KILL_SWITCH]` + 触发 `scripts/notify.py` 紧急推送：
   - 核心宏观/避险标的（`SPY / UUP / SHY / ^IRX / GLD / TLT / IEF`）缺失或陈旧（超过 5 个自然日）；
   - 任意监控标的较前收盘出现疑似未复权拆股/脏数据跳变（单日涨跌幅 `> ±45%` 且无拆股白名单记录）；
   - 同一交易日检测到相同 `(symbol, side)` 重复下单（豁免保护性 GTC 止损单与合法 `twap2` 分批单）；
   - 本地 CSV 账本与券商模拟盘净值漂移 `> 1.5%`。
2. **执行方式与滑点评估（`--execution-mode`）**：
   - **`limit`（默认，美东 `09:35–09:45`）**：代码硬性避开开盘前 5 分钟（`09:30–09:35 ET`）高点差剧烈波动期；买入采用 `+0.3%` 限价保护单（且不超参考价 `+3%`），卖出采用 `-0.5%` 限价保护单，**实盘测试双账本平均滑点仅 ~5 bps**。
   - **`twap2`（大额分批限价）**：当单笔名义金额 `≥ $15,000`（可调 `--twap-threshold-usd`）时自动拆成两笔整数股限价单，间隔 3 分钟二次询价并复核限价保护带。
   - **`moc`（收盘集合竞价 `time_in_force="cls"`）可行性结论**：Alpaca Paper 已在 `brokers/alpaca_paper.py` 封装 `submit_moc_order()`（美东 `15:50` 前提交），但 **当前默认不推荐直接替换 `09:40` 限价单**：原因在于 `X16_THERM` 全套回测与 `mom_stop12_5.py` 理论账本严格按 **T+1 开盘价** 成交；若改为当日或次日收盘 MOC，将引入全天隔夜/日内偏差并导致双账本对账漂移。`moc` 保留为显式可选模式，供未来研究与大资金阶段评估。
3. **盘中黑天鹅宽止损（`-12%` 至 `-15%` 可选，默认 `-15%`）**：
   - 仅对**个股持仓**挂出 GTC 硬止损（宏观/避险 ETF 豁免），可通过 `--intraday-stop-pct 0.12..0.15` 调节或 `--disable-intraday-stop` 关闭；
   - **自动撤旧挂新**：当个股因加减仓/部分成交导致持仓股数变化，或目标止损价偏离现有挂单超过 `1.5%` 时，自动先撤销旧止损单再挂出最新精确股数/价格的 GTC 止损单；次日 T+1 卖出调仓时严格先撤止损单再卖股，零冲突。
4. **美联储净流动性曲线（只读展示）**：`dashboard/fetch_macro_indicators.py` 通过 FRED 免费接口拉取周频 `WALCL`（美联储总资产，百万美元）、`WTREGEN`（财政部 TGA，百万美元）与 `RRPONTSYD`（隔夜逆回购，十亿美元），统一换算为十亿/万亿美元并计算 `Net_Liquidity = WALCL - WTREGEN - RRPONTSYD` 及近 4 周/13 周变化，在首页「宏观与情绪」面板以只读 SVG 曲线展示，**绝不改动已冻结的 `X16_THERM` 主策略**。
