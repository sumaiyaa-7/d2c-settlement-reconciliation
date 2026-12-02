-- =====================================================================
-- ORDER-LEVEL 3-WAY RECONCILIATION:  OMS  <->  Payment Gateway  <->  SAP
-- Period close date is passed in as :period_end (2026-11-30)
--
-- Idea: for every order, compare
--   what the customer was charged (gateway net = captures - refunds)
--   with what hit the ledger       (SAP net    = posted invoices - credit memos)
-- If they agree, the order is MATCHED. If not, a rule decides WHY.
-- =====================================================================

DROP TABLE IF EXISTS order_recon;

CREATE TABLE order_recon AS
WITH
gw AS (                                   -- 1. Gateway view per order
    SELECT order_id,
           SUM(CASE WHEN txn_type = 'CAPTURE' THEN gross_amount ELSE 0 END)  AS gw_captured,
           SUM(CASE WHEN txn_type = 'CAPTURE' THEN 1 ELSE 0 END)             AS capture_count,
           -SUM(CASE WHEN txn_type = 'REFUND'  THEN gross_amount ELSE 0 END) AS gw_refunded,
           SUM(gross_amount)                                                 AS gw_net
    FROM gateway_transactions
    GROUP BY order_id
),
sap AS (                                  -- 2. SAP view per order
    SELECT order_id,
           -- only documents that actually reached the ledger inside the period count
           SUM(CASE WHEN interface_status = 'POSTED' AND posting_date <= :period_end
                    THEN amount ELSE 0 END)                                   AS sap_net,
           MAX(CASE WHEN interface_status = 'FAILED'  THEN 1 ELSE 0 END)      AS has_failed_idoc,
           MAX(CASE WHEN interface_status = 'BLOCKED' THEN 1 ELSE 0 END)      AS has_billing_block,
           MAX(CASE WHEN interface_status = 'POSTED' AND posting_date > :period_end
                    THEN 1 ELSE 0 END)                                        AS posted_after_close,
           MAX(CASE WHEN doc_type = 'CREDIT_MEMO' THEN 1 ELSE 0 END)          AS has_credit_memo,
           MAX(CASE WHEN doc_type = 'INVOICE' THEN amount END)                AS sap_invoice_amount
    FROM sap_postings
    GROUP BY order_id
),
joined AS (                               -- 3. Line everything up on order_id
    SELECT o.order_id, o.order_date, o.brand, o.channel, o.gateway, o.promo_code,
           o.order_status, o.subtotal, o.discount, o.order_total,
           CASE WHEN o.order_status = 'Shipped' THEN o.order_total ELSE 0 END AS oms_expected,
           COALESCE(g.gw_captured, 0)   AS gw_captured,
           COALESCE(g.capture_count, 0) AS capture_count,
           COALESCE(g.gw_refunded, 0)   AS gw_refunded,
           ROUND(COALESCE(g.gw_net, 0), 2)  AS gw_net,
           ROUND(COALESCE(s.sap_net, 0), 2) AS sap_net,
           COALESCE(s.has_failed_idoc, 0)    AS has_failed_idoc,
           COALESCE(s.has_billing_block, 0)  AS has_billing_block,
           COALESCE(s.posted_after_close, 0) AS posted_after_close,
           COALESCE(s.has_credit_memo, 0)    AS has_credit_memo,
           s.sap_invoice_amount,
           -- what SAP would bill if the promo discount were ignored
           ROUND(o.subtotal + ROUND(o.subtotal * 0.06625, 2), 2) AS list_price_total
    FROM oms_orders o
    LEFT JOIN gw  g ON g.order_id = o.order_id
    LEFT JOIN sap s ON s.order_id = o.order_id
)
SELECT *,
       ROUND(gw_net - sap_net, 2) AS gw_minus_sap,
       -- 4. Classification rules, checked top to bottom (first match wins)
       CASE
         WHEN order_status = 'Cancelled' AND gw_net > 0                    THEN 'CANCELLED_BUT_CAPTURED'
         WHEN capture_count > 1                                            THEN 'DUPLICATE_CAPTURE'
         WHEN ABS(gw_net - sap_net) < 0.01 AND ABS(gw_net - oms_expected) < 0.01
                                                                           THEN 'MATCHED'
         WHEN has_failed_idoc = 1                                          THEN 'INTERFACE_FAILURE'
         WHEN has_billing_block = 1                                        THEN 'BILLING_BLOCK'
         WHEN discount > 0 AND ABS(sap_invoice_amount - list_price_total) < 0.01
                                                                           THEN 'PRICING_MISMATCH'
         WHEN gw_refunded > 0 AND has_credit_memo = 0                      THEN 'REFUND_NOT_POSTED'
         WHEN posted_after_close = 1                                       THEN 'TIMING'
         ELSE 'UNEXPLAINED'
       END AS recon_status
FROM joined;
