-- ============================================================================
-- Business question
--   How dependent is the business on a small number of customers?
-- Why it matters
--   Concentration is a risk statement and a targeting statement at once. If
--   the top 10% of customers carry most of the revenue, retention of that
--   decile is the highest-value activity in the business - and losing a
--   handful of accounts is a material revenue event.
-- Technique: NTILE decile bucketing + share-of-total windows
-- ============================================================================
WITH deciles AS (
    SELECT
        customer_id,
        net_revenue,
        orders,
        NTILE(10) OVER (ORDER BY net_revenue DESC) AS revenue_decile
    FROM dim_customer
)
SELECT
    revenue_decile,
    COUNT(*)                                                   AS customers,
    ROUND(SUM(net_revenue), 2)                                 AS net_revenue,
    ROUND(100.0 * SUM(net_revenue) / SUM(SUM(net_revenue)) OVER (), 2) AS pct_of_revenue,
    ROUND(100.0 * SUM(SUM(net_revenue)) OVER (ORDER BY revenue_decile
                                              ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
          / SUM(SUM(net_revenue)) OVER (), 2)                  AS cumulative_pct_of_revenue,
    ROUND(AVG(net_revenue), 2)                                 AS avg_revenue_per_customer,
    ROUND(AVG(orders), 2)                                      AS avg_orders_per_customer,
    ROUND(MIN(net_revenue), 2)                                 AS min_revenue_in_decile,
    ROUND(MAX(net_revenue), 2)                                 AS max_revenue_in_decile
FROM deciles
GROUP BY revenue_decile
ORDER BY revenue_decile;
