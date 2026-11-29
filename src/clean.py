"""
Cleaning and line-type classification for Online Retail II.

Design principle: nothing is silently dropped. Every row is classified and
every exclusion is counted, so the data-quality report can be reconciled
back to the raw row count exactly.

Produces
--------
data/processed/transactions_clean.parquet   one row per raw line, enriched
data/processed/dq_report.json               machine-readable quality report
docs/DATA_QUALITY_REPORT.md                 human-readable quality report

Run: python -m src.clean
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from src import config

RAW_DTYPES = {
    "Invoice": "string",
    "StockCode": "string",
    "Description": "string",
    "Quantity": "int64",
    "Price": "float64",
    "Country": "string",
}


# ---------------------------------------------------------------------------
# Load
# ---------------------------------------------------------------------------
def load_raw() -> pd.DataFrame:
    if not config.RAW_CSV.exists():
        raise FileNotFoundError(
            f"{config.RAW_CSV} not found. Run `python -m src.download_data` first."
        )
    df = pd.read_csv(
        config.RAW_CSV,
        dtype={k: v for k, v in RAW_DTYPES.items() if k != "Quantity"},
        parse_dates=["InvoiceDate"],
    )
    return df


# ---------------------------------------------------------------------------
# Classification
# ---------------------------------------------------------------------------
def classify_line_type(stock_code: pd.Series) -> pd.Series:
    """
    Map each StockCode to one of:
      product   - a genuine giftware product line
      shipping  - postage / carriage recovery
      admin     - manual entries, discounts, samples, fees, bad-debt adjustments
      voucher   - gift-voucher sales
      test      - test rows entered by the retailer

    Codes are normalised to upper case first, because the file contains both
    'M' and 'm' for Manual.
    """
    code = stock_code.fillna("").str.strip()
    upper = code.str.upper()

    out = pd.Series("product", index=code.index, dtype="object")
    out[upper.isin({c.upper() for c in config.SHIPPING_CODES})] = "shipping"
    out[upper.isin({c.upper() for c in config.ADMIN_CODES})] = "admin"
    out[upper.isin({c.upper() for c in config.TEST_CODES})] = "test"
    out[code.str.startswith(config.VOUCHER_CODE_PREFIX)] = "voucher"
    out[upper.isin({c.upper() for c in config.VOUCHER_CODES})] = "voucher"
    return out


def clean(df_raw: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Return (clean_frame, report). The clean frame keeps every raw row that
    survived exact-duplicate removal, with flags attached."""
    rep: dict[str, object] = {}
    rep["generated_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    rep["raw_rows"] = int(len(df_raw))
    rep["raw_columns"] = list(df_raw.columns)

    # --- raw profile -------------------------------------------------------
    rep["nulls_raw"] = {c: int(df_raw[c].isna().sum()) for c in df_raw.columns}
    rep["raw_distinct_customers"] = int(df_raw["Customer ID"].nunique())
    rep["raw_date_min"] = str(df_raw["InvoiceDate"].min())
    rep["raw_date_max"] = str(df_raw["InvoiceDate"].max())

    df = df_raw.copy()

    # --- whitespace normalisation -----------------------------------------
    # Several StockCodes/Descriptions carry leading or trailing spaces, which
    # would otherwise create phantom distinct products.
    for col in ("Invoice", "StockCode", "Description", "Country"):
        df[col] = df[col].astype("string").str.strip()
    rep["stockcodes_before_strip"] = int(df_raw["StockCode"].astype("string").nunique())
    rep["stockcodes_after_strip"] = int(df["StockCode"].nunique())

    # --- exact duplicate rows ---------------------------------------------
    # Identical Invoice+StockCode+timestamp+Quantity+Price lines. These are
    # data-entry duplicates: the same physical basket line recorded twice.
    # They inflate quantity, revenue and basket size, so they are removed.
    dup_mask = df.duplicated(keep="first")
    rep["exact_duplicate_rows_removed"] = int(dup_mask.sum())
    df = df.loc[~dup_mask].reset_index(drop=True)
    rep["rows_after_dedupe"] = int(len(df))

    # --- derived flags -----------------------------------------------------
    inv = df["Invoice"].astype("string")
    df["is_cancellation"] = inv.str.startswith("C").fillna(False)
    df["is_adjustment_invoice"] = inv.str.startswith("A").fillna(False)
    df["line_type"] = classify_line_type(df["StockCode"])
    df["line_revenue"] = df["Quantity"] * df["Price"]
    df["has_customer_id"] = df["Customer ID"].notna()

    # A "sale line" is the universe used for all revenue and customer
    # analytics: a genuine product, positive quantity, positive price.
    df["is_sale_line"] = (
        df["line_type"].eq("product")
        & df["Quantity"].gt(0)
        & df["Price"].gt(0)
        & ~df["is_cancellation"]
        & ~df["is_adjustment_invoice"]
    )
    # A "return line" is a genuine product leaving with negative quantity,
    # whether or not it carries a C-prefixed invoice.
    df["is_return_line"] = (
        df["line_type"].eq("product")
        & df["Quantity"].lt(0)
        & df["Price"].gt(0)
        & ~df["is_adjustment_invoice"]
    )

    # Calendar helpers
    df["invoice_date"] = df["InvoiceDate"].dt.normalize()
    df["invoice_month"] = df["InvoiceDate"].dt.to_period("M").dt.to_timestamp()
    df["customer_id"] = df["Customer ID"]

    # --- reconciliation ----------------------------------------------------
    rep["line_type_counts"] = df["line_type"].value_counts().to_dict()
    rep["cancellation_rows"] = int(df["is_cancellation"].sum())
    rep["adjustment_invoice_rows"] = int(df["is_adjustment_invoice"].sum())
    rep["negative_quantity_rows"] = int((df["Quantity"] < 0).sum())
    rep["negative_quantity_without_cancel_flag"] = int(
        ((df["Quantity"] < 0) & ~df["is_cancellation"]).sum()
    )
    rep["zero_price_rows"] = int((df["Price"] == 0).sum())
    rep["negative_price_rows"] = int((df["Price"] < 0).sum())
    rep["missing_customer_rows"] = int((~df["has_customer_id"]).sum())
    rep["missing_customer_pct_of_rows"] = round(
        100 * (~df["has_customer_id"]).sum() / len(df), 2
    )
    rep["missing_description_rows"] = int(df["Description"].isna().sum())

    rep["sale_lines"] = int(df["is_sale_line"].sum())
    rep["return_lines"] = int(df["is_return_line"].sum())

    # Negative quantity splits into two commercially different things.
    neg = df["Quantity"] < 0
    rep["negative_qty_cancellation_rows"] = int((neg & df["is_cancellation"]).sum())
    rep["negative_qty_noncancel_rows"] = int((neg & ~df["is_cancellation"]).sum())
    rep["negative_qty_noncancel_all_zero_price"] = bool(
        (df.loc[neg & ~df["is_cancellation"], "Price"] == 0).all()
    )
    rep["inventory_writeoff_rows"] = int(
        (neg & ~df["is_cancellation"] & df["Price"].eq(0)).sum()
    )
    # Would a naive "Quantity < 0" return filter be contaminated?
    rep["naive_negqty_filter_rows"] = int(neg.sum())
    rep["naive_negqty_filter_contamination_pct"] = round(
        100 * rep["negative_qty_noncancel_rows"] / rep["naive_negqty_filter_rows"], 2
    )
    rep["product_returns_outside_c_prefix"] = int(
        (neg & ~df["is_cancellation"] & df["line_type"].eq("product") & df["Price"].gt(0)).sum()
    )

    # Revenue definitions (see docs). Gross = product sale lines only.
    gross = float(df.loc[df["is_sale_line"], "line_revenue"].sum())
    returns = float(-df.loc[df["is_return_line"], "line_revenue"].sum())
    shipping = float(df.loc[df["line_type"].eq("shipping"), "line_revenue"].sum())
    rep["gross_product_revenue"] = round(gross, 2)
    rep["returns_value"] = round(returns, 2)
    rep["net_product_revenue"] = round(gross - returns, 2)
    rep["return_rate_pct_of_gross"] = round(100 * returns / gross, 2)
    rep["shipping_revenue_excluded"] = round(shipping, 2)

    # Customer-analytics universe
    cust = df.loc[df["is_sale_line"] & df["has_customer_id"]]
    rep["customer_universe_rows"] = int(len(cust))
    rep["customer_universe_customers"] = int(cust["customer_id"].nunique())
    rep["customer_universe_orders"] = int(cust["Invoice"].nunique())
    rep["customer_universe_revenue"] = round(float(cust["line_revenue"].sum()), 2)
    rep["revenue_attributable_to_known_customers_pct"] = round(
        100 * float(cust["line_revenue"].sum()) / gross, 2
    )
    rep["customer_universe_date_min"] = str(cust["InvoiceDate"].min())
    rep["customer_universe_date_max"] = str(cust["InvoiceDate"].max())

    # Integrity checks against the published signature
    rep["integrity_row_count_matches_published"] = (
        rep["raw_rows"] == config.EXPECTED_RAW_ROWS
    )
    rep["integrity_columns_match_published"] = (
        rep["raw_columns"] == config.EXPECTED_COLUMNS
    )

    return df, rep


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------
def write_markdown_report(rep: dict) -> None:
    lt = rep["line_type_counts"]
    md = f"""# Data Quality Report - Online Retail II

Generated: `{rep['generated_utc']}`
Source: {config.DATASET_URL}
Citation: {config.DATASET_CITATION}
Licence: {config.DATASET_LICENCE}

## 1. File integrity

| Check | Value |
|---|---|
| Raw rows | {rep['raw_rows']:,} |
| Matches published row count ({config.EXPECTED_RAW_ROWS:,}) | **{rep['integrity_row_count_matches_published']}** |
| Columns match published schema | **{rep['integrity_columns_match_published']}** |
| Date range | {rep['raw_date_min']} -> {rep['raw_date_max']} |
| Distinct Customer IDs (raw) | {rep['raw_distinct_customers']:,} |

## 2. Missing values (raw)

| Column | Nulls |
|---|---|
""" + "\n".join(
        f"| `{c}` | {n:,} |" for c, n in rep["nulls_raw"].items()
    ) + f"""

`Customer ID` is missing on **{rep['missing_customer_rows']:,} rows
({rep['missing_customer_pct_of_rows']}% of rows after de-duplication)**. These
rows are real revenue but cannot be attributed to a customer, so they are kept
for total-revenue reporting and excluded from every customer-level metric.
**{rep['revenue_attributable_to_known_customers_pct']}%** of gross product
revenue is attributable to a known customer; all cohort, RFM and replenishment
results in this project describe that subset, not the whole business.

## 3. Duplicate rows

**{rep['exact_duplicate_rows_removed']:,}** rows were exact duplicates across
all eight columns (same invoice, same product, same timestamp, same quantity,
same price). They are data-entry duplicates rather than genuine repeat lines -
a second physical line for the same product in the same basket would normally
be recorded by increasing `Quantity`. They are removed, leaving
**{rep['rows_after_dedupe']:,}** rows.

Whitespace normalisation of `StockCode` reduced the distinct product-code count
from {rep['stockcodes_before_strip']:,} to {rep['stockcodes_after_strip']:,},
removing phantom duplicate products caused by trailing spaces.

## 4. Line-type classification

The file is not purely product sales. Each line is classified:

| Line type | Rows | Meaning |
|---|---|---|
| `product` | {lt.get('product', 0):,} | Genuine giftware product lines |
| `shipping` | {lt.get('shipping', 0):,} | `POST`, `DOT`, `C2`, `C3` - postage and carriage |
| `admin` | {lt.get('admin', 0):,} | `M`/`m` Manual, `D` Discount, `S` Samples, `BANK CHARGES`, `ADJUST`, `AMAZONFEE`, `CRUK`, `B` bad debt |
| `voucher` | {lt.get('voucher', 0):,} | `gift_0001_*` gift vouchers |
| `test` | {lt.get('test', 0):,} | `TEST001`, `TEST002` - explicitly test rows |

Product codes that *look* irregular but are genuine products are deliberately
retained: the `DCGS*` range (e.g. `DCGS0058` "MISO PRETTY GUM",
`DCGS0076` "SUNJAR LED NIGHT LIGHT"), `DCGSSGIRL`/`DCGSSBOY` party bags,
`PADS`, `SP1002` and `47503J`. Excluding them because the code shape is unusual
would silently discard real demand.

## 5. Cancellations, returns and adjustments

| Check | Rows |
|---|---|
| Invoices prefixed `C` (cancellations) | {rep['cancellation_rows']:,} |
| Invoices prefixed `A` (bad-debt adjustments) | {rep['adjustment_invoice_rows']:,} |
| Negative quantity (all) | {rep['negative_quantity_rows']:,} |
| Negative quantity **without** a `C` invoice | {rep['negative_quantity_without_cancel_flag']:,} |
| Zero price | {rep['zero_price_rows']:,} |
| Negative price | {rep['negative_price_rows']:,} |

Two findings that matter:

1. **Negative quantity means two completely different things in this file, and
   conflating them corrupts the returns metric.** Of
   {rep['naive_negqty_filter_rows']:,} negative-quantity rows:

   - **{rep['negative_qty_cancellation_rows']:,}** are customer cancellations and
     returns. Every one carries a `C`-prefixed invoice and a non-zero price.
   - **{rep['negative_qty_noncancel_rows']:,}** sit on ordinary invoice numbers
     and are **all zero-priced**
     (`all_zero_price = {rep['negative_qty_noncancel_all_zero_price']}`). Their
     descriptions are warehouse language, not customer language: `check`,
     `damages`, `damaged`, `missing`, `smashed`, `thrown away`,
     `Unsaleable, destroyed.` These are **inventory write-offs**, not returns.

   The number of genuine product returns found outside the `C` prefix is
   **{rep['product_returns_outside_c_prefix']}**.

   So the shortcut to avoid here is the *opposite* of the one usually warned
   about: filtering returns on `Quantity < 0` alone - which looks safer than
   trusting a prefix - pulls
   {rep['negative_qty_noncancel_rows']:,} warehouse write-offs into the customer
   returns population, a **{rep['naive_negqty_filter_contamination_pct']}%**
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

2. **Zero-price rows are not sales.** All {rep['zero_price_rows']:,} zero-price
   rows carry stock-management descriptions (`check`, `damages`, `damaged`,
   `found`, `missing`, `?`) and almost none carry a customer. They are inventory
   adjustments and are excluded from the sales universe. The
   {rep['negative_price_rows']:,} negative-price rows are all `Adjust bad debt`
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
| Gross product revenue | {rep['gross_product_revenue']:,.2f} |
| Returns value | {rep['returns_value']:,.2f} |
| **Net product revenue** | **{rep['net_product_revenue']:,.2f}** |
| Return rate (% of gross) | {rep['return_rate_pct_of_gross']}% |
| Shipping revenue (excluded from product revenue) | {rep['shipping_revenue_excluded']:,.2f} |

Shipping is excluded from product revenue because it is cost recovery, not
demand; including it would distort average order value and product-mix
analysis. It is reported separately rather than deleted.

## 7. Customer-analytics universe

All cohort, segmentation and replenishment analysis runs on sale lines with a
known customer:

| Measure | Value |
|---|---|
| Rows | {rep['customer_universe_rows']:,} |
| Distinct customers | {rep['customer_universe_customers']:,} |
| Distinct orders (invoices) | {rep['customer_universe_orders']:,} |
| Revenue | {rep['customer_universe_revenue']:,.2f} |
| Date range | {rep['customer_universe_date_min']} -> {rep['customer_universe_date_max']} |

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
"""
    (config.DOCS_DIR / "DATA_QUALITY_REPORT.md").write_text(md)


def main() -> int:
    config.DATA_PROCESSED.mkdir(parents=True, exist_ok=True)
    config.DOCS_DIR.mkdir(parents=True, exist_ok=True)

    print("[clean] loading raw CSV ...")
    raw = load_raw()
    print(f"[clean] raw shape {raw.shape}")

    df, rep = clean(raw)
    print(f"[clean] cleaned shape {df.shape}")

    df.to_parquet(config.CLEAN_PARQUET, index=False)
    (config.DATA_PROCESSED / "dq_report.json").write_text(json.dumps(rep, indent=2, default=str))
    write_markdown_report(rep)

    print(f"[clean] wrote {config.CLEAN_PARQUET}")
    print(f"[clean] wrote {config.DATA_PROCESSED / 'dq_report.json'}")
    print(f"[clean] wrote {config.DOCS_DIR / 'DATA_QUALITY_REPORT.md'}")
    print("\n--- headline numbers ---")
    for k in ("raw_rows", "exact_duplicate_rows_removed", "sale_lines", "return_lines",
              "gross_product_revenue", "returns_value", "net_product_revenue",
              "customer_universe_customers", "customer_universe_orders"):
        print(f"  {k:36s} {rep[k]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
