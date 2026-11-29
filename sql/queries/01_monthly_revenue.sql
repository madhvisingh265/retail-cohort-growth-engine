-- ============================================================================
-- Business question
--   How is revenue trending month by month, and how much of each month's
--   gross is given back as returns?
-- Why it matters
--   Growth conversations start here. A month that looks healthy on gross can
--   be flat on net if returns are rising, which changes the diagnosis.
-- Technique: aggregation + FULL OUTER JOIN + LAG window function
-- ============================================================================
WITH gross AS (
    SELECT invoice_month AS month,
           SUM(line_revenue)          AS gross_revenue,
           COUNT(DISTINCT invoice_id) AS orders,
           COUNT(DISTINCT customer_id) AS active_customers
    FROM fct_sale_line
    GROUP BY invoice_month
),
returns AS (
    SELECT invoice_month AS month,
           -SUM(line_revenue) AS returns_value
    FROM fct_return_line
    WHERE customer_id IS NOT NULL
    GROUP BY invoice_month
),
combined AS (
    SELECT
        COALESCE(g.month, r.month)              AS month,
        COALESCE(g.gross_revenue, 0)            AS gross_revenue,
        COALESCE(r.returns_value, 0)            AS returns_value,
        COALESCE(g.gross_revenue, 0) - COALESCE(r.returns_value, 0) AS net_revenue,
        COALESCE(g.orders, 0)                   AS orders,
        COALESCE(g.active_customers, 0)         AS active_customers
    FROM gross g
    FULL OUTER JOIN returns r ON g.month = r.month
)
SELECT
    month,
    gross_revenue,
    returns_value,
    net_revenue,
    orders,
    active_customers,
    ROUND(100.0 * returns_value / NULLIF(gross_revenue, 0), 2) AS return_rate_pct,
    ROUND(net_revenue / NULLIF(orders, 0), 2)                  AS avg_order_value,
    ROUND(net_revenue / NULLIF(active_customers, 0), 2)        AS revenue_per_active_customer,
    -- Month-on-month growth, computed in SQL rather than in the dashboard so
    -- the definition lives with the data.
    ROUND(100.0 * (net_revenue - LAG(net_revenue) OVER (ORDER BY month))
          / NULLIF(LAG(net_revenue) OVER (ORDER BY month), 0), 2) AS net_revenue_mom_pct
FROM combined
ORDER BY month;
