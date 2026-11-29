"""
Revenue decomposition and scenario simulation.

The identity
------------
    Revenue = Active Customers  x  Orders per Active Customer  x  Average Order Value

This holds exactly, by construction, because:
    Orders per Active Customer = Orders / Active Customers
    Average Order Value        = Revenue / Orders
so the product telescopes back to Revenue. `verify_identity` asserts this on
the real data rather than trusting the algebra.

Attributing a change to the three factors
-----------------------------------------
Naive attribution ("active customers fell 10% so revenue fell 10%") does not
add up, because the factors interact: the cross-terms have to go somewhere.
Two common fixes are both unsatisfying - sequential substitution depends on
the order you substitute in, and splitting cross-terms evenly is arbitrary.

This module uses **LMDI-I** (Logarithmic Mean Divisia Index), which gives an
*exactly additive* decomposition with no residual and no ordering dependence:

    L(a, b) = (a - b) / ln(a / b)      for a != b,   L(a, a) = a

    contribution of factor x = L(R_t, R_0) * ln(x_t / x_0)

and the three contributions sum to (R_t - R_0) exactly. The implementation
checks that residual and reports it, so the property is demonstrated rather
than asserted.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


# ---------------------------------------------------------------------------
# Monthly factorisation
# ---------------------------------------------------------------------------
def monthly_factors(orders: pd.DataFrame) -> pd.DataFrame:
    """
    Build the monthly factor table from order-level data.

    Parameters
    ----------
    orders : one row per order with customer_id, order_month, order_value
    """
    o = orders.copy()
    o["order_month"] = pd.to_datetime(o["order_month"])
    g = o.groupby("order_month").agg(
        revenue=("order_value", "sum"),
        orders=("order_value", "size"),
        active_customers=("customer_id", "nunique"),
    )
    g["orders_per_active_customer"] = g["orders"] / g["active_customers"]
    g["avg_order_value"] = g["revenue"] / g["orders"]
    return g.reset_index().rename(columns={"order_month": "month"})


def verify_identity(factors: pd.DataFrame, tol: float = 1e-6) -> pd.DataFrame:
    """Check Revenue == A x O/A x AOV on every row of real data."""
    f = factors.copy()
    f["reconstructed_revenue"] = (
        f["active_customers"] * f["orders_per_active_customer"] * f["avg_order_value"]
    )
    f["abs_error"] = (f["reconstructed_revenue"] - f["revenue"]).abs()
    f["rel_error"] = f["abs_error"] / f["revenue"]
    f["identity_holds"] = f["rel_error"] < tol
    return f[["month", "revenue", "reconstructed_revenue", "abs_error", "rel_error", "identity_holds"]]


# ---------------------------------------------------------------------------
# LMDI-I decomposition
# ---------------------------------------------------------------------------
def _log_mean(a: float, b: float) -> float:
    """Logarithmic mean L(a, b). Returns a when a == b; 0 if either is <= 0."""
    if a <= 0 or b <= 0:
        return 0.0
    if np.isclose(a, b):
        return float(a)
    return float((a - b) / np.log(a / b))


def lmdi_decompose(factors: pd.DataFrame, base_idx: int, target_idx: int) -> dict:
    """
    Decompose the revenue change between two rows of the factor table.

    Returns the contribution of each factor in currency units, plus the
    residual (which is zero up to floating point for LMDI-I).
    """
    b = factors.iloc[base_idx]
    t = factors.iloc[target_idx]

    L = _log_mean(float(t["revenue"]), float(b["revenue"]))
    contrib = {}
    for name, col in [
        ("active_customers", "active_customers"),
        ("orders_per_active_customer", "orders_per_active_customer"),
        ("avg_order_value", "avg_order_value"),
    ]:
        bv, tv = float(b[col]), float(t[col])
        contrib[name] = L * np.log(tv / bv) if (bv > 0 and tv > 0) else 0.0

    total_change = float(t["revenue"]) - float(b["revenue"])
    explained = sum(contrib.values())
    out = {
        "base_month": str(b["month"])[:10],
        "target_month": str(t["month"])[:10],
        "base_revenue": round(float(b["revenue"]), 2),
        "target_revenue": round(float(t["revenue"]), 2),
        "total_change": round(total_change, 2),
        "pct_change": round(100 * total_change / float(b["revenue"]), 2),
        "contrib_active_customers": round(contrib["active_customers"], 2),
        "contrib_orders_per_customer": round(contrib["orders_per_active_customer"], 2),
        "contrib_avg_order_value": round(contrib["avg_order_value"], 2),
        "explained_total": round(explained, 2),
        "residual": round(total_change - explained, 6),
    }
    denom = abs(total_change) if abs(total_change) > 1e-9 else np.nan
    out["share_active_customers_pct"] = round(100 * contrib["active_customers"] / denom, 1)
    out["share_orders_per_customer_pct"] = round(100 * contrib["orders_per_active_customer"] / denom, 1)
    out["share_avg_order_value_pct"] = round(100 * contrib["avg_order_value"] / denom, 1)
    out["dominant_driver"] = max(contrib, key=lambda k: abs(contrib[k]))
    return out


def lmdi_month_over_month(factors: pd.DataFrame) -> pd.DataFrame:
    """LMDI decomposition for every consecutive month pair."""
    rows = [lmdi_decompose(factors, i - 1, i) for i in range(1, len(factors))]
    return pd.DataFrame(rows)


def lmdi_year_over_year(factors: pd.DataFrame, periods: int = 12) -> pd.DataFrame:
    """
    LMDI decomposition against the same month a year earlier. This strips out
    the strong seasonality in this dataset, which month-on-month comparison
    cannot do.
    """
    rows = [
        lmdi_decompose(factors, i - periods, i) for i in range(periods, len(factors))
    ]
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Scenario simulator
# ---------------------------------------------------------------------------
class ScenarioSimulator:
    """
    Hypothetical revenue under changed assumptions.

    IMPORTANT, and repeated in the dashboard UI: every number this class
    produces is **arithmetic on a user-supplied assumption**. It is not a
    forecast, not a model output, and not an observed result. Nothing here has
    been tested against a holdout. The simulator's only job is to size an
    opportunity so a team can decide what is worth testing.

    Baseline
    --------
    Built from the last `baseline_months` complete months of data. The final
    month of this dataset (December 2011) covers only 1-9 December, so it is
    excluded by default: including a 9-day month as if it were a full month
    would understate the baseline badly.
    """

    def __init__(
        self,
        factors: pd.DataFrame,
        customers: pd.DataFrame,
        baseline_months: int = 12,
        drop_partial_final_month: bool = True,
    ):
        f = factors.copy().sort_values("month").reset_index(drop=True)
        self.dropped_partial_month = None
        if drop_partial_final_month and len(f) > 1:
            self.dropped_partial_month = str(f.iloc[-1]["month"])[:10]
            f = f.iloc[:-1]
        self.factors_used = f.tail(baseline_months).reset_index(drop=True)
        self.customers = customers

        self.baseline_revenue = float(self.factors_used["revenue"].sum())
        self.baseline_orders = float(self.factors_used["orders"].sum())
        # Active customers are de-duplicated per month, so the annual figure is
        # the mean monthly active base, not a sum (summing would count a
        # customer active in 6 months as 6 customers).
        self.baseline_avg_monthly_active = float(self.factors_used["active_customers"].mean())
        self.baseline_aov = self.baseline_revenue / self.baseline_orders
        self.baseline_orders_per_active = (
            self.baseline_orders / self.factors_used["active_customers"].sum()
        )
        self.months = len(self.factors_used)

    # -- individual levers -------------------------------------------------
    def frequency_uplift(self, pct: float) -> dict:
        """Every active customer places `pct`% more orders at today's AOV."""
        extra_orders = self.baseline_orders * (pct / 100.0)
        return {
            "lever": "Purchase frequency",
            "assumption": f"+{pct}% orders per active customer",
            "incremental_revenue": round(extra_orders * self.baseline_aov, 2),
            "mechanism": f"{extra_orders:,.0f} additional orders x GBP {self.baseline_aov:,.2f} baseline AOV",
        }

    def aov_uplift(self, pct: float) -> dict:
        """Order count unchanged; each order is `pct`% larger."""
        return {
            "lever": "Average order value",
            "assumption": f"+{pct}% AOV",
            "incremental_revenue": round(self.baseline_revenue * (pct / 100.0), 2),
            "mechanism": f"{self.baseline_orders:,.0f} orders x GBP {self.baseline_aov * pct / 100:,.2f} extra per order",
        }

    def reactivate_dormant(self, n_customers: int, orders_each: float = 1.0,
                           aov: float | None = None) -> dict:
        """
        `n_customers` currently-dormant customers each place `orders_each`
        orders. AOV defaults to the observed median AOV of dormant customers,
        not the overall AOV, because dormant customers historically spend less.
        """
        if aov is None:
            dormant = self.customers[self.customers.get("segment").eq("Dormant")] \
                if "segment" in self.customers else self.customers.iloc[0:0]
            aov = float(dormant["avg_order_value"].median()) if len(dormant) else self.baseline_aov
        return {
            "lever": "Dormant reactivation",
            "assumption": f"{n_customers:,} dormant customers place {orders_each} order(s) each",
            "incremental_revenue": round(n_customers * orders_each * aov, 2),
            "mechanism": f"{n_customers:,} x {orders_each} orders x GBP {aov:,.2f} dormant-segment median AOV",
        }

    def convert_one_time_buyers(self, pct_converted: float, extra_orders: float = 1.0) -> dict:
        """
        `pct_converted`% of one-time buyers place `extra_orders` more orders,
        valued at the observed AOV of one-time buyers.
        """
        one_timers = self.customers[self.customers["orders"] == 1]
        n = len(one_timers)
        converted = n * pct_converted / 100.0
        aov = float(one_timers["avg_order_value"].median()) if n else self.baseline_aov
        return {
            "lever": "One-time to repeat conversion",
            "assumption": f"{pct_converted}% of {n:,} one-time buyers place {extra_orders} further order(s)",
            "incremental_revenue": round(converted * extra_orders * aov, 2),
            "mechanism": f"{converted:,.0f} converted x {extra_orders} orders x GBP {aov:,.2f} one-time-buyer median AOV",
        }

    # -- combined ----------------------------------------------------------
    def run(
        self,
        frequency_pct: float = 0.0,
        aov_pct: float = 0.0,
        dormant_reactivated: int = 0,
        dormant_orders_each: float = 1.0,
        one_time_conversion_pct: float = 0.0,
    ) -> dict:
        levers = []
        if frequency_pct:
            levers.append(self.frequency_uplift(frequency_pct))
        if aov_pct:
            levers.append(self.aov_uplift(aov_pct))
        if dormant_reactivated:
            levers.append(self.reactivate_dormant(dormant_reactivated, dormant_orders_each))
        if one_time_conversion_pct:
            levers.append(self.convert_one_time_buyers(one_time_conversion_pct))

        incremental = sum(l["incremental_revenue"] for l in levers)
        return {
            "baseline_window_months": self.months,
            "baseline_window": f"{str(self.factors_used.iloc[0]['month'])[:10]} to {str(self.factors_used.iloc[-1]['month'])[:10]}",
            "excluded_partial_month": self.dropped_partial_month,
            "baseline_revenue": round(self.baseline_revenue, 2),
            "baseline_orders": int(self.baseline_orders),
            "baseline_aov": round(self.baseline_aov, 2),
            "baseline_avg_monthly_active_customers": round(self.baseline_avg_monthly_active, 1),
            "levers": levers,
            "incremental_revenue": round(incremental, 2),
            "scenario_revenue": round(self.baseline_revenue + incremental, 2),
            "pct_uplift": round(100 * incremental / self.baseline_revenue, 2),
            "DISCLAIMER": (
                "Hypothetical. These figures are arithmetic applied to assumptions you "
                "entered, using baseline rates measured from the dataset. They are not a "
                "forecast and no intervention has been tested or measured."
            ),
        }
