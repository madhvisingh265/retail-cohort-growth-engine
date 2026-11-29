-- ============================================================================
-- Business question
--   How long does each customer normally leave between orders, and who is now
--   overdue against their own rhythm?
-- Why it matters
--   A customer who always buys every 30 days and has been silent for 80 days
--   is a far stronger reorder target than a customer who buys twice a year and
--   is 80 days quiet. A single company-wide "lapsed after 90 days" rule
--   conflates the two and wastes contacts.
-- Technique: LAG window function per customer, MEDIAN/STDDEV aggregation
-- ============================================================================
WITH gaps AS (
    SELECT
        customer_id,
        order_ts,
        DATE_DIFF('day',
                  LAG(order_ts) OVER (PARTITION BY customer_id ORDER BY order_ts),
                  order_ts) AS gap_days
    FROM fct_order
),
per_customer AS (
    SELECT
        customer_id,
        COUNT(gap_days)                 AS gap_count,
        ROUND(MEDIAN(gap_days), 1)      AS median_gap_days,
        ROUND(AVG(gap_days), 1)         AS mean_gap_days,
        ROUND(STDDEV_SAMP(gap_days), 1) AS stddev_gap_days,
        MIN(gap_days)                   AS min_gap_days,
        MAX(gap_days)                   AS max_gap_days
    FROM gaps
    WHERE gap_days IS NOT NULL
    GROUP BY customer_id
)
SELECT
    p.customer_id,
    c.orders,
    p.gap_count,
    p.median_gap_days,
    p.mean_gap_days,
    p.stddev_gap_days,
    p.min_gap_days,
    p.max_gap_days,
    c.recency_days,
    ROUND(c.recency_days / NULLIF(p.median_gap_days, 0), 2) AS overdue_ratio,
    ROUND(c.net_revenue, 2)                                 AS net_revenue,
    -- Coefficient of variation: how regular is this customer? Low = clockwork,
    -- high = erratic, so the median gap means less.
    ROUND(p.stddev_gap_days / NULLIF(p.mean_gap_days, 0), 2) AS gap_cv
FROM per_customer p
JOIN dim_customer c USING (customer_id)
WHERE p.gap_count >= 2        -- at least 3 orders => at least 2 gaps
ORDER BY overdue_ratio DESC;
