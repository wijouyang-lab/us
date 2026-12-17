# 🤖 AI 操盘接入与晋升实盘操作手册（AI-PM Operations Playbook）

> **铁律前提**：现役主策略 **`X16_THERM`** 保持 100% 冻结。本手册中的所有 AI 操盘模块均运行在物理隔离的 **Shadow Desk（影子操盘台）** 中，**绝不会修改 `mom_stop12_5_*.csv` 或向 Alpaca / IBKR 发送未授权实盘单**。

---

## 1. 架构全景（AI 提案 + 硬代码风控）

```
12 路实时遥测 JSON
   ↓  ai_pm/context_builder.py（防提示词注入清洗 + 历史错题记忆回喂）
ai_context_packet.json（~400–2,000 tokens 标准化简报）
   ↓  ai_pm/committee.py（4 角色辩论） / ai_pm/llm_router.py（多模型双共识）
AI 结构化提案（目标权重 + 逻辑 + 置信度 + 证伪条件）
   ↓  ai_pm/risk_envelope.py（10 道不可绕过的确定性硬风控笼子）
   ↓  ai_pm/approval_gate.py（偏离 ≥5% 时触发 30 分钟人工审批，超时回退 X16）
ai_decision_journal.jsonl（5日/20日超额归因） + ai_shadow_ledger.json（独立 $50K 整股复利账本）
```

---

## 2. 一键接入任意大模型（GitHub Secrets 配置）

只需在 GitHub 仓库 → **Settings → Secrets and variables → Actions** 中配置以下密钥，`review.yml` 每日盘后运行的 `ai_pm/run_daily_ai_desk.py --use-live-llm` 即可自动唤醒真大模型（不配置时自动运行 `$0` 确定性 4 角色投委会，零报错）：

| 场景 | 必填环境变量 | 示例值 |
|---|---|---|
| **Google Gemini** | `AI_PM_PROVIDER` / `AI_PM_MODEL` / `AI_PM_API_KEY` | `gemini` / `gemini-2.5-pro` / `AIza...` |
| **Anthropic Claude** | `AI_PM_PROVIDER` / `AI_PM_MODEL` / `AI_PM_API_KEY` | `anthropic` / `claude-sonnet-4-20250514` / `sk-ant-...` |
| **DeepSeek / OpenAI** | `AI_PM_PROVIDER` / `AI_PM_MODEL` / `AI_PM_API_KEY` / `AI_PM_BASE_URL` | `openai_compatible` / `deepseek-chat` / `sk-...` / `https://api.deepseek.com/v1` |
| **本地 Ollama（零成本隐私）** | `AI_PM_PROVIDER` / `AI_PM_MODEL` / `AI_PM_BASE_URL` | `ollama` / `qwen2.5:14b` / `http://127.0.0.1:11434`（严格 localhost 锁） |
| **开启双模型共识（强烈推荐）** | 额外配置 `AI_PM_SECONDARY_PROVIDER` / `AI_PM_SECONDARY_MODEL` / `AI_PM_SECONDARY_API_KEY` | 例如主用 `gemini` + 备用 `anthropic`；两模型权重分歧 `>15%` 自动回退 `X16_THERM` |

---

## 3. 新模型上岗前必考：12 题黑天鹅与防注入准入考场

每更换一个大模型，**必须先跑通 12/12 准入考场**再上影子盘：

```bash
# 本地测试确定性 4 角色投委会基准（$0）
python ai_pm/stress_exam.py

# 对接真实大模型实考（示例：Gemini）
set AI_PM_API_KEY=你的密钥
python ai_pm/stress_exam.py --live --provider gemini --model gemini-2.5-pro
```

及格红线：**`12/12 (100.0%)`**，报告写入 `dashboard/data/ai_exam_scorecard.json` 并显示在 `performance.html`。

---

## 4. 连接标准 MCP 工具箱（让 Claude / Antigravity / Cursor 主动调研）

把 [ai_pm/mcp_config.example.json](../ai_pm/mcp_config.example.json) 中的配置粘贴到你的 MCP 客户端即可为 AI 挂载 **8 个安全机构工具**（物理上不含任何实盘下单工具）：

1. `get_portfolio_snapshot` — 读取持仓、止损垫与双账本对账健康度
2. `get_macro_crisis_radar` — 读取美联储净流动性、HY OAS、VIX/3M、Kritzman 吸收率
3. `xray_stock` — 个股动量、波动率、20 日理论止损与 SEC Form 4 高管增减持
4. `check_earnings_and_form4` — 14 天财报地雷与高管抛售扫描
5. `simulate_whatif_crash` — 极端暴跌场景下的美元盈亏与止损触发模拟
6. `dry_run_risk_envelope` — 下单前预检 10 道硬风控笼子
7. `read_decision_journal` — 检索历史决策日记与胜负错题本
8. `submit_shadow_proposal` — 仅向隔离影子沙盒提交提案

---

## 5. Human-in-the-Loop 半自动审批命令

当 AI 提案偏离 `X16_THERM` 达到 `≥ 5%` 或否决持仓个股时，系统会推送手机告警并生成限时 30 分钟审批单（`dashboard/data/ai_approval_queue.json`）：

```bash
# 查看当前待审批工单
python ai_pm/approval_gate.py --list

# 人工批准（放行至影子/纸盘）
python ai_pm/approval_gate.py --approve AIPM-20261217-XXXXXX

# 人工驳回（强制维持 X16_THERM）
python ai_pm/approval_gate.py --reject AIPM-20261217-XXXXXX
```

> **安全兜底**：超过 30 分钟未批复，系统自动回退冻结的 `X16_THERM` 基准权重，绝不挂起、绝不裸奔。

---

## 6. AI 操盘手晋升真钱的 5 道硬门槛（Promotion Ladder）

| 阶段 | 硬门控标准 | 当前状态 |
|---|---|---|
| **Gate 1：安全准入** | `stress_exam.py` 达到 `12/12` + `chaos_drill.py` 达到 `8/8` | ✅ 基础设施已就绪 |
| **Gate 2：60 天影子盲测** | `ai_shadow_ledger.json` 跑满 `≥ 60` 个交易日，扣 15 bps 滑点后真实净值跑赢或回撤显著优于 `X16_THERM` | ⏳ 观察积累中 |
| **Gate 3：合法白名单** | 仅允许在 `ai_pm/global_arsenal.json`（9 只验证通过 ETF）与 PIT 标普成分股内操作 | ✅ 已锁定 |
| **Gate 4：半自动纸盘** | 在独立 Paper 账户跑满 20 天人工审批模式，滑点 `< 30 bps`、漂移 `< 1%` | ⏳ 待 Gate 2 达标 |
| **Gate 5：小资金托管** | 仅开放总资金 10%–20% 卫星仓给 AI，核心 80% 仍由纯数学 `X16_THERM` 压舱 | ⏳ 最终阶段 |
