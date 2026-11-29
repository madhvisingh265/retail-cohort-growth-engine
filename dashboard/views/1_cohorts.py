"""Customer cohorts and retention."""
from __future__ import annotations
import sys as _sys
from pathlib import Path as _Path
_HERE = _Path(__file__).resolve()
for _p in (_HERE.parents[1], _HERE.parents[2]):
    if str(_p) not in _sys.path:
        _sys.path.insert(0, str(_p))


import numpy as np
import plotly.graph_objects as go
import streamlit as st

import data_access as da
import theme

st.markdown(theme.CSS, unsafe_allow_html=True)
st.title("Customer Cohorts and Retention")

res = da.results()
cells = da.csv("cohort_cells")
pooled = da.csv("pooled_retention_curve")
summary = da.csv("cohort_summary")
acq = da.csv("acquisition_by_month")

st.markdown(theme.definition(
    "<b>Cohort</b> = the calendar month of a customer's first observed purchase. "
    "<b>Retention at month <i>m</i></b> = customers from that cohort who ordered in month "
    "<i>m</i>, divided by the <b>full original cohort size</b>. The denominator never "
    "shrinks — it is not 'customers active last month', which measures month-to-month "
    "survival and always looks higher. Month 0 is 100% by construction."
), unsafe_allow_html=True)

st.markdown(theme.caveat(
    "<b>Two censoring effects are handled explicitly.</b><br>"
    "<b>Right-censoring:</b> a cohort acquired two months before the data ends has no "
    "month-6 value. That cell is <i>unknown</i>, not 0% — it is left blank below and "
    "excluded from every average.<br>"
    "<b>Left-censoring:</b> the data opens on 1 Dec 2009, so everyone who bought that "
    "month is labelled 'new', including customers acquired earlier. That cohort behaves "
    "measurably differently (35% month-1 retention vs 17–25% for later cohorts) and is "
    "excluded from pooled comparisons."
), unsafe_allow_html=True)

# ------------------------------------------------- heatmap
st.subheader("Retention by acquisition cohort")
obs = cells[cells["is_observable"]]
mat = obs.pivot_table(index="cohort_month", columns="months_since", values="retention_pct")
mat = mat.sort_index()
labels = [str(c)[:7] for c in mat.index]
fig = go.Figure(go.Heatmap(
    z=mat.values, x=[f"M{c}" for c in mat.columns], y=labels,
    colorscale=[[0, theme.SEQUENTIAL[0]], [0.25, theme.SEQUENTIAL[2]],
                [0.6, theme.SEQUENTIAL[4]], [1, theme.SEQUENTIAL[6]]],
    zmin=0, zmax=45, hovertemplate="Cohort %{y}<br>%{x}<br>%{z:.1f}%<extra></extra>",
    colorbar=dict(title="%", ticksuffix="%", thickness=12),
    hoverongaps=False,
))
fig.update_layout(height=620, xaxis_title="Months since acquisition",
                  yaxis_title="Acquisition cohort", yaxis_autorange="reversed",
                  xaxis=dict(side="top"))
st.plotly_chart(fig, width="stretch")
st.caption("Blank cells are months that have not happened yet for that cohort — not zero retention. "
           "Colour is capped at 45% so differences in the 10–30% working range stay visible.")

# ------------------------------------------------- pooled curve
st.subheader("Pooled retention curve")
sig = res["annual_repurchase_signal"]
cL, cR = st.columns([3, 2])
with cL:
    f2 = go.Figure()
    f2.add_scatter(x=pooled["months_since"], y=pooled["retention_pct"], mode="lines+markers",
                   line=dict(color=theme.ACCENT, width=2.5), name="Retention",
                   marker=dict(size=6))
    if sig.get("available"):
        f2.add_scatter(x=[12], y=[sig["month_12_retention_pct"]], mode="markers",
                       marker=dict(size=14, color=theme.NEGATIVE, symbol="circle-open",
                                   line=dict(width=2.5)), name="Month 12")
    f2.update_layout(height=360, yaxis_title="Retention (%)", yaxis_ticksuffix="%",
                     xaxis_title="Months since acquisition", xaxis=dict(dtick=2))
    st.plotly_chart(f2, width="stretch")
with cR:
    m1 = pooled[pooled["months_since"] == 1]["retention_pct"].iloc[0]
    st.metric("Month-1 retention", f"{m1}%")
    if sig.get("available"):
        st.metric("Month-12 retention", f"{sig['month_12_retention_pct']}%",
                  f"{sig['uplift_pp']:+.1f} pp vs months 10–11")
        st.markdown(
            f"Retention is **not a smooth decay**. It falls to a trough of "
            f"**{sig['trough_mean_retention_pct']}%** at months 10–11, then rises to "
            f"**{sig['month_12_retention_pct']}%** at month 12 — a "
            f"**{sig['uplift_relative_pct']}% relative** increase. Revenue per eligible "
            f"customer rises further, from "
            f"{theme.gbp(sig['trough_mean_revenue_per_eligible'], 2)} to "
            f"{theme.gbp(sig['month_12_revenue_per_eligible'], 2)} "
            f"(**+{sig['revenue_uplift_relative_pct']}%**)."
        )
if sig.get("available"):
    st.markdown(theme.caveat(
        f"<b>Do not over-read the month-12 bump.</b> {sig['confound']}"
    ), unsafe_allow_html=True)
st.caption("Pooled on counts, not by averaging cohort percentages: the numerator is total "
           "customers active at that offset, the denominator is the total size of only the "
           "cohorts observable at that offset. Averaging percentages would weight a "
           "70-customer cohort the same as a 950-customer one.")

# ------------------------------------------------- acquisition
st.subheader("New-customer acquisition")
a1, a2 = st.columns([3, 2])
with a1:
    acq["cohort_month"] = acq["cohort_month"].astype(str).str[:10]
    f3 = go.Figure()
    f3.add_bar(x=acq["cohort_month"], y=acq["new_customers"], marker_color=theme.ACCENT,
               name="New customers")
    f3.update_layout(height=330, yaxis_title="New customers", xaxis_title=None)
    st.plotly_chart(f3, width="stretch")
with a2:
    st.metric("First 12 months", f"{res['acquisition_year1']:,}")
    st.metric("Next 12 months", f"{res['acquisition_year2']:,}",
              f"{res['acquisition_change_pct']}%")
    st.markdown(
        f"New-customer acquisition fell **{abs(res['acquisition_change_pct'])}%** between the "
        f"first and second twelve months of the window "
        f"({res['acquisition_year1']:,} → {res['acquisition_year2']:,}).\n\n"
        "This is the single largest structural change in the dataset. With acquisition "
        "falling and revenue broadly held, the business became materially more dependent "
        "on its existing base — which makes retention and replenishment the higher-leverage "
        "work, not acquisition."
    )
st.markdown(theme.caveat(
    "Part of this fall is mechanical: a customer can only be 'new' once, so a fixed "
    "customer population produces fewer first-time buyers in later months. The cohort "
    "counts alone cannot separate that from a genuine slowdown in acquisition, and this "
    "dataset carries no marketing-spend or traffic data that would let us."
), unsafe_allow_html=True)

# ------------------------------------------------- table
st.subheader("Cohort summary")
show = summary.copy()
show["cohort_month"] = show["cohort_month"].astype(str).str[:7]
cols = ["cohort_month", "cohort_customers", "total_orders", "total_revenue",
        "revenue_per_cohort_customer", "orders_per_cohort_customer",
        "retention_m1_pct", "retention_m3_pct", "retention_m6_pct", "retention_m12_pct",
        "is_left_censored"]
st.dataframe(show[cols], width="stretch", hide_index=True)
st.caption("Blank retention cells = that cohort cannot be observed at that offset.")
