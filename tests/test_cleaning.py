"""Cleaning and classification correctness."""
from __future__ import annotations

import pandas as pd

from src import clean as clean_mod
from src import config


def test_no_exact_duplicates_remain(clean_df):
    """De-duplication actually removed every exact duplicate."""
    assert clean_df.duplicated().sum() == 0


def test_row_count_reconciles(clean_df):
    """clean rows + duplicates removed == published raw row count."""
    import json
    rep = json.loads((config.DATA_PROCESSED / "dq_report.json").read_text())
    assert rep["rows_after_dedupe"] + rep["exact_duplicate_rows_removed"] == config.EXPECTED_RAW_ROWS
    assert len(clean_df) == rep["rows_after_dedupe"]


def test_line_types_are_exhaustive(clean_df):
    """Every row is classified; no nulls, no unexpected labels."""
    allowed = {"product", "shipping", "admin", "voucher", "test"}
    assert clean_df["line_type"].notna().all()
    assert set(clean_df["line_type"].unique()) <= allowed


def test_known_service_codes_are_not_products(clean_df):
    """POST/DOT/M/BANK CHARGES etc must never be counted as product demand."""
    for code in ("POST", "DOT", "C2", "M", "D", "S", "BANK CHARGES", "AMAZONFEE", "B"):
        rows = clean_df[clean_df["StockCode"].str.upper().eq(code)]
        if len(rows):
            assert not rows["line_type"].eq("product").any(), f"{code} classified as product"
            assert not rows["is_sale_line"].any(), f"{code} counted as a sale line"


def test_genuine_products_with_odd_codes_are_kept(clean_df):
    """DCGS*/PADS are real giftware and must survive cleaning."""
    for code in ("DCGS0058", "DCGS0076", "PADS"):
        rows = clean_df[clean_df["StockCode"].eq(code)]
        if len(rows):
            assert rows["line_type"].eq("product").all(), f"{code} wrongly excluded"


def test_test_rows_excluded(clean_df):
    rows = clean_df[clean_df["StockCode"].isin(["TEST001", "TEST002"])]
    assert len(rows) > 0
    assert not rows["is_sale_line"].any()


def test_sale_lines_are_strictly_positive(clean_df):
    sale = clean_df[clean_df["is_sale_line"]]
    assert (sale["Quantity"] > 0).all()
    assert (sale["Price"] > 0).all()
    assert (sale["line_revenue"] > 0).all()
    assert not sale["is_cancellation"].any()


def test_returns_exclude_inventory_writeoffs(clean_df):
    """
    Regression guard for the subtle bug in this dataset.

    Negative quantity means two different things here: customer returns (all
    C-prefixed, all priced) and zero-price warehouse write-offs on ordinary
    invoices ("damages", "check", "smashed"). A naive `Quantity < 0` returns
    filter mixes them, which corrupts every count-based returns metric while
    leaving revenue reconciliation looking correct.

    These assertions pin the actual structure of the data.
    """
    neg = clean_df[clean_df["Quantity"] < 0]
    non_prefixed = neg[~neg["is_cancellation"]]

    # Write-offs exist and are ALL zero-priced.
    assert len(non_prefixed) > 0
    assert (non_prefixed["Price"] == 0).all(), \
        "expected every non-cancellation negative-quantity row to be zero-priced"

    # Therefore no genuine priced product return hides outside the C prefix.
    priced_product_returns_outside_c = non_prefixed[
        non_prefixed["line_type"].eq("product") & non_prefixed["Price"].gt(0)
    ]
    assert len(priced_product_returns_outside_c) == 0

    # And the return universe must exclude the write-offs entirely.
    returns = clean_df[clean_df["is_return_line"]]
    assert (returns["Quantity"] < 0).all()
    assert (returns["Price"] > 0).all()
    assert len(returns) < len(neg), "returns must be a strict subset of negative-qty rows"


def test_writeoffs_are_retained_but_not_counted_as_returns(clean_df):
    """Write-offs stay auditable in the file rather than being deleted."""
    writeoffs = clean_df[
        (clean_df["Quantity"] < 0) & ~clean_df["is_cancellation"] & clean_df["Price"].eq(0)
    ]
    assert len(writeoffs) > 0
    assert not writeoffs["is_return_line"].any()
    assert not writeoffs["is_sale_line"].any()


def test_zero_and_negative_price_excluded_from_sales(clean_df):
    assert not clean_df.loc[clean_df["Price"] <= 0, "is_sale_line"].any()


def test_classifier_is_case_insensitive():
    """'m' and 'M' are both Manual."""
    s = pd.Series(["M", "m", "post", "POST", "85123A"])
    out = clean_mod.classify_line_type(s)
    assert list(out) == ["admin", "admin", "shipping", "shipping", "product"]


def test_whitespace_is_stripped(clean_df):
    for col in ("Invoice", "StockCode", "Country"):
        vals = clean_df[col].dropna()
        assert not vals.str.startswith(" ").any()
        assert not vals.str.endswith(" ").any()
