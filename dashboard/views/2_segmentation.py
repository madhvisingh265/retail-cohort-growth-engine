"""RFM segmentation."""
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
st.title("Customer Segmentation")

res = da.results()
prof = da.csv("segment_profile")
cust = da.csv("customer_rfm")

st.markdown(theme.definition(
    "<b>RFM</b> scores every customer 1–5 on <b>Recency</b> (days since last order, "
    "reversed so 5 = most recent), <b>Frequency</b> (number of orders) and "
    "<b>Monetary</b> value (net revenue). Scores are quintiles of the customer base, "
    "computed on <i>ranks</i> — with a third of customers on exactly one order, "
    "quintiles of the raw values collapse. Segments are then assigned by explicit "
    "priority-ordered rules, so each customer lands in exactly one segment and the "
    "definition is readable and arguable."
), unsafe_allow_html=True)

# ---------------------------------------------- segment map
st.subheader("Segments: share of customers vs share of revenue")
p = prof.sort_values("pct_of_revenue", ascending=True)
fig = go.Figure()
fig.add_bar(y=p["segment"], x=p["pct_of_customers"], name="% of customers",
            orientation="h", marker_color=theme.MUTED)
fig.add_bar(y=p["segment"], x=p["pct_of_revenue"], name="% of revenue",
            orientation="h", marker_color=theme.ACCENT)
fig.update_layout(barmode="group", height=430, xaxis_title="Share (%)",
                  xaxis_ticksuffix="%", yaxis_title=None)
st.plotly_chart(fig, width="stretch")
st.caption("Where the blue bar exceeds the grey bar, the segment earns more than its "
           "headcount share. The ratio of the two is the concentration index in the table below.")

# ---------------------------------------------- table
st.subheader("Segment profile and recommended action")
show = prof[["segment", "customers", "pct_of_customers", "pct_of_revenue",
             "revenue_concentration_index", "avg_net_revenue", "avg_orders",
             "avg_order_value", "median_recency_days", "meaning", "recommended_action"]]
st.dataframe(show, width="stretch", hide_index=True,
             column_config={
                 "meaning": st.column_config.TextColumn("What it is", width="large"),
                 "recommended_action": st.column_config.TextColumn("Recommended action", width="large"),
             })
st.markdown(theme.caveat(
    "<b>Recommended actions are recommendations.</b> None of them has been executed or "
    "measured against a holdout in this dataset. No uplift, conversion rate or revenue "
    "impact is claimed for any of them anywhere in this project."
), unsafe_allow_html=True)

# ---------------------------------------------- frequency vs value finding
st.subheader("Does the 'frequent but low-spend' customer actually exist here?")
fvc = res["frequency_value_coupling"]
k1, k2, k3 = st.columns(3)
k1.metric("Orders vs total spend (Spearman)", f"{fvc['spearman_orders_vs_net_revenue']:.3f}")
k2.metric("Orders vs order value (Spearman)", f"{fvc['spearman_orders_vs_avg_order_value']:.3f}")
k3.metric("Off-archetype customers", f"{fvc['combined_offdiagonal_pct']}%")

st.markdown(
    f"The brief for this kind of analysis usually assumes two archetypes: customers who "
    f"buy often but spend little, and customers who place large orders rarely. "
    f"**In this dataset both are rare.**\n\n"
    f"- Frequency and total spend are tightly coupled (**Spearman "
    f"{fvc['spearman_orders_vs_net_revenue']:.3f}**).\n"
    f"- Frequency and *order size* are only weakly related (**Spearman "
    f"{fvc['spearman_orders_vs_avg_order_value']:.3f}**).\n"
    f"- Frequent-but-low-spend: **{fvc['frequent_low_spend_customers']} customers "
    f"({fvc['frequent_low_spend_pct']}%)**. Infrequent-big-basket: "
    f"**{fvc['infrequent_big_basket_customers']} ({fvc['infrequent_big_basket_pct']}%)**. "
    f"Together **{fvc['combined_offdiagonal_pct']}%** of the base.\n\n"
    f"**Commercial read-through:** customer value here is driven by *how often* someone "
    f"orders, not by how large each order is. For the base as a whole, frequency and "
    f"reactivation work should out-earn basket-size work. Basket-size work is still the "
    f"right lever for the specific frequent-but-low-spend group — it is just a much "
    f"smaller prize than the framing implies."
)

# ---------------------------------------------- R/F grid
st.subheader("Where customers sit on the Frequency × Monetary grid")
grid = cust.pivot_table(index="f_score", columns="m_score", values="customer_id",
                        aggfunc="count").fillna(0)
fig3 = go.Figure(go.Heatmap(
    z=grid.values, x=[f"M{c}" for c in grid.columns], y=[f"F{i}" for i in grid.index],
    colorscale=[[0, theme.SEQUENTIAL[0]], [0.5, theme.SEQUENTIAL[3]], [1, theme.SEQUENTIAL[6]]],
    text=grid.values.astype(int), texttemplate="%{text}",
    hovertemplate="F%{y} · M%{x}<br>%{z:.0f} customers<extra></extra>",
    colorbar=dict(title="Customers", thickness=12)))
fig3.update_layout(height=400, xaxis_title="Monetary quintile (5 = highest spend)",
                   yaxis_title="Frequency quintile (5 = most orders)")
st.plotly_chart(fig3, width="stretch")
st.caption("Mass concentrates on the diagonal — which is the coupling finding above, seen directly. "
           "The off-diagonal corners (high F / low M and high M / low F) are nearly empty.")

# ---------------------------------------------- clustering honesty
st.subheader("Would K-Means have done better?")
cc = res["clustering_check"]
m1, m2 = st.columns(2)
m1.metric(f"Best K-Means (k={cc['best_k']}) silhouette", f"{cc['best_silhouette']:.4f}")
m2.metric("Rule-based segmentation silhouette", f"{cc['rule_based_silhouette']:.4f}")
st.markdown(cc["verdict"])
with st.expander("Cluster profile and k sweep"):
    import pandas as pd
    st.dataframe(pd.DataFrame(cc["cluster_profile"]), width="stretch", hide_index=True)
    st.dataframe(pd.DataFrame(cc["sweep"]), width="stretch", hide_index=True)
