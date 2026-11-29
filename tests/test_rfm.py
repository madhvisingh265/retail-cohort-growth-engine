"""RFM scoring and segmentation."""
from __future__ import annotations

import pandas as pd
import pytest

from src.analytics import rfm


@pytest.fixture(scope="module")
def scored(customers):
    return rfm.score_rfm(customers)


def test_all_quintiles_populated(scored):
    """
    Rank-based quintiles must produce all five bands even though order counts
    are heavily tied (a third of customers have exactly one order).
    """
    for col in ("r_score", "f_score", "m_score"):
        assert set(scored[col].unique()) == {1, 2, 3, 4, 5}, f"{col} missing bands"


def test_quintiles_are_balanced(scored):
    """Each band should hold roughly a fifth of the base."""
    n = len(scored)
    for col in ("r_score", "f_score", "m_score"):
        counts = scored[col].value_counts()
        assert counts.min() >= 0.15 * n
        assert counts.max() <= 0.25 * n


def test_recency_score_is_reversed(scored):
    """Score 5 must mean *recent*, i.e. the lowest recency_days."""
    med = scored.groupby("r_score")["recency_days"].median()
    assert med.loc[5] < med.loc[1]
    assert med.is_monotonic_decreasing


def test_frequency_and_monetary_scores_increase(scored):
    assert scored.groupby("f_score")["orders"].median().is_monotonic_increasing
    assert scored.groupby("m_score")["net_revenue"].median().is_monotonic_increasing


def test_segments_partition_the_base(scored):
    """Every customer in exactly one segment, no nulls, no double counting."""
    assert scored["segment"].notna().all()
    profile = rfm.segment_profile(scored)
    assert int(profile["customers"].sum()) == len(scored)
    assert profile["pct_of_customers"].sum() == pytest.approx(100.0, abs=0.1)
    assert profile["pct_of_revenue"].sum() == pytest.approx(100.0, abs=0.1)


def test_every_segment_has_meaning_and_action(scored):
    profile = rfm.segment_profile(scored)
    assert (profile["meaning"].str.len() > 0).all()
    assert (profile["recommended_action"].str.len() > 0).all()


def test_high_value_repeat_outranks_dormant(scored):
    """Sanity: the premium segment must actually be worth more per customer."""
    g = scored.groupby("segment")["net_revenue"].mean()
    if "High-Value Repeat" in g and "Dormant" in g:
        assert g["High-Value Repeat"] > g["Dormant"]


def test_high_value_declining_is_genuinely_lapsed(scored):
    """The recovery segment must be high-spend AND quiet, or the name lies."""
    seg = scored[scored["segment"] == "High-Value Declining"]
    if len(seg):
        assert (seg["m_score"] >= 4).all()
        assert (seg["r_score"] <= 2).all()
        assert seg["recency_days"].median() > scored["recency_days"].median()


def test_new_customers_are_actually_new(scored):
    seg = scored[scored["segment"] == "New Customer"]
    if len(seg):
        assert (seg["orders"] <= 2).all()
        assert (seg["tenure_days"] <= 90).all()
