-- ============================================================================
-- Business question
--   Is the business growing because more customers are buying, or because the
--   same customers are spending more?
-- Why it matters
--   This is the single most useful diagnostic in a growth review. Rising
--   revenue on a flat customer count is depth; rising revenue on flat spend
--   per customer is acquisition. The two need opposite interventions.
-- Technique: monthly aggregation + LAG for period-on-period deltas
-- ============================================================================
WITH monthly AS (
    SELECT
        invoice_month                 AS month,
        COUNT(DISTINCT customer_id)   AS active_customers,
        COUNT(DISTINCT invoice_id)    AS orders,
        SUM(line_revenue)             AS gross_revenue
    FROM fct_sale_line
    GROUP BY invoice_month
)
SELECT
    month,
    active_customers,
    orders,
    ROUND(gross_revenue, 2)                                      AS gross_revenue,
    ROUND(gross_revenue / active_customers, 2)                   AS revenue_per_active_customer,
    ROUND(1.0 * orders / active_customers, 3)                    AS orders_per_active_customer,
    ROUND(gross_revenue / orders, 2)                             AS avg_order_value,
    active_customers - LAG(active_customers) OVER (ORDER BY month) AS delta_active_customers,
    ROUND(gross_revenue / active_customers
          - LAG(gross_revenue / active_customers) OVER (ORDER BY month), 2) AS delta_rev_per_customer
FROM monthly
ORDER BY month;
