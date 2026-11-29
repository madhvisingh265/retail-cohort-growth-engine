-- ============================================================================
-- Business question
--   What does a typical order look like, and is the average order value
--   representative or dragged by outliers?
-- Why it matters
--   AOV targets set off the mean are misleading when the distribution is
--   skewed. The median and the quantiles tell you whether a "raise AOV"
--   initiative should target the middle of the book or the tail.
-- Technique: QUANTILE_CONT, aggregation, monthly trend
-- ============================================================================
WITH overall AS (
    SELECT
        'all orders'                               AS scope,
        COUNT(*)                                   AS orders,
        ROUND(AVG(order_value), 2)                 AS mean_aov,
        ROUND(QUANTILE_CONT(order_value, 0.10), 2) AS p10,
        ROUND(QUANTILE_CONT(order_value, 0.25), 2) AS p25,
        ROUND(QUANTILE_CONT(order_value, 0.50), 2) AS median,
        ROUND(QUANTILE_CONT(order_value, 0.75), 2) AS p75,
        ROUND(QUANTILE_CONT(order_value, 0.90), 2) AS p90,
        ROUND(QUANTILE_CONT(order_value, 0.99), 2) AS p99,
        ROUND(MAX(order_value), 2)                 AS max_order,
        ROUND(AVG(distinct_products), 2)           AS avg_distinct_products,
        ROUND(AVG(units), 2)                       AS avg_units
    FROM fct_order
)
SELECT * FROM overall;
