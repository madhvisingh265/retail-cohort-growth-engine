-- ============================================================================
-- Business question
--   Who are the customers, what is each one worth, and how do they rank?
-- Why it matters
--   Any targeting decision needs a ranked customer list with the measures that
--   justify the targeting: value, frequency, basket size, recency.
-- Technique: window functions (RANK, PERCENT_RANK, running share of total)
-- ============================================================================
SELECT
    customer_id,
    country,
    cohort_month,
    orders,
    ROUND(net_revenue, 2)                                   AS net_revenue,
    ROUND(avg_order_value, 2)                               AS avg_order_value,
    recency_days,
    tenure_days,
    is_repeat_customer,
    RANK() OVER (ORDER BY net_revenue DESC)                 AS revenue_rank,
    ROUND(100.0 * PERCENT_RANK() OVER (ORDER BY net_revenue), 2) AS revenue_percentile,
    ROUND(100.0 * net_revenue / SUM(net_revenue) OVER (), 4) AS pct_of_total_revenue,
    ROUND(100.0 * SUM(net_revenue) OVER (ORDER BY net_revenue DESC
                                         ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
          / SUM(net_revenue) OVER (), 2)                    AS cumulative_pct_of_revenue
FROM dim_customer
ORDER BY net_revenue DESC;
