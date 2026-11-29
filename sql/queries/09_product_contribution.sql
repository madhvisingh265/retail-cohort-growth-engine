-- ============================================================================
-- Business question
--   Which products carry the revenue, how concentrated is that, and which
--   products reach the most customers?
-- Why it matters
--   Reach and revenue are different jobs. A high-revenue, low-reach product is
--   a margin line for a few buyers; a high-reach, low-revenue product is a
--   basket-builder and a natural recommendation anchor.
-- Technique: window running total for Pareto, RANK, share-of-total
-- ============================================================================
WITH product_totals AS (
    SELECT
        stock_code,
        ANY_VALUE(description)      AS description,
        SUM(line_revenue)           AS gross_revenue,
        SUM(quantity)               AS units,
        COUNT(DISTINCT invoice_id)  AS orders,
        COUNT(DISTINCT customer_id) AS customers
    FROM fct_sale_line
    GROUP BY stock_code
),
ranked AS (
    SELECT
        *,
        RANK() OVER (ORDER BY gross_revenue DESC) AS revenue_rank,
        100.0 * gross_revenue / SUM(gross_revenue) OVER () AS pct_of_revenue,
        100.0 * SUM(gross_revenue) OVER (ORDER BY gross_revenue DESC
                                         ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
            / SUM(gross_revenue) OVER () AS cumulative_pct_of_revenue,
        COUNT(*) OVER () AS total_products
    FROM product_totals
)
SELECT
    revenue_rank,
    stock_code,
    description,
    ROUND(gross_revenue, 2)              AS gross_revenue,
    units,
    orders,
    customers,
    ROUND(pct_of_revenue, 4)             AS pct_of_revenue,
    ROUND(cumulative_pct_of_revenue, 2)  AS cumulative_pct_of_revenue,
    ROUND(100.0 * revenue_rank / total_products, 2) AS pct_of_product_range,
    ROUND(gross_revenue / NULLIF(customers, 0), 2)  AS revenue_per_buying_customer
FROM ranked
ORDER BY revenue_rank;
