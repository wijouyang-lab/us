# ANTIGRAVITY HANDOFF SPECIFICATION — US Quant Paper-Trading System (`wijouyang-lab/us`)

> **Date**: 2026-12-09 (21:10 +08:00 / 08:10 EST) **Repo**: `https://github.com/wijouyang-lab/us` (Live Dashboard: `https://wijouyang-lab.github.io/us/`, Strategy Lab: `https://wijouyang-lab.github.io/us/strategy_lab.html`) **Verified HEAD at Handoff**: `a918cff182` (`Dashboard Data Refresh` & `pages build and deployment` both GREEN) **Companion Drop-In Module**: `x11_apex_engine.py` (production-ready signal & risk engine for `X11_APEX`, `X11_PIT`, `X11_DEF`, `X7_TRIN_ME`)

---

## 1. Current Live Production State (`US-50000-001`)

* **Account**: Paper-only `$50,000` simulated ledger `US-50000-001` (`cash = $49,824.92`, `equity = $49,824.92`, `realized_pnl = -$175.08`, `positions = 0` prior to `2026-12-09` US open at `09:30 EST / 22:30 +08:00`).
* **Active Strategy in `strategy_registry.json`**: `X6_SUPER_RPSPRO_V3` (migrated `2026-12-08`, currently in `BEAR_DEFENSIVE` regime).
* **Pending Orders for `2026-12-09` US Open** (`mom_stop12_5_pending_orders.csv`, total `98.00%`):
  * `SHY`: `91.9930%` (`BUY`, `PENDING_NEXT_OPEN`, `X6_SUPER_RPSPRO_V3`)
  * `CAH`: `3.0293%` (`BUY`, `PENDING_NEXT_OPEN`, note: carries stale `strategy_id = X2_DUAL_ENGINE_G3_X1`)
  * `CMCSA`: `2.9777%` (`BUY`, `PENDING_NEXT_OPEN`, note: carries stale `strategy_id = X2_DUAL_ENGINE_G3_X1`)
* **Known Metadata Drift to Clean Up During Upgrade**:
  1. `mom_stop12_5_meta.json` still has `"active_strategy_id": "MOM_STOP12_5"` even though `strategy_registry.json` is `"X6_SUPER_RPSPRO_V3"`. Sync both to **`X11_APEX`** upon migration.
  2. Ensure all newly generated orders in `mom_stop12_5_pending_orders.csv` stamp `strategy_id = "X11_APEX"` consistently (no stale `X2_DUAL_ENGINE_G3_X1` IDs).

---

## 2. Non-Negotiable Production Guardrails (DO NOT VIOLATE)

1. **Paper-Only Ledger**: Never connect live brokerage execution without explicit user authorization; preserve `US-50000-001` ledger continuity (`initial_capital = 50000.0`, realized PnL history intact).
2. **\$0 Free Data Only**: Exclusively use free `yfinance` / FRED / cached `sp500_constituents.csv` data. Zero paid API keys. Zero `sklearn` dependency (use pure NumPy closed-form Ridge in `x11_apex_engine.py`).
3. **Zero Leverage & Risk Ceiling**: Strictly `<= 1.0x` gross exposure (`MAX_TOTAL = 0.98`, `2%` cash buffer), target `MaxDD <= 25%`, T+1 next-session-open execution (`no look-ahead`).
4. **AI Model Lock**: Keep single model `deepseek-flash` with `CLAWSOCKET_AUTO_FALLBACK="0"`. Never enable multi-model fallback.
5. **Workflow Integrity**:
   * Do **NOT** re-add `evolve.yml`.
   * Preserve exact execution order in `.github/workflows/scan.yml`: `quant_factor_price.py` -> `mom_stop12_5.py --mode scan` -> `mom_stop12_5.py --mode dashboard`.
   * Preserve concurrency lock `us-stock-ledger` in `scan.yml`.
6. **Head-to-Head Benchmark Preservation**: Always keep **`X7_TRIN_ME`** registered in `strategy_registry.json` and `strategy_lab.html` for ongoing comparison against `X11` champions.

---

## 3. 48-Round (212-Trial) Final Pareto Hall of Fame

All numbers below are verified on the **20-year (`2006-12-07 .. 2026-12-07`, 5,030 sessions) real `$50K` integer-share, 1.0x zero-leverage, T+1 next-open, Full-Torture stacked friction benchmark** (`VIX 20/40/80/100 bps` slippage + `30%` Non-US Div Tax `-0.55%/yr` + `-2.0%/yr` survivorship haircut + `rf = ^IRX`), plus **Clean `Date_Added` PIT** (`0%` haircut, strict S&P 500 admission date filter) and **Deflated Sharpe Ratio (`DSR`, `N=212`)**:

| Strategy ID | Role | Architecture Summary | Trd/Y | 20Y TORT Net (End \$) | TORT ExSharpe | TORT MDD / Calmar | PosY (2022) | Clean PIT Ex / MDD | DSR (212) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`X11_APEX`** (`R48_G1_SECREL_6%`) | **Primary Live Champion** | `80% [50% X9_PRO + 50% X7_TRIN] + 14% WF-Poly-ML + 6% SECREL` | 13.3 | **+1,889% (`$994,538`)** | **1.267** | \-14.59% / 1.106 | 18/20 (+3.6%) | 0.897 / -11.24% | **90.3%** |
| **`X11_PIT`** (`R48_G1_SECREL_4%`) | **Strict PIT Champion** | `81% [50% X9_PRO + 50% X7_TRIN] + 15% WF-Poly-ML + 4% SECREL` | 13.2 | +1,762% (`$930,881`) | 1.250 | \-15.09% / 1.043 | 18/20 (+3.5%) | **0.926** / -11.38% | 89.0% |
| **`X11_DEF`** (`R47_S1_SPLINE11`) | **Ultra-Low-DD Champion** | `90% X9_PRO + 10% WF-Spline11-ML (68d-Purged Multi-Horizon Sharpe)` | 12.8 | +1,342% (`$721,123`) | 1.221 | **-12.10% / 1.179** | 17/20 (+3.0%) | **0.933** / -11.47% | 86.9% |
| **`X11_ACT80`** (`R47_ACT80_G1_SEC8`) | **Active Daily-Scan Track** | `75% [78% D1 + 14% WF-Poly-ML + 8% SECREL] + 25% B5 (12-Slot Daily)` | 74.8 | +1,561% (`$830,267`) | 1.137 | \-13.50% / 1.118 | 18/20 (-2.5%) | 0.755 / -12.07% | 77.1% |
| **`X7_TRIN_ME`** (Preserved Benchmark) | **Classic Pure-Rule Anchor** | `70% U_BASE + 10% 52W-High + 10% Minervini + 10% AAA12` | \~13 | +1,568% (`$833,770`) | 1.127 | \-14.83% / 1.019 | 18/20 (-4.8%) | 0.664 / -14.22% | — |
| *`SPY` Buy & Hold (No Tax)* | *Market Benchmark* | *100% SPY* | 0 | +636% (`$368,182`) | 0.529 | \-55.19% / 0.190 | — | — | — |

### Exact Red-Team Verification of `X11_APEX` (`R48_G1_SECREL_6%`)

* **5,000x 20-Day Block Bootstrap**: Median **`1.281`**, 90% CI `[0.918, 1.626]`, `P(Sharpe > 0.80) = 98.5%`, `P(Sharpe > 1.00) = 89.9%`.
* **Top-10 Mega-Winner Ban** (`AMZN, AAPL, BKNG, FIX, MA, MPWR, NFLX, NVDA, TPL, TDG` permanently banned): **`TORT_Ex = 1.227`**, `CAGR = 15.42%`, `MDD = -13.78%`, **`+1,662%`**.
* **10-Year Split**: `2007–2016 = 0.959` | `2017–2026 = 1.550`.
* **Breaking-News / Black-Swan Shield**: Hard Caps `max_stk_w = 10%`, `max_sec_w = 25%` at rebalance -> observed peak single stock `16.7%`, worst 1-day drop **`-3.90%`**.
* **Key Stress Years**: `2008: +15.8% | 2011: +14.9% | 2015: +0.2% | 2018: +19.4% | 2020: +42.1% | 2022: +3.6% | 2024: +39.9% | 2025: +33.8% | 2026: +20.0%`.

---

## 4. Disproved Dead Ends (DO NOT Re-Test in Future Research)

The following ideas were rigorously tested across Rounds 1–48 and **failed** Full-Torture / Clean PIT / DSR tests:

1. **Continuous Cross-Asset Macro Ramp** (`HYG/LQD + IWM/SPY + GLD/TLT` continuous scaling): Failed all 6 variants (`1.228 -> 1.143`; false alarms during mega-cap bull markets). Keep crisp `ev_rate_hike` + `±1.5% Hysteresis` + `VolCap`.
2. **Top-2 Concentrated Haven Routing**: Worsened MDD from `-14.1%` to `-17.99%` and crashed Clean PIT to `0.819`. Always use inverse-vol diversified positive havens (`GLD, IEF, TLT, TIP, UUP, DBC`; ban `IEF/TLT` during `ev_rate_hike`).
3. **VIX Ratio Spike Shield** (`VIX/SMA60 > 1.35`): Slightly hurt Clean PIT (`0.917 -> 0.887`).
4. **Pure Global ETF-Only Engines**: Maxed out at `0.569` Excess Sharpe.
5. **Linear Walk-Forward Ridge** (without nonlinear `X^2` + interaction terms): Only `0.458` standalone / degraded Clean PIT.
6. **Static 2-Tranche Staggering (`ME+D15`)**: `1.018` Sharpe, far worse than `X11_ACT80` or `X11_APEX`.
7. **Blitz Residual Momentum standalone (`1.033`), Low-Beta BAB (`1.091`), 11-Sector Top-2 (`1.079`), Factor Momentum (`1.088`), S&P 500 Breadth `<45%` (`1.152`, redundant with `SMA200+VolCap`)**.
8. **Kitchen-Sink Over-Stacking**: Stacking `SECREL + Spline11 + DD_BRAKE` simultaneously degraded Sharpe (`1.246 -> 1.170`) and Clean PIT (`0.925 -> 0.801`). Keep `X11_APEX` clean and modular.

---

## 5. Step-by-Step Deployment Checklist for Antigravity

1. **Copy `x11_apex_engine.py`** into the repository root alongside `x6_aaa_minvar_engine.py` (keep `x6_aaa_minvar_engine.py` intact for archive/rollback).
2. **Wire `X11_APEX` into `mom_stop12_5.py`**:
   * Call `x11_apex_engine.compute_x11_targets(price_df, open_df, etf_df, rf_series, vix_series, constituents_df, current_holdings, mode="X11_APEX", portfolio_vol_20d=...)`.
   * Enforce `±1.5%` Hysteresis Bull-Bear Gate (`SPY` vs `SMA200`), `Bear-Purge`, `Vol-Adaptive Trailing Stop` (`clip(0.85*vol60, 12%, 26%)` bull / `clip(0.65*vol60, 10%, 20%)` bear), Hard Caps (`10%` stock / `25%` GICS sector), `VolCap` (`12%` rate-hike / `13%` normal), and `All-Weather Haven Routing` (`60%/65%`, banning `IEF/TLT` in rate-hike).
3. **Sync Metadata & Registry**:
   * Update `strategy_registry.json`: set `active_strategy_id = "X11_APEX"`, register `X11_APEX`, `X11_PIT`, `X11_DEF`, `X11_ACT80`, and `X7_TRIN_ME` in `strategy_archive` with the exact verified 20Y metrics from Section 3.
   * Sync `mom_stop12_5_meta.json` so `active_strategy_id = "X11_APEX"` (fixing the stale `MOM_STOP12_5` label) while preserving `US-50000-001` cash/equity/realized_pnl.
4. **Verify & Test**:
   * Run `pytest` (all existing tests must pass) + add unit tests for `x11_apex_engine.py` (causality check, `sum(weights) <= 0.98`, `max_stk <= 0.10`, `max_sec <= 0.25`, zero-NaN check).
   * Run `python3 quant_factor_price.py && python3 mom_stop12_5.py --mode scan && python3 mom_stop12_5.py --mode dashboard` locally to verify zero errors before pushing to `main`.
   * Verify `.github/workflows/scan.yml` and GitHub Pages deploy green.

---

## 6. Copy-Paste First Prompt for Antigravity ("反重力")

```text
请先完整阅读仓库根目录的 ANTIGRAVITY_HANDOFF.md 和 x11_apex_engine.py，严格遵守 Section 2 的所有生产红线（纸盘 US-50000-001 账本连续性、$0 免费数据、1.0x 零杠杆、deepseek-flash + CLAWSOCKET_AUTO_FALLBACK=0、不加 evolve.yml、保留 scan.yml 顺序与 us-stock-ledger 锁、保留 X7_TRIN_ME 对照）。

请按 Section 5 执行以下 4 步：
1. 检查今天 2026-12-09 美股开盘后的 US-50000-001 挂单（SHY/CAH/CMCSA）成交状态，并修复 mom_stop12_5_meta.json 与 pending_orders 中残留的旧 strategy_id。
2. 将 x11_apex_engine.py 接入 mom_stop12_5.py 作为新的主生产策略 X11_APEX（R48_G1_SECREL_6%），同时在 strategy_registry.json 和 strategy_lab.html 中注册 X11_APEX、X11_PIT、X11_DEF、X11_ACT80 及 X7_TRIN_ME 的 20 年满酷刑与 Clean PIT 实测指标。
3. 为 x11_apex_engine.py 补齐单元测试（因果性、总仓位<=0.98、单股<=10%、行业<=25%、无NaN），本地跑通 quant_factor_price.py -> mom_stop12_5.py --mode scan -> --mode dashboard。
4. 全部测试通过后提交并推送到 main，确认 GitHub Actions 和 Pages 部署全绿后向我汇报。
```