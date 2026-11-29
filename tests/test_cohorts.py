"""Cohort logic: denominators, censoring, leakage."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.analytics import cohorts


@pytest.fixture(scope="module")
def cf(orders):
    return cohorts.build_cohort_frame(orders)


def test_offset_zero_is_always_full_cohort(cf):
    """By construction every customer is active in their acquisition month."""
    m0 = cf[cf["months_since"] == 0]
    assert (m0["retention_pct"] == 100.0).all()
    assert (m0["active_customers"] == m0["cohort_customers"]).all()


def test_retention_never_exceeds_100(cf):
    """A cohort cannot have more active customers than it ever contained."""
    assert cf["retention_pct"].max() <= 100.0 + 1e-9


def test_no_negative_offsets(cf):
    """
    Leakage guard: a customer must never appear active BEFORE the month they
    were acquired in. A negative offset would mean the cohort assignment used
    future information.
    """
    assert (cf["months_since"] >= 0).all()


def test_cohort_sizes_sum_to_customer_base(cf, customers):
    sizes = cf.groupby("cohort_month")["cohort_customers"].first()
    assert int(sizes.sum()) == len(customers)


def test_each_customer_in_exactly_one_cohort(orders):
    first = orders.groupby("customer_id")["order_month"].min()
    assert first.index.is_unique
    assert first.notna().all()


def test_unobservable_cells_are_nan_not_zero(cf):
    """
    The matrix must distinguish "we know retention was 0%" from "this month
    does not exist yet for this cohort".
    """
    mat = cohorts.retention_matrix(cf)
    last_cohort = cf["cohort_month"].max()
    row = mat.loc[last_cohort]
    # The newest cohort can only be observed at offset 0.
    assert row.loc[0] == 100.0
    assert row.loc[[c for c in mat.columns if c >= 1]].isna().all()


def test_observable_flag_matches_horizon(cf):
    assert (cf.loc[cf["is_observable"], "months_since"]
            <= cf.loc[cf["is_observable"], "observable_horizon"]).all()
    assert (cf.loc[~cf["is_observable"], "months_since"]
            > cf.loc[~cf["is_observable"], "observable_horizon"]).all()


def test_pooled_curve_uses_only_eligible_cohorts(cf):
    """
    The pooled denominator at offset m must only include cohorts that could
    actually be observed at offset m, and must shrink as m grows.
    """
    pooled = cohorts.pooled_retention_curve(cf)
    assert pooled["retention_pct"].iloc[0] == 100.0
    assert pooled["eligible_customers"].is_monotonic_decreasing
    assert (pooled["active_customers"] <= pooled["eligible_customers"]).all()
    assert pooled["cohorts_contributing"].is_monotonic_decreasing


def test_pooled_curve_excludes_left_censored_cohort(cf):
    """The first cohort in the window is excluded from pooled comparison."""
    pooled_excl = cohorts.pooled_retention_curve(cf, exclude_left_censored=True)
    pooled_incl = cohorts.pooled_retention_curve(cf, exclude_left_censored=False)
    first_size = cf.groupby("cohort_month")["cohort_customers"].first().iloc[0]
    assert (pooled_incl["eligible_customers"].iloc[0]
            - pooled_excl["eligible_customers"].iloc[0]) == first_size


def test_pooled_retention_is_count_weighted_not_mean_of_percentages(cf):
    """
    Guard against averaging percentages, which would weight a tiny cohort the
    same as a large one. Recompute from counts and compare.
    """
    pooled = cohorts.pooled_retention_curve(cf)
    row = pooled[pooled["months_since"] == 1].iloc[0]
    expected = 100 * row["active_customers"] / row["eligible_customers"]
    assert row["retention_pct"] == pytest.approx(expected, abs=0.01)


def test_cohort_revenue_matches_order_revenue(cf, orders):
    assert float(cf["revenue"].sum()) == pytest.approx(float(orders["order_value"].sum()), rel=1e-9)


def test_frequency_value_coupling_shape(customers):
    from src.analytics import rfm
    scored = rfm.score_rfm(customers)
    out = cohorts.frequency_value_coupling(scored)
    assert -1 <= out["spearman_orders_vs_net_revenue"] <= 1
    assert out["customers"] == len(customers)
