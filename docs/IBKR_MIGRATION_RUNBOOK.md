# IBKR（盈透证券）实盘/模拟盘迁移操作手册

本仓库执行层 [`broker_executor.py`](../broker_executor.py) 与券商适配器 [`brokers/ibkr_paper.py`](../brokers/ibkr_paper.py) 已完成解耦，从 **Alpaca Paper** 切换到 **IBKR** 无需修改任何 `X16_THERM` 策略逻辑，只需走完下面 4 步清单。

## 一、迁移前硬性准入门槛（先在 Alpaca Paper 达标）
1. `performance.html` 上 OOS 样本外观察满 **20–60 个交易日**；
2. 双账本最大净值漂移 `< 1.0%`、平均成交滑点 `< 30 bps`、Kill Switch 误报 `0` 次；
3. 本地与券商均已切换为 **100% 整股模式**（IBKR 标准限价/止损/MOC 单不支持碎股）。

## 二、IBKR 适配器内置安全护栏（`brokers/ibkr_paper.py`）
- **三道物理锁**：仅允许 `127.0.0.1` / `localhost` 网关地址；仅允许 `DU*` 模拟账号（`U*`/`F*`/`I*` 实盘号会被 `SAFETY_BLOCK` 拒绝，直到你未来明确审批切实盘）；强制整股校验（传入小数股直接抛 `ValueError`）。
- **防盘前盘后滑点**：所有 `LMT`（限价保护单）、`MOC`（收盘集合竞价）、`STP`（`-15%` GTC 硬止损单）均显式锁定 `outsideRth=False`。
- **自动会话保活**：支持 `/tickle` 保活与 `502/503/504` 自动重试。

## 三、本地 10 分钟 IBKR Paper 迁移演练步骤
1. **先跑离线零资金演练**（验证锁、整股、三类订单格式）：
   ```powershell
   python scripts/ibkr_migration_drill.py
   ```
2. **下载并启动官方 IBKR Client Portal Gateway**（本地运行于 `https://127.0.0.1:5000`），浏览器登录你的 IBKR 模拟盘 `DUxxxxxxx`。
3. **设置本地环境变量并执行只读同步**：
   ```powershell
   $env:IBKR_PAPER_ACCOUNT_ID="DUxxxxxxx"
   $env:IBKR_GATEWAY_URL="https://127.0.0.1:5000/v1/api"
   python broker_executor.py --broker ibkr_paper --sync-only
   ```
4. **验证净值与持仓正常后，美东 `09:35–09:45 ET` 跑一次模拟下单**：
   ```powershell
   python broker_executor.py --broker ibkr_paper --execution-mode limit
   ```

## 四、未来切真金白银（Live `U*`）前的最后一步
- 建议先用 IBKR Paper (`DU*`) 连续无故障运行 **10 个交易日**；
- 确认电脑/VPS 网关保活与 `ntfy` 手机告警畅通后，再单独新建 `brokers/ibkr_live.py`（独立人工二次确认开关，永不破坏纸账户适配器）。
