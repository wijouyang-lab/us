---
name: equity-memo-committee
description: Multi-agent institutional equity & portfolio investment committee workflow inspired by TauricResearch/TradingAgents, virattt/ai-hedge-fund, and alirezarezvani/claude-skills/stock-analysis. Use for deep US or A-share stock memos, sector rotation reviews, and adversarial bull/bear portfolio decisions.
---

# Institutional Multi-Agent Equity Memo & Committee Protocol

## Purpose
Eliminate single-perspective confirmation bias by running every stock, ETF, sector, or portfolio decision through a structured **2-Round Adversarial Debate + 3 Legendary Investor Personas + Hard Risk Envelope**.

## Required Committee Architecture
1. **Stage 1 — Grounded Data Snapshot (Zero Hallucination)**:
   - Cite only verified numbers: price vs SMA50/SMA200, 20d/63d relative strength, SEC 10-Q/10-K (or CNINFO annual/quarterly) revenue YoY, net margin, FCF, options IV/PCR/walls (for US), macro liquidity (`Fed Net Liq`, `HY OAS`, Bridgewater quadrant), and Euler risk contribution.
2. **Stage 2 — 3-Persona Legendary Investor Roundtable (`ai-hedge-fund` Protocol)**:
   - **🏛️ Warren Buffett (Moat & Margin of Safety)**: Assess free cash flow durability, ROIC/margin stability, balance sheet fortress, and valuation cushion.
   - **🌊 Stanley Druckenmiller (Macro Liquidity & Right-Tail Trend)**: Assess liquidity tailwinds, sector leadership, earnings acceleration, and asymmetric breakout timing.
   - **🐻 Michael Burry (Contrarian Tail-Risk Audit)**: Hunt hidden concentration risk, crowded consensus, accounting red flags, credit spreads, and 8-K/insider selling warnings.
3. **Stage 3 — 2-Round Bull vs Bear Debate (`TradingAgents` Protocol)**:
   - **Round 1 (Opening Arguments)**: Bull presents upside catalysts & leadership; Bear presents downside traps & risk concentration.
   - **Round 2 (Direct Rebuttal + Macro Moderation)**: Each side must explicitly refute the other's strongest point; Macro Lead sets liquidity/regime boundaries.
4. **Stage 4 — CIO Synthesis & Falsifiable Invalidation**:
   - Output clear stance (`OVERWEIGHT / HOLD / DEFENSIVE / AVOID`), numeric invalidation trigger (exact price/SMA/spread level that proves the thesis wrong), and next 5-day catalysts to monitor.
   - Always pass portfolio changes through the deterministic 10-rule Risk Envelope (`1.0x` zero-leverage live ceiling, single-stock cap, sector cap, cash buffer).
