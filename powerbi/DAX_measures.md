# DAX measures

Paste each one with **New measure** on the `_Measures` table.

```DAX
Orders Reconciled = COUNTROWS ( fact_order_recon )

Matched Orders =
CALCULATE ( COUNTROWS ( fact_order_recon ), fact_order_recon[recon_status] = "MATCHED" )

Auto-Match Rate = DIVIDE ( [Matched Orders], [Orders Reconciled] )

Timing Items =
CALCULATE ( COUNTROWS ( fact_order_recon ), fact_order_recon[recon_status] = "TIMING" )

True Exceptions =
CALCULATE ( COUNTROWS ( fact_exceptions ), fact_exceptions[recon_status] <> "TIMING" )

$ At Risk = SUM ( fact_exceptions[amount_at_risk] )

$ At Risk (True Breaks) =
CALCULATE ( [$ At Risk], fact_exceptions[recon_status] <> "TIMING" )

Gateway Net = SUM ( fact_order_recon[gw_net] )

SAP Posted = SUM ( fact_order_recon[sap_net] )

Gateway vs SAP Difference = [Gateway Net] - [SAP Posted]

-- Every dollar of difference must belong to a named exception type
Tie-Out Unexplained =
VAR Explained =
    CALCULATE ( SUM ( fact_order_recon[gw_minus_sap] ), fact_order_recon[recon_status] <> "MATCHED" )
RETURN ROUND ( [Gateway vs SAP Difference] - Explained, 2 )

Avg Days Open = AVERAGE ( fact_exceptions[days_open] )

$ Over 30 Days =
CALCULATE ( [$ At Risk], fact_exceptions[aging_bucket] = "31+" )

Payout Amount = SUM ( fact_batch_recon[payout_amount] )

Bank Amount = SUM ( fact_batch_recon[bank_amount] )

Bank Variance $ = [Payout Amount] - [Bank Amount]

Batches With Variance =
CALCULATE ( COUNTROWS ( fact_batch_recon ), fact_batch_recon[recon_status] = "AMOUNT_VARIANCE" )

Fee Rate = DIVIDE ( SUM ( fact_batch_recon[fees] ), SUM ( fact_batch_recon[gross] ) )

Exception Rate = DIVIDE ( [True Exceptions], [Orders Reconciled] )
```

**Design notes:** `CALCULATE` changes the filter context, for example counting only matched orders. `DIVIDE` is used instead of `/` so an empty slicer selection returns blank instead of an error. `Tie-Out Unexplained` proves the model still balances under any slicer selection.
