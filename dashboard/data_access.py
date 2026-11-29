"""
Cached loaders for the dashboard.

The dashboard reads pre-computed outputs from data/processed/ rather than
recomputing from the 1M-row file. That keeps page loads instant and - more
importantly - guarantees the dashboard shows exactly the numbers the tested
pipeline produced, not a second implementation that could drift from it.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
PROC = ROOT / "data" / "processed"
QRES = PROC / "query_results"


def _require(path: Path) -> Path:
    if not path.exists():
        st.error(
            f"Missing `{path.relative_to(ROOT)}`.\n\n"
            "Run the pipeline first:\n\n"
            "```\npython -m src.download_data\npython -m src.pipeline\n```"
        )
        st.stop()
    return path


@st.cache_data(show_spinner=False)
def csv(name: str, folder: str = "processed") -> pd.DataFrame:
    base = PROC if folder == "processed" else QRES
    return pd.read_csv(_require(base / f"{name}.csv"))


@st.cache_data(show_spinner=False)
def results() -> dict:
    return json.loads(_require(PROC / "pipeline_results.json").read_text())


@st.cache_data(show_spinner=False)
def dq() -> dict:
    return json.loads(_require(PROC / "dq_report.json").read_text())


def months(df: pd.DataFrame, col: str = "month") -> pd.DataFrame:
    df = df.copy()
    df[col] = pd.to_datetime(df[col])
    return df


PARTIAL_MONTH_NOTE = (
    "The dataset ends on <b>9 December 2011</b>, so the final month covers only "
    "nine days. It is shown for completeness but excluded from trend, growth and "
    "baseline calculations - treating a nine-day month as a full one would distort "
    "every rate derived from it."
)

PROXY_NOTE = (
    "<b>What this data is.</b> UCI Online Retail II: a UK online giftware retailer, "
    "December 2009 to December 2011. Many of its customers are understood to be "
    "wholesalers, but the dataset does not flag which. It is used here as a "
    "<i>proxy</i> for demonstrating transferable cohort, frequency and replenishment "
    "analytics. Nothing here describes retailer behaviour on a B2B quick-commerce platform."
)
