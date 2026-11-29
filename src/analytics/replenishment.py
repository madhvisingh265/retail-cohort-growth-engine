"""
Replenishment intelligence.

The question this answers is deliberately narrow and honest:

    "Which customers have not ordered for noticeably longer than THEY
     normally leave between orders?"

That is an **observational** statement about purchase cadence. It is not a
churn prediction. No survival model is fitted, no probability of return is
estimated, and nothing here should be read as "this customer will not come
back". The distinction matters commercially: an overdue flag justifies a
reorder prompt, it does not justify writing the customer off.

Why per-customer cadence instead of a global rule
-------------------------------------------------
A single "lapsed after 90 days" threshold treats a customer who orders every
three weeks and a customer who orders twice a year identically. The first is
badly overdue at 90 days; the second is early. Comparing each customer against
their own median interval removes that error.

Reliability guard
-----------------
A customer needs at least `MIN_ORDERS_FOR_CADENCE` orders (default 3, giving
at least 2 intervals) before their median interval is treated as a cadence.
Customers below that threshold are reported separately as "cadence unknown"
rather than being assigned a fabricated interval.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src import config

CADENCE_BANDS = [
    ("On schedule", 0.0, 1.0),
    ("Slightly overdue", 1.0, 1.5),
    ("Overdue", 1.5, 3.0),
    ("Long overdue", 3.0, np.inf),
]


def order_intervals(orders: pd.DataFrame) -> pd.DataFrame:
    """One row per gap between consecutive orders for a customer."""
    o = orders.sort_values(["customer_id", "order_ts"]).copy()
    o["prev_order_ts"] = o.groupby("customer_id")["order_ts"].shift(1)
    o["gap_days"] = (o["order_ts"] - o["prev_order_ts"]).dt.total_seconds() / 86400.0
    return o.dropna(subset=["gap_days"])


def customer_cadence(orders: pd.DataFrame, asof: pd.Timestamp | None = None) -> pd.DataFrame:
    """
    Per-customer purchase cadence and overdue position.

    `asof` defaults to the last timestamp in the data - never today's date,
    because this is a fixed historical dataset.
    """
    o = orders.copy()
    o["order_ts"] = pd.to_datetime(o["order_ts"])
    asof = pd.Timestamp(asof) if asof is not None else o["order_ts"].max()

    gaps = order_intervals(o)
    cad = gaps.groupby("customer_id").agg(
        intervals=("gap_days", "size"),
        median_gap_days=("gap_days", "median"),
        mean_gap_days=("gap_days", "mean"),
        std_gap_days=("gap_days", "std"),
        min_gap_days=("gap_days", "min"),
        max_gap_days=("gap_days", "max"),
    )

    base = o.groupby("customer_id").agg(
        orders=("invoice_id", "nunique"),
        first_order_ts=("order_ts", "min"),
        last_order_ts=("order_ts", "max"),
        total_revenue=("order_value", "sum"),
        avg_order_value=("order_value", "mean"),
    )

    df = base.join(cad, how="left")
    df["recency_days"] = (asof - df["last_order_ts"]).dt.total_seconds() / 86400.0

    # Cadence is only trusted with enough history behind it.
    df["cadence_reliable"] = df["orders"] >= config.MIN_ORDERS_FOR_CADENCE

    # Coefficient of variation: how regular is this customer?
    df["gap_cv"] = (df["std_gap_days"] / df["mean_gap_days"]).replace([np.inf, -np.inf], np.nan)

    df["overdue_ratio"] = np.where(
        df["cadence_reliable"] & df["median_gap_days"].gt(0),
        df["recency_days"] / df["median_gap_days"],
        np.nan,
    )
    df["expected_next_order_date"] = df["last_order_ts"] + pd.to_timedelta(
        df["median_gap_days"].fillna(0), unit="D"
    )
    df.loc[~df["cadence_reliable"], "expected_next_order_date"] = pd.NaT
    df["days_past_expected"] = (df["recency_days"] - df["median_gap_days"]).round(1)
    df.loc[~df["cadence_reliable"], "days_past_expected"] = np.nan

    df["cadence_band"] = _band(df["overdue_ratio"])
    df["asof"] = asof
    return df.reset_index()


def _band(ratio: pd.Series) -> pd.Series:
    out = pd.Series("Cadence unknown (<3 orders)", index=ratio.index, dtype="object")
    for label, lo, hi in CADENCE_BANDS:
        out[(ratio >= lo) & (ratio < hi)] = label
    return out


def replenishment_opportunities(
    cadence: pd.DataFrame,
    overdue_multiple: float | None = None,
    max_cv: float = 1.0,
) -> pd.DataFrame:
    """
    Rank the actionable reorder list.

    Filters
    -------
    - cadence must be reliable (>= 3 orders)
    - overdue_ratio must exceed `overdue_multiple` (default 1.5)
    - gap_cv must be <= `max_cv`: an erratic buyer's median interval carries
      little information, so flagging them as "overdue" would be noise. This
      filter is the difference between a targeted list and a mailing list.

    Ranking
    -------
    `expected_order_value` is the customer's own historical average order
    value. It is what one recovered order would be worth *if* the customer
    orders again - not a forecast that they will. `opportunity_value` is the
    same figure; it is named separately so the dashboard never implies that
    summing the column equals recoverable revenue.
    """
    mult = config.OVERDUE_MULTIPLE if overdue_multiple is None else overdue_multiple
    df = cadence[
        cadence["cadence_reliable"]
        & cadence["overdue_ratio"].notna()
        & (cadence["overdue_ratio"] > mult)
    ].copy()
    df = df[df["gap_cv"].le(max_cv) | df["gap_cv"].isna()]

    df["expected_order_value"] = df["avg_order_value"].round(2)
    df["opportunity_value"] = df["expected_order_value"]
    df["priority_rank"] = df["opportunity_value"].rank(ascending=False, method="first").astype(int)

    cols = [
        "customer_id", "orders", "total_revenue", "avg_order_value",
        "median_gap_days", "gap_cv", "last_order_ts", "recency_days",
        "overdue_ratio", "days_past_expected", "expected_next_order_date",
        "cadence_band", "opportunity_value", "priority_rank",
    ]
    return df[cols].sort_values("priority_rank").reset_index(drop=True)


def cadence_band_summary(cadence: pd.DataFrame) -> pd.DataFrame:
    """How the customer base distributes across cadence bands."""
    g = cadence.groupby("cadence_band").agg(
        customers=("customer_id", "count"),
        revenue=("total_revenue", "sum"),
        median_orders=("orders", "median"),
        median_gap_days=("median_gap_days", "median"),
        median_recency_days=("recency_days", "median"),
        median_aov=("avg_order_value", "median"),
    )
    g["pct_of_customers"] = (100 * g["customers"] / len(cadence)).round(2)
    g["pct_of_revenue"] = (100 * g["revenue"] / cadence["total_revenue"].sum()).round(2)
    g["revenue"] = g["revenue"].round(2)
    for c in ("median_gap_days", "median_recency_days", "median_aov"):
        g[c] = g[c].round(1)

    order = [b[0] for b in CADENCE_BANDS] + ["Cadence unknown (<3 orders)"]
    order = [o for o in order if o in g.index]
    return g.loc[order].reset_index()


def intervention_playbook() -> pd.DataFrame:
    """
    The recommended action per cadence band.

    These are recommendations grounded in the observed cadence structure. None
    of them has been executed or measured in this dataset - no intervention
    result is claimed anywhere in this project.
    """
    rows = [
        {
            "cadence_band": "On schedule",
            "observation": "Within their own normal interval since last order.",
            "recommended_intervention": "No reorder prompt. Use for complementary-product recommendations only.",
            "kpi_to_monitor": "Orders per active customer; AOV",
        },
        {
            "cadence_band": "Slightly overdue",
            "observation": "Past their median interval but within 1.5x of it.",
            "recommended_intervention": "Low-friction reorder reminder listing their last basket. No discount.",
            "kpi_to_monitor": "Reorder rate within 14 days of prompt",
        },
        {
            "cadence_band": "Overdue",
            "observation": "1.5x to 3x their own median interval with no order.",
            "recommended_intervention": "Targeted reorder prompt plus a basket-building recommendation; consider a service check for high-value accounts.",
            "kpi_to_monitor": "Reactivation rate; incremental orders vs a holdout",
        },
        {
            "cadence_band": "Long overdue",
            "observation": "More than 3x their own median interval.",
            "recommended_intervention": "Re-engagement offer, tested against a holdout before any broad rollout.",
            "kpi_to_monitor": "Reactivation rate; margin after incentive",
        },
        {
            "cadence_band": "Cadence unknown (<3 orders)",
            "observation": "Too few orders to establish a personal interval.",
            "recommended_intervention": "Treat as a second-order problem, not a replenishment problem: use the cohort median days-to-second-order as the timing cue.",
            "kpi_to_monitor": "Second-order rate within 90 days",
        },
    ]
    return pd.DataFrame(rows)
