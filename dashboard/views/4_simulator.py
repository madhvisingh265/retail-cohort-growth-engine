"""Interactive revenue opportunity simulator."""
from __future__ import annotations
import sys as _sys
from pathlib import Path as _Path
_HERE = _Path(__file__).resolve()
for _p in (_HERE.parents[1], _HERE.parents[2]):
    if str(_p) not in _sys.path:
        _sys.path.insert(0, str(_p))


import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import data_access as da
import theme

st.markdown(theme.CSS, unsafe_allow_html=True)
st.title("Revenue Opportunity Simulator")

res = da.results()
base = res["scenario_baseline"]
cust = da.csv("customer_rfm")
prof = da.csv("segment_profile")

st.markdown(theme.caveat(
    "<b>Everything on this page is hypothetical.</b> These are arithmetic results from "
    "assumptions <i>you</i> set, applied to baseline rates measured from the dataset. "
    "They are not a forecast, not a model output, and no intervention has been run or "
    "measured. The purpose is to size an opportunity so a team can decide what is worth "
    "testing — the test itself is what would produce a real number."
), unsafe_allow_html=True)

st.markdown(theme.definition(
    f"<b>Baseline</b>: the 12 complete months <b>{base['window']}</b>. "
    f"Revenue {theme.gbp(base['revenue'])}, {base['orders']:,} orders, AOV "
    f"{theme.gbp(base['aov'], 2)}, averaging {base['avg_monthly_active_customers']:,.0f} "
    f"active customers per month. The dataset's final month "
    f"(<b>{base['excluded_partial_month']}</b>) covers only nine days and is excluded — "
    f"treating it as a full month would understate the baseline."
), unsafe_allow_html=True)

b1, b2, b3, b4 = st.columns(4)
b1.metric("Baseline revenue (12m)", theme.gbp(base["revenue"]))
b2.metric("Orders", f"{base['orders']:,}")
b3.metric("Average order value", theme.gbp(base["aov"], 2))
b4.metric("Avg monthly active customers", f"{base['avg_monthly_active_customers']:,.0f}")

st.markdown("## Set your assumptions")
c1, c2 = st.columns(2)
with c1:
    freq_pct = st.slider("Purchase frequency uplift (%)", 0.0, 25.0, 5.0, 0.5,
                         help="Every active customer places this many percent more orders, at today's AOV.")
    aov_pct = st.slider("Average order value uplift (%)", 0.0, 25.0, 0.0, 0.5,
                        help="Order count unchanged; each order is this much larger.")
with c2:
    n_dormant = int((cust["segment"] == "Dormant").sum())
    dormant_n = st.slider("Dormant customers reactivated", 0, n_dormant,
                          min(100, n_dormant), 10,
                          help=f"Out of {n_dormant:,} customers currently in the Dormant segment.")
    dormant_orders = st.slider("Orders each reactivated customer places", 0.5, 3.0, 1.0, 0.5)
    n_one = int((cust["orders"] == 1).sum())
    one_pct = st.slider("One-time buyers converted to a repeat order (%)", 0.0, 30.0, 0.0, 1.0,
                        help=f"Out of {n_one:,} one-time buyers.")

# ---- recompute the simulator in-page using the documented formulas ----
aov_base = base["aov"]
orders_base = base["orders"]
rev_base = base["revenue"]

levers = []
if freq_pct:
    extra = orders_base * freq_pct / 100
    levers.append({"Lever": "Purchase frequency",
                   "Assumption": f"+{freq_pct}% orders per active customer",
                   "Mechanism": f"{extra:,.0f} extra orders × {theme.gbp(aov_base,2)} AOV",
                   "Incremental revenue": extra * aov_base})
if aov_pct:
    levers.append({"Lever": "Average order value",
                   "Assumption": f"+{aov_pct}% AOV",
                   "Mechanism": f"{orders_base:,} orders × {theme.gbp(aov_base*aov_pct/100,2)} extra",
                   "Incremental revenue": rev_base * aov_pct / 100})
if dormant_n:
    dm = cust[cust["segment"] == "Dormant"]["avg_order_value"]
    d_aov = float(dm.median()) if len(dm) else aov_base
    levers.append({"Lever": "Dormant reactivation",
                   "Assumption": f"{dormant_n:,} dormant × {dormant_orders} order(s)",
                   "Mechanism": f"× {theme.gbp(d_aov,2)} dormant-segment median AOV",
                   "Incremental revenue": dormant_n * dormant_orders * d_aov})
if one_pct:
    om = cust[cust["orders"] == 1]["avg_order_value"]
    o_aov = float(om.median()) if len(om) else aov_base
    conv = n_one * one_pct / 100
    levers.append({"Lever": "One-time → repeat",
                   "Assumption": f"{one_pct}% of {n_one:,} one-time buyers place 1 more order",
                   "Mechanism": f"{conv:,.0f} converted × {theme.gbp(o_aov,2)} their own median AOV",
                   "Incremental revenue": conv * o_aov})

incremental = sum(l["Incremental revenue"] for l in levers)

st.markdown("## Hypothetical result")
r1, r2, r3 = st.columns(3)
r1.metric("Baseline revenue", theme.gbp(rev_base))
r2.metric("Hypothetical incremental", theme.gbp(incremental))
r3.metric("Scenario revenue", theme.gbp(rev_base + incremental),
          f"{100*incremental/rev_base:+.2f}%")

if levers:
    df = pd.DataFrame(levers)
    f = go.Figure(go.Bar(x=df["Incremental revenue"], y=df["Lever"], orientation="h",
                         marker_color=theme.ACCENT,
                         text=[theme.gbp(v) for v in df["Incremental revenue"]],
                         textposition="auto"))
    f.update_layout(height=max(220, 70 * len(df)), xaxis_title="Hypothetical incremental revenue (£)",
                    xaxis_tickprefix="£", xaxis_tickformat=",.0f", yaxis_title=None)
    st.plotly_chart(f, width="stretch")
    show = df.copy()
    show["Incremental revenue"] = show["Incremental revenue"].map(lambda v: theme.gbp(v, 2))
    st.dataframe(show, width="stretch", hide_index=True)
    st.markdown(theme.caveat(
        "<b>Levers are additive here and that is a simplification.</b> In reality a "
        "reactivation campaign and a frequency campaign can target the same customer, so "
        "adding the two overstates the combined effect. Each lever is also valued using "
        "the relevant group's <i>own</i> historical AOV rather than the overall average — "
        "dormant and one-time buyers spend materially less than the base, and using the "
        "blended AOV would inflate both."
    ), unsafe_allow_html=True)
else:
    st.info("Set at least one assumption above to see a scenario.")

with st.expander("How each lever is calculated"):
    st.markdown(f"""
```
Baseline window        {base['window']}  (12 complete months)
Baseline revenue       {theme.gbp(rev_base, 2)}
Baseline orders        {orders_base:,}
Baseline AOV           {theme.gbp(aov_base, 2)}   = revenue / orders

Frequency uplift   =  orders x (pct/100) x baseline_AOV
AOV uplift         =  baseline_revenue x (pct/100)
Dormant reactivate =  n_customers x orders_each x median_AOV(Dormant segment)
One-time convert   =  n_one_time x (pct/100) x 1 order x median_AOV(one-time buyers)
```

Group-specific AOVs are used deliberately. The median AOV of the Dormant segment and of
one-time buyers are both well below the blended baseline AOV, so valuing those levers at
the overall average would inflate them.
""")
