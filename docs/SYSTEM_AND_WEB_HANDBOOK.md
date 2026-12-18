# 📘 美股机构级量化系统 & 网页终端全景用途指南书

> **适用版本**：`X16_THERM`（冻结实盘模拟主策略 · `US-50000-001` Paper-Only · `1.0x` 零杠杆）
> **线上终端**：https://wijouyang-lab.github.io/us/
> **设计哲学**：前台极简清爽、后台重装甲防护；`\$0` 免费数据闭环、外部触发 (`cron-job.org`) 单源调度、生产与研究物理隔离。

---

## 一、4 大核心网页终端与各模块用途说明

你的网页终端共有 **4 个正式页面**（旧版 `strategy-lab.html` 已合并为自动跳转重定向，无重复页面）：

### 1. 主驾驶舱：`index.html`（日常 90% 时间只看这一页）
顶部固定：**实时行情跑马灯** + **主题切换（亮色 / ⚡ 赛博终端）** + **系统巡检状态舱（点击展开，异常自动亮红警报）** + **6 大功能页签**：

| 页签 (Tab) | 包含模块 | 精确用途（看什么 / 解决什么问题） |
| :--- | :--- | :--- |
| **⚡ 策略与模拟盘** | 每日作战简报 · `X16_THERM` 实时净值与红绿灯 · **当前持仓明细（含一键导出对账 CSV）** · 待成交 T+1 挂单 · **真实券商模拟盘实况 (`Alpaca PA3FUT9ER`)** · 双账本对账与实盘就绪门控 (`live_readiness_gates`) · 实时风控预算与行业敞口 | **核心作战室**：每天一眼看清策略处于牛市进攻还是熊市避险（如 `UUP+SHY`）、本地理论账本 vs Alpaca 真实纸盘净值漂移是否 `<1%`、平均滑点是否 `<30 bps`、以及个股 `-15%` / 非现金 ETF `-10%` 盘中黑天鹅保护止损是否挂妥。 |
| **📈 24 策略赛马** | 2026 年内 24 策略实时收益率排行 + 净值对比曲线预览 | **快速比武场**：不用跳页就能看 `X16_THERM`、数学正交腿（`X16_ENTROPY20`/`KALMAN20`/`HMM20`）、多资产新秀（`X16_CRYPTO_PEAD`）和 `SPY` 基准今年谁领跑。 |
| **🔎 强股与聪明钱** | 标普 500 动量龙头雷达 · 机构超跌观察候选 · 股息质量样本 · SEC 13F 顶级对冲基金聪明钱持仓 · **个股 X-Ray 深度弹窗（点击任意股票代码）** | **选股与个股透视**：点击任意代码弹出个股 K 线 + 财报基本面 + AI 行业/个股四维研报 + 期权隐波/最大痛点（纯研究参考，绝不干扰 `X16_THERM` 自动执行）。 |
| **🌍 宏观与行业** | 全球市场全景（美/欧/亚/债/金/油/币） · 标普 11 行业轮动热力图 · **美联储净流动性曲线 (`WALCL - TGA - RRP`)** · CNN 恐惧贪婪指数 · **期权结构情报 (`SPY IV / PCR / Skew / Put-Call Wall / Max Pain / OpEx`)** · AI 行业四维深度研报 | **大势与资金面体检**：判断美股处于扩张、通胀还是紧缩周期，观察期权市场隐含的支撑/阻力墙与月度交割日波动窗口。 |
| **🏛️ 政策与央行** | 央行/政府政策雷达 · 宏观催化时间轴（支持 `.ics` 日历导出） · CPI/通胀 AI 预测 · 宏观风险预警雷达 | **事件日历防踩雷**：提前掌握 FOMC 议息、CPI、非农就业、国债拍卖等重磅宏观事件日期与预期影响。 |
| **📰 新闻与讲话** | 顶部「🎯 今日新闻行业催化」汇总条 · 自动中文化金融新闻（附 GICS 11 行业利多/利空标签） · 美联储/要员鹰鸽讲话分类 | **信息降噪阅读器**：把英文财经新闻自动翻译并按行业与利多/利空结构化，1 分钟扫完当日要闻。 |

---

### 2. 策略实验室：`strategy_lab.html`（量化研究与多周期验证中心）

| 模块卡片 | 数据源 | 精确用途 |
| :--- | :--- | :--- |
| **🏆 现役策略核心指标 & 历史档案总表** | `strategy_registry.json` | 对比 `X7 → X11 → X12 → X14 → X15 → X16` 历代策略 20 年 Full-Torture 回测、Clean-PIT 指标与 **DSR 防过拟合评分**。 |
| **📈 Live 24-Strategy Shadow Race** | `x11_shadow_race.json` | 每天收盘后自动更新 24 只策略（含 `X16_THERM`、3 大纯数学腿、`X16_CRYPTO_PEAD`、1.4x 融资研究对照及 `SPY`）的 2026 YTD 净值曲线与当前持仓。 |
| **📅 10 年历年回测矩阵 & 逐月热力图 + Carino 归因** | `strategy_history_tearsheets.json` | 任选一只策略，查看 **2017–2026 每年、每月（收益率 / 夏普 / 最大回撤）** 以及精确 Carino 对数分解的 **最大正贡献个股 / ETF / 拖累标的 Top 榜**。 |
| **🧮 纯非价量高级数学实验室（Phase 19–20）** | `math_lab_research.json` | 展示 8 套 0% 价量动量数学模型（卡尔曼、RMT-HRP、HMM、香农谱熵、最优传输、图论 MST、Black-Litterman）的 15 年样本内 + 5 年留出集终考结果。 |
| **🎯 真实盘口 SPY 期权 VRP 前向影子账本** | `options_vrp_shadow_ledger.json` | 专为 `\$50,000` 资金定制的定义风险 **SPY Put Credit Spread** 真实期权链 Bid/Ask 每日影子账本（门控关闭时 100% 现金吃 `^IRX` 短债息，绝不触碰 `X16_THERM`）。 |
| **🚀 全权限离线实验室（Phase 24 vs Phase 25）** | `phase24_*.json` & `phase25_*.json` | 双页签一键对比 **Phase 25 零杠杆 1.0x 四引擎破壁 `1.513` 十年夏普** 与 **Phase 24 开放做空 10 套策略真实摩擦实测**。 |
| **🛡️ Quant Guard 机器安检看板** | `quant_guard_audit.json` | 展示 **9 大核心引擎 AST 未来函数静态扫描结果（0 告警）** 及标普 500 3 大核心因子（动量 / 低波 / SEC 财报）月度滚动 Spearman Rank IC 衰减状态。 |

---

### 3. 机构绩效归因月报：`performance.html`
- **定位**：对标机构投资者月报（Monthly Tearsheet），集中展示 `X16_THERM` 模拟盘累计净值、最大回撤水下曲线、月度胜率、交易滑点统计、以及本地账本 vs 券商实盘双账本对账审计明细。

---

### 4. AI 操盘指挥塔：`ai_desk.html`（面向未来的 AI 投委会沙盒）
- **定位**：**完全沙盒隔离**（绝不越权改 `X16_THERM` 实盘）。
- **核心功能**：
  1. **0 成本 1 键复制 ~400 Token 机构投委会 Prompt**（直接贴给网页版 ChatGPT / Claude / DeepSeek 免费白嫖顶级推理）；
  2. **外部 AI 裁决 JSON 粘贴校验器**：自动用 **10 条硬风控笼规则**（零杠杆、无做空、单票/行业上限、白名单校验等）检查 AI 给出的建议，展示与 `X16_THERM` 的持仓差异并生成一键入驻 `\$50K` 影子竞技场命令；
  3. **AI 影子账本 + 4 角色辩论 + 人工审批队列 + 紧急熔断开关 + SEC 8-K 突发雷达 + 桥水宏观四象限 + 欧拉 VaR 风险分解 + 12 项上岗大考成绩单**。

---

## 二、后端核心代码与模块分工地图

| 层级 | 核心文件 / 目录 | 职责说明 |
| :--- | :--- | :--- |
| **策略大脑（冻结）** | `x15_engine.py`、`mom_stop12_5.py`、`strategy_registry.json` | 现役主策略 `X16_THERM` 信号生成、本地理论整股账本与挂单管理（**绝对冻结，严禁调参**）。 |
| **影子赛马 & 数学腿** | `shadow_race.py`、`math_sleeves.py`、`x11/x12/x14_engine.py` | 每日收盘同步计算 24 只影子策略（含卡尔曼/谱熵/HMM 与 `X16_CRYPTO_PEAD`）前向净值。 |
| **执行、风控与追单** | `broker_executor.py`、`brokers/alpaca_paper.py`、`brokers/ibkr_paper.py`、`brokers/kill_switch.py` | 券商无关执行引擎：Kill-Switch 四重硬熔断（数据陈旧、`>±45%` 脏跳变、同日防重、`>1.5%` 净值漂移）、开盘前 5 分钟避让、限价保护单/TWAP2/MOC、**部分成交/未成交自动追单状态机**、盘中宽止损自动撤旧挂新。 |
| **数据与 SEC PIT 层** | `data_providers/`、`dashboard/data/sec_pit_fundamentals.csv` | 统一 `DataProvider` 抽象接口（当前 `$0` Yahoo/SEC，未来一键切换 Norgate Data）+ 494 只美股 27,001 条官方 SEC `FiledDate` PIT 财报库。 |
| **前端数据构建流水线** | `dashboard_export.py`、`dashboard/build_*.py`、`dashboard/fetch_*.py`、`dashboard/update_options_vrp_shadow.py` | 零 AI 成本（新闻翻译/研报按需走 `deepseek-flash`）生成全部前端 JSON，含真实期权链 Black-Scholes IV 求解、真实 SPY 期权影子账本与新闻行业映射。 |
| **AI 投委会 & MCP** | `ai_pm/`（含 `mcp_server.py` 16 个工具、`risk_envelope.py`、`import_external_verdict.py`） | 机构级 AI 操盘沙盒、不可篡改审计日志 (`ai_audit_trail.jsonl`) 与 10 条硬风控笼。 |
| **统一运维与机器安检** | `scripts/ops_master.py`、`scripts/ci_health_doctor.py`、`scripts/security_audit.py`、`scripts/preflight_live_check.py`、`scripts/quant_guard_auditor.py` | 一键命令 `python scripts/ops_master.py --check` 跑通 **4/4 全套体检**（安全扫描 + 16 项 CI 体检 + 实盘就绪门控 + AST 未来函数/因子 IC 监控）。 |

---

## 三、外部定时触发与 GitHub Actions 流水线

| 工作流 | 触发方式 | 作用 |
| :--- | :--- | :--- |
| `scan.yml`（美股盘中扫描） | 外部 `cron-job.org` 定时触发 | 更新最新价格 → 跑 `X16_THERM` 信号与 24 只影子赛马 → 通过 Kill-Switch 后向 Alpaca Paper 执行整股限价保护单 + 追单状态机 + 挂出 GTC 宽止损。 |
| `review.yml`（美股盘后复盘） | 外部 `cron-job.org` 定时触发 | 盘后双账本对账（本地 CSV vs Alpaca 净值漂移与滑点统计）→ 更新复盘记录。 |
| `dashboard-data.yml`（数据刷新） | 外部 `cron-job.org` / Scan 完成后自动触发 | 刷新行情快照、新闻翻译、宏观指标、每 4 小时更新真实期权链情报与 SPY 期权 VRP 影子账本（全程受 `us-stock-ledger` 串行并发锁保护，防推库冲突）。 |

---

## 四、本次仓库瘦身与整理记录

- **已安全删除（零引用死代码）**：
  - `g3_fip_safehaven.py`（51 字节废弃旧桩文件，引用已淘汰的 `x2_dual_engine`）
  - `tencent_scf_review_trigger.py`（已彻底由 `cron-job.org` 替代的旧腾讯云函数脚本）
- **已合并收敛（消除重复网页模版）**：
  - `strategy-lab.html`（18 KB 旧版带连字符副本）→ 收敛为 350 字节规范重定向页，自动无缝跳转到最新版 `strategy_lab.html`。
- **已补齐缺失看板**：
  - 在 `strategy_lab.html` 补齐 **🛡️ Quant Guard 机器安检看板**（将 Phase 27 AST 未来函数扫描与核心因子 IC 衰减监控直接可视化上墙）。
- **刻意保留（防破坏历史回归测试）**：
  - `report.html` / `review_report.html`（`review.py` 生成产物）与 `us-market-terminal/`（`test_dashboard_data_stability.py` 回归测试明确校验其不被改写）。

---

## 五、日常 5 分钟极简使用 SOP

1. **每天盘后 / 次日早上（2 分钟）**：打开 `index.html` → 看顶部「系统巡检状态舱」是否全绿 → 看「策略与模拟盘」确认 `X16_THERM` 市场状态、Alpaca 净值漂移 `<1%`、无红字熔断。
2. **每周周末（3 分钟）**：打开 `strategy_lab.html` → 看看 **24 策略赛马榜**（对比 `X16_THERM` vs `X16_ENTROPY20` vs `X16_CRYPTO_PEAD`）和 **SPY 期权 VRP 影子账本**的前向实盘累积表现 → 扫一眼最底部 **Quant Guard 看板**确认 AST 0 告警。
3. **绝对禁忌**：在满 20–60 个交易日样本外验收期之前，**绝不手动修改 `X16_THERM` 参数，绝不因短期 1–2 周跑输大盘而手痒干预自动系统！**
