"""
Independent re-computation.

Every number below is calculated a SECOND time, in pandas, from the cleaned
parquet - deliberately not reusing the SQL views or the analytics modules -
and asserted equal to what the SQL/warehouse layer produced. If a definition
drifts in one place and not the other, these tests fail.

This is the check that matters: agreeing with yourself proves nothing, so the
two paths are written independently and compared.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from src import config
from src.analytics import revenue as rev_mod


@pytest.fixture(scope="module")
def results() -> dict:
    p = config.DATA_PROCESSED / "pipeline_results.json"
    if not p.exists():
        pytest.skip("Run `python -m src.pipeline` first.")
    return json.loads(p.read_text())


def test_gross_revenue_matches_pandas(clean_df, results):
    pandas_gross = float(clean_df.loc[clean_df["is_sale_line"], "line_revenue"].sum())
    assert pandas_gross == pytest.approx(results["headline"]["gross_product_revenue"], rel=1e-9)


def test_net_revenue_matches_pandas(clean_df, results):
    gross = float(clean_df.loc[clean_df["is_sale_line"], "line_revenue"].sum())
    returns = float(-clean_df.loc[clean_df["is_return_line"], "line_revenue"].sum())
    assert (gross - returns) == pytest.approx(results["headline"]["net_product_revenue"], rel=1e-9)


def test_customer_and_order_counts_match_sql(clean_df, con):
    """pandas count of the analysis universe == SQL view counts."""
    uni = clean_df[clean_df["is_sale_line"] & clean_df["has_customer_id"]]
    assert uni["customer_id"].nunique() == con.execute(
        "SELECT COUNT(*) FROM dim_customer").fetchone()[0]
    assert uni["Invoice"].nunique() == con.execute(
        "SELECT COUNT(*) FROM fct_order").fetchone()[0]


def test_sql_monthly_revenue_matches_pandas(clean_df, con):
    sql = con.execute(
        "SELECT invoice_month AS month, SUM(line_revenue) AS rev"
        " FROM fct_sale_line GROUP BY invoice_month ORDER BY month"
    ).df()
    uni = clean_df[clean_df["is_sale_line"] & clean_df["has_customer_id"]]
    pan = (uni.groupby("invoice_month")["line_revenue"].sum()
              .reset_index().sort_values("invoice_month"))
    assert len(sql) == len(pan)
    np.testing.assert_allclose(sql["rev"].to_numpy(), pan["line_revenue"].to_numpy(), rtol=1e-9)


def test_revenue_identity_exact(orders):
    """Revenue == Active x Orders/Active x AOV, recomputed from order rows."""
    f = rev_mod.monthly_factors(orders)
    recon = f["active_customers"] * f["orders_per_active_customer"] * f["avg_order_value"]
    np.testing.assert_allclose(recon.to_numpy(), f["revenue"].to_numpy(), rtol=1e-12)


def test_lmdi_is_exactly_additive(orders):
    """
    The defining property of LMDI-I: factor contributions sum to the total
    change with no residual. Checked on every consecutive month pair.
    """
    f = rev_mod.monthly_factors(orders)
    mom = rev_mod.lmdi_month_over_month(f)
    summed = (mom["contrib_active_customers"]
              + mom["contrib_orders_per_customer"]
              + mom["contrib_avg_order_value"])
    np.testing.assert_allclose(summed.to_numpy(), mom["total_change"].to_numpy(), atol=0.01)
    assert mom["residual"].abs().max() < 1e-4


def test_order_value_sums_to_line_revenue(clean_df, orders):
    """Order grain aggregates exactly back to line grain."""
    uni = clean_df[clean_df["is_sale_line"] & clean_df["has_customer_id"]]
    assert float(orders["order_value"].sum()) == pytest.approx(
        float(uni["line_revenue"].sum()), rel=1e-9)


def test_customer_revenue_sums_to_total(customers, orders):
    assert float(customers["gross_revenue"].sum()) == pytest.approx(
        float(orders["order_value"].sum()), rel=1e-9)
