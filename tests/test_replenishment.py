"""Replenishment cadence logic."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src import config
from src.analytics import replenishment as rp


@pytest.fixture(scope="module")
def cadence(orders):
    return rp.customer_cadence(orders)


def test_asof_is_data_max_not_today(cadence, orders):
    """Recency must be measured from the dataset, not wall-clock time."""
    assert pd.Timestamp(cadence["asof"].iloc[0]) == orders["order_ts"].max()
    assert (cadence["recency_days"] >= 0).all()


def test_cadence_requires_minimum_orders(cadence):
    """Customers below the threshold must not be given a cadence."""
    thin = cadence[cadence["orders"] < config.MIN_ORDERS_FOR_CADENCE]
    assert not thin["cadence_reliable"].any()
    assert thin["overdue_ratio"].isna().all()
    assert thin["expected_next_order_date"].isna().all()


def test_reliable_customers_have_intervals(cadence):
    rel = cadence[cadence["cadence_reliable"]]
    assert (rel["intervals"] >= config.MIN_ORDERS_FOR_CADENCE - 1).all()
    assert rel["median_gap_days"].notna().all()


def test_overdue_ratio_definition(cadence):
    """overdue_ratio == recency / own median gap."""
    rel = cadence[cadence["cadence_reliable"] & cadence["median_gap_days"].gt(0)].head(500)
    expected = rel["recency_days"] / rel["median_gap_days"]
    np.testing.assert_allclose(rel["overdue_ratio"].to_numpy(),
                               expected.to_numpy(), rtol=1e-9)


def test_bands_are_exhaustive(cadence):
    assert cadence["cadence_band"].notna().all()
    allowed = {b[0] for b in rp.CADENCE_BANDS} | {"Cadence unknown (<3 orders)"}
    assert set(cadence["cadence_band"].unique()) <= allowed


def test_band_summary_totals(cadence):
    s = rp.cadence_band_summary(cadence)
    assert int(s["customers"].sum()) == len(cadence)
    assert s["pct_of_customers"].sum() == pytest.approx(100.0, abs=0.1)


def test_opportunities_respect_filters(cadence):
    opps = rp.replenishment_opportunities(cadence)
    assert (opps["overdue_ratio"] > config.OVERDUE_MULTIPLE).all()
    assert (opps["orders"] >= config.MIN_ORDERS_FOR_CADENCE).all()
    # Erratic buyers are excluded: their median interval is uninformative.
    assert (opps["gap_cv"].fillna(0) <= 1.0).all()


def test_opportunity_list_is_a_subset(cadence):
    opps = rp.replenishment_opportunities(cadence)
    assert len(opps) < len(cadence)
    assert set(opps["customer_id"]) <= set(cadence["customer_id"])


def test_higher_threshold_narrows_the_list(cadence):
    assert len(rp.replenishment_opportunities(cadence, overdue_multiple=3.0)) <= \
           len(rp.replenishment_opportunities(cadence, overdue_multiple=1.5))


def test_expected_next_order_is_after_last_order(cadence):
    rel = cadence[cadence["cadence_reliable"]]
    assert (rel["expected_next_order_date"] >= rel["last_order_ts"]).all()


def test_playbook_covers_every_band():
    pb = rp.intervention_playbook()
    bands = {b[0] for b in rp.CADENCE_BANDS} | {"Cadence unknown (<3 orders)"}
    assert bands <= set(pb["cadence_band"])
