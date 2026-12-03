# D2C Order-to-Cash Settlement Reconciliation

**Reconciling 12,000 e-commerce orders across the order system, payment gateways, the bank and SAP, then finding *why* the numbers don't match.**

![Settlement Health dashboard](images/dashboard_settlement_health.png)

> All data is **synthetic**. Brands (Lumiere Skin, Velvet Hue Cosmetics, Aurelle Hair, Maison Noor Fragrance) and payment gateways (CardStream, PayFlow, WalletPay) are fictional.

---

## The business problem

When a customer buys a lipstick on a brand's website, the same sale shows up in **four different systems**:

```
 Customer order          Card is charged          Money arrives           Revenue is booked
┌──────────────┐       ┌────────────────┐       ┌──────────────┐       ┌──────────────────┐
│     OMS      │ ────► │ Payment gateway│ ────► │     Bank     │       │  SAP S/4HANA     │
│ (what sold)  │       │ (what charged) │ T+2   │ (what landed)│       │ (what's in the   │
└──────────────┘       └────────────────┘       └──────────────┘       │   ledger)        │
        └──────────────────────────────── interface (IDoc) ──────────► └──────────────────┘
```

They should all agree, and every day some of them don't. A cash applications analyst finds those breaks, works out the root cause and gets the right team to fix it **before it hits accounts receivable or the month-end close**.

This project rebuilds that daily process end to end.

## What it does

| Step | Tool | Output |
|---|---|---|
| 1. Generate 2 months of D2C data (12,000 orders, 5 source systems) with realistic problems planted in it | Python | `data/raw/` |
| 2. **3-way match** each order: OMS ↔ gateway ↔ SAP | SQL | `order_recon` |
| 3. Match each gateway **payout batch ↔ bank deposit** | SQL | `batch_recon` |
| 4. Classify every break by root cause, assign an owner, age it, and group it into **incident tickets** | Python | `exception_log`, `incident_tickets` |
| 5. **Tie-out**: prove every dollar of difference is explained | Python + Excel | `tie_out` |
| 6. Reusable, formula-driven **Excel recon workbook** with a control checklist | Excel | `excel/` |
| 7. **Power BI** star-schema model, DAX measures and dashboard | Power BI | `powerbi/` |

## Results (Oct 1 – Nov 30, 2026)

| Metric | Result |
|---|---|
| Orders reconciled | **12,000** (≈ $926K charged) |
| Auto-matched across all 3 systems | **92.8%** (11,131 orders) |
| Timing differences (posted after close, clear next month) | 214 |
| True exceptions found | **655 orders, $29,609 at risk** |
| Unexplained after rules | **0** |
| Tie-out difference | **$0.00** |
| Payout batches checked against bank | 183. 2 short-paid ($1,179 reserve holds), 1 deposit with no reference |

### The 6 types of break the engine catches

| Exception | What happened | Owner | Fix |
|---|---|---|---|
| **Pricing mismatch** | Promo discount given on the website, but SAP billed full price | Pricing / IT | Load the promo condition in SAP, re-bill |
| **Interface failure** | Order never reached SAP (IDoc failed) | IT | Fix mapping, reprocess IDocs |
| **Billing block** | SAP won't bill: delivery not confirmed | Supply Chain | Confirm delivery, release block |
| **Cancelled but captured** | Customer cancelled but was still charged | AR / Customer Care | Refund customer |
| **Refund not posted** | Customer refunded, but no credit memo in SAP | AR | Post credit memo |
| **Duplicate capture** | Gateway charged the customer twice | IT / Payments | Refund, fix retry logic |

### Root causes found
Grouping exceptions by gateway, brand, promo and date showed that most of the dollars came from **two fixable system issues**, not hundreds of random errors:

1. **INC-1001 – HOLIDAY20 promo missing from SAP pricing (413 orders, $8,002 over-billed).** Every case was *Velvet Hue Cosmetics* with promo *HOLIDAY20*, starting the week of Black Friday. One pricing-condition fix clears all 413.
2. **INC-1002 – WalletPay interface failure (91 orders, $7,899 unposted).** 74% occurred between Nov 12–14, which points to an interface mapping change, not user error. Fixing the mapping and reprocessing the failed IDocs clears them.
3. **Duplicate captures were 100% CardStream**, which points to that gateway's retry logic.

![Exceptions and aging](images/dashboard_exceptions_aging.png)

## Excel workbook
`excel/D2C_Settlement_Recon_Nov2026.xlsx` contains **38,000+ live formulas**, so pasting in a new day's data recalculates everything.

| Tab | Purpose |
|---|---|
| Inputs | Period end, tolerance, preparer / reviewer sign-off |
| Summary | KPIs and exceptions by type (`COUNTIF`, `SUMIF`, `INDEX/MATCH`) |
| Aging | $ at risk by type × age bucket (`SUMIFS`) |
| Tie_Out | Gateway total − SAP total = sum of explained breaks → **TIES OUT** |
| Control_Checklist | 7 controls, each a live PASS / FAIL formula |
| Order_Recon | 12,000 orders with variance and "ties out?" formulas |
| Exceptions | Exception log with owner, ticket, days open, aging, status dropdown |
| Batch_Recon | Payout vs bank, fee rate, variance status |
| Incident_Tickets | One ticket per root cause, linked to the exception log |

## Power BI
A star schema (4 fact tables, 4 dimensions) is in `powerbi/data/`. The DAX measures are in [`powerbi/DAX_measures.md`](powerbi/DAX_measures.md), and [`powerbi/BUILD_GUIDE.md`](powerbi/BUILD_GUIDE.md) describes the data model and report design. A colour theme is in `powerbi/d2c_theme.json`.

## How to run
```bash
pip install -r requirements.txt
python run_all.py        # generate data → reconcile → Excel → Power BI model + images
pytest -q                # 6 checks: every order classified, tie-out = 0, etc.
```

## Repo layout
```
sql/        01_order_recon.sql (3-way match + classification rules), 02_batch_recon.sql
src/        generate_data.py, reconcile.py, build_excel.py, build_powerbi.py
data/raw/   the 5 source-system extracts
data/output exception_log, incident_tickets, tie_out, order_recon, batch_recon
excel/      reconciliation workbook
powerbi/    star-schema CSVs, DAX, build guide
tests/      pytest checks
```

## Limitations / what I'd do next
- **The engine scores 100% against the planted answer key because I wrote the rules knowing which breaks exist.** Real data would produce some "UNEXPLAINED" items for manual review. The rules are built to send anything they don't recognise to that bucket instead of forcing it into a category.
- Real gateways settle in batches with chargebacks, reserves and FX. I modelled reserves only.
- Next steps: schedule the job daily, email the owner of each new ticket, and track mean time to resolve.

---
*Built by Sumaiya Muhaimeen · Synthetic data only*
