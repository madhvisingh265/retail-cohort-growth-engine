"""Purchase frequency and replenishment intelligence."""
from __future__ import annotations
import sys as _sys
from pathlib import Path as _Path
_HERE = _Path(__file__).resolve()
for _p in (_HERE.parents[1], _HERE.parents[2]):
    if str(_p) not in _sys.path:
        _sys.path.insert(0, str(_p))


import plotly.graph_objects as go
import streamlit as st

import data_access as da
import theme

st.markdown(theme.CSS, unsafe_allow_html=True)
st.title("Purchase Frequency and Replenishment")

res = da.results()
freq = da.csv("03_purchase_frequency", "queries")
bands = da.csv("cadence_band_summary")
opps = da.csv("replenishment_opportunities")
cad = da.csv("customer_cadence")
play = da.csv("intervention_playbook")
rep6 = da.csv("06_repeat_purchase_rate", "queries")

# ------------------------------------------------ frequency
st.subheader("Where revenue sits by purchase frequency")
f1 = go.Figure()
f1.add_bar(x=freq["frequency_band"], y=freq["pct_of_customers"],
           name="% of customers", marker_color=theme.MUTED)
f1.add_bar(x=freq["frequency_band"], y=freq["pct_of_revenue"],
           name="% of revenue", marker_color=theme.ACCENT)
f1.update_layout(barmode="group", height=360, yaxis_title="Share (%)",
                 yaxis_ticksuffix="%", xaxis_title=None)
st.plotly_chart(f1, width="stretch")

one = freq.iloc[0]
top = freq.iloc[-1]
st.markdown(
    f"**{one['pct_of_customers']}%** of customers ordered exactly once and account for "
    f"**{one['pct_of_revenue']}%** of revenue. At the other end, the "
    f"**{top['pct_of_customers']}%** who ordered 21+ times account for "
    f"**{top['pct_of_revenue']}%**.\n\n"
    f"Average order value also climbs with frequency — from "
    f"{theme.gbp(one['avg_order_value'], 2)} for one-time buyers to "
    f"{theme.gbp(top['avg_order_value'], 2)} for the most frequent band. Frequent "
    f"customers do not place smaller orders; they place more of the same or larger ones."
)
st.dataframe(freq, width="stretch", hide_index=True)

# ------------------------------------------------ second order
st.subheader("The first-to-second order step")
valid = rep6[rep6["eligible_90d"] > 30].copy()
valid["cohort_month"] = valid["cohort_month"].astype(str).str[:7]
f2 = go.Figure()
f2.add_bar(x=valid["cohort_month"], y=valid["repeat_rate_90d_pct"],
           marker_color=theme.ACCENT, name="Repeated within 90 days")
f2.add_scatter(x=valid["cohort_month"], y=valid["median_days_to_second"],
               name="Median days to 2nd order", yaxis="y2", mode="lines+markers",
               line=dict(color=theme.INK, width=2))
f2.update_layout(height=360, yaxis_title="Repeated within 90 days (%)",
                 yaxis_ticksuffix="%", xaxis_title=None,
                 yaxis2=dict(overlaying="y", side="right", title="Days", showgrid=False))
st.plotly_chart(f2, width="stretch")
st.markdown(theme.caveat(
    "Cohorts with fewer than 30 customers whose full 90-day window falls inside the data "
    "are excluded from this chart. Including them would show a collapsing repeat rate that "
    "is purely an artefact of the data ending — the most recent cohorts have had almost no "
    "time to come back."
), unsafe_allow_html=True)
st.markdown(
    "The median gap to a second order sits in the **40–85 day** range for most cohorts. "
    "That is the window a second-order prompt has to land inside; a reminder sent at day "
    "120 arrives after most of the decision has already been made."
)

# ------------------------------------------------ replenishment
st.markdown("---")
st.subheader("Replenishment: who is overdue against their own rhythm")
st.markdown(theme.definition(
    "<b>Overdue ratio</b> = days since last order ÷ that customer's own median interval "
    "between orders. A ratio of 2.0 means they have been silent for twice as long as they "
    "normally leave between orders. A customer needs <b>at least 3 orders</b> before their "
    "median interval is treated as a cadence — below that it is reported as "
    "<i>cadence unknown</i> rather than guessed."
), unsafe_allow_html=True)
st.markdown(theme.caveat(
    "<b>This is an observation, not a churn prediction.</b> No survival model is fitted and "
    "no probability of return is estimated. An overdue flag justifies a reorder prompt; it "
    "does not mean the customer has left."
), unsafe_allow_html=True)

b1, b2 = st.columns([3, 2])
with b1:
    order = ["On schedule", "Slightly overdue", "Overdue", "Long overdue",
             "Cadence unknown (<3 orders)"]
    bb = bands.set_index("cadence_band").reindex([o for o in order if o in set(bands["cadence_band"])]).reset_index()
    f3 = go.Figure()
    f3.add_bar(x=bb["cadence_band"], y=bb["pct_of_customers"], name="% of customers",
               marker_color=theme.MUTED)
    f3.add_bar(x=bb["cadence_band"], y=bb["pct_of_revenue"], name="% of revenue",
               marker_color=theme.ACCENT)
    f3.update_layout(barmode="group", height=360, yaxis_title="Share (%)",
                     yaxis_ticksuffix="%", xaxis_title=None)
    st.plotly_chart(f3, width="stretch")
with b2:
    st.metric("Actionable reorder list", f"{len(opps):,} customers")
    st.metric("Median interval (customers with a cadence)",
              f"{res['replenishment_median_gap_days_overall']:.0f} days")
    unknown = bands[bands["cadence_band"] == "Cadence unknown (<3 orders)"]
    if len(unknown):
        u = unknown.iloc[0]
        st.markdown(
            f"**{u['pct_of_customers']}%** of customers have fewer than three orders, so they "
            f"have no measurable cadence. They hold only **{u['pct_of_revenue']}%** of revenue. "
            "These are a *second-order* problem, not a replenishment problem — the right cue "
            "is the cohort median days-to-second-order, not an interval they do not have yet."
        )

st.dataframe(bands, width="stretch", hide_index=True)

st.subheader("Prioritised reorder list")
st.markdown(theme.definition(
    "Filtered to customers with a reliable cadence who are more than <b>1.5×</b> past their "
    "own median interval, <b>and</b> whose interval is reasonably regular "
    "(coefficient of variation ≤ 1.0). The regularity filter matters: an erratic buyer's "
    "median interval carries little information, so flagging them as overdue would be noise. "
    "<b>Opportunity value</b> is that customer's own historical average order value — what "
    "one recovered order would be worth <i>if</i> they order again. It is not a forecast that "
    "they will, and the column should not be summed into a 'recoverable revenue' figure."
), unsafe_allow_html=True)

mult = st.slider("Overdue threshold (× the customer's own median interval)",
                 1.0, 6.0, 1.5, 0.25)
view = opps[opps["overdue_ratio"] > mult].copy()
st.caption(f"{len(view):,} customers at or above {mult}× their own interval.")
st.dataframe(
    view[["customer_id", "orders", "median_gap_days", "gap_cv", "recency_days",
          "overdue_ratio", "days_past_expected", "avg_order_value",
          "opportunity_value", "total_revenue", "cadence_band"]].head(300),
    width="stretch", hide_index=True)

st.subheader("Intervention playbook")
st.dataframe(play, width="stretch", hide_index=True,
             column_config={
                 "observation": st.column_config.TextColumn("Observation", width="medium"),
                 "recommended_intervention": st.column_config.TextColumn("Recommended intervention", width="large"),
                 "kpi_to_monitor": st.column_config.TextColumn("KPI to monitor", width="medium"),
             })
