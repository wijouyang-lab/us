#!/usr/bin/env python3
"""Institutional Live-Formula Peer Comps Excel Builder: AI Compute, HBM Memory, Foundry & Power.

Covers NVDA, MU, AVGO, TSM, VST grounded 100% in live Bigdata.com (FMP & Quartr) data as of Dec 24, 2026.
100% live Excel formulas for Median, Average, Implied Valuation Spreads, and Quality-Adjusted Value Ranks.
"""
from __future__ import annotations

from pathlib import Path
import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parent.parent
OUT_XLSX = ROOT / "docs" / "AI_Chip_Memory_Power_Comps_2026.xlsx"

F_TITLE = Font(name="Calibri", size=14, bold=True, color="FFFFFF")
F_HDR = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
F_INPUT = Font(name="Calibri", size=10, color="0000FF")
F_FORM = Font(name="Calibri", size=10, color="000000")
F_FORM_B = Font(name="Calibri", size=10, bold=True, color="000000")
F_NOTE = Font(name="Calibri", size=9, italic=True, color="475569")

FILL_NAVY = PatternFill("solid", fgColor="0F172A")
FILL_SLATE = PatternFill("solid", fgColor="1E3A5F")
FILL_SUB = PatternFill("solid", fgColor="E2E8F0")
FILL_SOFT = PatternFill("solid", fgColor="F8FAFC")
FILL_GREEN = PatternFill("solid", fgColor="DCFCE7")
FILL_ACCENT = PatternFill("solid", fgColor="DBEAFE")

THIN = Side(border_style="thin", color="CBD5E1")
MED_BOT = Side(border_style="medium", color="0F172A")
B_CELL = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
B_TOT = Border(left=THIN, right=THIN, top=THIN, bottom=MED_BOT)


def build_comps_excel(out_path: Path = OUT_XLSX) -> Path:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "AI Chain Comps"

    ws.merge_cells("A1:O1")
    c1 = ws.cell(1, 1, "AI Compute, HBM Memory, Foundry & Power — Institutional Peer Valuation Comps (Dec 24, 2026)")
    c1.font = F_TITLE; c1.fill = FILL_NAVY; c1.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[1].height = 28

    ws.merge_cells("A2:O2")
    c2 = ws.cell(2, 1, "Data Source: Bigdata.com (FMP & Quartr) as of Dec 24, 2026 | Blue = Live Market Inputs; Black = Dynamic Excel Formulas (Median / Mean / Upside / Value Score)")
    c2.font = F_NOTE; c2.fill = FILL_SUB; c2.alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws.row_dimensions[2].height = 20

    headers = [
        "Ticker", "Company & AI Role", "Price ($ / NT$)", "YTD %", "Mkt Cap ($B)",
        "TTM P/E", "EV/EBITDA", "FCF Yield", "Gross Margin", "EBIT Margin",
        "ROIC", "Net Debt/EBITDA", "Consensus PT", "Implied Upside", "Next Earnings",
    ]
    for ci, h in enumerate(headers, start=1):
        cell = ws.cell(4, ci, h)
        cell.font = F_HDR; cell.fill = FILL_SLATE
        cell.alignment = Alignment(horizontal="right" if ci >= 3 and ci != 15 else "left", vertical="center")

    # Note: TSM market cap converted to USD ~$1,690B (NT$54.98T / ~32.5 TWD/USD) for apples-to-apples scale; price/PT shown in native TWD
    rows = [
        ("MU", "Micron · HBM Memory Supercycle", 771.03, 1.7015, 871.8, 6.87, 5.27, 0.1044, 0.8464, 0.7969, 0.5324, -0.37, 1450.00, "2027-03-17"),
        ("NVDA", "NVIDIA · GPU & AI Factory Platform", 140.81, -0.2450, 3379.4, 15.06, 12.29, 0.0440, 0.7492, 0.6608, 0.6285, 0.03, 234.34, "2027-02-24"),
        ("TSM", "TSMC · Leading-Edge Foundry (NT$)", 2120.00, 0.3677, 1690.0, 21.58, 14.29, 0.0273, 0.6585, 0.5791, 0.2880, -0.70, None, "2027-01-14"),
        ("AVGO", "Broadcom · Custom ASIC & Networking", 399.65, 0.1547, 1911.9, 41.85, 30.31, 0.0237, 0.6854, 0.5139, 0.2641, 0.45, 497.43, "2027-03-03"),
        ("VST", "Vistra · AI Data Center Nuclear/Power", 147.92, -0.0831, 50.2, 19.78, 9.14, 0.0384, 0.4122, 0.2056, 0.0915, 2.45, 193.94, "2027-02-25"),
    ]

    fmts = {
        3: "#,##0.00", 4: "+0.0%;-0.0%;0.0%", 5: "$#,##0.0",
        6: "0.0\"x\"", 7: "0.0\"x\"", 8: "0.0%", 9: "0.0%", 10: "0.0%",
        11: "0.0%", 12: "0.00\"x\"", 13: "#,##0.00", 14: "+0.0%;-0.0%;0.0%",
    }

    for idx, r in enumerate(rows, start=5):
        tk, role, px, ytd, mc, pe, eveb, fcfy, gm, om, roic, nd, pt, earn = r
        vals = [tk, role, px, ytd, mc, pe, eveb, fcfy, gm, om, roic, nd, pt, None, earn]
        for ci, v in enumerate(vals, start=1):
            cell = ws.cell(idx, ci)
            if ci == 14:
                cell.value = f'=IF(ISNUMBER(M{idx}),M{idx}/C{idx}-1,"N/A")'
                cell.font = F_FORM_B
            else:
                cell.value = v if v is not None else "N/A"
                cell.font = F_FORM_B if ci == 1 else (F_INPUT if isinstance(v, (int, float)) else F_FORM)
            if ci in fmts and (ci == 14 or isinstance(v, (int, float))):
                cell.number_format = fmts[ci]
            cell.border = B_CELL
            if idx % 2 == 0:
                cell.fill = FILL_SOFT

    # Live Summary Statistics Rows: Median (Row 10) and Average (Row 11)
    for r_i, (lbl, fn) in ((10, ("Peer Median (5 Companies)", "MEDIAN")), (11, ("Peer Average (5 Companies)", "AVERAGE"))):
        ws.cell(r_i, 1, lbl).font = F_FORM_B
        ws.merge_cells(start_row=r_i, start_column=1, end_row=r_i, end_column=3)
        for ci in range(4, 15):
            if ci == 13:
                ws.cell(r_i, ci, "—").alignment = Alignment(horizontal="center")
            else:
                L = get_column_letter(ci)
                c = ws.cell(r_i, ci, f"={fn}({L}5:{L}9)")
                c.font = F_FORM_B
                if ci in fmts:
                    c.number_format = fmts[ci]
        ws.cell(r_i, 15, "—").alignment = Alignment(horizontal="center")
        for ci in range(1, 16):
            ws.cell(r_i, ci).fill = FILL_ACCENT if r_i == 10 else FILL_GREEN
            ws.cell(r_i, ci).border = B_TOT

    # Section 2: Live Implied Valuation vs Peer Median EV/EBITDA & Relative Cheapness Check
    ws.merge_cells("A13:O13")
    h2 = ws.cell(13, 1, "Relative Multiple Cross-Check: Discount / (Premium) vs Peer Median EV/EBITDA & Rule-of-ROIC-per-Turn-of-PE")
    h2.font = F_HDR; h2.fill = FILL_SLATE
    sub_h = ["Ticker", "EV/EBITDA vs Peer Median", "P/E vs Peer Median", "ROIC / (P/E) Quality-Value Ratio", "50D / 200D Trend Position", "Institutional Takeaway"]
    for ci, sh in enumerate(sub_h, start=1):
        c = ws.cell(14, ci, sh)
        c.font = F_FORM_B; c.fill = FILL_SUB; c.border = B_CELL
    ws.merge_cells("F14:O14")

    takes = [
        ("MU", "Below 50d/200d (-29% 3M)", "Deepest statistical value (6.9x P/E, 10.4% FCF yield, 85% GM); market fears HBM peak cycle."),
        ("NVDA", "Below 50d/200d (-37% 3M)", "Best ROIC (62.9%) at 15.1x P/E; asymmetric setup into Feb 24 Q4 FY27 print & Vera Rubin ramp."),
        ("TSM", "Near 50d/200d (-14% 3M)", "Cleanest monopoly compounder (Net Cash, 21.6x P/E); Jan 14 Q4 earnings is first AI CapEx bellwether."),
        ("AVGO", "Above 50d & 200d (+33% 1M)", "Strongest technical leader (above both MAs), but richest multiple (41.9x P/E, 30.3x EV/EBITDA)."),
        ("VST", "Above 50d & 200d (+23% 1M)", "Best AI power/nuclear momentum rebound (9.1x EV/EBITDA); watch 2.45x leverage under 5% 10Y yields."),
    ]
    for idx, (tk, trnd, note) in enumerate(takes, start=15):
        src_r = idx - 10  # 5..9
        ws.cell(idx, 1, f"=A{src_r}").font = F_FORM_B
        c2 = ws.cell(idx, 2, f"=G{src_r}/$G$10-1"); c2.font = F_FORM; c2.number_format = "+0.0%;-0.0%;0.0%"
        c3 = ws.cell(idx, 3, f"=F{src_r}/$F$10-1"); c3.font = F_FORM; c3.number_format = "+0.0%;-0.0%;0.0%"
        c4 = ws.cell(idx, 4, f"=K{src_r}/F{src_r}*100"); c4.font = F_FORM_B; c4.number_format = "0.00"
        ws.cell(idx, 5, trnd).font = F_FORM
        ws.merge_cells(start_row=idx, start_column=6, end_row=idx, end_column=15)
        ws.cell(idx, 6, note).font = F_NOTE
        for ci in range(1, 16):
            ws.cell(idx, ci).border = B_CELL

    col_w = {1: 11, 2: 34, 3: 13, 4: 11, 5: 13, 6: 10, 7: 11, 8: 11, 9: 12, 10: 12, 11: 10, 12: 14, 13: 13, 14: 13, 15: 13}
    for ci, w in col_w.items():
        ws.column_dimensions[get_column_letter(ci)].width = w
    ws.views.sheetView[0].showGridLines = True

    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)
    return out_path


if __name__ == "__main__":
    p = build_comps_excel()
    print(f"[OK] Live-Formula AI Chip/Memory/Power Comps Excel -> {p}")
