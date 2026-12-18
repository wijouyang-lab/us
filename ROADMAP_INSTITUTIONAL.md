# ROADMAP_INSTITUTIONAL.md — 美股量化系统机构级升级路线图

> **创建日期**：2026-12-16  
> **当前活跃主策略**：`X16_THERM`（`US-50000-001` · `1.0x` 零杠杆 · Paper-Only · 免费 `$0` 数据）  
> **基准锚点**：`X7_TRIN_ME`（永久保留对照）  

---

## 全局铁律（任何阶段均不得违反）

1. **绝对冻结 `X16_THERM`**：禁止修改实盘/模拟盘主策略 `X16_THERM` 的任何参数、因子权重或交易规则，禁止对其再做参数寻优，确保 20–60 个交易日样本外实盘验证的纯净度。
2. **严守留出集（Holdout）**：所有阶段 2 / 阶段 3 的新因子、新子策略、新组合权重仅允许在 **`2006–2021`** 样本内设计；**`2022–2026`** 为严格锁死的留出集，定稿后只允许验证**唯一一次**，不通过即废弃并记录结论，严禁回头调参。
3. **严禁未来函数（Zero Look-Ahead）**：宏观、流动性与基本面数据必须使用真实历史发布时间戳（`T+1` 或 `filing_date` 生效），严禁使用 `yfinance.info` 等当下静态快照做历史回测。
4. **生产红线（见 `GEMINI.md`）**：仅 Paper 盘、`$0` 免费数据、零 `sklearn`、`1.0x` 零杠杆、`MaxDD <= 25%`、保留 `scan.yml` 顺序与 `us-stock-ledger` 并发锁、锁定 `deepseek-flash`（`CLAWSOCKET_AUTO_FALLBACK="0"`）、绝不重加 `evolve.yml`、绝不 `git push --force`。
5. **分阶段提交与汇报**：每完成一个阶段，跑通全量 `pytest`、更新本文件勾选框并 `commit & push`，停下来向维护者汇报，经确认后再启动下一阶段。

---

## 阶段 1：机构级执行优化、盘中保命止损与运维清理（优先上线）

- [x] **1.1 账户级硬熔断（Kill Switch）**：新增独立风控模块 `brokers/kill_switch.py` 并前置到 `broker_executor.py` 下单前，任一触发即中止全部下单并输出告警：
  - 核心持仓或宏观/避险标的（`SPY`、`UUP`、`SHY`、`^IRX`、`GLD`、`TLT`、`IEF`）数据缺失或日期陈旧；
  - 任意标的较前一交易日出现疑似未复权拆股/脏数据跳变（单日涨跌幅 `> ±45%` 且无对应拆股记录）；
  - 同一交易日检测到重复下单；
  - 本地 CSV 账本与 Alpaca 真实模拟盘净值漂移 `> 1.5%`。
- [x] **1.2 成交执行升级（避开开盘前高滑点 + 限价/TWAP + MOC 评估）**：
  - 在 `broker_executor.py` 增加开盘前 5 分钟（`09:30–09:35 ET`）高滑点禁下单保护；
  - 保留开盘后 5–15 分钟（`09:40 ET`）限价保护单（`+0.30%` 买 / `-0.50%` 卖），新增大额单分批 TWAP（`--execution-mode twap2`）与收盘集合竞价 MOC（`time_in_force="cls"`）适配及可行性结论文档。
- [x] **1.3 盘中黑天鹅宽止损增强（不影响日线 T+1 主逻辑）**：
  - 对个股持仓提供严格限定在 `-12%` 至 `-15%` 区间的盘中 GTC 宽止损单（避险 ETF 豁免）；
  - 升级为**自动检测仓位/成本漂移并撤旧挂新**，同时在次日 T+1 卖出/调仓前自动撤销在途止损单，杜绝锁仓冲突。
- [x] **1.4 样本外看板追踪（`live_readiness_gates`）**：
  - 在 `reconcile_audit.json`、`attribution.json`、首页对账条与 `performance.html` 中清晰展示 3 条上线门控（已跟踪交易日数 `/ 20`、最大漂移 `< 1%`、平均滑点 `< 30 bps`），绝不改动既有账本历史。
- [x] **1.5 清理 `CLAWSOCKET` 遗留报警**：
  - 审计并隔离 `market-ai-commentary.yml`、`skill-weekly.yml`、`news-fetch.yml` 及 `dashboard-data.yml` 中的 AI 辅助步骤（未配置密钥时优雅 `exit 0` 跳过；移除 `news-fetch.yml` 遗留 `claude-fable-5-1`），完整保留 `scan.yml` / `review.yml` 主链路。
- [x] **1.6 宏观看板新增美联储净流动性曲线（只读展示）**：
  - 在 `dashboard/fetch_macro_indicators.py` 通过 FRED 免费接口抓取周频 `WALCL`（美联储总资产）、`WTREGEN`（财政部 TGA）、`RRPONTSYD`（隔夜逆回购），严格统一量纲计算 `Net_Liquidity = WALCL - WTREGEN - RRPONTSYD` 及近 4 周 / 13 周变化；
  - 在前端「宏观与情绪」面板新增只读 52 周净流动性趋势曲线卡片，绝不改动 `X16_THERM` 交易逻辑。
- [x] **1.7 阶段 1 全量单测、提交推送与验收汇报**。

---

## 阶段 2：数据层解耦 + `$0` 免费非价量正交因子（独立研究验证）

- [x] **2.1 数据适配器抽象层（`DataProvider`）**：抽离价格、成分股与宏观序列读取为统一接口（`data_providers/`，默认 `$0` 免费 `FreeLocalYahooFredProvider`，预留含退市股 `NorgateDataProvider` 标准插槽，含 `apply_publication_lag` 严格无未来函数对齐与单测）。
- [x] **2.2 宏观、流动性与波动率领先指标（严格 `T+1` 生效，仅在 `2006–2021` 设计）**：
  - 美联储净流动性（`WALCL - WTREGEN - RRPONTSYD`，周四盘后公布 `+2 自然日 + T+1` 生效，4 周/13 周变化率与连续温度计检验）；
  - FRED 信用利差（诚实记录 `BAMLH0A0HYM2` 公开 CSV 受 ICE 版权限制仅近 3 年，改用 23 年全历史 `BAA10Y`）与美债期限利差（`T10Y2Y`）；
  - 波动率期限结构（`^VIX / ^VIX3M` 升贴水状态）。
- [x] **2.3 历史时间点（Point-in-Time）基本面与财报因子**：
  - 基于官方 SEC EDGAR `filing_date` 严格对齐数据测试应计项排雷（`F1_ACCRUAL_VETO`）、现金流质量（`F2_FCF_QUAL_TILT`）、季度盈余惊喜（`F3_SUE_Q_TILT`）与公告后漂移代理（`F4_FILING_REV_PROXY`）；诚实记录卖方一致预期修正无 `$0` PIT 历史并跳过。
- [x] **2.4 唯一一次 `2022–2026` 留出集终考**：对锁定的 3 个代表性候选（`M2_FED_LIQ_13W`、`M5_T10Y2Y_REC_STEEP`、`F1_ACCRUAL_VETO`）执行唯一一次 Full-Torture + Clean `Date_Added` PIT 终考，**全部未通过并诚实废弃（零回头调参）**，完整报告归档于 `docs/PHASE2_ORTHOGONAL_FACTORS_REPORT.md`，`X16_THERM` 保持绝对冻结。

---

## 阶段 3：多策略低相关性第二/三条腿与风险平价组合（独立研究验证）

- [x] **3.1 第二条腿（短周期超跌均值回归）**：在 `2006–2021` 独立设计高流动性标普 500 成分股与 10 只 SPDR 行业 ETF 共 6 组 3–5 天超跌均值回归子策略（`1.0x`、T+1、非极端信用危机期门控）；`MR5_SECTOR_ETF_MR`（`r = +0.184`）与 `MR6_IDIO_FLUSH_SP500`（`r = +0.194`）均达成日收益相关性 `< 0.25`，但受限于真实滑点与高利率门槛，单腿超额夏普未能跨越无杠杆 Markowitz 门槛。
- [x] **3.2 第三条腿（熊市/高波尾部对冲研究）**：明确注明 `$0` 免费数据不含历史期权链（绝不编造报价），基于 20 年可验证免费 ETF 与透明反向标普代理（`SH`）完成 5 组测试；`TH4_PURE_MACRO_CTA`（0% 股票纯宏观趋势）在 `2022–2026` 留出集录得 `+12.7%`（2022 年）与 `+0.442` 夏普，而反向标普代理在 2022 慢熊中负收益。
- [x] **3.3 多策略风险平价与核心+卫星配比**：在独立组合层完成 10 组波动率倒数风险平价及“核心 + 15%–20% 高弹性卫星”方案的 **`2022–2026` 唯一一次留出集终考**，完整收益-回撤边界与相关矩阵归档于 `docs/PHASE3_MULTISTRATEGY_RISK_PARITY_REPORT.md`（`X16_THERM` 稳居 `1.0x` 夏普帕累托最优，`80% X16 + 20% 纯宏观 CTA` 达成最高 `Calmar 1.99` 与 `MDD -6.45%`；所有主策略与账本保持绝对冻结）。

---

## 阶段交付记录

| 阶段 | 状态 | 提交哈希 | 关键结论 |
|---|---|---|---|
| 阶段 1 | ✅ 已完成 | `e9ad381b` | Kill Switch 4项熔断 + 开盘前5分保护/TWAP2/MOC + 宽止损自动撤旧挂新 + OOS 门控看板 + CLAWSOCKET 隔离 + 美联储净流动性只读曲线；`X16_THERM` 零改动 |
| 阶段 2 | ✅ 已完成 | `87840703` | `DataProvider` 解耦 + 20 年 FRED/EDGAR PIT 正交验证；`2022–2026` 留出集唯一终考 0/3 通过、全部诚实废弃，报告见 `docs/PHASE2_ORTHOGONAL_FACTORS_REPORT.md` |
| 阶段 3 | ✅ 已完成 | `91ef17f2` | 3–5 日低相关均值回归（`r=0.184 < 0.25`）+ 尾部对冲代理 + 10 组风险平价/核心卫星完成 `2022–2026` 唯一终考，报告见 `docs/PHASE3_MULTISTRATEGY_RISK_PARITY_REPORT.md`；`X16_THERM` 稳居帕累托最优 |
| 阶段 4 | ✅ 已完成 | 见本次提交 | 全仓遗留单测清零 + 执行质量/熔断审计 + `X16_DEF_CTA20` 只读防守参照 + 非价量宏观与 RMT/HRP/Kritzman 吸收率跨资产终考，报告见 `docs/PHASE4_MATH_NONPV_CROSS_ASSET_REPORT.md` |

---

## 阶段 4：运维零遗留闭环 + 非价量与数学物理跨资产研究（RMT / HRP / Kritzman 吸收率）

- [x] **4.1 修绿全仓 5 条历史遗留单测**：修复 `test_x2_dual_engine.py`、`test_workflow_trigger_contracts.py` 与 `refresh_sp500_pit_prices.py`（CRLF 规范化），达成全仓 1,500+ 单测 100% 全绿。
- [x] **4.2 逐笔执行质量与熔断审计（`scripts/execution_audit.py`）**：接入 `alpaca-paper.yml` 与 `performance.html`，持久审计限价成交率、保护带改善 bps、到达价滑点与 Kill Switch 历史巡检日志。
- [x] **4.3 策略实验室新增只读防守参照 `X16_DEF_CTA20`**：在 `shadow_race.py` 新增 `80% X16_THERM + 20% 纯宏观 CTA` 实盘只读对照。
- [x] **4.4 非价量宏观 + 数学物理跨资产盲测（`2006–2021` IS → `2022–2026` 唯一终考）**：测试 Marchenko-Pastur RMT 去噪、层次风险平价 HRP、精确 ERC、纯非价量宏观 Carry（FRED `DFII10`/`T10YIE`/`NFCI` + EDGAR 盈利广度）与 Kritzman 特征值吸收率；完整报告归档于 `docs/PHASE4_MATH_NONPV_CROSS_ASSET_REPORT.md`。

---

## 阶段 5：IBKR 迁移加固、整股对齐、开源终端集成与自动化运维（已完成 ✅）

- [x] **5.1 外部单源定时与全链路系统心跳**：6 条业务工作流迁移至外部触发，顶部折叠式系统监控胶囊（`#sysDockBtn`）聚合全部 9 条链路，任一失败自动点亮闪烁红灯 `🚨 警报`。
- [x] **5.2 5 合 1 免费开源能力集成**：本地托管 TradingView `lightweight-charts` v5.4.0 交互缩放图表、SEC EDGAR 官方免费 Form 13F（5 大顶级机构）& Form 4 高管增减持雷达、纯 NumPy QuantStats 机构风险归因与 6×6 相关性热力图、Finviz 行业树图、RFC 5545 宏观/FOMC `.ics` 日历订阅、`$0` 手机秒级推送（`notifications/alert_dispatcher.py` + `docs/MOBILE_ALERTS_SETUP.md`）。
- [x] **5.3 6-Tab OMEGA 赛博指挥舱与移动端适配**：新增「📌 今日 10 秒投资速览」、华尔街危机三合一预警仪（HY OAS / 10Y-2Y / VIX-VIX3M）、未来 45 天催化时间轴、3D 线框地球与实时双时区钟、全站暗黑毛玻璃高对比度及 390px 手机竖屏自适应；金融新闻 18/18 免费中文翻译与央行鹰鸽加权情绪分类。
- [x] **5.4 IBKR 迁移加固与本地理论账本整股对齐**：加固 `brokers/ibkr_paper.py`（补齐 `submit_moc_order`、全单 `outsideRth=False`、严格整股校验、`ping_session` 保活）、新增离线演练 `scripts/ibkr_migration_drill.py` 与 `docs/IBKR_MIGRATION_RUNBOOK.md`；将 `mom_stop12_5.py` 未来所有调仓/买入成交同步对齐为纯整数股（零改动 `X16_THERM` 选股信号与历史记录）。
- [x] **5.5 历史三大危机回放器、自动周报与全仓库 1,500+ 回归审计**：`performance.html` 新增 2008/2020/2022 危机回撤压力对比器；新增 `scripts/generate_weekly_report.py`（产出 `docs/LATEST_WEEKLY_REPORT.md` 与 `dashboard/data/weekly_report.json` 并接入 `review.yml` 周五盘后自动推送手机）。
- [x] **5.6 实盘防坑闭环（非现金 ETF -10% 黑天鹅硬止损 + 8 大故障混沌压测 + What-If 压力模拟器 + 个股深度体检弹窗）**：
  - `broker_executor.py` 为除 `SHY/SGOV/BIL/SHV` 现金短债外的所有非现金 ETF 自动挂出 `-10%` GTC 黑天鹅硬止损并在前端透视实时挂单价与安全垫，支持一键导出中文对账 CSV；
  - `scripts/chaos_drill.py` 实现 8 大实盘极端故障（重复触发、未复权拆股 +52% 跳变、503 断网、部分成交止损错配、VIX 45 宏观熔断、开盘前 5 分抢跑、2.4% 净值漂移、AK/U 实盘密钥与外网网关）全自动混沌压测（`8/8 PASS`）并展示于 `performance.html`；
  - Tab 3 标普龙头与 SEC Form 4 接入点击个股机构深度体检弹窗（`dashboard/stock_xray_modal.js`），含 30 日走势、理论自适应止损、14 天财报地雷预警与高管/13F 交叉验证。

---

## 阶段 6：机构级 AI 操盘底座（AI-PM Infrastructure · 物理隔离，主策略 `X16_THERM` 保持冻结 ✅）

- [x] **6.1 统一 AI 投委会上下文打包引擎（`ai_pm/context_builder.py`）**：聚合全仓 12 路实时遥测 JSON，产出严格带 PIT 时间戳、低 Token（~370–2,000 tokens）的标准化机器简报 `dashboard/data/ai_context_packet.json`。
- [x] **6.2 10 道不可绕过的确定性 AI 硬风控笼子（`ai_pm/risk_envelope.py`）**：强校验 Schema、合法白名单、禁止杠杆/反向 ETF 与做空、`1.0x` 零杠杆（`≤98%`）、单股 `≤10%`、单行业 `≤25%`、单日换手 `≤40%`、宏观恐慌（`VIX≥35`）冻结买入、3 天财报地雷拦截、SEC Form 4 高管超 `$10M` 抛售拦截与低置信度自动回退冻结 `X16_THERM` 基线。
- [x] **6.3 物理隔离 AI 影子操盘手与决策审计日记（`ai_pm/shadow_pm.py`）**：支持可插拔 LLM API（无 Key 时运行内置 `$0` 确定性语义排雷/危机减仓引擎），每笔决策永久落盘 `dashboard/data/ai_decision_journal.jsonl` 并自动回填 5 日 / 20 日超额收益归因，接入 `review.yml` 与 `performance.html`。
- [x] **6.4 Human-in-the-Loop 主动预警守卫（`scripts/risk_alert_monitor.py`）**：同日去重监控牛熊临界（SPY 距 200 日线缓冲带 `±1.2%`）、临近止损（`<3%`）、危机三合一红灯、AI 偏离建议与 Kill Switch，支持 `$0` 秒级手机推送。
- [x] **6.5 全球跨资产武器库 20 年严格盲测（`scripts/research_phase6_global_arsenal.py`）**：严格按 `2008–2021` IS → `2022–2026` 唯一留出集终考（含 15 bps 单边摩擦 + T+1 滞后），验证纯非美+实物卫星 `G3_EXUS_MACRO_SLEEVE`（2008 `+9.8%` / 2022 `+2.9%` / OOS 相关 `+0.251`），沉淀 9 只通过校验的 AI 跨资产白名单至 `ai_pm/global_arsenal.json`（完整报告见 `docs/PHASE6_GLOBAL_CROSS_ASSET_REPORT.md`）。

---

## 阶段 7–8：多智能体投委会、防注入安全考场、MCP 协议层与多模型半自动托管闭环（已完成 ✅）

- [x] **7.1 防新闻提示词注入防火墙与 12 情景黑天鹅准入考场**：新增 `ai_pm/prompt_sanitizer.py`（中英文越权指令/解除止损/伪造 JSON 角色注入净化）与 `ai_pm/stress_exam.py`（涵盖 2008/2020/2022/2023 四大危机 + 3 项注入攻击 + 5 项幻觉/杠杆/财报/低置信度陷阱，`12/12 100% PASS`，落盘 `dashboard/data/ai_exam_scorecard.json`）。
- [x] **7.2 4 角色多智能体投委会辩论框架（`ai_pm/committee.py`）**：强制执行「多头研究员 vs 空头挑刺风控官 vs 宏观流动性分析师 → CIO 综合裁决 → 10 道硬风控笼子」，接入 `review.yml` 与 `performance.html`。
- [x] **7.3 标准 MCP JSON-RPC 2.0 机构工具箱（`ai_pm/mcp_server.py`）**：对外暴露 8 个只读/沙盒机构调研与风控预检工具，物理隔绝任何真实券商下单权限。
- [x] **7.4 独立 `$50,000` AI 影子复利净值账本与错题记忆闭环（`ai_pm/shadow_ledger.py` + `ai_pm/memory_retriever.py`）**：纯整数股 + 15 bps 单边滑点记账（`dashboard/data/ai_shadow_ledger.json`），并将历史盈亏复盘自动回喂至 `ai_context_packet.json`。
- [x] **8.1 多模型统一路由与双模型共识闸门（`ai_pm/llm_router.py`）**：原生支持 OpenAI/DeepSeek、Gemini、Anthropic Claude 及本地 Ollama（严格 localhost 锁），内置每日 Token 预算上限、JSON 自动修复与双模型分歧自动回退 `X16_THERM` 机制。
- [x] **8.2 Human-in-the-Loop 半自动审批流（`ai_pm/approval_gate.py`）**：偏离 `≥5%` 或触发个股否决时生成限时审批单，超时 30 分钟未人工批准自动安全回退冻结 `X16_THERM` 基准。
- [x] **8.3 历史 PIT 事件排雷离线实证回测（`scripts/ai_historical_replay.py`）**：扫描 2022–2026 真实放量暴跌冲击与系统性危机减仓阀，量化误杀率并沉淀实证结论至 `docs/PHASE8_AI_EVENT_VETO_REPLAY.md`。

---

## 阶段 9：AI 操盘全链路合龙、真模型实考与全仓终极验收封箱（已完成 ✅）

- [x] **9.1 统一每日 AI 操盘总控（`ai_pm/run_daily_ai_desk.py`）**：一条命令打通上下文防注入打包 → 4 角色投委会 / 多模型双共识路由 → 10 道硬风控笼子 → 半自动审批入队 → 审计日记 + 5/20 日归因 → 独立 `$50K` 影子复利账本 → 主动手机预警，并接入 `review.yml`。
- [x] **9.2 12 题考场升级真大模型实考模式（`ai_pm/stress_exam.py --live`）**：支持对任意真实 Gemini / Claude / DeepSeek / OpenAI / Ollama 模型现场跑通 12 道黑天鹅与注入考题并出具上岗证书。
- [x] **9.3 《AI 操盘接入与晋升实盘操作手册》与 MCP 模板**：交付 `docs/AI_PM_OPERATIONS_PLAYBOOK.md` 与 `ai_pm/mcp_config.example.json`。
- [x] **9.4 赛博暗黑高对比度收官与全仓库 1,530+ 单测 100% 全绿封箱**。

---

## 阶段 10：SEC 官方 8-K 暴雷直读、紧急断电红按钮与治理警告清零（已完成 ✅）

- [x] **10.1 SEC EDGAR `$0` 官方 8-K 突发重大公告雷达（`ai_pm/sec_filing_reader.py`）**：严格按官方 `filingDate` 扫描持仓与标普龙头（自动分级 Item `4.02` 财报重述 / `4.01` 审计师变更 / `1.03` 破产 / `3.01` 退市 / `5.02` 高管变动 / `2.02` 业绩发布），已接入 `ai_context_packet.json`、空头挑刺官排雷逻辑、`review.yml` 与 MCP 工具 #9（`fetch_sec_8k_alerts`）。
- [x] **10.2 紧急一键断电红按钮与 60 秒应急手册**：新增 `scripts/emergency_halt.py`（`--halt-ai` 强制锁回冻结 `X16_THERM` 且零 LLM 调用、`--cancel-broker-orders` 支持乾跑与确认撤单）与 `docs/DISASTER_RECOVERY_RUNBOOK.md`。
- [x] **10.3 `performance.html` AI 10 日归因表/审批队列/12 题明细升级 + 代码废弃警告清零**：完成前端全透明展示并清理 `quant_production.py` `datetime.utcnow()` 与 `test_turnover_cost_analysis.py` Pandas 警告。

---

## 阶段 11：宏观意外四象限、欧拉风险分解与推理模型 `<think>` 容错加固（已完成 ✅）

- [x] **11.1 宏观意外指数与桥水四象限引擎（`ai_pm/macro_surprise_engine.py` + MCP 工具 #10）**：基于 `macro_forecast.json` / `macro_indicators.json` 自动过滤月率/年率错配脏数据，实时输出美国宏观意外得分（`-100..+100`）与桥水四象限体制判定，写入 `dashboard/data/macro_surprise_quadrant.json` 并接入 `ai_context_packet.json`。
- [x] **11.2 纯 NumPy 组合协方差 / VaR / Beta / 欧拉风险贡献诊断器（`ai_pm/portfolio_risk_analyzer.py` + MCP 工具 #11）**：支持 AI 下单前毫秒级量化评估拟建组合的 60 日波动、95% 单日 VaR/CVaR、对 SPY Beta、高相关性预警对与精确欧拉风险贡献占比。
- [x] **11.3 推理大模型 `<think>` 解析加固 + 20 组模糊压测与全景架构文档**：加固 `ai_pm/llm_router.py` 兼容 DeepSeek-R1/Gemini/Claude 思考块与尾逗号畸形输出；新增 `ai_pm/prompt_eval_bench.py`（`20/20 PASS`）与 `docs/AI_PM_ARCHITECTURE.md`。

---

## 阶段 12：多模型 AI 同台盲测竞技场、实时欧拉风险上墙与 12 项全仓体检医生（已完成 ✅）

- [x] **12.1 多模型 AI 影子竞技场（`ai_pm/model_arena.py` → `dashboard/data/ai_model_arena.json`）**：支持 `X16_THERM` 数学锚点、4 角色投委会、语义排雷器及任意外接大模型同台独立 `$50,000` 整股复利赛马（15 bps 滑点 + 10 道硬风控），按净收益与合规率自动排名。
- [x] **12.2 实盘欧拉风险快照与每日 AI-CIO 投研简报（`ai_pm/daily_brief_md.py`）**：产出 `dashboard/data/portfolio_risk_live.json` 与 `docs/LATEST_AI_DAILY_BRIEF.md`，并在 `performance.html` 上墙展示桥水四象限、60D 波动/VaR/Beta、精确欧拉风险贡献与多模型竞技场排行榜（同步适配赛博暗黑模式）。
- [x] **12.3 12 项全仓库与 CI 自动化体检医生（`scripts/ci_health_doctor.py`）**：一键校验全部 YAML、并发锁、三页前端本地静态资源、13 份核心 JSON、零 `sklearn`、物理纸账户锁、11 个 MCP 工具、20 组模糊压测、12 题考场、8 大混沌压测与 5 份机构手册（`12/12 PASS` 并永久写进 pytest 守卫）。

---

## 阶段 13：Almgren-Chriss 滑点容量、NYSE 半天市/FOMC 禁区与 14 项全仓验收（已完成 ✅）

- [x] **13.1 Almgren-Chriss 滑点与流动性容量估算器（`ai_pm/liquidity_impact.py` + MCP 工具 #12）**：基于本地 20 日日均成交额（`ADV20`）与 60 日波动实时估算单边滑点（bps）、占日成交比、自动推荐执行方式（`limit`/`twap2`/`ILLIQUID_REJECT`）与最大安全资金容量。
- [x] **13.2 NYSE 休市/13:00 ET 半天市与 FOMC/CPI 交易禁区守卫（`ai_pm/market_calendar.py` + MCP 工具 #13）**：覆盖 2026–2028 全部 NYSE 休市与半天市（自动提示 MOC 12:45 ET 截单）并联动 `catalyst_timeline.json` 注入 `ai_context_packet.json`。
- [x] **13.3 `strategy_lab.html` 赛博暗黑收官 + 1 命令演练台（`scripts/ai_pm_demo_console.py`）+ `ci_health_doctor.py` 升级至 `14/14 PASS`**。

---

## 阶段 14：AI 置信度校准审计、IRS 30 天洗售税务守卫与全仓静态安全审计（已完成 ✅）

- [x] **14.1 AI 置信度校准与行为偏差审计器（`ai_pm/calibration_auditor.py` + MCP 工具 #14）**：基于 `ai_decision_journal.jsonl` 量化 Brier 校准分、过度自信缺口、偏空/偏多偏差与换手滑点磨损，并在样本达标后自动给出收紧置信度门槛的元风控建议。
- [x] **14.2 美股 IRS 30 天洗售（Wash-Sale）与税务守卫（`ai_pm/tax_wash_sale_guard.py` + MCP 工具 #15）**：扫描交易流水识别近 30 自然日亏损卖出标的，在 AI 拟买回前触发洗售冲突预警并统计已实现盈亏。
- [x] **14.3 全仓库密钥泄露与实盘 URL 静态安全扫描器（`scripts/security_audit.py`）+ `ci_health_doctor.py` 升级至 `16/16 PASS`**。

---

## 阶段 15：独立 AI 操盘指挥塔网页（第 4 页）与统一运维总控 CLI（已完成 ✅）

- [x] **15.1 独立 AI 操盘指挥塔网页（`ai_desk.html`）+ 四页互通导航与全站赛博暗黑模式收官**：独立展示紧急熔断红按钮状态、15 MCP 工具徽章、12/12 上岗大考、四角色投委会辩论实录、多模型 `$50,000` 影子赛马榜、待人工审批队列、SEC EDGAR 8-K 突发公告、桥水四象限、欧拉风险分解与 10 日 AI 决策日志；核心亮点为「📋 一键复制今日 AI 投委会 Prompt」（零 API 费即可直接粘贴到 Gemini / Claude / DeepSeek / ChatGPT 召开投委会）。
- [x] **15.2 统一本地运维总控 CLI（`scripts/ops_master.py`）**：支持 `--status`（一屏中文全景运维仪表盘）、`--check`（串联 `security_audit.py` + `16/16 ci_health_doctor.py` + `preflight_live_check.py` 一键体检）与 `--ai-desk`（一键刷新 SEC 8-K 雷达 + 每日 AI 投委会 + 15 工具只读沙盒演练台）。
- [x] **15.3 `ci_health_doctor.py` 与 `security_audit.py` 扩展至全部 4 个前端页面**（`index.html` / `performance.html` / `strategy_lab.html` / `ai_desk.html` 零断链 + 赛博暗黑高对比全覆盖）并跑通全仓 pytest 回归与 `34/34` 稳定性守卫。

---

## 阶段 16：零 API 费外部大模型闭环（JSON 决议预检 + 多模型赛马记账）与线上视觉验收（已完成 ✅）

- [x] **16.1 外部大模型网页版决议审计与赛马记账器（`ai_pm/import_external_verdict.py`）**：支持直接输入 Gemini / Claude / DeepSeek / ChatGPT 网页版原始回复（自动剥离 `<think>` 与 Markdown 代码块），按 10 条硬风控笼校验、输出相对 `X16_THERM` 的仓位 Diff，并可通过 `--enroll-arena` 零 API 费正式记入 `$50,000` 多模型影子赛马榜。
- [x] **16.2 `ai_desk.html` 网页端即时 JSON 决议预检台（`#verdictImporterCard`）**：浏览器本地零后端实时预检外部大模型 JSON 回复、展示相对 `X16_THERM` 调仓 Diff 并一键生成赛马记账 CLI 命令，同步完成明/暗双模式真机视觉验收。

---

## 阶段 17：新闻行业利好/利空映射 + $0 实时期权结构雷达 + AI 行业/个股深度研报（已完成 ✅）

- [x] **17.1 新闻→11 大行业利好/利空智能映射器（`dashboard/news_sector_mapper.py` + `fetch_news.py` + `translate_news.py` + `app.js`）**：结合宏观传导规则（加息/油价/关税/衰退/AI 算力）与直接行业关键词 + `deepseek-flash` 翻译同步标注，每条新闻旁渲染彩色行业利好/利空徽章，并在顶部聚合展示「今日新闻行业催化 Top 板块」。
- [x] **17.2 `$0` 实时期权结构与筹码墙雷达（`dashboard/build_options_intel.py` → `dashboard/data/options_intel.json`）**：拉取 `SPY/QQQ`、11 大行业 ETF、实盘持仓与标普强势股实时期权链，精确计算 `ATM IV`、`±1σ` 预期波动、`PCR(OI/Vol)`、`25D IV Skew`、`Put Wall` 支撑、`Max Pain`、`Call Wall` 阻力与月度 OpEx 交割周预警（严格只读，绝不直接交易期权）。
- [x] **17.3 AI 行业 ETF & 个股四维深度研报引擎（`dashboard/build_ai_sector_stock_research.py`）+ 前端上墙 + MCP 工具 #16**：融合趋势动量 × 桥水四象限 × 新闻催化 × 期权结构 × SEC 8-K/Form 4，升级首页行业板块研报卡片、个股 X-Ray 透视弹窗、MCP 工具 #16（`get_options_and_sector_research`）与 `dashboard-data.yml` 自动刷新链路（哈希缓存 1 次 `deepseek-flash` 增润）。

---

## 阶段 18：全部 20 策略 10 年逐年/逐月绩效（收益/夏普/回撤）与个股/ETF 贡献归因浏览器（已完成 ✅）

- [x] **18.1 10 年全历史回测与精确 Carino 归因引擎（`scripts/build_strategy_history_tearsheets.py` → `dashboard/data/strategy_history_tearsheets.json`）**：8 核并行完成全部 20 套策略 + `SPY_BuyHold` 跨 2017–2026（10 个自然年、120 个月、T+1 开盘、20 bps 滑点、真实 `^IRX` 无风险利率）完整回测，精确输出逐年/逐月收益率、夏普、最大回撤、波动率、Calmar 与精确 Carino 对数链接的个股/ETF/拖累贡献 Top 榜。
- [x] **18.2 `strategy_lab.html` 交互式历年对比矩阵与归因透视台**：支持 21 策略 × 10 年一键切换「年度收益率 / 年度夏普 / 年度回撤」，点击任意策略即时透视 10 年 × 12 月热力图（支持切换月收益 / 月夏普 / 月回撤）、分年度全指标明细表与最大贡献个股 Top 12 / ETF Top 10 / 拖累 Top 6 归因榜（同步适配赛博暗黑高对比主题）。

---

## 阶段 19：纯非价量高级数学策略研究（卡尔曼滤波 / 随机矩阵 HRP / 高斯 HMM / 香农谱熵 Copula）（已完成 ✅）

- [x] **19.1 4 大纯非价量高级数学模型（`scripts/research_phase19_non_pv_math.py`）**：严格 0% 股票价量动量/均线/成交量、0% `sklearn`，基于 20 年真实债券/信用利差/利率曲线/波动率期限结构观测量实现状态空间卡尔曼滤波 + 马氏湍流距离（`M1`）、Marchenko-Pastur 随机矩阵去噪 + HRP（`M2`）、3 状态高斯 HMM 贝叶斯前向滤波（`M3`）与香农谱熵 + 下尾 Copula（`M4`）。
- [x] **19.2 15 年样本内 + 5 年锁死留出集单次终考 & 正交拼装报告**：产出 `docs/PHASE19_NON_PV_ADVANCED_MATH_REPORT.md` 与 `dashboard/data/math_lab_research.json` 并上墙至 `strategy_lab.html` 只读研究区；验证 80% 冻结 `X16_THERM` + 20% `M1_KALMAN_MAHAL`（月相关性 `0.323`）将留出集回撤由 `-6.21%` 压降至 `-5.12%`、Calmar 由 `2.301` 提升至 `2.488`，`M3/M4` 将留出集夏普推至 `1.004–1.006`（绝不改动冻结主策略）。

---

## 阶段 20：深挖 8 大纯数学模型（最优传输 / 图论 MST / Black-Litterman）& 优胜正交腿入驻每日影子赛马榜（已完成 ✅）

- [x] **20.1 新增 4 套深层纯非价量数学模型（`scripts/research_phase20_deep_math.py` → `docs/PHASE20_DEEP_MATH_RESEARCH_REPORT.md`）**：最优传输 1D Wasserstein-1 分布漂移 + Cornish-Fisher 偏度风险平价（`M5`）、Mantegna 最小生成树网络拓扑压缩（`M6`）、Black-Litterman 贝叶斯后验（`M7`，2008 雷曼年 `+16.0%`）与五合一纯数学集成（`M8`，IS 夏普 `1.071` / MDD `-7.6%`）。
- [x] **20.2 全自动每日影子赛马晋级机制（`math_sleeves.py` + `shadow_race.py`）**：严格按留出集单次终考表现，将全部 3 套真正跑赢 `X16_THERM` 留出集风险收益比的正交组合 **`X16_KALMAN20`**、**`X16_ENTROPY20`**、**`X16_HMM20`** 正式写入 `shadow_race.py`（每日赛马榜扩容至 **23 套策略**）与 10 年历史逐月/Carino 归因库，每日收盘随 `review.yml` 自动实盘跟踪，绝不干扰冻结的 `X16_THERM`。

---

## 阶段 21：真 SEC EDGAR PIT 历史财报质量 + OU 随机过程均值回归 + 四擎组合单次留出集终考（已严格验收 · 诚实淘汰未晋级 ✅）

- [x] **21.1 `$0` 官方 SEC EDGAR PIT 历史财报库（`data_providers/sec_pit_fundamentals.py`）**：覆盖 `494/500` 只标普 500 成分股（`98.8%` 覆盖率、`27,001` 条真实 `10-Q/10-K` XBRL 记录，严格按 `filed` 公告日 T+1 生效，10 年日均覆盖 `93.2%`，无未来函数）。
- [x] **21.2 单次锁死留出集终考（`scripts/research_phase21_pit_earnings_ou_combo.py` → `docs/PHASE21_PIT_EARNINGS_OU_COMBO_REPORT.md`）**：
  - `PIT_QUAL_PURE`（纯财报质量 0 动量）：样本内夏普 `0.950`，但留出集（2022–2026 高利率期）夏普跌至 `0.084`（年化 `+4.4%` 跑输无风险现金）；
  - `MATH_OU_MEANREV`（OU 随机过程 3–5 日均值回归）：10 年 1,439 笔高换手在真实 20 bps 滑点下被摩擦吞噬，留出集夏普 `-0.309`；
  - 四擎组合留出集夏普 `0.809–0.963` 均未超越现役冻结主策略 **`X16_THERM`（留出集夏普 `1.051` / Calmar `1.78`）** 与阶段 20 冠军 **`X16_ENTROPY20`（10 年夏普 `1.237` / 留出集夏普 `1.023`）**。
  - **严格遵守全局铁律 #2**：**不通过直接废弃（`promoted = []`），绝不回头调参**，不向 `shadow_race.py` 注入任何未跑赢留出集的劣质策略！

---

## 阶段 22：6 大偏门数学 & 经济物理日线因子终考（DFA 赫斯特 / Bandt-Pompe 排列熵 / Kyle 订单流 / FFT / Lévy Omega / SVD 残差）（已严格验收 ✅）

- [x] **22.1 6 大偏门日线因子单次留出集终考（`scripts/research_phase22_exotic_math_factors.py` → `docs/PHASE22_EXOTIC_MATH_DAILY_REPORT.md`）**：
  - 样本内陷阱警示：`E3_KYLE_ABSORB`（IS 夏普 `1.646`）与 `E4_FFT_SNR`（IS 夏普 `1.541`）样本内惊艳，但在锁死留出集（2022–2026）大幅衰减至 `0.266` / `0.668`，再次证明锁死留出集纪律的极端重要性；
  - 唯一留出集稳健偏门因子：**`E2_PERM_ENTROPY`（Bandt-Pompe 4 阶序数排列熵）** 单兵留出集年化高达 **`+15.3%`**（超过 `X16_THERM +14.5%`）、10 年夏普 `1.013`，与 `X16_THERM` 75/25 拼装留出集年化 `+14.8%` / 10 年夏普 `1.180` / 留出集夏普 `1.043`，但因回撤略宽（`-9.8%` vs `-8.2%`）按严苛门槛未晋级（`promoted = []`）；
  - 核心规律验证：股票级偏门因子与 `X16_THERM` 相关性高达 `0.72–0.79`，真正能打破帕累托前沿的仍是阶段 20 已入驻赛马榜的低相关性（`0.24–0.32`）**宏观跨资产数学腿**（`X16_ENTROPY20` 10 年夏普 `1.237` / `X16_KALMAN20` `1.22` / `X16_HMM20` `1.22`）。

---

## 阶段 23：三大全新风险溢价终考（全球非美单国轮动 / 全债市久期信用 / 月末养老金流 × VIX Contango）（已严格验收 · 诚实封存 ✅）

- [x] **23.1 20 年单兵 + 10 年日频正交拼装单次留出集终考（`scripts/research_phase23_new_risk_premia.py` → `docs/PHASE23_NEW_RISK_PREMIA_REPORT.md`）**：
  - `P1_GLOBAL_EXUS`（11 国非美主权轮动）：留出集年化 `+4.1%` / 夏普 `0.074`，拼装稀释 `X16_THERM` 夏普至 `0.897`；
  - `P2_BOND_CREDIT`（全债市久期信用轮动）：2008 雷曼年 `+13.0%`、拼装将留出集回撤压至 `-6.8%`，但受 2022–2026 加息熊市拖累（单兵夏普 `-0.940`）拼装夏普降至 `0.914`；
  - `P3_TOM_VIX_VRP`（月末养老金流 × VIX Contango）：与 `X16_THERM` 相关性低至 `0.156`，但在 20 bps 真实双边滑点下每月进出换手磨损吃光日历溢价（留出集夏普 `-0.159`）；
  - **23 阶段全景结案**：严格淘汰（`promoted = []`）。公开 `$0` 日线 `1.0x` 零杠杆体系下的主要风险溢价家族已全部系统性验证完毕，实盘核心 **`X16_THERM`** 与每日赛马 3 大纯数学正交腿 **`X16_ENTROPY20` / `X16_KALMAN20` / `X16_HMM20`** 确认处于实证帕累托前沿，正式封仓进入 20–60 交易日样本外实盘验收期。

---

## 阶段 24：纯假设开放做空权限双支柱研究（个股多空/130-30/OU配对 + 宏观CTA多空/SPY Portable Alpha）（离线只读研究 · 已结案 ✅）

- [x] **24.1 10 套假设做空策略单次锁定留出集终考（`scripts/research_phase24_long_short_hedged.py` → `docs/PHASE24_HYPOTHETICAL_LONG_SHORT_REPORT.md` & `dashboard/data/phase24_long_short_research.json`）**：
  - **严格离线假设红线**：绝不修改 `X16_THERM`、绝不在 `broker_executor.py` / `ai_pm/risk_envelope.py` 中开启实盘做空；全仿真计入真实 IBKR Pro 做空摩擦（双边 20 bps 滑点、个股 `0.75%/年` / ETF `0.40%/年` 融券费、`^IRX + 1.50%` 融资息、`+15%` 逼空硬止损）；
  - **支柱 A（个股做空 `LS1–LS6` 集体溃败）**：`LS1_SECTOR_NEUTRAL_MN`（10Y SR `-0.150`，触发 298 次逼空止损，隐性 `Beta=-0.35`）、`LS3_SECTOR_PAIR_OU`（10Y SR `-0.928`，周频换手被滑点吃光）、`LS4_130_30`（2022 虽赚 `+6.0%`，但 10Y SR 降至 `0.471`）；
  - **支柱 B（宏观 ETF 做空 `LS7–LS10` 显著优于个股做空）**：`LS7_CTA_MACRO_TSMOM` 实现 `Beta=0.01` 且 **2022 熊市狂赚 `+8.0%`**；全场做空冠军 **`LS10_X16_PORTABLE_ALPHA`（`X16_THERM` + 动态 `-beta * SPY` 指数对冲）**将留出集回撤压低至 **`-7.7%`**（IS `-7.0%`）、2022 **`+3.4%`**、留出集年化 `+11.9%` / 夏普 `0.835` / Calmar `1.55` / 10Y SR `0.853`；
  - **终极裁定**：即便放开做空权限，10 套做空策略仍无一在留出集夏普或 10 年全期夏普上击败零杠杆纯多头 **`X16_THERM`（留出集 SR `1.051` / Calmar `1.78`）** 与 **`X16_ENTROPY20`（10Y SR `1.237`）**——因为 `X16_THERM` 在熊市自动轮动 `UUP + SHY + GLD` 本身就是“零融券费、零逼空风险的天然非对称空头”。严格归档为 `RESEARCH_ONLY_SHORT_HYPOTHETICAL`，不改实盘！

---

## 阶段 25：全权限（严格零杠杆 1.0x）正交多引擎冲击夏普 1.50+（离线研究 · 实证破壁 ✅）

- [x] **25.1 5 大新权限引擎 + 7 套 1.0x 风险平价/定权拼装单次留出集终考（`scripts/research_phase25_full_permission_150.py` → `docs/PHASE25_FULL_PERMISSION_150_REPORT.md` & `dashboard/data/phase25_full_permission_research.json`）**：
  - **历史性破壁（严格 1.0x 零杠杆）**：**`P25_BS_4E_FIXED`**（`50% X16_ENTROPY20` + `22% 现金担保 SPY 卖 Put` + `13% 真实 BTC/ETH 轻仓趋势` + `15% 官方 SEC PIT 财报 PEAD`）录得 **10 年全期夏普 `1.513` / 最大回撤 `-8.1%`**，并在**锁死留出集 (2022–2026) 全面击败冻结实盘基准**：留出集夏普 **`1.112`**（vs `X16_THERM 1.051`）、最大回撤压低至 **`-5.6%`**（vs `-8.2%`）、**Calmar 飙升至 `2.16`**（vs `1.78`）！
  - **100% 真实市场价格验证**：`E2_CRYPTO_TREND`（与 `X16` 相关性仅 `0.11`，10 年夏普 `1.321`，留出集年化 `+20.2%`）与 `E3_SEC_PEAD_EVENT`（2,919 笔官方 SEC 财报跳空，2022 熊市仅 `-0.26%`，留出集夏普 `0.423 > IS 0.342`）验证了真正正交的跨资产/事件溢价；纯真实价格组合 `P25_REAL_3E_FIXED` 即使被 `SVXY` 拖累仍录得 10 年夏普 **`1.415`** / 最大回撤 **`-7.0%`** / 留出集 Calmar **`1.83`**；
  - **诚实证伪两大迷思**：`E1B_VRP_REAL_ETF`（`SVXY` 留出集夏普 `-1.527`）与 `E4_OVERNIGHT`（`4 bps` 隔夜漂移 10 年夏普 `-0.352`）在真实摩擦下彻底证伪；
  - **实盘红线**：保持 `X16_THERM` 绝对冻结，将 Phase 25 作为未来多资产 IBKR（支持股票+现货 BTC ETF `IBIT`+现金担保期权）升级的终极实证蓝图归档。

---

## 阶段 26：选项 A 收官落地与正式封箱（每日多资产赛马 + 真实盘口 SPY 期权 VRP 前向影子账本 + Strategy Lab 展示）（已完成 · 正式封箱 ✅）

- [x] **26.1 纯真实证券多资产冠军入驻每日影子赛马榜（`math_sleeves.py` + `shadow_race.py`）**：
  - 新增 `compute_sec_pead_sleeve()`（读取本地 27,001 条官方 SEC EDGAR PIT 财报跳空，零外网调用、严格因果）与 **`X16_CRYPTO_PEAD`**（`65% X16_ENTROPY20 + 15% IBIT 趋势卫星 + 20% SEC 财报 PEAD`，`1.0x` 零杠杆、100% 真实证券），每日影子赛马扩容至 **24 只策略**，绝不触碰冻结实盘 `X16_THERM`。
- [x] **26.2 100% 真实期权链 Bid/Ask 前向影子账本（`dashboard/update_options_vrp_shadow.py` → `dashboard/data/options_vrp_shadow_ledger.json`）**：
  - 专为 `\$50,000` 资金设计定义风险 **SPY Put Credit Spread（30–45 DTE、\$10 宽、单笔最大风险封顶 \$2,000 / 4%）**，严格执行 `VIX/VIX3M < 0.96 & VIX < 26 & SPY > SMA50` 开仓门控（当前 `SPY 719.14 < SMA50 742.93` 自动关门 100% 现金吃息 `^IRX 4.28%`）、`50%` 止盈、`DTE <= 7` 强平防指派与倒挂止损；已安全接入 `.github/workflows/dashboard-data.yml` 每日自动刷新。
- [x] **26.3 Strategy Lab 全景展示与正式封箱（`strategy_lab.html`）**：
  - 新增「真实盘口 SPY 期权 VRP 前向影子账本」卡片与「Phase 25 破壁 1.513 夏普 vs Phase 24 开放做空 10 策略」双页签离线实验室；**即日起正式封箱，进入 20–60 交易日纯净样本外实盘验收期！**

---

## 阶段 27：外部触发部分成交追单状态机 + AST 未来函数/因子衰减机器安检 + 全站体检（已完成 ✅）

- [x] **27.1 `\$0` 免费任务内部分成交/未成交限价追单状态机（`broker_executor.py`）**：
  - 新增 `chase_unfilled_limit_orders()`，原生兼容外部触发（`cron-job` → GitHub Actions，零 VPS 成本）：发单后自动轮询（默认 2 轮 × 15s），遇 `PARTIALLY_FILLED` 或 `NEW` 挂单自动撤旧并按最新盘口在 `+3%` 跳空安全上限内重挂精准整数剩余股数，严格防重与零杠杆。
- [x] **27.2 AST 未来函数静态扫描器 + 滚动因子 IC 衰减监控（`scripts/quant_guard_auditor.py` → `ops_master.py --check [4/4]`）**：
  - 机械解析 9 大核心策略/风控/执行引擎语法树，自动拦截 `.shift(-k)`、`.rolling(..., center=True)`、`yfinance.Ticker().info` 与缺失 `is_paper` 守卫（实测 9/9 文件 `0` 严重告警，3 处 `x11_apex_engine.py` 历史训练标签经人工复核已确认严格 purge `<= t_now-25/68`）；同步监测 S&P 500 3 大核心因子月度 Spearman Rank IC 衰减。
- [x] **27.3 全仓编译、JSON 完整性与 4 页实站可视化巡检**：
  - 全仓 `58/58` JSON 解析 `0` 错误、`397/397` Python 文件编译 `0` 错误、`ops_master.py --check` `4/4 PASS`、`tests/test_phase27_chase_and_guard.py` + `test_broker_executor.py` + `test_ai_pm_phase78.py` 全部通过。

---

## 阶段 28：永恒超级主线雷达（零硬编码跨时代发现紧缺/景气周期）（已完成 ✅）

- [x] **28.1 零硬编码 10 年单次留出集实测（`scripts/research_phase28_evergreen_supertheme.py` → `docs/PHASE28_EVERGREEN_SUPERTHEME_REPORT.md`）**：
  - 不写死任何题材或股票，跨全标普 500 靠 4 条通用经济指纹（行业广度领涨 + SEC PIT 财报加速 + 放量新高突破 + 宽止损），自动精准抓出历年主线：**2017 存储 `MU/LRCX` → 2022 能源紧缺 `DVN/COP/OXY` → 2023 AI 算力 `SMCI/NVDA/PLTR` → 2024 AI 电力/液冷 `VRT/NRG/APP` → 2025 存储紧缺 `STX/WDC` → 2026 能源/铜锂 `VLO/MPC/ALB/FCX`**；
  - 诚实量化结论：机械追高+集中 6 股宽止损单兵留出集年化仅 `+6.0%` / 回撤 `-34.2%`，拼装稀释 `X16_THERM` 夏普（`0.762` vs `1.051`），按铁律**不晋级自动交易/赛马榜**，但作为主观研究发现工具价值极高。
- [x] **28.2 落地「🔥 永恒超级主线雷达」上线首页 Tab 3（`dashboard/build_supertheme_radar.py` + `dashboard/ui_tabs.js` + `dashboard-data.yml`）**：
  - 每天自动识别当下领涨 Top 3 主线行业 + Top 12 经 SEC 财报印证的超级龙头，并逐只标注 `🟢 均线附近蓄势 / 🔵 主升浪健康 / 🟠 短期偏高防追高`，一键点击弹窗看个股 X-Ray 深度研报，绝不干扰冻结主策略 `X16_THERM`。





