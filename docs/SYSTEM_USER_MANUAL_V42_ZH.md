# 📘 美股量化模拟盘与 AI 自进化投研系统 · 全功能操作指南（V42 终极版）

> **更新时间**：2026-12-28 ｜ **线上地址**：`https://wijouyang-lab.github.io/us/`
> **核心纪律**：现役主策略 **`X16_THERM`（US-50000-001，1.0x 零杠杆纯多头，Paper-Only）** 永久冻结，一切离线研究、期权影子台与 AI 自进化策略均物理隔离，绝不触碰实盘下单或生产账本。

---

## 一、 四大核心网页模块用途一览

### 1. 首页看板（`index.html`）— 每日 30 秒看盘入口
- **现役冻结实盘区（`X16_THERM`）**：展示 Alpaca Paper 同步净值（自动计入 `holding_dividends.json` 除息日在途股息，避免假回撤）、可用现金、当前持仓与待成交挂单。
- **🧠 AI 自进化策略 × 三指数期权 VRP × Phase 42 TWAP 实时联播栏**：首页直接并排显示 `AI_CIO_DYNAMIC` 净值/Alpha、三指数期权组合 Greeks（`Δ / Θ / POP`）与 IBKR `10:05/10:35/11:05 ET` 三段 TWAP 拆单省费预估。
- **全球市场 & 宏观温度计**：5 因子牛熊温度计、美债利率、VIX 期限结构、金融新闻情绪、行业轮动与政策雷达。
- **每日 33 策略影子赛马榜**：2026 YTD 实时同台排名，A 股红涨绿跌配色，支持亮色 / 暗色 / 赛博暗色三主题一键切换。

### 2. 策略对比实验室（`strategy_lab.html`）— Phase 1–42 全量量化研究与工具箱
- **20 年严苛架构演化表 & 2026 交互净值曲线**：覆盖 `X16_THERM`、`X16_ENTROPY20`、`P38_M12_ELITE5_1X`（10Y 夏普 **1.684** / OOS **1.140** / 年化 **+19.43%**）、`P38_M8_PURE_LONG_HRP`（纯多零加密 **1.230**）等 33 套策略。
- **Path 3 → IBKR 实盘过渡蓝图**：50% `X16_ENTROPY20` + 33% `X16_CRYPTO_PEAD` + 17% 多指数期权 VRP，输出整股限价单、**Phase 42 美东 `10:05/10:35/11:05` 三段 TWAP 拆单表**、配套 GTC 硬止损与 20 日验收门禁。
- **🎯 三指数真实盘口期权 VRP 影子交易台（`SPY + QQQ + IWM`）**：
  - 实时读取 yfinance 真实期权链，盘后采用 Black-Scholes 价格反解真实 IV + 偏度保护；
  - 展示组合总 Greeks（`Net Delta / Gamma / Theta($/日) / Vega / 均胜率 POP`）与三指数 30–45D ATM IV vs 20D RV、VRP 溢价、做市商 **Put/Call OI 支撑阻力墙**；
  - 硬风控：总定义风险 ≤ 12%，到期前 7 天强制平仓防指派，闲置担保金吃 `^IRX` 国债息。
- **10 年逐年/逐月热力矩阵 + Carino 归因 + QuantStats 34 策略体检矩阵（支持一键导出独立 HTML 研报）**。
- **DIY 自由拼装调音台 & 蒙特卡洛 3,000 次未来 1–5 年财富扇形预测器 & 5 次真实黑天鹅压力回放器**。
- **🚀 全权限巅峰实验室（Phase 24–42 完整标签页）**：完整存档全部 42 期 700+ 策略真实回测与证伪记录（含 Phase 39 全球 34 标的、Phase 40 9 大顶级学术引擎、Phase 41 X17 底盘、Phase 42 微创消融 + 2 年真实 60 分钟小时线微结构实证）。
- **🛡️ Quant Guard AST 机器安检看板**：静态语法树扫描 0 未来函数 + 核心因子月度 Rank IC 监控。

### 3. AI 操盘指挥塔（`ai_desk.html`）— AI 自进化引擎与多模型投委会
- **🧠 AI 自主思考与持续进化策略引擎（`AI_CIO_DYNAMIC` vs 纯机械 `X16_THERM`）**：
  - **今日决策与智能止损**：展示 AI 自主推理、证伪红线、相对 X16 仓位 Diff 与逐票动态止盈/止损指令（永不突破 `-15%` 个股 / `-10%` ETF 物理硬底线）；
  - **自我进化记忆库（`ai_playbook_memory.json`）**：展示 7 项安全区间钳位参数 + 2 项开关、5 条不可修改硬红线、活跃策略法则（`L001–L004`）与 Git 可审计版本进化轨迹；
  - **`$50K` 独立账本与交易**：15 bps 单边扣费、整股持仓、实时对比纯机械 `X16_THERM` 的超额 Alpha。
- **零 API 费一键复制今日投委会 Prompt & 外部大模型 JSON 决议浏览器端预检器**。
- **四角色投委会辩论实录（Bull / Bear / Macro → CIO + 10 条硬风控笼）** + **AI 个股/核心 ETF/10 大行业深度研报** + **桥水四象限 & 欧拉风险分解** + **官方 SEC EDGAR XBRL 财报体检 & 8-K 突发公告雷达** + **12 情景 AI 上岗资格大考**。

### 4. 绩效归因与风控透视（`performance.html`）
- 展示 `X16_THERM` 实时净值对账、Brinson/行业归因、策略相关性热力矩阵、周报归档与极端危机对照。

---

## 二、 每日自动化工作流与常用本地命令

- **GitHub Actions 自动调度**：
  - `dashboard-data.yml`：刷新行情、股息修正与三指数期权 VRP 影子账本；
  - `review.yml`：盘后执行 `X16_THERM` 记账、33 策略赛马、Path 3 TWAP 蓝图、SEC 8-K/XBRL、AI 资产研报、`run_daily_ai_desk.py`（含 `AI_CIO_DYNAMIC` 与 Playbook 自我进化，优先支持 `GEMINI_API_KEY` / `ANTHROPIC_API_KEY` 双模型共识并兼容 DeepSeek）。
- **本地一键全栈体检**：
  - `python scripts/ops_master.py --check`（安全扫描 + CI 健康 + 实盘前检 + Quant Guard AST 未来函数检查）
- **单独运行核心模块**：
  - 刷新三指数期权 VRP 台：`python dashboard/update_options_vrp_shadow.py`
  - 运行 AI 自进化策略循环：`python ai_pm/evolving_cio.py`
  - 刷新 Path 3 IBKR TWAP 蓝图：`python scripts/path3_ibkr_blueprint.py`
  - 紧急 AI 断电熔断（强制 100% 锁回 `X16_THERM`）：`python scripts/emergency_halt.py --halt-ai --reason "手动熔断"`

---

## 三、 42 期核心量化实证结论速查（100% 真价 · 20 bps 滑点 · 锁死盲测）

1. **零杠杆全权限世界纪录**：`P38_M12_ELITE5_1X`（IS `2.223` ｜ 盲测 **`1.140`** ｜ 10Y **`1.684`** ｜ 年化 **`+19.43%`** ｜ 回撤 `-10.03%`）。
2. **零加密纯多头世界纪录**：`P38_M8_PURE_LONG_HRP`（IS `1.473` ｜ 盲测 **`1.003`** ｜ 10Y **`1.230`** ｜ 年化 **`+14.14%`** ｜ 回撤 `-8.76%`）。
3. **执行微结构黄金法则（Phase 42）**：日线收盘出信号（拒绝 60m 高频假突破）+ 美东 **`10:05 / 10:35 / 11:05` 三段 TWAP 限价拆分**（较 09:30 开盘平均节省 **`+28.8 bps/笔`**）。
4. **近期深度个股研报与动态 Excel DCF 模型**：
   - [AI_SCOUT_LEADERS_DEEP_MEMO_20261228.md](AI_SCOUT_LEADERS_DEEP_MEMO_20261228.md)（`VLTO` / `CCL` / `GEN` 深度研报）
   - [AI_Scout_DCF_Valuation_VLTO_CCL_GEN_2026.xlsx](AI_Scout_DCF_Valuation_VLTO_CCL_GEN_2026.xlsx)（348 条实时公式动态 DCF + 5×5 敏感性矩阵）
   - [AI_CHIP_MEMORY_POWER_COMPS_20261224.md](AI_CHIP_MEMORY_POWER_COMPS_20261224.md) & [AI_Chip_Memory_Power_Comps_2026.xlsx](AI_Chip_Memory_Power_Comps_2026.xlsx)
