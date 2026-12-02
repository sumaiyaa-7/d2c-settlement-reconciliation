"""
Build the formula-driven reconciliation workbook: excel/D2C_Settlement_Recon_Nov2026.xlsx

Every total, variance, aging bucket and control check is an Excel formula, so
pasting a new day's data into the data tabs recalculates the whole workbook.
"""
from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "output"
XL = ROOT / "excel"
XL.mkdir(exist_ok=True)

F = "Arial"
NAVY = "1F3864"
HDR_FILL = PatternFill("solid", fgColor=NAVY)
HDR_FONT = Font(name=F, bold=True, color="FFFFFF", size=10)
BODY = Font(name=F, size=10)
BOLD = Font(name=F, size=10, bold=True)
BLUE = Font(name=F, size=10, color="0000FF")
GREEN = Font(name=F, size=10, color="008000")
TITLE = Font(name=F, size=14, bold=True, color=NAVY)
SUB = Font(name=F, size=10, italic=True, color="595959")
YELLOW = PatternFill("solid", fgColor="FFFF00")
LIGHT = PatternFill("solid", fgColor="F2F2F2")
RED_FILL = PatternFill("solid", fgColor="F8CBAD")
GREEN_FILL = PatternFill("solid", fgColor="C6EFCE")
THIN = Side(style="thin", color="BFBFBF")
BOX = Border(top=THIN, bottom=THIN, left=THIN, right=THIN)
USD = '$#,##0.00;($#,##0.00);"-"'
INT = '#,##0;(#,##0);"-"'
PCT = '0.0%;(0.0%);"-"'
DATE = "yyyy-mm-dd"

CATS = ["INTERFACE_FAILURE", "PRICING_MISMATCH", "BILLING_BLOCK", "DUPLICATE_CAPTURE",
        "REFUND_NOT_POSTED", "CANCELLED_BUT_CAPTURED", "TIMING"]


def header(ws, row, cols, widths=None):
    for i, c in enumerate(cols, 1):
        cell = ws.cell(row=row, column=i, value=c)
        cell.font, cell.fill, cell.border = HDR_FONT, HDR_FILL, BOX
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[row].height = 30
    if widths:
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = w


def title(ws, text, sub):
    ws["A1"], ws["A2"] = text, sub
    ws["A1"].font, ws["A2"].font = TITLE, SUB
    ws.sheet_view.showGridLines = False


def write_rows(ws, df, start_row, fmts):
    for r, row in enumerate(df.itertuples(index=False), start_row):
        for c, v in enumerate(row, 1):
            cell = ws.cell(row=r, column=c, value=v)
            cell.font = BODY
            if c in fmts:
                cell.number_format = fmts[c]


def main():
    recon = pd.read_csv(OUT / "order_recon.csv", parse_dates=["order_date"])
    exc = pd.read_csv(OUT / "exception_log.csv", parse_dates=["order_date"])
    batch = pd.read_csv(OUT / "batch_recon.csv", parse_dates=["activity_date", "payout_date", "deposit_date"])
    tickets = pd.read_csv(OUT / "incident_tickets.csv")

    wb = Workbook()

    # ------------------------------------------------------------------ Inputs
    ws = wb.active
    ws.title = "Inputs"
    title(ws, "D2C Settlement Reconciliation - November 2026 Close",
          "Synthetic data. Fictional brands and gateways. Built for a portfolio project.")
    ws["A4"], ws["B4"] = "Period end date", pd.Timestamp("2026-11-30").to_pydatetime()
    ws["A5"], ws["B5"] = "Match tolerance ($)", 0.01
    ws["A6"], ws["B6"] = "Prepared by", "Sumaiya Muhaimeen"
    ws["A7"], ws["B7"] = "Reviewed by", ""
    ws["A8"], ws["B8"] = "Review date", ""
    ws["B4"].number_format, ws["B5"].number_format, ws["B8"].number_format = DATE, USD, DATE
    for r in range(4, 9):
        ws[f"A{r}"].font = BOLD
        ws[f"B{r}"].font = BLUE
        ws[f"B{r}"].border = BOX
    for r in (7, 8):
        ws[f"B{r}"].fill = YELLOW
    ws["A10"] = "How to use this workbook"
    ws["A10"].font = BOLD
    notes = [
        "1. Paste the day's engine output into Order_Recon (columns A-K) and Batch_Recon (columns A-H).",
        "   Every formula column (shaded grey header note) and every summary recalculates on its own.",
        "2. Blue text = typed inputs. Black = formulas. Green = pulled from another tab.",
        "3. Yellow cells are for the reviewer to fill in (sign-off).",
        "4. Tie_Out must show 0.00 unexplained and Control_Checklist must be all PASS before sign-off.",
        "Example row: ORD-100000 | 2026-11-16 | Maison Noor Fragrance | PayFlow | Shipped | 44.77 | 44.77 | 44.77 -> MATCHED",
    ]
    for i, n in enumerate(notes, 11):
        ws[f"A{i}"] = n
        ws[f"A{i}"].font = BODY
    ws.column_dimensions["A"].width = 24
    ws.column_dimensions["B"].width = 22

    # ------------------------------------------------------------- Order_Recon
    wo = wb.create_sheet("Order_Recon")
    cols = ["Order ID", "Order Date", "Brand", "Channel", "Gateway", "Promo", "Order Status",
            "OMS Expected ($)", "Gateway Net ($)", "SAP Posted ($)", "Engine Status",
            "Gateway - SAP ($)", "Gateway - OMS ($)", "Ties Out?"]
    header(wo, 1, cols, [13, 11, 22, 12, 12, 11, 12, 14, 14, 14, 24, 14, 14, 10])
    od = recon[["order_id", "order_date", "brand", "channel", "gateway", "promo_code", "order_status",
                "oms_expected", "gw_net", "sap_net", "recon_status"]].copy()
    od["order_date"] = od.order_date.dt.to_pydatetime()
    write_rows(wo, od, 2, {2: DATE, 8: USD, 9: USD, 10: USD})
    n = len(od) + 1
    for r in range(2, n + 1):
        wo[f"L{r}"] = f"=ROUND(I{r}-J{r},2)"
        wo[f"M{r}"] = f"=ROUND(I{r}-H{r},2)"
        wo[f"N{r}"] = f'=IF(AND(ABS(L{r})<Inputs!$B$5,ABS(M{r})<Inputs!$B$5),"Yes","No")'
        for c in "LM":
            wo[f"{c}{r}"].number_format = USD
            wo[f"{c}{r}"].font = BODY
        wo[f"N{r}"].font = BODY
    wo.conditional_formatting.add(f"N2:N{n}", CellIsRule(operator="equal", formula=['"No"'], fill=RED_FILL))
    wo.freeze_panes = "B2"
    wo.auto_filter.ref = f"A1:N{n}"
    OR_N = n

    # -------------------------------------------------------------- Exceptions
    we = wb.create_sheet("Exceptions")
    cols = ["Exception ID", "Order ID", "Order Date", "Brand", "Gateway", "Promo", "Exception Type",
            "Amount at Risk ($)", "Owner", "Root Cause", "Next Action", "Ticket", "Days Open",
            "Aging Bucket", "Status", "Resolution Note"]
    header(we, 1, cols, [12, 13, 11, 22, 12, 11, 24, 14, 16, 42, 40, 10, 10, 11, 10, 30])
    ed = exc[["exception_id", "order_id", "order_date", "brand", "gateway", "promo_code", "recon_status",
              "amount_at_risk", "owner", "root_cause", "next_action", "ticket_id"]].copy()
    ed["ticket_id"] = ed.ticket_id.fillna("-")
    ed["order_date"] = ed.order_date.dt.to_pydatetime()
    write_rows(we, ed, 2, {3: DATE, 8: USD})
    m = len(ed) + 1
    dv = DataValidation(type="list", formula1='"Open,In Progress,Resolved"', allow_blank=False)
    we.add_data_validation(dv)
    for r in range(2, m + 1):
        we[f"M{r}"] = f"=Inputs!$B$4-C{r}"
        we[f"N{r}"] = f'=IF(M{r}<=15,"0-15",IF(M{r}<=30,"16-30","31+"))'
        we[f"O{r}"] = "Open"
        we[f"M{r}"].number_format = INT
        for c in "MNO":
            we[f"{c}{r}"].font = BODY
        we[f"O{r}"].font = BLUE
        dv.add(f"O{r}")
    we.conditional_formatting.add(f"N2:N{m}", CellIsRule(operator="equal", formula=['"31+"'], fill=RED_FILL))
    we.freeze_panes = "C2"
    we.auto_filter.ref = f"A1:P{m}"
    EX_N = m

    # ------------------------------------------------------------- Batch_Recon
    wbk = wb.create_sheet("Batch_Recon")
    cols = ["Batch ID", "Gateway", "Activity Date", "Payout Date", "Gross ($)", "Fees ($)",
            "Payout ($)", "Bank Amount ($)", "Variance ($)", "Fee Rate", "Match Rule", "Status"]
    header(wbk, 1, cols, [14, 12, 12, 12, 13, 11, 13, 14, 12, 9, 18, 18])
    bd = batch[["batch_id", "gateway", "activity_date", "payout_date", "gross", "fees",
                "payout_amount", "bank_amount", "match_rule"]].copy()
    for c in ("activity_date", "payout_date"):
        bd[c] = bd[c].dt.to_pydatetime()
    for r, row in enumerate(bd.itertuples(index=False), 2):
        vals = list(row)
        for c, v in enumerate(vals[:8], 1):
            cell = wbk.cell(row=r, column=c, value=v)
            cell.font = BODY
            cell.number_format = {3: DATE, 4: DATE, 5: USD, 6: USD, 7: USD, 8: USD}.get(c, "General")
        wbk.cell(row=r, column=11, value=vals[8]).font = BODY
        wbk[f"I{r}"] = f"=ROUND(G{r}-H{r},2)"
        wbk[f"J{r}"] = f"=IF(E{r}=0,0,F{r}/E{r})"
        wbk[f"L{r}"] = (f'=IF(H{r}=0,"NOT RECEIVED",IF(ABS(I{r})>=Inputs!$B$5,"AMOUNT VARIANCE",'
                        f'IF(K{r}="AMOUNT_AND_DATE","MATCHED - NO REF","MATCHED")))')
        wbk[f"I{r}"].number_format, wbk[f"J{r}"].number_format = USD, "0.00%"
        for c in "IJL":
            wbk[f"{c}{r}"].font = BODY
    b = len(bd) + 1
    wbk.conditional_formatting.add(f"A2:L{b}", FormulaRule(formula=[f'LEFT($L2,7)<>"MATCHED"'], fill=RED_FILL))
    wbk.conditional_formatting.add(f"A2:L{b}", FormulaRule(formula=[f'$L2="MATCHED - NO REF"'],
                                                           fill=PatternFill("solid", fgColor="FFE699")))
    wbk.freeze_panes = "B2"
    wbk.auto_filter.ref = f"A1:L{b}"
    BR_N = b

    # ---------------------------------------------------------------- Summary
    wsu = wb.create_sheet("Summary", 1)
    title(wsu, "Reconciliation Summary", "All figures are formulas over Order_Recon, Exceptions and Batch_Recon.")
    wsu["A4"] = "Key metrics"
    wsu["A4"].font = BOLD
    o, e, bb = f"Order_Recon!$K$2:$K${OR_N}", f"Exceptions!$G$2:$G${EX_N}", f"Batch_Recon!$L$2:$L${BR_N}"
    kpis = [
        ("Orders reconciled", f"=COUNTA(Order_Recon!$A$2:$A${OR_N})", INT),
        ("Auto-matched orders", f'=COUNTIF({o},"MATCHED")', INT),
        ("Auto-match rate", "=IF(B5=0,0,B6/B5)", PCT),
        ("Timing items (clear next period)", f'=COUNTIF({o},"TIMING")', INT),
        ("True exceptions", f'=COUNTA(Exceptions!$A$2:$A${EX_N})-COUNTIF({e},"TIMING")', INT),
        ("$ at risk (true exceptions)", f'=SUM(Exceptions!$H$2:$H${EX_N})-SUMIF({e},"TIMING",Exceptions!$H$2:$H${EX_N})', USD),
        ("Unexplained exceptions", f'=COUNTIF({o},"UNEXPLAINED")', INT),
        ("Settlement batches", f"=COUNTA(Batch_Recon!$A$2:$A${BR_N})", INT),
        ("Batches with bank variance", f'=COUNTIF({bb},"AMOUNT VARIANCE")+COUNTIF({bb},"NOT RECEIVED")', INT),
        ("Net bank variance ($)", f"=SUM(Batch_Recon!$I$2:$I${BR_N})", USD),
        ("Gateway fees paid ($)", f"=SUM(Batch_Recon!$F$2:$F${BR_N})", USD),
        ("Tie-out unexplained ($)", "=Tie_Out!$B$14", USD),
    ]
    for i, (lab, f, fmt) in enumerate(kpis, 5):
        wsu[f"A{i}"], wsu[f"B{i}"] = lab, f
        wsu[f"A{i}"].font, wsu[f"B{i}"].font = BODY, BOLD
        wsu[f"B{i}"].number_format = fmt
        wsu[f"A{i}"].border = wsu[f"B{i}"].border = BOX
    wsu["B16"].font = Font(name=F, size=10, bold=True, color="008000")

    wsu["D4"] = "Exceptions by type"
    wsu["D4"].font = BOLD
    for i, c in enumerate(["Exception Type", "Count", "$ at Risk", "Owner", "% of $"], 4):
        cell = wsu.cell(row=5, column=i, value=c)
        cell.font, cell.fill, cell.border = HDR_FONT, HDR_FILL, BOX
    for i, cat in enumerate(CATS, 6):
        wsu[f"D{i}"] = cat
        wsu[f"E{i}"] = f'=COUNTIF({e},D{i})'
        wsu[f"F{i}"] = f'=SUMIF({e},D{i},Exceptions!$H$2:$H${EX_N})'
        wsu[f"G{i}"] = f'=IFERROR(INDEX(Exceptions!$I$2:$I${EX_N},MATCH(D{i},{e},0)),"-")'
        wsu[f"H{i}"] = f"=IF(SUM($F$6:$F$12)=0,0,F{i}/SUM($F$6:$F$12))"
        wsu[f"E{i}"].number_format, wsu[f"F{i}"].number_format, wsu[f"H{i}"].number_format = INT, USD, PCT
        for c in "DEFGH":
            wsu[f"{c}{i}"].font, wsu[f"{c}{i}"].border = BODY, BOX
    wsu["D13"], wsu["E13"], wsu["F13"] = "Total", "=SUM(E6:E12)", "=SUM(F6:F12)"
    wsu["E13"].number_format, wsu["F13"].number_format = INT, USD
    for c in "DEF":
        wsu[f"{c}13"].font, wsu[f"{c}13"].border = BOLD, BOX
    for col, w in zip("ABCDEFGH", [34, 16, 3, 26, 9, 14, 18, 9]):
        wsu.column_dimensions[col].width = w

    # ------------------------------------------------------------------ Aging
    wa = wb.create_sheet("Aging", 2)
    title(wa, "Exception Aging ($ at risk)", "Days open measured from order date to period end (Inputs!B4).")
    buckets = ["0-15", "16-30", "31+"]
    for i, c in enumerate(["Exception Type"] + buckets + ["Total"], 1):
        cell = wa.cell(row=4, column=i, value=c)
        cell.font, cell.fill, cell.border = HDR_FONT, HDR_FILL, BOX
    for r, cat in enumerate(CATS, 5):
        wa[f"A{r}"] = cat
        wa[f"A{r}"].font, wa[f"A{r}"].border = BODY, BOX
        for j, bk in enumerate(buckets, 2):
            col = get_column_letter(j)
            wa[f"{col}{r}"] = (f'=SUMIFS(Exceptions!$H$2:$H${EX_N},Exceptions!$G$2:$G${EX_N},$A{r},'
                               f'Exceptions!$N$2:$N${EX_N},{col}$4)')
            wa[f"{col}{r}"].number_format, wa[f"{col}{r}"].font, wa[f"{col}{r}"].border = USD, BODY, BOX
        wa[f"E{r}"] = f"=SUM(B{r}:D{r})"
        wa[f"E{r}"].number_format, wa[f"E{r}"].font, wa[f"E{r}"].border = USD, BOLD, BOX
    tr = 5 + len(CATS)
    wa[f"A{tr}"] = "Total"
    wa[f"A{tr}"].font = BOLD
    for col in "BCDE":
        wa[f"{col}{tr}"] = f"=SUM({col}5:{col}{tr - 1})"
        wa[f"{col}{tr}"].number_format, wa[f"{col}{tr}"].font, wa[f"{col}{tr}"].border = USD, BOLD, BOX
    wa.conditional_formatting.add(f"D5:D{tr - 1}", CellIsRule(operator="greaterThan", formula=["0"], fill=RED_FILL))
    wa.column_dimensions["A"].width = 26
    for col in "BCDE":
        wa.column_dimensions[col].width = 15

    # ---------------------------------------------------------------- Tie_Out
    wt = wb.create_sheet("Tie_Out", 3)
    title(wt, "Tie-Out: Gateway vs SAP", "Proves every dollar of difference is explained by a named exception type.")
    wt["A4"], wt["B4"] = "Gateway net charged (captures - refunds)", f"=SUM(Order_Recon!$I$2:$I${OR_N})"
    wt["A5"], wt["B5"] = "SAP net posted in period", f"=SUM(Order_Recon!$J$2:$J${OR_N})"
    wt["A6"], wt["B6"] = "Difference to explain", "=B4-B5"
    wt["A7"] = "Explained by:"
    for i, cat in enumerate(CATS, 7):
        wt[f"C{i}"] = cat
        wt[f"B{i}"] = f'=SUMIF(Order_Recon!$K$2:$K${OR_N},C{i},Order_Recon!$L$2:$L${OR_N})'
        wt[f"C{i}"].font = BODY
    wt["A7"] = "Explained by:"
    wt["A14"], wt["B14"] = "Unexplained difference (must be 0.00)", "=ROUND(B6-SUM(B7:B13),2)"
    wt["A15"], wt["B15"] = "Result", '=IF(ABS(B14)<Inputs!$B$5,"TIES OUT","DOES NOT TIE - INVESTIGATE")'
    for r in range(4, 16):
        wt[f"A{r}"].font = BOLD if r in (6, 14, 15) else BODY
        wt[f"B{r}"].font = BOLD if r in (6, 14, 15) else BODY
        if r <= 14:
            wt[f"B{r}"].number_format = USD
        wt[f"B{r}"].border = BOX
    wt.conditional_formatting.add("B15", CellIsRule(operator="equal", formula=['"TIES OUT"'], fill=GREEN_FILL))
    wt.conditional_formatting.add("B15", CellIsRule(operator="notEqual", formula=['"TIES OUT"'], fill=RED_FILL))
    wt.column_dimensions["A"].width = 40
    wt.column_dimensions["B"].width = 18
    wt.column_dimensions["C"].width = 26

    # ---------------------------------------------------------------- Tickets
    wk = wb.create_sheet("Incident_Tickets")
    cols = ["Ticket ID", "Exception Type", "Assigned To", "Exceptions Linked", "$ at Risk",
            "Pattern Found", "Root Cause", "Requested Fix", "Priority", "Opened", "Status"]
    header(wk, 1, cols, [10, 24, 16, 11, 13, 40, 44, 40, 9, 11, 9])
    td = tickets[["ticket_id", "exception_type", "assigned_to"]].copy()
    write_rows(wk, td, 2, {})
    for r, row in enumerate(tickets.itertuples(index=False), 2):
        wk[f"D{r}"] = f'=COUNTIF(Exceptions!$G$2:$G${EX_N},B{r})'
        wk[f"E{r}"] = f'=SUMIF(Exceptions!$G$2:$G${EX_N},B{r},Exceptions!$H$2:$H${EX_N})'
        wk[f"D{r}"].number_format, wk[f"E{r}"].number_format = INT, USD
        for c, v in zip("FGHIJK", [row.pattern_found, row.root_cause, row.requested_fix, row.priority,
                                    row.opened, row.status]):
            wk[f"{c}{r}"] = v
        for c in "DEFGHIJK":
            wk[f"{c}{r}"].font = BODY
            wk[f"{c}{r}"].alignment = Alignment(wrap_text=True, vertical="top")

    # ------------------------------------------------------- Control_Checklist
    wc = wb.create_sheet("Control_Checklist", 4)
    title(wc, "Control Checklist", "Each result is a live formula. All must PASS before the reviewer signs off.")
    cols = ["#", "Control", "Risk it addresses", "Frequency", "Evidence", "Result"]
    for i, c in enumerate(cols, 1):
        cell = wc.cell(row=4, column=i, value=c)
        cell.font, cell.fill, cell.border = HDR_FONT, HDR_FILL, BOX
    controls = [
        ("Gateway-to-SAP difference fully explained", "Revenue misstated in ledger", "Daily", "Tie_Out!B14",
         '=IF(ABS(Tie_Out!B14)<Inputs!$B$5,"PASS","FAIL")'),
        ("No unexplained order breaks", "Unknown errors left in AR", "Daily", "Summary!B11",
         '=IF(Summary!B11=0,"PASS","FAIL")'),
        ("Every exception has an owner and ticket", "Breaks sit with no one accountable", "Daily",
         "Exceptions!I:L", f'=IF(COUNTBLANK(Exceptions!$I$2:$I${EX_N})+COUNTIF(Exceptions!$L$2:$L${EX_N},"-")'
                           f'=COUNTIF(Exceptions!$G$2:$G${EX_N},"TIMING"),"PASS","FAIL")'),
        ("Every payout batch received in bank", "Cash not collected", "Daily", "Batch_Recon!L",
         f'=IF(COUNTIF(Batch_Recon!$L$2:$L${BR_N},"NOT RECEIVED")=0,"PASS","FAIL")'),
        ("Payout equals bank deposit", "Gateway reserves / short payments", "Daily", "Batch_Recon!I",
         f'=IF(COUNTIF(Batch_Recon!$L$2:$L${BR_N},"AMOUNT VARIANCE")=0,"PASS","FAIL - "&'
         f'COUNTIF(Batch_Recon!$L$2:$L${BR_N},"AMOUNT VARIANCE")&" batch(es)")'),
        ("No exception older than 30 days", "Stale items written off late", "Weekly", "Aging!D",
         "=IF(Aging!D12=0,\"PASS\",\"FAIL\")"),
        ("Reviewer sign-off recorded", "Recon not independently checked", "Monthly", "Inputs!B7:B8",
         '=IF(AND(Inputs!B7<>"",Inputs!B8<>""),"PASS","PENDING")'),
    ]
    for i, (c, risk, freq, ev, f) in enumerate(controls, 5):
        for j, v in enumerate([i - 4, c, risk, freq, ev, f], 1):
            cell = wc.cell(row=i, column=j, value=v)
            cell.font, cell.border = BODY, BOX
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    last = 4 + len(controls)
    wc.conditional_formatting.add(f"F5:F{last}", FormulaRule(formula=['LEFT(F5,4)="PASS"'], fill=GREEN_FILL))
    wc.conditional_formatting.add(f"F5:F{last}", FormulaRule(formula=['LEFT(F5,4)="FAIL"'], fill=RED_FILL))
    wc.conditional_formatting.add(f"F5:F{last}", FormulaRule(formula=['F5="PENDING"'],
                                                             fill=PatternFill("solid", fgColor="FFE699")))
    for col, w in zip("ABCDEF", [4, 40, 34, 11, 16, 22]):
        wc.column_dimensions[col].width = w

    for s in wb.worksheets:
        s.sheet_properties.tabColor = {"Summary": "1F3864", "Tie_Out": "008000",
                                       "Control_Checklist": "C00000"}.get(s.title, "BFBFBF")
    path = XL / "D2C_Settlement_Recon_Nov2026.xlsx"
    wb.save(path)
    print(path)


if __name__ == "__main__":
    main()
