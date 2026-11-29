-- ============================================================================
-- 01_build_model.sql
-- Analytical data model for the Online Retail II cohort engine.
--
-- Input : table `transactions` (loaded from data/processed/transactions_clean.parquet)
-- Output: views consumed by every query in sql/queries/
--
-- Grain notes
--   transactions      : one row per raw invoice line
--   fct_sale_line     : one row per *product sale* line (the analysis universe)
--   fct_return_line   : one row per product return line
--   fct_order         : one row per invoice (an order)
--   dim_customer      : one row per customer, with cohort and lifetime measures
--   dim_product       : one row per product
-- ============================================================================

-- ---------------------------------------------------------------------------
-- Sale lines: genuine product demand, attributable to a customer.
-- This is the universe for all customer analytics.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE VIEW fct_sale_line AS
SELECT
    "Invoice"                              AS invoice_id,
    "StockCode"                            AS stock_code,
    "Description"                          AS description,
    "Quantity"                             AS quantity,
    "Price"                                AS unit_price,
    "InvoiceDate"                          AS invoice_ts,
    invoice_date,
    invoice_month,
    CAST(customer_id AS BIGINT)            AS customer_id,
    "Country"                              AS country,
    line_revenue
FROM transactions
WHERE is_sale_line
  AND has_customer_id;

-- Sale lines including rows with no Customer ID - used only for
-- whole-business revenue totals, never for customer metrics.
CREATE OR REPLACE VIEW fct_sale_line_all AS
SELECT
    "Invoice"      AS invoice_id,
    "StockCode"    AS stock_code,
    "Quantity"     AS quantity,
    "Price"        AS unit_price,
    invoice_month,
    line_revenue,
    has_customer_id
FROM transactions
WHERE is_sale_line;

-- ---------------------------------------------------------------------------
-- Return lines: negative-quantity product lines. Defined by quantity sign,
-- NOT by the 'C' invoice prefix - 3,457 returns carry an ordinary invoice.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE VIEW fct_return_line AS
SELECT
    "Invoice"                   AS invoice_id,
    "StockCode"                 AS stock_code,
    "Quantity"                  AS quantity,
    invoice_month,
    CAST(customer_id AS BIGINT) AS customer_id,
    line_revenue,
    is_cancellation
FROM transactions
WHERE is_return_line;

-- ---------------------------------------------------------------------------
-- Orders: one row per invoice. Order timestamp is the earliest line in the
-- invoice; order value is the sum of its sale lines.
-- ---------------------------------------------------------------------------
CREATE OR REPLACE VIEW fct_order AS
SELECT
    invoice_id,
    customer_id,
    MIN(invoice_ts)            AS order_ts,
    MIN(invoice_date)          AS order_date,
    MIN(invoice_month)         AS order_month,
    ANY_VALUE(country)         AS country,
    COUNT(*)                   AS line_count,
    SUM(quantity)              AS units,
    COUNT(DISTINCT stock_code) AS distinct_products,
    SUM(line_revenue)          AS order_value
FROM fct_sale_line
GROUP BY invoice_id, customer_id;

-- ---------------------------------------------------------------------------
-- Customers: lifetime measures plus the acquisition cohort.
--
-- cohort_month is the calendar month of the customer's FIRST observed sale.
-- "First observed" is deliberate wording: the dataset starts 2009-12-01, so a
-- customer whose first row is in Dec 2009 may well have been acquired earlier.
-- That cohort is therefore left-censored and is reported but excluded from
-- retention averages (see sql/queries/07_cohort_retention.sql).
-- ---------------------------------------------------------------------------
CREATE OR REPLACE VIEW dim_customer AS
WITH per_customer AS (
    SELECT
        customer_id,
        MIN(order_ts)                AS first_order_ts,
        MAX(order_ts)                AS last_order_ts,
        MIN(order_month)             AS cohort_month,
        COUNT(DISTINCT invoice_id)   AS orders,
        SUM(order_value)             AS gross_revenue,
        AVG(order_value)             AS avg_order_value,
        SUM(units)                   AS units,
        ANY_VALUE(country)           AS country
    FROM fct_order
    GROUP BY customer_id
),
returns_per_customer AS (
    SELECT customer_id, -SUM(line_revenue) AS returns_value
    FROM fct_return_line
    WHERE customer_id IS NOT NULL
    GROUP BY customer_id
),
as_of_bounds AS (SELECT MAX(order_ts) AS asof_ts FROM fct_order)
SELECT
    p.customer_id,
    p.cohort_month,
    p.first_order_ts,
    p.last_order_ts,
    p.orders,
    p.units,
    p.country,
    p.gross_revenue,
    COALESCE(r.returns_value, 0)                        AS returns_value,
    p.gross_revenue - COALESCE(r.returns_value, 0)      AS net_revenue,
    p.avg_order_value,
    -- Customer lifespan in days: 0 for one-time buyers.
    DATE_DIFF('day', p.first_order_ts, p.last_order_ts) AS tenure_days,
    -- Recency measured from the last timestamp in the dataset, not today.
    DATE_DIFF('day', p.last_order_ts, a.asof_ts)        AS recency_days,
    p.orders > 1                                        AS is_repeat_customer
FROM per_customer p
LEFT JOIN returns_per_customer r USING (customer_id)
CROSS JOIN as_of_bounds a;

-- ---------------------------------------------------------------------------
-- Products
-- ---------------------------------------------------------------------------
CREATE OR REPLACE VIEW dim_product AS
SELECT
    stock_code,
    ANY_VALUE(description)        AS description,
    COUNT(DISTINCT invoice_id)    AS orders,
    COUNT(DISTINCT customer_id)   AS customers,
    SUM(quantity)                 AS units,
    SUM(line_revenue)             AS gross_revenue
FROM fct_sale_line
GROUP BY stock_code;
