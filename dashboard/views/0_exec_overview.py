"""
Retail Cohort & Replenishment Intelligence Engine - dashboard entry point.

Run:  streamlit run dashboard/app.py
"""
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

st.title("Executive Revenue Overview")
st.caption("UCI Online Retail II · Dec 2009 – Dec 2011 · every figure computed from the dataset")

dq = da.dq()
res = da.results()
monthly = da.months(da.csv("01_monthly_revenue", "queries"))
full = monthly.iloc[:-1]           # exclude the 9-day final month
head = res["headline"]

# ---------------------------------------------------------------- KPI strip
c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Net product revenue", theme.gbp(dq["net_product_revenue"]))
c2.metric("Customers", f"{dq['customer_universe_customers']:,}")
c3.metric("Orders", f"{dq['customer_universe_orders']:,}")
c4.metric("Median order value", theme.gbp(head["median_order_value"], 2))
c5.metric("Return rate", f"{dq['return_rate_pct_of_gross']}%")

st.markdown(theme.definition(
    f"<b>Net product revenue</b> = gross product sales − customer returns. "
    f"Gross {theme.gbp(dq['gross_product_revenue'])} − returns "
    f"{theme.gbp(dq['returns_value'])} = <b>{theme.gbp(dq['net_product_revenue'])}</b>. "
    f"Shipping ({theme.gbp(dq['shipping_revenue_excluded'])}) is cost recovery, not demand, "
    f"so it is reported separately and excluded. "
    f"<b>{dq['revenue_attributable_to_known_customers_pct']}%</b> of gross revenue carries a "
    f"Customer ID; all customer-level analysis describes that subset."
), unsafe_allow_html=True)

# ---------------------------------------------------------------- revenue trend
st.subheader("Monthly net revenue")
fig = go.Figure()
fig.add_bar(x=monthly["month"], y=monthly["net_revenue"], name="Net revenue",
            marker_color=[theme.ACCENT] * (len(monthly) - 1) + [theme.MUTED])
fig.add_scatter(x=full["month"], y=full["net_revenue"].rolling(3).mean(),
                name="3-month average", mode="lines",
                line=dict(color=theme.INK, width=2, dash="dot"))
fig.update_layout(height=380, yaxis_title="Net revenue (£)", xaxis_title=None,
                  yaxis_tickprefix="£", yaxis_tickformat=",.0f")
fig.add_annotation(x=monthly["month"].iloc[-1], y=monthly["net_revenue"].iloc[-1],
                   text="9 days only", showarrow=True, arrowhead=0, ax=-38, ay=-34,
                   font=dict(size=11, color=theme.MUTED), arrowcolor=theme.MUTED)
st.plotly_chart(fig, width="stretch")
st.markdown(theme.caveat(da.PARTIAL_MONTH_NOTE), unsafe_allow_html=True)

# ---------------------------------------------------------------- drivers
st.subheader("What is driving revenue change")
st.markdown(theme.definition(
    "Revenue decomposes exactly into <b>Active Customers × Orders per Active Customer × "
    "Average Order Value</b>. Attribution uses <b>LMDI-I</b> (Logarithmic Mean Divisia "
    "Index), which splits a revenue change across the three factors with "
    "<b>zero residual</b> and no dependence on the order you substitute them in. "
    f"Verified on this data: identity holds on all 25 months (max relative error "
    f"{res['identity_max_rel_error']:.1e}); maximum LMDI residual across every month "
    f"and year pair is <b>{res['lmdi_max_abs_residual']:.6f}</b>."
), unsafe_allow_html=True)

yoy = da.csv("lmdi_year_over_year")
yoy = yoy[~yoy["target_month"].str.startswith("2011-12")]
fig2 = go.Figure()
for col, label, colr in [
    ("contrib_active_customers", "Active customers", theme.ACCENT),
    ("contrib_orders_per_customer", "Orders per customer", theme.ACCENT_LIGHT),
    ("contrib_avg_order_value", "Average order value", theme.MUTED),
]:
    fig2.add_bar(x=yoy["target_month"], y=yoy[col], name=label, marker_color=colr)
fig2.add_scatter(x=yoy["target_month"], y=yoy["total_change"], name="Total change",
                 mode="markers", marker=dict(color=theme.INK, size=7, symbol="diamond"))
fig2.update_layout(barmode="relative", height=380, yaxis_title="Contribution to YoY change (£)",
                   yaxis_tickprefix="£", yaxis_tickformat=",.0f", xaxis_title=None)
st.plotly_chart(fig2, width="stretch")

tot = res["yoy_total_contributions"]
counts = res["yoy_dominant_driver_counts"]
st.markdown(
    f"Across the {len(yoy)} year-on-year comparisons available, the largest single driver was "
    f"**average order value** in {counts.get('avg_order_value', 0)} months, "
    f"**active customers** in {counts.get('active_customers', 0)}, and "
    f"**orders per customer** in {counts.get('orders_per_active_customer', 0)}. "
    f"Summed across the period: active customers "
    f"{theme.gbp(tot['active_customers'])}, orders per customer "
    f"{theme.gbp(tot['orders_per_customer'])}, average order value "
    f"{theme.gbp(tot['avg_order_value'])}."
)

# ---------------------------------------------------------------- concentration
st.subheader("Revenue concentration")
conc = da.csv("10_revenue_concentration", "queries")
cc1, cc2 = st.columns([3, 2])
with cc1:
    f3 = go.Figure()
    f3.add_bar(x=conc["revenue_decile"], y=conc["pct_of_revenue"],
               marker_color=theme.ACCENT, name="Share of revenue")
    f3.add_scatter(x=conc["revenue_decile"], y=conc["cumulative_pct_of_revenue"],
                   name="Cumulative", mode="lines+markers", yaxis="y2",
                   line=dict(color=theme.INK, width=2))
    f3.update_layout(height=330, xaxis_title="Customer decile (1 = highest value)",
                     yaxis_title="Share of revenue (%)",
                     yaxis2=dict(overlaying="y", side="right", range=[0, 105],
                                 title="Cumulative (%)", showgrid=False),
                     xaxis=dict(dtick=1))
    st.plotly_chart(f3, width="stretch")
with cc2:
    top = conc.iloc[0]
    st.metric("Top decile share of revenue", f"{top['pct_of_revenue']}%")
    st.metric("Top two deciles", f"{conc.iloc[1]['cumulative_pct_of_revenue']}%")
    st.markdown(
        f"The top **{int(top['customers']):,}** customers "
        f"({100*top['customers']/dq['customer_universe_customers']:.0f}% of the base) carry "
        f"**{top['pct_of_revenue']}%** of net revenue, averaging "
        f"{theme.gbp(top['avg_revenue_per_customer'])} each across "
        f"{top['avg_orders_per_customer']:.0f} orders.\n\n"
        f"The bottom decile contains customers whose returns exceed their purchases — "
        f"its minimum net revenue is {theme.gbp(conc.iloc[-1]['min_revenue_in_decile'], 2)}."
    )

st.markdown("---")
st.markdown(theme.caveat(da.PROXY_NOTE), unsafe_allow_html=True)
st.caption(
    f"Source: {dq.get('citation', 'Chen, D. (2012). Online Retail II. UCI ML Repository. DOI: 10.24432/C5CG6D.')} "
    "· Licence CC BY 4.0 · Use the sidebar to move between pages."
)
