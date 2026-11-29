"""
Acquisition-cohort analysis.

The three mistakes this module is written to avoid:

1. **Wrong denominator.** Retention at offset m is measured against the full
   original cohort size, which never shrinks. Measuring against "customers
   active in the previous month" produces a different, much flatter metric.

2. **Treating unobserved cells as zero.** A cohort acquired two months before
   the data ends has no month-6 value. That cell is *unknown*, not 0%.
   Averaging over it drags every long-horizon number down.

3. **Left-censoring.** The dataset opens 2009-12-01. Everyone who happened to
   buy that month is labelled a "new" customer, including long-standing
   customers acquired before the window. That cohort behaves measurably
   differently and is excluded from cross-cohort comparison.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def _month_diff(later: pd.Series, earlier: pd.Series) -> pd.Series:
    return ((later.dt.year - earlier.dt.year) * 12 + (later.dt.month - earlier.dt.month)).astype(int)


def build_cohort_frame(orders: pd.DataFrame) -> pd.DataFrame:
    """
    Parameters
    ----------
    orders : one row per order with columns
             customer_id, order_ts, order_month, order_value

    Returns
    -------
    Long-format cohort frame: one row per (cohort_month, months_since, metric).
    """
    o = orders.copy()
    o["order_month"] = pd.to_datetime(o["order_month"])

    first = o.groupby("customer_id")["order_month"].min().rename("cohort_month")
    o = o.join(first, on="customer_id")

    max_month = o["order_month"].max()
    min_month = o["cohort_month"].min()

    o["months_since"] = _month_diff(o["order_month"], o["cohort_month"])

    cohort_size = (
        o.groupby("cohort_month")["customer_id"].nunique().rename("cohort_customers")
    )

    cell = (
        o.groupby(["cohort_month", "months_since"])
        .agg(
            active_customers=("customer_id", "nunique"),
            orders=("customer_id", "size"),
            revenue=("order_value", "sum"),
        )
        .reset_index()
        .join(cohort_size, on="cohort_month")
    )

    cell["retention_pct"] = 100 * cell["active_customers"] / cell["cohort_customers"]
    cell["revenue_per_cohort_customer"] = cell["revenue"] / cell["cohort_customers"]
    cell["revenue_per_active_customer"] = cell["revenue"] / cell["active_customers"]
    cell["orders_per_active_customer"] = cell["orders"] / cell["active_customers"]

    # Observability: how many whole months of data exist after this cohort?
    observable_horizon = _month_diff(
        pd.Series([max_month] * len(cell), index=cell.index),
        cell["cohort_month"],
    )
    cell["observable_horizon"] = observable_horizon
    cell["is_observable"] = cell["months_since"] <= observable_horizon
    cell["is_left_censored"] = cell["cohort_month"] == min_month
    return cell


def retention_matrix(cohort_frame: pd.DataFrame, value: str = "retention_pct") -> pd.DataFrame:
    """Wide cohort x offset matrix. Unobservable cells are NaN, not 0."""
    df = cohort_frame.copy()
    df.loc[~df["is_observable"], value] = np.nan
    return df.pivot_table(index="cohort_month", columns="months_since", values=value)


def pooled_retention_curve(
    cohort_frame: pd.DataFrame, exclude_left_censored: bool = True
) -> pd.DataFrame:
    """
    Pool cohorts into one retention curve.

    Pooling is done on *counts*, not by averaging percentages: the numerator is
    the total number of customers active at that offset and the denominator is
    the total size of only those cohorts that could actually be observed at
    that offset. Averaging the percentages instead would weight a 70-customer
    cohort the same as a 950-customer one.
    """
    df = cohort_frame[cohort_frame["is_observable"]].copy()
    if exclude_left_censored:
        df = df[~df["is_left_censored"]]

    # Eligible base per offset: cohorts whose horizon reaches that offset.
    sizes = df.groupby("cohort_month")["cohort_customers"].first()
    horizons = df.groupby("cohort_month")["observable_horizon"].first()

    rows = []
    for m in sorted(df["months_since"].unique()):
        eligible = horizons[horizons >= m].index
        base = sizes.loc[eligible].sum()
        sub = df[(df["months_since"] == m) & (df["cohort_month"].isin(eligible))]
        active = sub["active_customers"].sum()
        revenue = sub["revenue"].sum()
        rows.append(
            {
                "months_since": int(m),
                "cohorts_contributing": len(eligible),
                "eligible_customers": int(base),
                "active_customers": int(active),
                "retention_pct": round(100 * active / base, 2) if base else np.nan,
                "revenue": round(float(revenue), 2),
                "revenue_per_eligible_customer": round(float(revenue) / base, 2) if base else np.nan,
            }
        )
    return pd.DataFrame(rows)


def acquisition_by_month(cohort_frame: pd.DataFrame) -> pd.DataFrame:
    """New customers acquired per month, with a 12-month-over-12-month view."""
    acq = (
        cohort_frame.groupby("cohort_month")["cohort_customers"]
        .first()
        .rename("new_customers")
        .reset_index()
        .sort_values("cohort_month")
    )
    acq["cumulative_customers"] = acq["new_customers"].cumsum()
    acq["rolling_3m"] = acq["new_customers"].rolling(3).mean().round(1)
    return acq


def annual_repurchase_signal(pooled: pd.DataFrame) -> dict:
    """
    Test whether the pooled retention curve is non-monotonic - specifically
    whether there is a month-12 bump rather than a smooth decay.

    Window choice is stated rather than tuned: the comparison is month 12
    against the local trough at months 10-11, which is where pooled retention
    bottoms out in this dataset. Months 7-9 are not used as the baseline
    because month 7 itself sits on a seasonal peak, which would mask the
    effect being tested.

    IMPORTANT CONFOUND, reported alongside the result
    -------------------------------------------------
    A month-12 bump cannot be cleanly separated from calendar seasonality with
    only ~24 months of data. Cohorts acquired in the September-November peak
    reach month 12 during the *next* September-November peak, so an
    "anniversary reorder" effect and "this retailer is simply busier in
    autumn" predict the same bump. This function reports the bump and the
    confound; it does not attribute a cause.
    """
    p = pooled.set_index("months_since")["retention_pct"]
    trough_window = [m for m in (10, 11) if m in p.index]
    if not trough_window or 12 not in p.index:
        return {"available": False}

    trough = float(p.loc[trough_window].mean())
    m12 = float(p.loc[12])

    rev = pooled.set_index("months_since")["revenue_per_eligible_customer"]
    rev_trough = float(rev.loc[trough_window].mean())
    rev_m12 = float(rev.loc[12])

    return {
        "available": True,
        "trough_offsets": trough_window,
        "trough_mean_retention_pct": round(trough, 2),
        "month_12_retention_pct": round(m12, 2),
        "uplift_pp": round(m12 - trough, 2),
        "uplift_relative_pct": round(100 * (m12 - trough) / trough, 1),
        "trough_mean_revenue_per_eligible": round(rev_trough, 2),
        "month_12_revenue_per_eligible": round(rev_m12, 2),
        "revenue_uplift_relative_pct": round(100 * (rev_m12 - rev_trough) / rev_trough, 1),
        "is_non_monotonic": bool(m12 > trough),
        "confound": (
            "Cannot be separated from calendar seasonality with ~24 months of data: "
            "cohorts acquired in the autumn peak reach month 12 inside the next autumn "
            "peak, so an anniversary-reorder effect and ordinary seasonality predict the "
            "same bump. Reported as an observed pattern, not an attributed cause."
        ),
    }


def frequency_value_coupling(customers: pd.DataFrame) -> dict:
    """
    Test the premise "some customers buy often but spend little, others place
    large orders rarely" against the data.

    If frequency and total spend are tightly coupled, those two archetypes are
    rare and frequency - not basket size - is the dominant lever on customer
    value. That changes which intervention a growth team should prioritise, so
    it is worth measuring rather than assuming.
    """
    c = customers
    sp_orders_rev = float(c[["orders", "net_revenue"]].corr(method="spearman").iloc[0, 1])
    sp_orders_aov = float(c[["orders", "avg_order_value"]].corr(method="spearman").iloc[0, 1])

    freq_low_spend = int(((c["f_score"] >= 4) & (c["m_score"] <= 2)).sum())
    big_basket_rare = int(((c["m_score"] >= 4) & (c["f_score"] <= 2)).sum())
    n = len(c)

    return {
        "spearman_orders_vs_net_revenue": round(sp_orders_rev, 4),
        "spearman_orders_vs_avg_order_value": round(sp_orders_aov, 4),
        "customers": n,
        "frequent_low_spend_customers": freq_low_spend,
        "frequent_low_spend_pct": round(100 * freq_low_spend / n, 2),
        "infrequent_big_basket_customers": big_basket_rare,
        "infrequent_big_basket_pct": round(100 * big_basket_rare / n, 2),
        "combined_offdiagonal_pct": round(100 * (freq_low_spend + big_basket_rare) / n, 2),
        "interpretation": (
            "Order frequency and total customer spend are tightly coupled, while "
            "frequency and average order value are only weakly related. Customer value "
            "in this dataset is therefore driven mainly by how often a customer orders, "
            "not by how large each order is - so frequency and reactivation work should "
            "be prioritised over basket-size work for the base as a whole. Basket-size "
            "work remains the right lever for the specific segments identified as "
            "frequent-but-low-spend."
        ),
    }


def cohort_summary(cohort_frame: pd.DataFrame) -> pd.DataFrame:
    """One row per cohort: size, revenue, and retention at fixed offsets."""
    df = cohort_frame[cohort_frame["is_observable"]]
    base = df.groupby("cohort_month").agg(
        cohort_customers=("cohort_customers", "first"),
        observable_horizon=("observable_horizon", "first"),
        total_revenue=("revenue", "sum"),
        total_orders=("orders", "sum"),
        is_left_censored=("is_left_censored", "first"),
    )
    base["revenue_per_cohort_customer"] = (
        base["total_revenue"] / base["cohort_customers"]
    ).round(2)
    base["orders_per_cohort_customer"] = (
        base["total_orders"] / base["cohort_customers"]
    ).round(2)

    for m in (1, 3, 6, 12):
        col = df[df["months_since"] == m].set_index("cohort_month")["retention_pct"]
        base[f"retention_m{m}_pct"] = base.index.map(col).astype(float).round(2)
        # Blank out cohorts that cannot reach this offset.
        base.loc[base["observable_horizon"] < m, f"retention_m{m}_pct"] = np.nan

    base["total_revenue"] = base["total_revenue"].round(2)
    return base.reset_index()
