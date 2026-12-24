---
name: dcf-excel-modeler
description: Institutional dynamic-formula Discounted Cash Flow (DCF) Excel (.xlsx) valuation model builder inspired by claude-office-skills/dcf-valuation and hermes-agent/dcf-model. Use whenever the user asks for an editable Excel valuation model, WACC calculation, Enterprise-to-Equity bridge, or 2D sensitivity matrix for US or A-share companies.
---

# Dynamic-Formula Institutional DCF Excel Modeler Skill

## Purpose
Generate clean, audit-ready, editable `.xlsx` valuation models via Python (`openpyxl`) using **100% live Excel formulas** (NEVER hardcode calculated totals, PV sums, WACC, or implied share prices!).

## Mandatory Modeling Standards
1. **Color Coding (Wall Street Convention)**:
   - Blue font (`#0000FF`): Hardcoded inputs / historical actuals (sourced from SEC EDGAR XBRL / official filings).
   - Black font (`#000000`): Same-sheet formulas (`=SUM(...)`, `=B5*(1+C6)`).
   - Green font (`#008000`): Cross-sheet links (`='Assumptions'!B4`).
2. **Required Tabs**:
   - `Summary & Sensitivity`: Executive Valuation Banner (Current Price vs Base/Bull/Bear Implied Value & Upside %), **5×5 2D Sensitivity Matrix** (`WACC ±1.0%` vs `Terminal Growth g ±0.5%` using live cell formulas, never static numbers!).
   - `WACC & Equity Bridge`: Risk-free rate (10Y UST / 10Y CGB), Equity Risk Premium, Beta, Cost of Equity (`CAPM`), After-tax Cost of Debt, Capital Structure weights, plus **Enterprise Value -> Equity Value Bridge** (`EV + Cash & Short-Term Inv - Total Debt - Minority Interest - Preferred Stock = Equity Value / Diluted Shares`).
   - `5Y UFCF Projection`: 3Y historical baseline + 5Y explicit forecast (Revenue, Growth %, EBIT Margin, NOPAT, +D&A, -CapEx, -ΔNWC = **Unlevered Free Cash Flow**), Discount Factor (`1/(1+WACC)^t`), Present Value of UFCF, and BOTH Terminal Value methods (**Gordon Growth** & **Exit EV/EBITDA Multiple**) cross-checked side by side.
3. **Self-Audit Before Delivery**:
   - Verify `WACC > Terminal Growth g` (`WACC - g >= 2.0%`), zero `#REF!`/`#DIV/0!`/`#VALUE!`/`#NAME?` formula errors, properly formatted currency/percentage masks (`#,##0.0`, `0.0%`), and auto-fitted column widths.
