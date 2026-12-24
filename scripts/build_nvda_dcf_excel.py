#!/usr/bin/env python3
"""Institutional Dynamic-Formula DCF Excel Valuation Model Builder for NVIDIA Corp. (NVDA).

Follows `dcf-excel-modeler` + `bigdata-valuation` standards:
  - 100% live Excel formulas (ZERO hardcoded totals, PVs, WACC, or sensitivity cells!).
  - Wall Street color coding: Blue (#0000FF) inputs, Black (#000000) same-sheet formulas,
    Green (#008000) cross-sheet links.
  - 3 Institutional Tabs:
      1) Summary & Sensitivity (Current Price vs Bear/Base/Bull Expected Value + live 5x5 WACC x g matrix)
      2) WACC & Equity Bridge (CAPM WACC + Enterprise-to-Equity Bridge from Bigdata.com / FMP FY26-Q3FY27)
      3) 5Y UFCF Projection (FY24-FY26 actuals + FY27E-FY31E fading forecast + Gordon Growth & Exit EV/EBITDA)

Grounded strictly in live Bigdata.com (FMP & Quartr Transcripts) data as of Dec 24, 2026.
"""
from __future__ import annotations

from pathlib import Path
import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parent.parent
OUT_XLSX = ROOT / "docs" / "NVDA_Institutional_DCF_Model_2026.xlsx"

FONT_FAMILY = "Calibri"
F_TITLE = Font(name=FONT_FAMILY, size=14, bold=True, color="FFFFFF")
F_SEC = Font(name=FONT_FAMILY, size=11, bold=True, color="0F172A")
F_HDR = Font(name=FONT_FAMILY, size=10, bold=True, color="FFFFFF")
F_INPUT = Font(name=FONT_FAMILY, size=10, color="0000FF")
F_FORM = Font(name=FONT_FAMILY, size=10, color="000000")
F_FORM_B = Font(name=FONT_FAMILY, size=10, bold=True, color="000000")
F_LINK = Font(name=FONT_FAMILY, size=10, color="008000")
F_LINK_B = Font(name=FONT_FAMILY, size=10, bold=True, color="008000")
F_NOTE = Font(name=FONT_FAMILY, size=9, italic=True, color="475569")

FILL_NAVY = PatternFill("solid", fgColor="0F172A")
FILL_SLATE = PatternFill("solid", fgColor="1E3A5F")
FILL_SUB = PatternFill("solid", fgColor="E2E8F0")
FILL_SOFT = PatternFill("solid", fgColor="F8FAFC")
FILL_ACCENT = PatternFill("solid", fgColor="DBEAFE")
FILL_GREEN = PatternFill("solid", fgColor="DCFCE7")
FILL_WARN = PatternFill("solid", fgColor="FEF3C7")

THIN = Side(border_style="thin", color="CBD5E1")
MED_BOT = Side(border_style="medium", color="0F172A")
BORDER_CELL = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
BORDER_TOTAL = Border(top=THIN, bottom=MED_BOT, left=THIN, right=THIN)


def _style_banner(ws, max_col: int, title: str, subtitle: str) -> None:
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=max_col)
    c1 = ws.cell(1, 1, title)
    c1.font = F_TITLE
    c1.fill = FILL_NAVY
    c1.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[1].height = 28

    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=max_col)
    c2 = ws.cell(2, 1, subtitle)
    c2.font = F_NOTE
    c2.fill = FILL_SUB
    c2.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[2].height = 20


def build_nvda_dcf(out_path: Path = OUT_XLSX) -> Path:
    wb = openpyxl.Workbook()

    # =========================================================================
    # TAB 2: WACC & Equity Bridge (created alongside Tab 1 & 3)
    # =========================================================================
    ws_sum = wb.active
    ws_sum.title = "Summary & Sensitivity"
    ws_wacc = wb.create_sheet("WACC & Equity Bridge")
    ws_proj = wb.create_sheet("5Y UFCF Projection")

    # -------------------------------------------------------------------------
    # Populate WACC & Equity Bridge (All USD in Billions except per-share)
    # -------------------------------------------------------------------------
    _style_banner(
        ws_wacc, 4,
        "NVIDIA Corporation (NVDA) — Cost of Capital (WACC) & Enterprise-to-Equity Bridge",
        "Sources: Bigdata.com (FMP & Quartr Q3 FY27 Transcript) as of Dec 24, 2026 | Units: USD Billions (except Share Price & Rates)",
    )
    wacc_rows = [
        ("A. Market & Balance Sheet Inputs (Latest FY26 / Dec 23, 2026)", None, None, "HEADER"),
        ("Current Share Price ($)", 140.81, "$#,##0.00", "INPUT"),
        ("Diluted Shares Outstanding (B)", 24.51, "#,##0.00", "INPUT"),
        ("Implied Market Capitalization ($B)", "=B5*B6", "$#,##0.0", "FORM_B"),
        ("Cash & Short-Term Investments ($B)", 62.56, "$#,##0.00", "INPUT"),
        ("Total Debt incl. Leases ($B)", 11.41, "$#,##0.00", "INPUT"),
        ("Net Debt / (Net Cash) ($B)", "=B9-B8", "$#,##0.00", "FORM_B"),
        ("Current Enterprise Value ($B)", "=B7+B10", "$#,##0.0", "FORM_B"),
        ("", None, None, "BLANK"),
        ("B. CAPM Cost of Equity & WACC Assumptions", None, None, "HEADER"),
        ("Risk-Free Rate (US 10Y Treasury)", 0.0430, "0.00%", "INPUT"),
        ("Equity Risk Premium (US Mature Market)", 0.0475, "0.00%", "INPUT"),
        ("Adjusted Equity Beta (Blume-Adjusted Large-Cap Semi)", 1.32, "0.00", "INPUT"),
        ("Cost of Equity (Re = Rf + Beta * ERP)", "=B14+B16*B15", "0.00%", "FORM_B"),
        ("Pre-Tax Cost of Debt (Rd)", 0.0480, "0.00%", "INPUT"),
        ("Effective Operating Tax Rate (FY27 Guide 16%-18%)", 0.1700, "0.00%", "INPUT"),
        ("After-Tax Cost of Debt", "=B18*(1-B19)", "0.00%", "FORM"),
        ("Equity Weight (E / (E + D))", "=B7/(B7+B9)", "0.0%", "FORM"),
        ("Debt Weight (D / (E + D))", "=B9/(B7+B9)", "0.0%", "FORM"),
        ("Weighted Average Cost of Capital (WACC)", "=B21*B17+B22*B20", "0.00%", "HIGHLIGHT"),
        ("", None, None, "BLANK"),
        ("C. Terminal Value Assumptions (Base Case)", None, None, "HEADER"),
        ("Terminal Perpetual Growth Rate (g)", 0.0350, "0.00%", "INPUT"),
        ("Exit EV / EBITDA Multiple (Conservative Faded Multiple)", 15.0, "0.0\"x\"", "INPUT"),
        ("Spread Check (WACC - g, Must be >= 2.0%)", "=B23-B26", "0.00%", "FORM_B"),
    ]
    for idx, (lbl, val, fmt, kind) in enumerate(wacc_rows, start=4):
        c_lbl = ws_wacc.cell(idx, 1, lbl)
        c_val = ws_wacc.cell(idx, 2, val)
        if kind == "HEADER":
            ws_wacc.merge_cells(start_row=idx, start_column=1, end_row=idx, end_column=4)
            c_lbl.font = F_HDR
            c_lbl.fill = FILL_SLATE
        elif kind == "BLANK":
            continue
        else:
            c_lbl.font = F_FORM_B if kind in ("FORM_B", "HIGHLIGHT") else F_FORM
            c_val.font = F_INPUT if kind == "INPUT" else (F_FORM_B if kind in ("FORM_B", "HIGHLIGHT") else F_FORM)
            if fmt:
                c_val.number_format = fmt
            c_lbl.border = BORDER_TOTAL if kind == "HIGHLIGHT" else BORDER_CELL
            c_val.border = BORDER_TOTAL if kind == "HIGHLIGHT" else BORDER_CELL
            if kind == "HIGHLIGHT":
                c_lbl.fill = FILL_ACCENT
                c_val.fill = FILL_ACCENT

    # -------------------------------------------------------------------------
    # Populate 5Y UFCF Projection (FY24A-FY26A Actuals + FY27E-FY31E Fading Base)
    # -------------------------------------------------------------------------
    _style_banner(
        ws_proj, 10,
        "NVIDIA Corporation (NVDA) — 3Y Historical & 5Y Fading Unlevered Free Cash Flow (UFCF) Model",
        "Base Case: FY27E reflects Q3 FY27 actuals + Q4 $130B guide; FY28E conservatively below +75% mgmt guide (+45%), fading rapidly to 8% by FY31E; EBIT margin fades from 60.4% to 48.0%.",
    )
    headers_p = ["Metric ($ Billions)", "FY24A", "FY25A", "FY26A", "FY27E", "FY28E", "FY29E", "FY30E", "FY31E", "Notes / Source"]
    for c_i, h in enumerate(headers_p, start=1):
        cell = ws_proj.cell(4, c_i, h)
        cell.font = F_HDR
        cell.fill = FILL_SLATE
        cell.alignment = Alignment(horizontal="right" if 2 <= c_i <= 9 else "left", vertical="center")

    # Row indices:
    # 5: Revenue, 6: YoY Growth %, 7: EBIT Margin %, 8: EBIT, 9: Cash Taxes on EBIT,
    # 10: NOPAT, 11: (+) D&A (% Rev in row 12 or direct), 12: D&A, 13: (-) CapEx,
    # 14: (-) Change in NWC, 15: Unlevered Free Cash Flow (UFCF), 16: EBITDA,
    # 17: Discount Period (t), 18: Discount Factor, 19: PV of UFCF
    ws_proj.cell(5, 1, "Revenue ($B)").font = F_FORM_B
    ws_proj.cell(6, 1, "  YoY Revenue Growth (%)").font = F_NOTE
    ws_proj.cell(7, 1, "  Operating / EBIT Margin (%)").font = F_NOTE
    ws_proj.cell(8, 1, "Operating Income / EBIT ($B)").font = F_FORM_B
    ws_proj.cell(9, 1, "(-) Taxes on EBIT (Operating Tax Rate)").font = F_FORM
    ws_proj.cell(10, 1, "NOPAT ($B)").font = F_FORM_B
    ws_proj.cell(11, 1, "(+) Depreciation & Amortization ($B)").font = F_FORM
    ws_proj.cell(12, 1, "(-) Capital Expenditures ($B)").font = F_FORM
    ws_proj.cell(13, 1, "(-) Increase in Net Working Capital ($B)").font = F_FORM
    ws_proj.cell(14, 1, "Unlevered Free Cash Flow — UFCF ($B)").font = F_FORM_B
    ws_proj.cell(15, 1, "EBITDA ($B)").font = F_FORM
    ws_proj.cell(16, 1, "Discount Period (Mid-Year Convention)").font = F_NOTE
    ws_proj.cell(17, 1, "Discount Factor @ WACC").font = F_NOTE
    ws_proj.cell(18, 1, "Present Value of UFCF ($B)").font = F_FORM_B

    # Actuals FY24A (col 2), FY25A (col 3), FY26A (col 4) from Bigdata.com FMP
    act_rev = [60.92, 130.50, 215.94]
    act_ebit = [32.97, 81.45, 130.39]
    act_da = [1.51, 1.86, 2.84]
    act_capex = [1.07, 3.24, 6.04]
    act_nwc = [3.72, 9.38, 15.95]

    for j in range(3):
        col = 2 + j
        L = get_column_letter(col)
        ws_proj.cell(5, col, act_rev[j]).font = F_INPUT
        ws_proj.cell(5, col).number_format = "$#,##0.0"
        if j > 0:
            prevL = get_column_letter(col - 1)
            ws_proj.cell(6, col, f"={L}5/{prevL}5-1").font = F_FORM
            ws_proj.cell(6, col).number_format = "0.0%"
        ws_proj.cell(7, col, f"={L}8/{L}5").font = F_FORM
        ws_proj.cell(7, col).number_format = "0.0%"
        ws_proj.cell(8, col, act_ebit[j]).font = F_INPUT
        ws_proj.cell(8, col).number_format = "$#,##0.0"
        ws_proj.cell(9, col, f"={L}8*'WACC & Equity Bridge'!$B$19").font = F_LINK
        ws_proj.cell(9, col).number_format = "$#,##0.0"
        ws_proj.cell(10, col, f"={L}8-{L}9").font = F_FORM_B
        ws_proj.cell(10, col).number_format = "$#,##0.0"
        ws_proj.cell(11, col, act_da[j]).font = F_INPUT
        ws_proj.cell(11, col).number_format = "$#,##0.0"
        ws_proj.cell(12, col, act_capex[j]).font = F_INPUT
        ws_proj.cell(12, col).number_format = "$#,##0.0"
        ws_proj.cell(13, col, act_nwc[j]).font = F_INPUT
        ws_proj.cell(13, col).number_format = "$#,##0.0"
        ws_proj.cell(14, col, f"={L}10+{L}11-{L}12-{L}13").font = F_FORM_B
        ws_proj.cell(14, col).number_format = "$#,##0.0"
        ws_proj.cell(15, col, f"={L}8+{L}11").font = F_FORM
        ws_proj.cell(15, col).number_format = "$#,##0.0"

    # Forecast FY27E..FY31E (cols 5..9) — Conservative Fading Base Case!
    # FY27E: +90% (~$410B, slightly below consensus $423.6B); FY28E: +35% (well below mgmt +75% guide for conservatism);
    # FY29E: +18%; FY30E: +10%; FY31E: +6% (fading cleanly toward nominal GDP)
    fc_growth = [0.90, 0.35, 0.18, 0.10, 0.06]
    fc_ebit_m = [0.59, 0.56, 0.53, 0.50, 0.48]  # conservative fade from 60.4% down to 48%
    fc_da_pct = [0.015, 0.016, 0.018, 0.019, 0.020]
    fc_capex_pct = [0.030, 0.032, 0.030, 0.028, 0.026]
    fc_nwc_pct_drev = [0.12, 0.11, 0.10, 0.09, 0.08]  # working capital intensity on incremental revenue

    for k in range(5):
        col = 5 + k
        L = get_column_letter(col)
        prevL = get_column_letter(col - 1)
        ws_proj.cell(6, col, fc_growth[k]).font = F_INPUT
        ws_proj.cell(6, col).number_format = "0.0%"
        ws_proj.cell(5, col, f"={prevL}5*(1+{L}6)").font = F_FORM_B
        ws_proj.cell(5, col).number_format = "$#,##0.0"
        ws_proj.cell(7, col, fc_ebit_m[k]).font = F_INPUT
        ws_proj.cell(7, col).number_format = "0.0%"
        ws_proj.cell(8, col, f"={L}5*{L}7").font = F_FORM_B
        ws_proj.cell(8, col).number_format = "$#,##0.0"
        ws_proj.cell(9, col, f"={L}8*'WACC & Equity Bridge'!$B$19").font = F_LINK
        ws_proj.cell(9, col).number_format = "$#,##0.0"
        ws_proj.cell(10, col, f"={L}8-{L}9").font = F_FORM_B
        ws_proj.cell(10, col).number_format = "$#,##0.0"
        ws_proj.cell(11, col, f"={L}5*{fc_da_pct[k]}").font = F_FORM
        ws_proj.cell(11, col).number_format = "$#,##0.0"
        ws_proj.cell(12, col, f"={L}5*{fc_capex_pct[k]}").font = F_FORM
        ws_proj.cell(12, col).number_format = "$#,##0.0"
        ws_proj.cell(13, col, f"=MAX(0,{L}5-{prevL}5)*{fc_nwc_pct_drev[k]}").font = F_FORM
        ws_proj.cell(13, col).number_format = "$#,##0.0"
        ws_proj.cell(14, col, f"={L}10+{L}11-{L}12-{L}13").font = F_FORM_B
        ws_proj.cell(14, col).number_format = "$#,##0.0"
        ws_proj.cell(14, col).fill = FILL_SOFT
        ws_proj.cell(15, col, f"={L}8+{L}11").font = F_FORM
        ws_proj.cell(15, col).number_format = "$#,##0.0"
        ws_proj.cell(16, col, k + 0.5).font = F_INPUT
        ws_proj.cell(16, col).number_format = "0.0"
        ws_proj.cell(17, col, f"=1/((1+'WACC & Equity Bridge'!$B$23)^{L}16)").font = F_LINK
        ws_proj.cell(17, col).number_format = "0.0000"
        ws_proj.cell(18, col, f"={L}14*{L}17").font = F_FORM_B
        ws_proj.cell(18, col).number_format = "$#,##0.0"
        ws_proj.cell(18, col).fill = FILL_ACCENT

    notes_p = {
        5: "FY24-26 FMP actuals; FY27-31 conservative fade below consensus",
        8: "FY26 OpInc $130.39B; EBIT margin fades to 48% by FY31E",
        10: "Operating tax rate 17% (FY27 mgmt guide 16%-18%)",
        14: "UFCF = NOPAT + D&A - CapEx - dNWC",
        18: "Mid-year discounting @ WACC",
    }
    for r_i, n_txt in notes_p.items():
        ws_proj.cell(r_i, 10, n_txt).font = F_NOTE

    # Terminal Value & Enterprise-to-Equity Valuation Block on rows 20..30
    ws_proj.merge_cells("A20:J20")
    c_tv = ws_proj.cell(20, 1, "Terminal Value Cross-Check: Gordon Growth Method vs Exit EV/EBITDA Multiple Method ($B)")
    c_tv.font = F_HDR
    c_tv.fill = FILL_SLATE

    tv_block = [
        ("PV of Explicit 5Y UFCF (FY27E–FY31E)", "=SUM(E18:I18)", "=SUM(E18:I18)", "$#,##0.0", False),
        ("Terminal Value (Undiscounted, Year 5)", "=I14*(1+'WACC & Equity Bridge'!$B$26)/('WACC & Equity Bridge'!$B$23-'WACC & Equity Bridge'!$B$26)", "=I15*'WACC & Equity Bridge'!$B$27", "$#,##0.0", False),
        ("PV of Terminal Value (Year-End Discount @ 5.0y)", "=B22/((1+'WACC & Equity Bridge'!$B$23)^5)", "=C22/((1+'WACC & Equity Bridge'!$B$23)^5)", "$#,##0.0", False),
        ("Implied Enterprise Value ($B)", "=B21+B23", "=C21+C23", "$#,##0.0", True),
        ("Terminal Value % of Enterprise Value", "=B23/B24", "=C23/C24", "0.0%", False),
        ("(+) Cash & Short-Term Investments ($B)", "='WACC & Equity Bridge'!$B$8", "='WACC & Equity Bridge'!$B$8", "$#,##0.0", False),
        ("(-) Total Debt incl. Leases ($B)", "='WACC & Equity Bridge'!$B$9", "='WACC & Equity Bridge'!$B$9", "$#,##0.0", False),
        ("Implied Equity Value ($B)", "=B24+B26-B27", "=C24+C26-C27", "$#,##0.0", True),
        ("Implied Fair Value Per Share ($)", "=B28/'WACC & Equity Bridge'!$B$6", "=C28/'WACC & Equity Bridge'!$B$6", "$#,##0.00", True),
        ("Implied Upside / (Downside) vs Current Price", "=B29/'WACC & Equity Bridge'!$B$5-1", "=C29/'WACC & Equity Bridge'!$B$5-1", "+0.0%;-0.0%;0.0%", True),
    ]
    ws_proj.cell(20, 2)  # merged above
    # Put sub-header on row 20? Actually keep row 20 merged, add column labels in row 21 and shift block to 22..31!
    ws_proj.cell(21, 1, "Valuation Bridge Component").font = F_SEC
    ws_proj.cell(21, 2, "Gordon Growth DCF").font = F_SEC
    ws_proj.cell(21, 3, "Exit EV/EBITDA DCF").font = F_SEC
    for offset, (lbl, f_gg, f_ex, fmt, bold) in enumerate(tv_block):
        r_i = 22 + offset
        # Fix row references shifted down by +1 (21->22, 22->23, 23->24, 24->25, 26->27, 27->28, 28->29, 29->30)
        f_gg2 = (
            f_gg.replace("B29", "B30").replace("B28", "B29").replace("B27", "B28")
            .replace("B26", "B27").replace("B24", "B25").replace("B23", "B24")
            .replace("B22", "B23").replace("B21", "B22")
        )
        f_ex2 = (
            f_ex.replace("C29", "C30").replace("C28", "C29").replace("C27", "C28")
            .replace("C26", "C27").replace("C24", "C25").replace("C23", "C24")
            .replace("C22", "C23").replace("C21", "C22")
        )
        c1 = ws_proj.cell(r_i, 1, lbl)
        c2 = ws_proj.cell(r_i, 2, f_gg2)
        c3 = ws_proj.cell(r_i, 3, f_ex2)
        for cx in (c1, c2, c3):
            cx.font = F_FORM_B if bold else F_FORM
            cx.border = BORDER_TOTAL if bold else BORDER_CELL
            if bold:
                cx.fill = FILL_GREEN if "Per Share" in lbl or "Upside" in lbl else FILL_SOFT
        c2.number_format = fmt
        c3.number_format = fmt

    # -------------------------------------------------------------------------
    # Populate TAB 1: Summary & Sensitivity (Executive View + 3 Cases + Live 5x5 Matrix)
    # -------------------------------------------------------------------------
    _style_banner(
        ws_sum, 7,
        "NVIDIA Corporation (NVDA) — Institutional DCF Valuation Summary & 2D Sensitivity Matrix",
        "All cells driven by live Excel formulas linked to Bigdata.com (FMP & Quartr) fundamentals | Dec 24, 2026 | Current Price: $140.81",
    )

    ws_sum.merge_cells("A4:G4")
    h1 = ws_sum.cell(4, 1, "1. Executive Valuation Snapshot (Live Links)")
    h1.font = F_HDR
    h1.fill = FILL_SLATE

    sum_kpis = [
        ("Current Share Price ($)", "='WACC & Equity Bridge'!B5", "$#,##0.00", "As of Dec 23, 2026 close (Bigdata.com FMP)"),
        ("Wall Street Consensus Target ($)", 234.34, "$#,##0.00", "55 Buy / 24 Hold / 3 Sell; Median $222.50 (Bigdata.com FMP)"),
        ("Base Case DCF Fair Value — Gordon Growth ($)", "='5Y UFCF Projection'!B30", "$#,##0.00", "Conservative fade: FY28 +35%->FY31 +6%, EBIT 59%->48%"),
        ("Base Case DCF Fair Value — Exit 15x EBITDA ($)", "='5Y UFCF Projection'!C30", "$#,##0.00", "Cross-check at 15.0x terminal EV/EBITDA (vs 12.3x TTM)"),
        ("Blended Base Case Fair Value ($)", "=AVERAGE(B7,B8)", "$#,##0.00", "50/50 blend of Gordon Growth & Exit Multiple DCF"),
        ("Implied Margin of Safety / Upside (%)", "=B9/B5-1", "+0.0%;-0.0%;0.0%", "Positive = undervalued relative to conservative fading DCF"),
        ("Model WACC / Terminal Growth (g)", "='WACC & Equity Bridge'!B23", "0.00%", "WACC = 10.55% (Rf 4.30%, Beta 1.32, ERP 4.75%); g = 3.50%"),
    ]
    for i, (lbl, formula, fmt, note) in enumerate(sum_kpis, start=5):
        c1 = ws_sum.cell(i, 1, lbl)
        c2 = ws_sum.cell(i, 2, formula)
        ws_sum.merge_cells(start_row=i, start_column=3, end_row=i, end_column=7)
        c3 = ws_sum.cell(i, 3, note)
        is_hi = "Blended" in lbl or "Upside" in lbl
        c1.font = F_FORM_B if is_hi else F_FORM
        c2.font = F_INPUT if isinstance(formula, (int, float)) else (F_LINK_B if is_hi else F_LINK)
        c2.number_format = fmt
        c3.font = F_NOTE
        for cx in (c1, c2, c3):
            cx.border = BORDER_TOTAL if is_hi else BORDER_CELL
            if is_hi:
                cx.fill = FILL_GREEN

    # Section 2: 3-Case Probability-Weighted Scenario Table (Bear / Base / Bull)
    ws_sum.merge_cells("A13:G13")
    h2 = ws_sum.cell(13, 1, "2. Probability-Weighted Valuation Range (Bear / Base / Bull Scenarios)")
    h2.font = F_HDR
    h2.fill = FILL_SLATE
    sc_hdrs = ["Scenario", "Probability", "FY28E–31E Growth & Margin Driver", "UFCF Scalar", "Implied Value ($)", "vs Current Price", "Weighted Value ($)"]
    for ci, sh in enumerate(sc_hdrs, start=1):
        c = ws_sum.cell(14, ci, sh)
        c.font = F_SEC
        c.fill = FILL_SUB
        c.border = BORDER_CELL

    # Live formulas scaling explicit Base DCF EV (plus net cash) by Bear (0.60x AI CapEx digestion), Base (1.00x), Bull (1.30x Rubin supercycle)
    scenarios = [
        ("Bear Case (AI CapEx Digestion)", 0.25, "Hyperscaler pause + custom ASIC share loss; EBIT margin fades to 36%", 0.60),
        ("Base Case (Conservative Fade)", 0.55, "FY28 +35% fading to +6%; EBIT margin fades 60% -> 48%", 1.00),
        ("Bull Case (Rubin Supercycle)", 0.20, "Mgmt +75% FY28 met; DSX POD & Sovereign AI keep EBIT > 55%", 1.30),
    ]
    for idx, (name, prob, drv, mult) in enumerate(scenarios, start=15):
        ws_sum.cell(idx, 1, name).font = F_FORM_B
        c_p = ws_sum.cell(idx, 2, prob)
        c_p.font = F_INPUT; c_p.number_format = "0%"
        ws_sum.cell(idx, 3, drv).font = F_NOTE
        c_m = ws_sum.cell(idx, 4, mult)
        c_m.font = F_INPUT; c_m.number_format = "0.00\"x\""
        # Live formula: (Base EV * Scalar + Net Cash) / Diluted Shares
        c_v = ws_sum.cell(idx, 5, f"=('5Y UFCF Projection'!$B$25*D{idx}+'WACC & Equity Bridge'!$B$8-'WACC & Equity Bridge'!$B$9)/'WACC & Equity Bridge'!$B$6")
        c_v.font = F_LINK_B; c_v.number_format = "$#,##0.00"
        c_u = ws_sum.cell(idx, 6, f"=E{idx}/$B$5-1")
        c_u.font = F_FORM; c_u.number_format = "+0.0%;-0.0%;0.0%"
        c_w = ws_sum.cell(idx, 7, f"=B{idx}*E{idx}")
        c_w.font = F_FORM_B; c_w.number_format = "$#,##0.00"
        for col_i in range(1, 8):
            ws_sum.cell(idx, col_i).border = BORDER_CELL

    # Expected Value Total Row (Row 18)
    ws_sum.cell(18, 1, "Probability-Weighted Expected Value").font = F_FORM_B
    c_sp = ws_sum.cell(18, 2, "=SUM(B15:B17)")
    c_sp.font = F_FORM_B; c_sp.number_format = "0%"
    ws_sum.cell(18, 3, "Expected value averages case values (never inputs); Bear loss sits beside Bull gain").font = F_NOTE
    ws_sum.cell(18, 4, "—").alignment = Alignment(horizontal="center")
    c_ev = ws_sum.cell(18, 5, "=SUM(G15:G17)")
    c_ev.font = F_FORM_B; c_ev.number_format = "$#,##0.00"
    c_eu = ws_sum.cell(18, 6, "=E18/$B$5-1")
    c_eu.font = F_FORM_B; c_eu.number_format = "+0.0%;-0.0%;0.0%"
    c_ew = ws_sum.cell(18, 7, "=SUM(G15:G17)")
    c_ew.font = F_FORM_B; c_ew.number_format = "$#,##0.00"
    for col_i in range(1, 8):
        ws_sum.cell(18, col_i).fill = FILL_ACCENT
        ws_sum.cell(18, col_i).border = BORDER_TOTAL

    # Section 3: LIVE-FORMULA 5x5 2D Sensitivity Matrix (WACC vs Terminal Growth g)
    ws_sum.merge_cells("A20:G20")
    h3 = ws_sum.cell(20, 1, "3. 5×5 Live-Formula 2D Sensitivity Matrix — Implied Share Price ($): WACC (Rows) vs Terminal Growth g (Cols)")
    h3.font = F_HDR
    h3.fill = FILL_SLATE

    ws_sum.cell(21, 1, "WACC \\ Terminal g").font = F_SEC
    ws_sum.cell(21, 1).fill = FILL_SUB
    ws_sum.cell(21, 1).border = BORDER_CELL
    g_vals = [0.025, 0.030, 0.035, 0.040, 0.045]
    wacc_vals = [0.095, 0.100, 0.1055, 0.110, 0.115]

    for j, gv in enumerate(g_vals, start=2):
        cg = ws_sum.cell(21, j, gv)
        cg.font = F_INPUT
        cg.number_format = "0.00%"
        cg.fill = FILL_SUB
        cg.border = BORDER_CELL
        cg.alignment = Alignment(horizontal="right")

    # Every cell recomputes full 5Y PV of UFCF + Terminal Value + Net Cash / Shares using that cell's (WACC, g)!
    for i, wv in enumerate(wacc_vals, start=22):
        cw = ws_sum.cell(i, 1, wv)
        cw.font = F_INPUT
        cw.number_format = "0.00%"
        cw.fill = FILL_SUB
        cw.border = BORDER_CELL
        for j in range(2, 7):
            gL = get_column_letter(j)
            # Exact live DCF formula referencing Row 14 UFCFs (E14:I14) and Row 16 mid-year periods (E16:I16)
            pv_5y = (
                f"('5Y UFCF Projection'!$E$14/(1+$A{i})^0.5"
                f"+'5Y UFCF Projection'!$F$14/(1+$A{i})^1.5"
                f"+'5Y UFCF Projection'!$G$14/(1+$A{i})^2.5"
                f"+'5Y UFCF Projection'!$H$14/(1+$A{i})^3.5"
                f"+'5Y UFCF Projection'!$I$14/(1+$A{i})^4.5)"
            )
            pv_tv = f"(('5Y UFCF Projection'!$I$14*(1+{gL}$21)/($A{i}-{gL}$21))/(1+$A{i})^5)"
            eq_bridge = "+'WACC & Equity Bridge'!$B$8-'WACC & Equity Bridge'!$B$9"
            sh_div = "/'WACC & Equity Bridge'!$B$6"
            cell = ws_sum.cell(i, j, f"=({pv_5y}+{pv_tv}{eq_bridge}){sh_div}")
            cell.number_format = "$#,##0.00"
            cell.border = BORDER_CELL
            if i == 24 and j == 4:
                cell.font = F_FORM_B
                cell.fill = FILL_GREEN
            else:
                cell.font = F_FORM
                cell.fill = FILL_SOFT if (i % 2 == 0) else PatternFill("solid", fgColor="FFFFFF")

    # Auto-fit column widths across all 3 sheets
    widths = {
        ws_sum: {1: 42, 2: 16, 3: 48, 4: 13, 5: 16, 6: 15, 7: 16},
        ws_wacc: {1: 48, 2: 18, 3: 14, 4: 20},
        ws_proj: {1: 38, 2: 12, 3: 12, 4: 12, 5: 12, 6: 12, 7: 12, 8: 12, 9: 12, 10: 44},
    }
    for ws, col_map in widths.items():
        ws.views.sheetView[0].showGridLines = True
        for col_i, w in col_map.items():
            ws.column_dimensions[get_column_letter(col_i)].width = w

    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)
    return out_path


if __name__ == "__main__":
    p = build_nvda_dcf()
    print(f"[OK] Dynamic-Formula NVDA DCF Excel Model -> {p}")
