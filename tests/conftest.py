"""Shared fixtures. Session-scoped so the 1M-row file is read once."""
from __future__ import annotations

import pandas as pd
import pytest

from src import config, warehouse


@pytest.fixture(scope="session")
def clean_df() -> pd.DataFrame:
    if not config.CLEAN_PARQUET.exists():
        pytest.skip("Run `python -m src.clean` first.")
    return pd.read_parquet(config.CLEAN_PARQUET)


@pytest.fixture(scope="session")
def con():
    if not config.DUCKDB_PATH.exists():
        pytest.skip("Run `python -m src.warehouse` first.")
    c = warehouse.connect(read_only=True)
    yield c
    c.close()


@pytest.fixture(scope="session")
def orders(con) -> pd.DataFrame:
    df = con.execute(
        "SELECT invoice_id, customer_id, order_ts, order_month, order_value, units"
        " FROM fct_order"
    ).df()
    df["order_ts"] = pd.to_datetime(df["order_ts"])
    df["order_month"] = pd.to_datetime(df["order_month"])
    return df


@pytest.fixture(scope="session")
def customers(con) -> pd.DataFrame:
    return con.execute("SELECT * FROM dim_customer").df()
