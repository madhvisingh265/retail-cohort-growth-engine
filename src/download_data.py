"""
Fetch the Online Retail II dataset.

The canonical source is the UCI Machine Learning Repository. The raw data is
NOT committed to this repository (it is ~95 MB as CSV), so this script is the
reproducible entry point: run it once and the rest of the pipeline works.

    python -m src.download_data

Primary route  : UCI official ZIP -> online_retail_II.xlsx (2 sheets) -> CSV
Fallback route : --from-url <direct CSV url>, for sandboxed/offline networks
                 where archive.ics.uci.edu is unreachable.

Whichever route is used, the file is verified against the published row count
and column list in src/config.py and its SHA-256 is recorded, so nobody has to
trust that the file is the real dataset - they can check it.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
import urllib.request
import zipfile
from datetime import datetime, timezone

import pandas as pd

from src import config

UCI_ZIP_URL = "https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip"
CHUNK = 1 << 20


def sha256_of(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(CHUNK), b""):
            h.update(block)
    return h.hexdigest()


def _http_get(url: str, timeout: int = 600) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "retail-cohort-growth-engine/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def from_uci() -> pd.DataFrame:
    """Download the official UCI ZIP and concatenate both yearly sheets."""
    print(f"[download] GET {UCI_ZIP_URL}")
    blob = _http_get(UCI_ZIP_URL)
    print(f"[download] {len(blob):,} bytes")
    with zipfile.ZipFile(io.BytesIO(blob)) as zf:
        names = [n for n in zf.namelist() if n.lower().endswith((".xlsx", ".csv"))]
        if not names:
            raise RuntimeError(f"No xlsx/csv inside ZIP: {zf.namelist()}")
        target = names[0]
        print(f"[download] extracting {target}")
        payload = zf.read(target)

    if target.lower().endswith(".csv"):
        return pd.read_csv(io.BytesIO(payload))

    # The official workbook splits the data across two sheets by year.
    sheets = pd.read_excel(io.BytesIO(payload), sheet_name=None, engine="openpyxl")
    print(f"[download] sheets: {list(sheets)}")
    frames = [df for _, df in sorted(sheets.items())]
    return pd.concat(frames, ignore_index=True)


def from_url(url: str) -> pd.DataFrame:
    print(f"[download] GET {url}")
    blob = _http_get(url)
    print(f"[download] {len(blob):,} bytes")
    if url.lower().endswith(".xlsx"):
        sheets = pd.read_excel(io.BytesIO(blob), sheet_name=None, engine="openpyxl")
        return pd.concat([df for _, df in sorted(sheets.items())], ignore_index=True)
    return pd.read_csv(io.BytesIO(blob))


def verify(df: pd.DataFrame) -> dict:
    """Check the downloaded file really is the published dataset."""
    checks: dict[str, object] = {}
    checks["row_count"] = int(len(df))
    checks["row_count_expected"] = config.EXPECTED_RAW_ROWS
    checks["row_count_matches"] = len(df) == config.EXPECTED_RAW_ROWS

    cols = list(df.columns)
    checks["columns"] = cols
    checks["columns_match"] = cols == config.EXPECTED_COLUMNS

    dates = pd.to_datetime(df["InvoiceDate"], errors="coerce")
    checks["date_min"] = str(dates.min())
    checks["date_max"] = str(dates.max())
    checks["date_range_matches"] = (
        str(dates.min())[:10] == config.EXPECTED_DATE_MIN
        and str(dates.max())[:10] == config.EXPECTED_DATE_MAX
    )
    checks["distinct_customers"] = int(df["Customer ID"].nunique())
    return checks


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Download the Online Retail II dataset.")
    ap.add_argument(
        "--from-url",
        help="Direct URL to a CSV/XLSX copy, used when archive.ics.uci.edu is unreachable.",
    )
    ap.add_argument("--force", action="store_true", help="Re-download even if the CSV exists.")
    args = ap.parse_args(argv)

    config.DATA_RAW.mkdir(parents=True, exist_ok=True)

    if config.RAW_CSV.exists() and not args.force:
        print(f"[download] {config.RAW_CSV} already present - use --force to replace.")
    else:
        df = from_url(args.from_url) if args.from_url else from_uci()
        df.to_csv(config.RAW_CSV, index=False)
        print(f"[download] wrote {config.RAW_CSV}")

    df = pd.read_csv(config.RAW_CSV, low_memory=False)
    checks = verify(df)
    checks["sha256"] = sha256_of(config.RAW_CSV)
    checks["source"] = args.from_url or UCI_ZIP_URL
    checks["retrieved_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    checks["citation"] = config.DATASET_CITATION
    checks["licence"] = config.DATASET_LICENCE

    out = config.DATA_RAW / "SOURCE_VERIFICATION.json"
    out.write_text(json.dumps(checks, indent=2))

    print("\n--- verification ---")
    for k in ("row_count", "row_count_matches", "columns_match",
              "date_min", "date_max", "date_range_matches",
              "distinct_customers", "sha256"):
        print(f"  {k:22s} {checks[k]}")
    print(f"\n[download] verification written to {out}")

    ok = checks["row_count_matches"] and checks["columns_match"] and checks["date_range_matches"]
    if not ok:
        print("\n[download] WARNING: the file does not match the published dataset "
              "signature. Do not treat downstream numbers as the real dataset.")
        return 1
    print("[download] file matches the published Online Retail II signature.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
