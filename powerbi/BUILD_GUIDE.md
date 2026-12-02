# Power BI build guide

Requires **Power BI Desktop** (Windows).
The data model is already prepared in `powerbi/data/`. The finished pages should look like the previews in `images/`.

---

## Step 1: Load the data
1. Open Power BI Desktop and choose **Get data → Text/CSV**.
2. Load all 8 files in `powerbi/data/`, one at a time. Click **Load**, not Transform.
3. Open **Model view** (the third icon on the left). Check the data types:
   - Every `*_date` and `date` column should be **Date**, not Date/Time.
   - Every `$`-type column (`gw_net`, `sap_net`, `amount_at_risk`, `payout_amount`, …) should be **Fixed decimal number**.

## Step 2: Create relationships (star schema)
Drag one column onto the other in Model view. Every relationship is many-to-one, single direction.

| From (fact, many side) | To (dimension, one side) |
|---|---|
| `fact_order_recon[order_date]` | `dim_date[date]` |
| `fact_order_recon[brand]` | `dim_brand[brand]` |
| `fact_order_recon[gateway]` | `dim_gateway[gateway]` |
| `fact_order_recon[recon_status]` | `dim_exception_type[recon_status]` |
| `fact_exceptions[order_date]` | `dim_date[date]` |
| `fact_exceptions[brand]` | `dim_brand[brand]` |
| `fact_exceptions[gateway]` | `dim_gateway[gateway]` |
| `fact_exceptions[recon_status]` | `dim_exception_type[recon_status]` |
| `fact_batch_recon[gateway]` | `dim_gateway[gateway]` |

Then right-click `dim_date` → **Mark as date table** → choose `date`.


## Step 3: Add the measures
Create an empty table to hold them: **Home → Enter data**, name it `_Measures`, then Load.
Select it and use **New measure** to paste each measure from `DAX_measures.md`.

## Step 4: Build the pages

**Page 1: Settlement Health**
- 6 **Card** visuals: `Orders Reconciled`, `Auto-Match Rate`, `True Exceptions`, `Timing Items`, `Batches With Variance`, `Tie-Out Unexplained`
- **Stacked column chart**: X = `fact_exceptions[order_date]`, Y = `True Exceptions`, Legend = `dim_exception_type[label]`
- **Bar chart**: Y = `dim_exception_type[label]`, X = `$ At Risk`. Filter `is_true_break = True` and sort descending.
- **Slicers** across the top: `dim_brand[brand]`, `dim_gateway[gateway]`, `dim_date[date]` (between)

**Page 2: Exceptions & Aging**
- **Stacked bar**: Y = `dim_exception_type[label]`, X = `$ At Risk`, Legend = `fact_exceptions[aging_bucket]`. Use light-to-dark blue, so older items are darker.
- **Matrix**: Rows = `fact_exceptions[owner]`, Columns = `aging_bucket`, Values = `$ At Risk`
- **Table**: `fact_incident_tickets` (ticket_id, exception_type, assigned_to, exceptions_linked, amount_at_risk, pattern_found, requested_fix, priority)

**Page 3: Settlements (Payout vs Bank)**
- **Line chart**: X = `fact_batch_recon[payout_date]`, Y = `Payout Amount` and `Bank Amount`
- **Card**: `Bank Variance $`, `Fee Rate`
- **Table**: batches where `recon_status <> "MATCHED"`

## Step 5: Polish
- **View → Themes**: pick one theme and stay with it. Navy and blue matches the previews.
- Add a text box on every page: *"Synthetic data · fictional brands"*
- Turn on **drill-through** from the exception bar to a details page filtered on `fact_exceptions`.

## Step 6: Save
- Save as `powerbi/D2C_Settlement_Recon.pbix` and commit it to GitHub.
- Take screenshots of each page for the README.
