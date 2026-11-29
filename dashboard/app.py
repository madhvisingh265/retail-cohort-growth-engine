"""
Retail Cohort & Replenishment Intelligence Engine.

Run from the project root:

    streamlit run dashboard/app.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))

import theme  # noqa: E402

st.set_page_config(
    page_title="Cohort Revenue & Replenishment Engine",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)
st.markdown(theme.CSS, unsafe_allow_html=True)

pages = [
    st.Page("views/0_exec_overview.py", title="Executive Revenue Overview", default=True),
    st.Page("views/1_cohorts.py", title="Cohorts and Retention"),
    st.Page("views/2_segmentation.py", title="Customer Segmentation"),
    st.Page("views/3_replenishment.py", title="Frequency and Replenishment"),
    st.Page("views/4_simulator.py", title="Revenue Opportunity Simulator"),
]

with st.sidebar:
    st.markdown("### Cohort Revenue & Replenishment Engine")
    st.caption("UCI Online Retail II · Dec 2009 – Dec 2011")

st.navigation(pages).run()

with st.sidebar:
    st.markdown("---")
    st.caption(
        "Every figure is computed from the dataset by the tested pipeline. "
        "The Revenue Opportunity Simulator is the only page showing hypothetical "
        "numbers, and it is labelled as such."
    )
