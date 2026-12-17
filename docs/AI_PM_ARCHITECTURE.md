# 🏛️ 美股量化与 AI 自主操盘全景架构手册（AI-PM Architecture）

> **生产铁律**：现役主策略 **`X16_THERM`**（`US-50000-001` · `1.0x` 零杠杆 · 仅 Paper 盘）与物理隔离的 **AI Shadow Desk** 严格分离；AI 永远只有「提案权」，确定性代码永远掌握「风控审批权与执行权」。

---

## 1. 全系统分层数据流架构

```mermaid
flowchart TD
  A["12 路 $0 免费遥测源<br/>(FRED / SEC EDGAR 8-K+Form4+13F / Yahoo / 5路RSS)"] --> B["ai_pm/context_builder.py<br/>防注入清洗 + 桥水四象限 + 错题记忆"]
  B --> C["ai_context_packet.json<br/>(~400-2000 tokens 严格 PIT)"]
  C --> D1["ai_pm/committee.py<br/>4 角色多智能体辩论 (Bull/Bear/Macro -> CIO)"]
  C --> D2["ai_pm/llm_router.py<br/>Gemini/Claude/DeepSeek/Ollama + 双模型共识"]
  C --> D3["ai_pm/mcp_server.py<br/>15 工具只读/沙盒 MCP 协议层"]
  D1 --> E["scripts/emergency_halt.py<br/>紧急断电红按钮检查"]
  D2 --> E
  E --> F["ai_pm/risk_envelope.py<br/>10 道不可绕过的确定性硬风控笼子"]
  F --> G["ai_pm/approval_gate.py<br/>偏离 ≥5% 限时 30 分钟人工审批 (超时回退 X16)"]
  G --> H["ai_pm/shadow_pm.py + shadow_ledger.py<br/>审计日记 (5D/20D归因) + 独立 $50K 整股复利净值"]
  H --> I["scripts/risk_alert_monitor.py<br/>$0 去重手机推送 + performance.html 实时透明看板"]
```

---

## 2. 15 个标准 MCP 机构工具清单（`ai_pm/mcp_server.py`）

| # | 工具名 | 功能说明 | 权限属性 |
|---:|---|---|---|
| 1 | `get_portfolio_snapshot` | 读取 `X16_THERM` 与 Alpaca 净值、持仓、止损安全垫 | 只读 |
| 2 | `get_macro_crisis_radar` | 读取美联储净流动性、HY OAS、10Y-2Y、VIX/3M、吸收率与新闻情绪 | 只读 |
| 3 | `xray_stock` | 单股 20/63/126 日动量、波动率、20 日理论止损与 Form 4 明细 | 只读 |
| 4 | `check_earnings_and_form4` | 14 天财报地雷与高管公开市场增减持 | 只读 |
| 5 | `simulate_whatif_crash` | 极端暴跌情景下的美元盈亏与硬止损触发模拟 | 沙盒计算 |
| 6 | `dry_run_risk_envelope` | 下单前预检 10 道硬风控笼子 | 沙盒校验 |
| 7 | `read_decision_journal` | 检索历史决策日记与胜负错题本 | 只读 |
| 8 | `submit_shadow_proposal` | 仅向物理隔离的 AI Shadow Desk 提交提案 | 隔离沙盒 |
| 9 | `fetch_sec_8k_alerts` | 读取官方 SEC EDGAR 8-K 突发重大公告（Item 4.02/5.02/2.02 等） | 只读 |
| 10 | `get_macro_surprise_quadrant` | 计算美国宏观预期意外指数（-100~+100）与桥水四象限 | 只读计算 |
| 11 | `analyze_proposed_portfolio_risk` | 纯 NumPy 计算拟建组合 60D 波动、95% VaR/CVaR、SPY Beta、高相关对预警与精确欧拉风险贡献 | 沙盒计算 |
| 12 | `estimate_execution_slippage` | Almgren-Chriss 平方根市场冲击、20D 成交额、执行方式推荐与最大安全资金容量 | 沙盒计算 |
| 13 | `check_market_calendar_and_blackout` | 2026–2028 NYSE 休市日、13:00 ET 半天市（MOC 12:45 截单）与 FOMC/CPI 高波动禁区检查 | 只读 |
| 14 | `audit_ai_calibration_and_bias` | 计算 AI Brier 置信度校准分、过度自信缺口、偏空/偏多偏差与换手滑点磨损 | 只读审计 |
| 15 | `check_wash_sale_risk` | 扫描过去 30 个自然日止损卖亏流水，预警 IRS 洗售税务冲突并给出替代代理 | 只读税务 |

---

## 3. 安全护栏三道纵深防线

1. **输入层防毒（`prompt_sanitizer.py` + `llm_router.py`）**：净化外部新闻中英文 Prompt Injection、剥离推理模型 `<think>` 干扰段、修复畸形 JSON、限制每日 `120,000` Token 预算。
2. **决策层准入（`stress_exam.py` + `risk_envelope.py` + `approval_gate.py`）**：新模型必过 12 道黑天鹅与注入考题（`12/12`）→ 10 道不可绕过硬风控 → 偏离 `≥5%` 必经 30 分钟人工审批（超时自动回退冻结 `X16_THERM`）。
3. **执行层物理锁（`brokers/kill_switch.py` + `broker_executor.py` + `emergency_halt.py`）**：Alpaca `PK` 纸账户锁 + IBKR `DU`/localhost 锁 + 个股 `-15%` / 非现金 ETF `-10%` 永久 GTC 硬止损 + 8 大故障混沌压测（`8/8 PASS`）+ 一键断电红按钮。
