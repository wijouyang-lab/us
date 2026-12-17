# 手机秒级推送告警配置指南（`$0` 免费 · 零注册）

仓库已内置轻量级多通道推送模块 [`notifications/alert_dispatcher.py`](../notifications/alert_dispatcher.py)（纯 Python 标准库，未配置任何 Secret 时自动静默跳过，绝不影响实盘/模拟盘或 CI）。

## 何时会自动推送到你手机？
1. **🚨 Kill Switch 硬熔断触发**（数据陈旧、疑似拆股脏数据、同日重复单、净值漂移 > 1.5% → 立即中止下单并最高优先级告警）
2. **⚡ Alpaca Paper 模拟盘真实成交 / 挂单回执**（买入/卖出标的、限价单价格、风控拦截或 `-15%` 盘中硬止损挂单更新）

## 方案 A（最推荐 · 30 秒搞定）：`ntfy` 免费开源 App
1. 手机应用商店（iOS / Android）安装免费开源 App **`ntfy`**（[github.com/binwiederhier/ntfy](https://github.com/binwiederhier/ntfy)），无需注册账号。
2. 在 App 里点 `+` 订阅一个**只有你自己知道的随机私密主题名**（例如 `us-quant-x16-9f4k2m8p`，请勿用简单词避免被别人订阅）。
3. 打开 GitHub 仓库 → `Settings` → `Secrets and variables` → `Actions` → `New repository secret`：
   - Name: `NTFY_TOPIC`
   - Secret: 填入你刚取的私密主题名。
4. 完成！无需改任何代码。

## 其他可选免费通道（任选一个或多个填入 GitHub Secrets）
- **iOS Bark**：新增 Secret `BARK_URL` = `https://api.day.app/<你的BarkKey>`
- **Telegram Bot**：新增 `TELEGRAM_BOT_TOKEN` 与 `TELEGRAM_CHAT_ID`
- **微信 PushPlus**：新增 `PUSHPLUS_TOKEN`
- **Discord**：新增 `DISCORD_WEBHOOK_URL`
