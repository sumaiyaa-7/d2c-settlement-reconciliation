-- =====================================================================
-- BATCH-LEVEL RECONCILIATION:  Gateway payout  <->  Bank deposit
-- Step 1: match on the batch reference printed on the ACH deposit
-- Step 2: for deposits with no usable reference, match on amount + date
-- =====================================================================

DROP TABLE IF EXISTS batch_recon;

CREATE TABLE batch_recon AS
WITH
by_ref AS (
    SELECT p.batch_id, d.deposit_id, 'REFERENCE' AS match_rule
    FROM gateway_payouts p
    JOIN bank_deposits d ON d.reference = 'ACH ' || p.batch_id
),
by_amount AS (
    SELECT p.batch_id, d.deposit_id, 'AMOUNT_AND_DATE' AS match_rule
    FROM gateway_payouts p
    JOIN bank_deposits d
      ON ABS(d.amount - p.payout_amount) < 0.01
     AND d.deposit_date = p.payout_date
    WHERE p.batch_id  NOT IN (SELECT batch_id   FROM by_ref)
      AND d.deposit_id NOT IN (SELECT deposit_id FROM by_ref)
),
links AS (
    SELECT * FROM by_ref
    UNION ALL
    SELECT * FROM by_amount
)
SELECT p.batch_id, p.gateway, p.activity_date, p.payout_date,
       p.gross, p.fees, p.payout_amount,
       d.deposit_id, d.deposit_date, d.reference AS bank_reference,
       COALESCE(d.amount, 0)                       AS bank_amount,
       ROUND(p.payout_amount - COALESCE(d.amount, 0), 2) AS variance,
       COALESCE(l.match_rule, 'NONE')              AS match_rule,
       CASE
         WHEN d.deposit_id IS NULL                          THEN 'NOT_RECEIVED'
         WHEN ABS(p.payout_amount - d.amount) >= 0.01       THEN 'AMOUNT_VARIANCE'
         WHEN l.match_rule = 'AMOUNT_AND_DATE'              THEN 'MATCHED_NO_REFERENCE'
         ELSE 'MATCHED'
       END AS recon_status
FROM gateway_payouts p
LEFT JOIN links l          ON l.batch_id = p.batch_id
LEFT JOIN bank_deposits d  ON d.deposit_id = l.deposit_id;
