"""
DuckDB warehouse: load the cleaned transactions, build the analytical model,
and run the business-question queries in sql/queries/.

Run: python -m src.warehouse
"""
from __future__ import annotations

import sys
from pathlib import Path

import duckdb
import pandas as pd

from src import config


def connect(read_only: bool = False) -> duckdb.DuckDBPyConnection:
    config.DATA_PROCESSED.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(config.DUCKDB_PATH), read_only=read_only)


def build(con: duckdb.DuckDBPyConnection | None = None) -> duckdb.DuckDBPyConnection:
    """Create the `transactions` base table and all model views."""
    close_after = con is None
    con = con or connect()

    if not config.CLEAN_PARQUET.exists():
        raise FileNotFoundError(
            f"{config.CLEAN_PARQUET} not found. Run `python -m src.clean` first."
        )

    con.execute("DROP TABLE IF EXISTS transactions")
    con.execute(
        "CREATE TABLE transactions AS SELECT * FROM read_parquet(?)",
        [str(config.CLEAN_PARQUET)],
    )
    n = con.execute("SELECT COUNT(*) FROM transactions").fetchone()[0]
    print(f"[warehouse] transactions loaded: {n:,} rows")

    model_sql = (config.SQL_DIR / "01_build_model.sql").read_text()
    con.execute(model_sql)
    print("[warehouse] model views created")

    for v in ("fct_sale_line", "fct_return_line", "fct_order", "dim_customer", "dim_product"):
        c = con.execute(f"SELECT COUNT(*) FROM {v}").fetchone()[0]
        print(f"[warehouse]   {v:20s} {c:>10,} rows")

    if close_after:
        return con
    return con


def query_files() -> list[Path]:
    return sorted((config.SQL_DIR / "queries").glob("*.sql"))


def run_query(con: duckdb.DuckDBPyConnection, path: Path) -> pd.DataFrame:
    return con.execute(path.read_text()).df()


def run_all(con: duckdb.DuckDBPyConnection | None = None, save: bool = True) -> dict[str, pd.DataFrame]:
    con = con or connect()
    out: dict[str, pd.DataFrame] = {}
    outdir = config.DATA_PROCESSED / "query_results"
    if save:
        outdir.mkdir(parents=True, exist_ok=True)
    for p in query_files():
        name = p.stem
        df = run_query(con, p)
        out[name] = df
        if save:
            df.to_csv(outdir / f"{name}.csv", index=False)
        print(f"[warehouse] {name:34s} -> {len(df):>7,} rows")
    return out


def main() -> int:
    con = connect()
    build(con)
    print()
    run_all(con)
    print(f"\n[warehouse] database at {config.DUCKDB_PATH}")
    print(f"[warehouse] query results in {config.DATA_PROCESSED / 'query_results'}")
    con.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
