# Data Quality Report - Online Retail II

Generated: `2026-11-29T11:38:18+00:00`
Source: https://archive.ics.uci.edu/dataset/502/online+retail+ii
Citation: Chen, D. (2012). Online Retail II. UCI Machine Learning Repository. DOI: 10.24432/C5CG6D.
Licence: Creative Commons Attribution 4.0 International (CC BY 4.0)

## 1. File integrity

| Check | Value |
|---|---|
| Raw rows | 1,067,371 |
| Matches published row count (1,067,371) | **True** |
| Columns match published schema | **True** |
| Date range | 2009-12-01 07:45:00 -> 2011-12-09 12:50:00 |
| Distinct Customer IDs (raw) | 5,942 |

## 2. Missing values (raw)

| Column | Nulls |
|---|---|
| `Invoice` | 0 |
| `StockCode` | 0 |
| `Description` | 4,382 |
| `Quantity` | 0 |
| `InvoiceDate` | 0 |
| `Price` | 0 |
| `Customer ID` | 243,007 |
| `Country` | 0 |

`Customer ID` is missing on **235,151 rows
(22.76% of rows after de-duplication)**. These
rows are real revenue but cannot be attributed to a customer, so they are kept
for total-revenue reporting and excluded from every customer-level metric.
**86.89%** of gross product
revenue is attributable to a known customer; all cohort, RFM and replenishment
results in this project describe that subset, not the whole business.

## 3. Duplicate rows

**34,335** rows were exact duplicates across
all eight columns (same invoice, same product, same timestamp, same quantity,
same price). They are data-entry duplicates rather than genuine repeat lines -
a second physical line for the same product in the same basket would normally
be recorded by increasing `Quantity`. They are removed, leaving
**1,033,036** rows.

Whitespace normalisation of `StockCode` reduced the distinct product-code count
from 5,305 to 5,304,
removing phantom duplicate products caused by trailing spaces.

## 4. Line-type classification

The file is not purely product sales. Each line is classified:

| Line type | Rows | Meaning |
|---|---|---|
| `product` | 1,027,235 | Genuine giftware product lines |
| `shipping` | 3,789 | `POST`, `DOT`, `C2`, `C3` - postage and carriage |
| `admin` | 1,894 | `M`/`m` Manual, `D` Discount, `S` Samples, `BANK CHARGES`, `ADJUST`, `AMAZONFEE`, `CRUK`, `B` bad debt |
| `voucher` | 101 | `gift_0001_*` gift vouchers |
| `test` | 17 | `TEST001`, `TEST002` - explicitly test rows |

Product codes that *look* irregular but are genuine products are deliberately
retained: the `DCGS*` range (e.g. `DCGS0058` "MISO PRETTY GUM",
`DCGS0076` "SUNJAR LED NIGHT LIGHT"), `DCGSSGIRL`/`DCGSSBOY` party bags,
`PADS`, `SP1002` and `47503J`. Excluding them because the code shape is unusual
would silently discard real demand.

## 5. Cancellations, returns and adjustments

| Check | Rows |
|---|---|
| Invoices prefixed `C` (cancellations) | 19,104 |
| Invoices prefixed `A` (bad-debt adjustments) | 6 |
| Negative quantity (all) | 22,496 |
| Negative quantity **without** a `C` invoice | 3,393 |
| Zero price | 6,014 |
| Negative price | 5 |

Two findings that matter:

1. **Negative quantity means two completely different things in this file, and
   conflating them corrupts the returns metric.** Of
   22,496 negative-quantity rows:

   - **19,103** are customer cancellations and
     returns. Every one carries a `C`-prefixed invoice and a non-zero price.
   - **3,393** sit on ordinary invoice numbers
     and are **all zero-priced**
     (`all_zero_price = True`). Their
     descriptions are warehouse language, not customer language: `check`,
     `damages`, `damaged`, `missing`, `smashed`, `thrown away`,
     `Unsaleable, destroyed.` These are **inventory write-offs**, not returns.

   The number of genuine product returns found outside the `C` prefix is
   **0**.

   So the shortcut to avoid here is the *opposite* of the one usually warned
   about: filtering returns on `Quantity < 0` alone - which looks safer than
   trusting a prefix - pulls
   3,393 warehouse write-offs into the customer
   returns population, a **15.08%**
   contamination of the row count. Because those rows are zero-priced they would
   not move the revenue total, which is exactly why the error is easy to miss:
   it silently corrupts every *count*-based returns metric (units returned,
   customers who returned, return incidence per cohort) while leaving the
   revenue reconciliation looking clean.

   This project therefore defines a return as **negative quantity AND a positive
   price AND a product line**, which isolates customer returns and excludes
   write-offs. The write-offs are retained in the cleaned file under
   `line_type='product'` with `is_return_line = false`, so they remain
   auditable rather than deleted.

2. **Zero-price rows are not sales.** All 6,014 zero-price
   rows carry stock-management descriptions (`check`, `damages`, `damaged`,
   `found`, `missing`, `?`) and almost none carry a customer. They are inventory
   adjustments and are excluded from the sales universe. The
   5 negative-price rows are all `Adjust bad debt`
   on `A`-prefixed invoices and are likewise excluded.

## 6. Revenue definitions used throughout this project

```
line_revenue       = Quantity * Price
sale line          = line_type='product' AND Quantity > 0 AND Price > 0
                     AND NOT cancellation AND NOT adjustment invoice
return line        = line_type='product' AND Quantity < 0 AND Price > 0
                     AND NOT adjustment invoice

gross_product_revenue = SUM(line_revenue) over sale lines
returns_value         = -SUM(line_revenue) over return lines
net_product_revenue   = gross_product_revenue - returns_value
```

| Measure | Value (GBP) |
|---|---|
| Gross product revenue | 19,643,861.64 |
| Returns value | 716,462.57 |
| **Net product revenue** | **18,927,399.07** |
| Return rate (% of gross) | 3.65% |
| Shipping revenue (excluded from product revenue) | 433,410.51 |

Shipping is excluded from product revenue because it is cost recovery, not
demand; including it would distort average order value and product-mix
analysis. It is reported separately rather than deleted.

## 7. Customer-analytics universe

All cohort, segmentation and replenishment analysis runs on sale lines with a
known customer:

| Measure | Value |
|---|---|
| Rows | 776,596 |
| Distinct customers | 5,852 |
| Distinct orders (invoices) | 36,594 |
| Revenue | 17,068,582.74 |
| Date range | 2009-12-01 07:45:00 -> 2011-12-09 12:50:00 |

## 8. Assumptions and limitations

1. **An invoice is treated as one order.** The data has no separate order ID.
2. **An order's date is its first line's timestamp.** Lines within an invoice
   share a timestamp in practice.
3. **"Customer" means `Customer ID`**, a billing account. One account may be a
   household or a reseller; the dataset does not say which.
4. **This is not B2B quick-commerce data.** It is a UK online giftware
   retailer, December 2009 to December 2011. Many of its customers are
   understood to be wholesalers, but the dataset does not flag which ones.
   Customers here are a *proxy* for demonstrating transferable cohort,
   frequency and replenishment analytics. No result in this project should be
   read as describing retailer behaviour on a quick-commerce platform.
5. **Analysis is "as of" the last timestamp in the data**, never today's date,
   so recency metrics are stable and reproducible.
6. **Returns are netted in the period they occur**, not the period of the
   original sale, because the data does not link a return to its original
   invoice.
