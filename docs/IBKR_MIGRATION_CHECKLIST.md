# IBKR Paper 迁移与上线清单 (`IBKRPaperAdapter`)

本系统已经采用**策略引擎与券商彻底解耦**架构：
- **策略大脑**（`x15_engine.py` + `mom_stop12_5.py`）只输出目标权重；
- **统一风控执行层**（`broker_executor.py`）统一执行 4 道防黑天鹅护栏（宏观熔断、+3% 限价帽、-7% 暴跌取消、先卖后买 + 仅整数股 + 个股 -15% GTC 硬止损）；
- **可插拔券商适配层**（`brokers/alpaca_paper.py` / `brokers/ibkr_paper.py`）只需切换 `--broker` 参数，**零改动任何策略与风控代码**。

---

## 1. 三重物理纸账户安全锁（绝不误触真钱）

`brokers/ibkr_paper.py` 内置 3 道不可绕过的物理安全锁：
1. **仅允许 `DU` 开头纸账户**：IBKR 模拟账号固定以 `DU` 开头（实盘账号为 `U`/`F`/`I` 开头），传入任何非 `DU` 账号立即抛出 `SAFETY_BLOCK` 拒绝启动。
2. **仅允许本机网关（`127.0.0.1` / `localhost`）**：拒绝连接任意远程地址，防止凭证泄露或误连远端实盘网关。
3. **仅允许整数股限价单 / 止损单**：与 Alpaca Paper 和未来 IBKR 实盘保持 100% 仓位一致，杜绝碎股和市价裸单滑点。

---

## 2. 5 分钟接入 IBKR Paper 步骤

1. **下载官方 Client Portal Gateway**（零额外 Python 依赖，只需内置 `requests`）：
   - 从 IBKR 官网下载 `clientportal.gw.zip` 并解压到本机或你自己的低配 VPS。
   - 运行 `bin/run.bat root/conf.yaml`（Windows）或 `bin/run.sh root/conf.yaml`（Linux/macOS），启动在 `https://127.0.0.1:5000`。
2. **浏览器登录纸账户**：
   - 打开 `https://127.0.0.1:5000`，使用你的 **IBKR Paper Trading 独立模拟账号（`DU...`）** 登录。
   - 确认页面显示 `Client login succeeds`。
3. **设置环境变量并先跑只读同步**：
   ```powershell
   $env:IBKR_PAPER_ACCOUNT_ID = "DU1234567"   # 替换为你的 DU 模拟账号
   # 可选：若修改了端口，设置 $env:IBKR_GATEWAY_URL = "https://127.0.0.1:5000/v1/api"
   python broker_executor.py --broker ibkr_paper --sync-only
   ```
4. **盘中执行一次真实纸盘同步**（美东 `09:40` 开盘后）：
   ```powershell
   python broker_executor.py --broker ibkr_paper
   ```

---

## 3. 未来从模拟盘切换实盘前的 30 天核对清单

- [ ] **双账本对账 30 天**：在首页「CSV 理论账本 vs 真实券商模拟盘对账栏」连续观察 1 个完整月末调仓周期，确认持仓标的 100% 对齐、净值偏差 `< 0.5%`、平均成交滑点 `< 20 bps`。
- [ ] **护栏演练通过**：确认 `-15%` GTC 个股硬止损单已自动挂在券商服务器端（避险 ETF 自动豁免）。
- [ ] **独立会话保活**：IBKR Client Portal Gateway 会话约 24 小时超时（且每日需重新 2FA 登录或部署 IBeam 容器保活），切换前请确保定时保活稳定运行一周无断连。
- [ ] **小资金灰度**：真正上实盘时，务必使用**独立的小资金账户**先跑 1–2 个月，确认成交、股息扣税与报表全部吻合后再逐步放大资金。
