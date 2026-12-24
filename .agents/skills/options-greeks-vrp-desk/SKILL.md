---
name: options-greeks-vrp-desk
description: Institutional options pricing, Greeks risk auditing, IV surface / Put-Call Wall analysis, and defined-risk Variance Risk Premium (VRP) credit-spread management skill inspired by VoltAgent/quant-analyst. Use whenever analyzing US equity/index options, auditing VRP shadow ledgers, or modeling option overlays.
---

# Options Greeks, Volatility Surface & Defined-Risk VRP Desk Skill

## 1. Strict Risk & Isolation Guardrails
- **Defined-Risk Only**: Never recommend or code naked short calls or uncapped short puts. Every short option leg MUST be paired with a protective long wing (`width <= $10` on SPY/QQQ) capping worst-case loss explicitly in dollars.
- **Live Strategy Isolation**: Keep all options VRP overlays physically isolated from the frozen zero-leverage spot strategy (`X16_THERM`).

## 2. Volatility & Market Structure Diagnostics
Before opening or evaluating any options position, audit all 5 signals:
1. **VIX Term Structure (`VIX / VIX3M`)**:
   - Contango (`< 0.96`): healthy VRP harvesting environment.
   - Backwardation (`>= 1.00`): panic regime -> block new short-vol entries and trigger protective unwinds.
2. **Trend Gate**: Require underlying `Close > SMA50` before selling Put Credit Spreads.
3. **IV vs Realized Vol (VRP Spread)**: Compare 30–45 DTE ATM IV against 20D/60D realized volatility; avoid selling options when `IV < RV` (negative VRP).
4. **Dealer Positioning & Walls**: Identify Open-Interest **Put Wall** (major support), **Call Wall** (major resistance), **Put/Call Ratio (OI)**, and days until monthly **OPEX** (Gamma pinning effect).
5. **Real Bid/Ask Pricing**: Always price entries at `Bid` (short) / `Ask` (long) or conservative midpoint minus spread haircut (`>= $0.05/contract`), never idealized Black-Scholes mid-prices for live shadow accounting.

## 3. Lifecycle & Assignment-Prevention Rules
- **Target DTE**: Enter at `30–45 DTE`, short strike around `0.15–0.20 Delta`.
- **Position Cap**: Maximum defined risk per spread `<= 4%` of portfolio equity; total concurrent defined risk `<= 12%`.
- **Profit Take & Stop**: Close at `50%` max profit OR `2.0x` credit stop-loss OR mandatory close at **`7 DTE`** to eliminate pin risk and early assignment risk.
- **Idle Collateral Yield**: Credit T-bill/money-market yield (`^IRX`) on cash securing spreads.
