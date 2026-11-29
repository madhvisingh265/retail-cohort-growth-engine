-- ============================================================================
-- Business question
--   What share of customers ever come back, and how quickly does the second
--   order arrive?
-- Why it matters
--   The first-to-second-order step is where most retail customer value is won
--   or lost. It is also the step a growth team can most directly influence.
-- Censoring warning
--   "Ever repeated" is unfair to recently acquired cohorts: a customer
--   acquired in the final month has had almost no time to come back. This
--   query therefore reports BOTH the raw lifetime rate and a fixed 90-day
--   window rate restricted to cohorts that had a full 90 days of observation.
-- Technique: CTEs, ROW_NUMBER window, conditional aggregation, date arithmetic
-- ============================================================================
WITH ordered AS (
    SELECT
        customer_id,
        invoice_id,
        order_ts,
        order_month,
        ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY order_ts, invoice_id) AS order_seq
    FROM fct_order
),
first_order AS (
    SELECT customer_id, order_ts AS first_ts, order_month AS cohort_month
    FROM ordered WHERE order_seq = 1
),
second_order AS (
    SELECT customer_id, order_ts AS second_ts
    FROM ordered WHERE order_seq = 2
),
bounds AS (SELECT MAX(order_ts) AS max_ts FROM fct_order),
joined AS (
    SELECT
        f.customer_id,
        f.cohort_month,
        f.first_ts,
        s.second_ts,
        DATE_DIFF('day', f.first_ts, s.second_ts)      AS days_to_second,
        -- Did this customer have a full 90 days of observable time?
        DATE_DIFF('day', f.first_ts, b.max_ts) >= 90   AS had_90d_window
    FROM first_order f
    LEFT JOIN second_order s USING (customer_id)
    CROSS JOIN bounds b
)
SELECT
    cohort_month,
    COUNT(*)                                                       AS cohort_size,
    COUNT(second_ts)                                               AS ever_repeated,
    ROUND(100.0 * COUNT(second_ts) / COUNT(*), 2)                  AS repeat_rate_lifetime_pct,
    -- 90-day rate, only over customers whose 90-day window is fully observed.
    SUM(CASE WHEN had_90d_window THEN 1 ELSE 0 END)                AS eligible_90d,
    SUM(CASE WHEN had_90d_window AND days_to_second <= 90 THEN 1 ELSE 0 END) AS repeated_within_90d,
    ROUND(100.0 * SUM(CASE WHEN had_90d_window AND days_to_second <= 90 THEN 1 ELSE 0 END)
          / NULLIF(SUM(CASE WHEN had_90d_window THEN 1 ELSE 0 END), 0), 2) AS repeat_rate_90d_pct,
    ROUND(MEDIAN(days_to_second), 1)                               AS median_days_to_second
FROM joined
GROUP BY cohort_month
ORDER BY cohort_month;
