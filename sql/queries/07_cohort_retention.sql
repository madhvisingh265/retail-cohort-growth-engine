-- ============================================================================
-- Business question
--   Of the customers acquired in a given month, what share are still buying
--   1, 2, 3 ... months later - and is that getting better or worse for newer
--   cohorts?
-- Why it matters
--   Retention by acquisition cohort separates "we acquired badly this month"
--   from "we are losing customers we already had". It is the backbone of any
--   cohort revenue-growth target.
--
-- Denominator (stated explicitly, because this is where cohort analysis is
-- most often wrong)
--   retention_pct at offset m = (distinct customers from cohort C who placed
--   at least one order in calendar month C+m) / (total distinct customers in
--   cohort C).
--   The denominator is the FULL original cohort size and never shrinks. It is
--   not "customers active last month", which would measure something else
--   (month-on-month survival) and always look higher.
--
-- Right-censoring
--   A cohort acquired in month C can only be observed for
--   (max_month - C) months. Cells beyond that are not zero - they are unknown.
--   `is_observable` marks this so averages are never taken across cells that
--   do not exist. Offset 0 is always 100% by construction.
--
-- Left-censoring
--   The dataset opens on 2009-12-01. Customers first seen in 2009-12 may have
--   been acquired before the window, so that cohort is flagged
--   `is_left_censored` and excluded from cross-cohort retention comparisons.
-- Technique: CTEs, DATE_DIFF month arithmetic, cross join for the grid
-- ============================================================================
WITH cohorts AS (
    SELECT customer_id, cohort_month FROM dim_customer
),
cohort_size AS (
    SELECT cohort_month, COUNT(DISTINCT customer_id) AS cohort_customers
    FROM cohorts
    GROUP BY cohort_month
),
activity AS (
    SELECT DISTINCT o.customer_id, c.cohort_month, o.order_month AS activity_month
    FROM fct_order o
    JOIN cohorts c USING (customer_id)
),
bounds AS (
    SELECT MIN(cohort_month) AS min_month, MAX(activity_month) AS max_month FROM activity
),
active_cells AS (
    SELECT
        cohort_month,
        activity_month,
        DATE_DIFF('month', cohort_month, activity_month) AS months_since_acquisition,
        COUNT(DISTINCT customer_id)                      AS active_customers
    FROM activity
    GROUP BY cohort_month, activity_month
)
SELECT
    a.cohort_month,
    s.cohort_customers,
    a.months_since_acquisition,
    a.activity_month,
    a.active_customers,
    ROUND(100.0 * a.active_customers / s.cohort_customers, 2) AS retention_pct,
    -- TRUE when this cohort/offset combination actually falls inside the data
    -- window; FALSE cells must be treated as unknown, not as zero.
    DATE_DIFF('month', a.cohort_month, b.max_month) >= a.months_since_acquisition AS is_observable,
    a.cohort_month = b.min_month                                                  AS is_left_censored
FROM active_cells a
JOIN cohort_size s USING (cohort_month)
CROSS JOIN bounds b
ORDER BY a.cohort_month, a.months_since_acquisition;
