# DAX measures

All measures live in a `_Measures` table. Format shown in brackets.

```DAX
Orders = COUNTROWS ( fact_order_recon )                                         -- [Whole number]

Matched Orders =
CALCULATE ( [Orders], fact_order_recon[recon_status] = "MATCHED" )              -- [Whole number]

Auto-Match Rate = DIVIDE ( [Matched Orders], [Orders] )                         -- [Percentage, 1 dp]

Timing Items =
CALCULATE ( [Orders], fact_order_recon[recon_status] = "TIMING" )               -- [Whole number]

Exceptions = COUNTROWS ( fact_exceptions )                                      -- [Whole number]

$ At Risk = SUM ( fact_exceptions[amount_at_risk] )                             -- [Currency, 0 dp]

Exceptions per 1K Orders = DIVIDE ( [Exceptions], [Orders] ) * 1000             -- [Decimal, 1 dp]

Bank Short-Paid = SUM ( fact_batch_recon[variance] )                            -- [Currency, 0 dp]

-- Every dollar of gateway-vs-SAP difference must belong to a named exception type
Tie-Out Unexplained =
VAR Difference = SUM ( fact_order_recon[gw_net] ) - SUM ( fact_order_recon[sap_net] )
VAR Explained =
    CALCULATE ( SUM ( fact_order_recon[gw_minus_sap] ), fact_order_recon[recon_status] <> "MATCHED" )
RETURN ROUND ( Difference - Explained, 2 )                                      -- [Currency, 2 dp]

-- Share of exceptions coming from the single biggest cause (high = one system issue)
Concentration Score =
VAR ByType =
    ADDCOLUMNS ( VALUES ( dim_exception_type[exception_type] ), "@n", [Exceptions] )
RETURN DIVIDE ( MAXX ( ByType, [@n] ), [Exceptions] )                           -- [Percentage, 1 dp]

-- Week over week (uses the latest COMPLETE Monday-Sunday week)
Last Full Week =
CALCULATE ( MAX ( dim_date[week_start] ), REMOVEFILTERS ( dim_date ), dim_date[is_complete_week] = TRUE () )

Exceptions Last Week =
VAR Wk = [Last Full Week]
RETURN CALCULATE ( [Exceptions], REMOVEFILTERS ( dim_date ), dim_date[week_start] = Wk )

Exceptions Prior Week =
VAR Wk = [Last Full Week] - 7
RETURN CALCULATE ( [Exceptions], REMOVEFILTERS ( dim_date ), dim_date[week_start] = Wk )

WoW Change % =
DIVIDE ( [Exceptions Last Week] - [Exceptions Prior Week], [Exceptions Prior Week] )   -- [Percentage, 1 dp]

Concentration Last Week =
VAR Wk = [Last Full Week]
RETURN CALCULATE ( [Concentration Score], REMOVEFILTERS ( dim_date ), dim_date[week_start] = Wk )  -- [Percentage, 1 dp]

-- Month over month
Exceptions Last Month =
VAR Mth = CALCULATE ( MAX ( dim_date[month_start] ), REMOVEFILTERS ( dim_date ) )
RETURN CALCULATE ( [Exceptions], REMOVEFILTERS ( dim_date ), dim_date[month_start] = Mth )

Exceptions Prior Month =
VAR Mth = EDATE ( CALCULATE ( MAX ( dim_date[month_start] ), REMOVEFILTERS ( dim_date ) ), -1 )
RETURN CALCULATE ( [Exceptions], REMOVEFILTERS ( dim_date ), dim_date[month_start] = Mth )

MoM Change % =
DIVIDE ( [Exceptions Last Month] - [Exceptions Prior Month], [Exceptions Prior Month] ) -- [Percentage, 1 dp]

-- Pearson correlation between daily order volume and daily exceptions
Daily Correlation =
VAR Days =
    FILTER (
        ADDCOLUMNS ( VALUES ( dim_date[date] ), "@x", [Orders], "@y", [Exceptions] + 0 ),
        [@x] > 0
    )
VAR MeanX = AVERAGEX ( Days, [@x] )
VAR MeanY = AVERAGEX ( Days, [@y] )
VAR Cov = SUMX ( Days, ( [@x] - MeanX ) * ( [@y] - MeanY ) )
VAR SpreadX = SUMX ( Days, ( [@x] - MeanX ) ^ 2 )
VAR SpreadY = SUMX ( Days, ( [@y] - MeanY ) ^ 2 )
RETURN DIVIDE ( Cov, SQRT ( SpreadX * SpreadY ) )                                     -- [Decimal, 2 dp]
```

**Design notes**
- `fact_order_recon` is deliberately *not* related to `dim_exception_type`, so filtering by exception type never changes the order count used in rates and correlation.
- `DIVIDE` instead of `/` returns blank rather than an error when a slicer leaves zero rows.
- Week-over-week compares complete Monday–Sunday weeks only; partial weeks at the edges of the period would distort counts.
