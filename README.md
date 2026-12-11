# us —— 美股全天候量化模拟交易与策略实验室

- **在线实时看板**：https://wijouyang-lab.github.io/us/
- **18 策略实验室**：https://wijouyang-lab.github.io/us/strategy_lab.html
- **当前活跃主策略**：**`X15_APEX`**（`1.0x` 零杠杆 · 20 年全折磨夏普 `1.270` / NoHC `1.355` / Clean PIT `1.067` / 最大回撤 `-9.77%`）
- **双轨模拟运行**：CSV 理论账本（`US-50000-001`）+ 物理隔离 **Alpaca Paper 真实券商模拟盘**（可插拔支持 **IBKR Paper**）

## 核心模块

| 模块 | 职责 | 驱动工作流 |
|---|---|---|
| `quant_factor_price.py` | 免费拉取 S&P 500 + 宏观/行业/避险 ETF + `^VIX`/`^IRX`/`IBIT` 日线 OHLCV | `scan.yml` / `review.yml` |
| `x15_engine.py` | `X15_APEX` 生产策略大脑（Barra-SemiCov + CTA-MinVar + 多尺度切线 + 5 因子牛熊温度计） | `mom_stop12_5.py` / `shadow_race.py` |
| `mom_stop12_5.py` | 因果 `T+1` 理论纸面账本（`--mode scan/execute/mark/dashboard`） | `scan.yml` / `review.yml` |
| `broker_executor.py` | 券商无关的 4 道防黑天鹅护栏执行引擎（宏观熔断、+3% 限价帽、-7% 暴跌取消、-15% GTC 止损） | `alpaca-paper.yml` / `review.yml` |
| `brokers/alpaca_paper.py` | 物理纸账户锁定的 Alpaca Paper 适配器（强制 `PK...` + `paper-api`） | `broker_executor.py` |
| `brokers/ibkr_paper.py` | 物理纸账户锁定的 IBKR Client Portal 适配器（强制 `DU...` + `127.0.0.1`） | `broker_executor.py --broker ibkr_paper` |
| `shadow_race.py` | 18 条策略每日因果影子赛马（含 `X16_THERM`、`X16_THERM_IBIT5`、`X15_LEV14` 等） | `review.yml` |
| `scripts/reconcile_audit.py` | CSV 理论账本 vs 真实券商模拟盘自动对账、滑点与上线门控审计 | `alpaca-paper.yml` / `review.yml` |

## 快速命令

```powershell
# 运行全量核心回归测试（Windows 推荐带 --basetemp）
python -m pytest --basetemp=.pytest_tmp/run tests/test_ibkr_adapter.py tests/test_broker_executor.py tests/test_x15_engine.py tests/test_mom_stop12_5.py -q

# 运行 CSV vs 券商双账本对账审计
python scripts/reconcile_audit.py --summary
```

## 重要文档

- **策略与运维总手册（架构图 / 每日时间表 / 晋升门槛 / 排错速查）**：[docs/OPERATIONS_MANUAL.md](docs/OPERATIONS_MANUAL.md)
- **IBKR Paper 5 分钟迁移与实盘前 30 天核对清单**：[docs/IBKR_MIGRATION_CHECKLIST.md](docs/IBKR_MIGRATION_CHECKLIST.md)
- **生产红线与铁律**：[GEMINI.md](GEMINI.md)
