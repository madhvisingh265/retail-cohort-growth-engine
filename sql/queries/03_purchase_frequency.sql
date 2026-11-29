-- ============================================================================
-- Business question
--   How often do customers actually buy, and what share of revenue sits with
--   each frequency band?
-- Why it matters
--   "Increase purchase frequency" is only actionable if you know where
--   customers currently sit. Moving a one-time buyer to a second order is a
--   different intervention from moving a 5-order buyer to 6.
-- Technique: CASE banding + aggregation + share-of-total window
-- ============================================================================
WITH banded AS (
    SELECT
        customer_id,
        orders,
        net_revenue,
        CASE
            WHEN orders = 1          THEN '1 order (one-time)'
            WHEN orders = 2          THEN '2 orders'
            WHEN orders BETWEEN 3 AND 5   THEN '3-5 orders'
            WHEN orders BETWEEN 6 AND 10  THEN '6-10 orders'
            WHEN orders BETWEEN 11 AND 20 THEN '11-20 orders'
            ELSE '21+ orders'
        END AS frequency_band,
        CASE
            WHEN orders = 1 THEN 1 WHEN orders = 2 THEN 2
            WHEN orders BETWEEN 3 AND 5 THEN 3
            WHEN orders BETWEEN 6 AND 10 THEN 4
            WHEN orders BETWEEN 11 AND 20 THEN 5
            ELSE 6
        END AS band_order
    FROM dim_customer
)
SELECT
    frequency_band,
    COUNT(*)                                               AS customers,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2)     AS pct_of_customers,
    SUM(orders)                                            AS total_orders,
    ROUND(SUM(net_revenue), 2)                             AS net_revenue,
    ROUND(100.0 * SUM(net_revenue) / SUM(SUM(net_revenue)) OVER (), 2) AS pct_of_revenue,
    ROUND(AVG(net_revenue), 2)                             AS avg_revenue_per_customer,
    ROUND(SUM(net_revenue) / NULLIF(SUM(orders), 0), 2)    AS avg_order_value
FROM banded
GROUP BY frequency_band, band_order
ORDER BY band_order;
