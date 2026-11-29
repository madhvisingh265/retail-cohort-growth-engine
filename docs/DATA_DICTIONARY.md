# Data Dictionary — Project 1

Three layers: the **raw file** as published by UCI, the **cleaned line table**, and the
**analytical model** in DuckDB. Every derived field states how it is computed.

---

## 1. Raw — `data/raw/online_retail_II.csv`

1,067,371 rows, 8 columns, 2009-12-01 to 2011-12-09. SHA-256
`32569a66f3842a82b0d8c4d63b263c5d98a76bde5d1f65c6c01bf457e541d3a9`.

| Column | Type | Description | Observed issues |
|---|---|---|---|
| `Invoice` | string | Invoice number. A leading `C` marks a cancellation. | 19,104 cancellation rows; 6 adjustment invoices |
| `StockCode` | string | Product code. Also encodes non-product lines (`POST`, `M`, `D`, `BANK CHARGES`, `TEST001`…). | 5,305 → 5,304 distinct after whitespace strip |
| `Description` | string | Free-text product name. **Not a category field.** | 4,382 nulls |
| `Quantity` | int | Units on the line. Negative = return or write-off. | 22,496 negative rows |
| `InvoiceDate` | datetime | Line timestamp. | — |
| `Price` | float | Unit price in GBP. | 6,014 zero-price rows; 5 negative |
| `Customer ID` | float | Customer identifier. | **243,007 null** (22.76% of rows) |
| `Country` | string | Customer country. | Dominated by United Kingdom |

---

## 2. Cleaned — `data/processed/transactions_clean.parquet`

1,033,036 rows after removing 34,335 exact duplicates. Raw columns are retained; the fields below
are added by `src/clean.py`.

| Field | Type | How it is derived |
|---|---|---|
| `is_cancellation` | bool | `Invoice` starts with `C` |
| `is_adjustment_invoice` | bool | `Invoice` starts with `A` (6 rows) |
| `line_type` | string | Classification from `StockCode`: `product` (1,027,235), `shipping` (3,789), `admin` (1,894), `voucher` (101), `test` (17) |
| `line_revenue` | float | `Quantity × Price`. Signed: negative on returns |
| `has_customer_id` | bool | `Customer ID` is not null |
| `is_sale_line` | bool | `line_type = product` **and** `Quantity > 0` |
| `is_return_line` | bool | `line_type = product` **and** `Quantity < 0` **and** price > 0 — i.e. a genuine return, excluding the 3,393 zero-price inventory write-offs |
| `invoice_date` | date | Date part of `InvoiceDate` |
| `invoice_month` | date | Month floor of `InvoiceDate` |
| `customer_id` | float | Cleaned `Customer ID` |

### Classification rules that change the answer

| Rule | Rows | Why |
|---|---|---|
| Exact duplicate removal | −34,335 | Identical lines inflate quantity and revenue |
| Shipping excluded from product revenue | 3,789 (£433,410.51) | Real cash, but not product demand; corrupts AOV |
| Admin/adjustment excluded | 1,894 | Bank charges, manual adjustments, Amazon fees |
| Test rows excluded | 17 | Retailer's own test entries |
| Vouchers excluded | 101 | A liability instrument, not product demand |
| Cancellations netted | 19,103 | Genuine returns against gross revenue |
| Write-offs excluded, not netted | 3,393 | All zero-price; not customer-driven returns. Treating them as returns contaminates the return rate by **15.08%** |

---

## 3. Analytical model — `data/processed/retail.duckdb`

Built by `sql/01_build_model.sql`.

### `fct_sale_line` — one row per product sale line, customer known
The universe for all customer analytics. Covers **86.89%** of net product revenue.
(`fct_sale_line_all` is the same without the customer filter, used only for whole-business totals.)

### `fct_return_line` — one row per genuine product return
Defined by **quantity sign and price**, not by the `C` invoice prefix — returns also appear on
ordinary invoices.

### `fct_order` — one row per invoice

| Field | Description |
|---|---|
| `invoice_id` | Invoice number |
| `customer_id` | Customer |
| `order_ts` | **Earliest** line timestamp in the invoice |
| `order_month` | Month floor of `order_ts` |
| `order_value` | Sum of sale-line revenue in the invoice |
| `units` | Total units |
| `distinct_products` | Distinct `StockCode` count |
| `country` | Customer country |

36,594 orders, 5,852 customers.

### `dim_customer` — one row per customer

| Field | Description |
|---|---|
| `customer_id` | Identifier |
| `cohort_month` | Month of **first observed** sale. Left-censored for Dec 2009 |
| `first_order_ts` / `last_order_ts` | Lifetime bounds |
| `orders` | Distinct invoice count |
| `net_revenue` | Lifetime net revenue |
| `avg_order_value` | `net_revenue / orders` |
| `tenure_days` | Days between first and last order; **0** for one-time buyers |
| `recency_days` | Days from last order to the **dataset maximum timestamp**, never to today |

### `dim_product` — one row per `StockCode`, with description and revenue contribution.

---

## 4. Analysis outputs — `data/processed/*.csv`

| File | Grain | Contents |
|---|---|---|
| `cohort_cells.csv` | cohort × month offset | Active customers, revenue, eligibility flag |
| `cohort_retention_matrix.csv` | cohort × offset | Retention %. Blank = right-censored (unknown, not 0) |
| `cohort_revenue_matrix.csv` | cohort × offset | Revenue per cohort customer |
| `pooled_retention_curve.csv` | month offset | Retention pooled across eligible cohorts |
| `cohort_summary.csv` | cohort | Size, revenue, retention summary |
| `acquisition_by_month.csv` | month | New customers acquired |
| `customer_rfm.csv` | customer | R/F/M scores and assigned segment |
| `segment_profile.csv` | segment | Size, revenue share, meaning, recommended action |
| `customer_cadence.csv` | customer | Median gap, recency, cadence band, reliability flag |
| `cadence_band_summary.csv` | band | Customers, revenue, medians |
| `replenishment_opportunities.csv` | customer | The 668 overdue against their own interval |
| `intervention_playbook.csv` | band | Observation, intervention, KPI to monitor |
| `monthly_factors.csv` | month | Active customers, orders/customer, AOV, revenue |
| `identity_check.csv` | month | Verification that the three factors multiply to revenue |
| `lmdi_month_over_month.csv` / `lmdi_year_over_year.csv` | month pair | Additive factor contributions, zero residual |
| `pipeline_results.json` | — | Every headline figure; the single source for reports and dashboard |
| `dq_report.json` | — | Full data-quality audit |

---

## 5. Metric definitions

| Metric | Formula | Denominator note |
|---|---|---|
| Net revenue | Σ sale-line revenue − Σ return value | Product lines only |
| Order | One invoice | Not one line |
| AOV | `net_revenue / orders` | Per customer or per period as labelled |
| Active customer (month) | ≥1 order in that month | — |
| Retention at month *m* | cohort customers active in month *m* ÷ **full original cohort size** | Denominator never shrinks; **not** share of last month's actives |
| Repeat purchase rate | customers with >1 order ÷ all customers | Lifetime, not windowed |
| Revenue per active customer | revenue in month ÷ active customers in month | — |
| Inter-purchase interval | Median gap between a customer's consecutive orders | Needs ≥3 orders to be "reliable" |
| Overdue | `recency_days > 1.5 × own median gap` | Per customer, not a global threshold |
| Recency | Days from last order to **dataset max timestamp** | Never "today" |
| Revenue decomposition | Active Customers × Orders per Customer × AOV | Verified monthly; max rel. error 1.3e-16 |
