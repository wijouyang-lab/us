# 🚨 60 秒极端实盘应急处置手册（Disaster Recovery Runbook）

> 适用场景：AI 操盘异常偏离、券商接口宕机、Kill Switch 误触发、GitHub Actions 并发锁死、极端黑天鹅闪崩。

---

## 情景 1：怀疑 AI 出现异常提案 / 幻觉 → 3 秒一键切断 AI（锁回纯数学 `X16_THERM`）

```bash
python scripts/emergency_halt.py --halt-ai --reason "人工巡检紧急断电"
```
- **效果**：写入 `dashboard/data/ai_emergency_halt.json`。`ai_pm/run_daily_ai_desk.py` 启动前优先检查该标志，一旦处于 `halted=true`，**零大模型调用、零偏离提案，强制 100% 锁定回冻结主策略 `X16_THERM`**。
- **恢复命令**：排查完毕后执行 `python scripts/emergency_halt.py --resume-ai`。

---

## 情景 2：需要紧急撤销券商全部在途挂单（Alpaca Paper / IBKR Paper）

```bash
# 第一步：先乾跑预演查看在途挂单数量（不真撤单）
python scripts/emergency_halt.py --cancel-broker-orders --broker alpaca_paper

# 第二步：确认无误后带 --confirm 真正撤单
python scripts/emergency_halt.py --cancel-broker-orders --broker alpaca_paper --confirm
```
> 若需紧急清仓，请直接登录 Alpaca Paper / IBKR Client Portal 网页端手动点击「Liquidate All」，绝不在应急状态下盲改自动化代码。

---

## 情景 3：账户级 Kill Switch 触发熔断（下单被自动中止）

1. 打开 `performance.html` → 查看 **执行质量与熔断审计** 或 [broker_paper.json](../dashboard/data/broker_paper.json) 中的 `kill_switch.reasons`：
   - **`CORE_DATA_MISSING / STALE`**：说明 `quant_factor_price.py` 未成功更新，手动触发一次 GitHub Actions `review.yml` 补拉行情。
   - **`DIRTY_DATA_JUMP (>45%)`**：某标的疑似拆股未复权或 Yahoo 脏报价，先在 Yahoo Finance 核实是否发生拆股，确认无误再等次日复权数据落盘。
   - **`EQUITY_DRIFT_BREACH (>1.5%)`**：本地 CSV 账本与 Alpaca 净值漂移超限，运行 `python scripts/reconcile_audit.py --summary` 对照逐只持仓股数与均价。
   - **`DUPLICATE_ORDER_SAME_DAY`**：同日已存在有效委托，**切勿重试下单**，直接等收盘对账即可。

---

## 情景 4：GitHub Actions 某条流水线报红或并发卡死

1. 网页顶部点击 **「⚙ 系统监控」** 胶囊（失败时右侧会闪烁 `🚨 警报`），定位具体哪条流水线超时。
2. 严禁修改 `concurrency.group: us-stock-ledger` 或使用 `git push --force`。
3. 等待当前正在运行的 `review.yml` / `dashboard-data.yml` 释放锁（最长 20 分钟自动超时），再从外部 cron-job 或 GitHub Actions 手动重触发。

---

## 情景 5：快速体检命令（随时 5 秒确认系统健康）

```bash
python scripts/emergency_halt.py --status
python scripts/preflight_live_check.py
python scripts/chaos_drill.py --no-write
```
