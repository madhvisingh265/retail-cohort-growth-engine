"""
Central configuration: paths, dataset metadata and the cleaning rule sets.

Every exclusion rule below was derived from an actual inspection of the raw
file (see docs/DATA_QUALITY_REPORT.md), not from assumption.
"""
from pathlib import Path

# ----------------------------------------------------------------------------
# Paths
# ----------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_RAW = PROJECT_ROOT / "data" / "raw"
DATA_PROCESSED = PROJECT_ROOT / "data" / "processed"
SQL_DIR = PROJECT_ROOT / "sql"
REPORTS_DIR = PROJECT_ROOT / "reports"
DOCS_DIR = PROJECT_ROOT / "docs"

RAW_CSV = DATA_RAW / "online_retail_II.csv"
RAW_XLSX = DATA_RAW / "online_retail_II.xlsx"
CLEAN_PARQUET = DATA_PROCESSED / "transactions_clean.parquet"
DUCKDB_PATH = DATA_PROCESSED / "retail.duckdb"

# ----------------------------------------------------------------------------
# Dataset provenance
# ----------------------------------------------------------------------------
DATASET_NAME = "Online Retail II"
DATASET_CITATION = (
    "Chen, D. (2012). Online Retail II. UCI Machine Learning Repository. "
    "DOI: 10.24432/C5CG6D."
)
DATASET_URL = "https://archive.ics.uci.edu/dataset/502/online+retail+ii"
DATASET_LICENCE = "Creative Commons Attribution 4.0 International (CC BY 4.0)"

# Integrity expectations, taken from the published dataset description and
# verified against the downloaded file by src/clean.py.
EXPECTED_RAW_ROWS = 1_067_371
EXPECTED_COLUMNS = [
    "Invoice", "StockCode", "Description", "Quantity",
    "InvoiceDate", "Price", "Customer ID", "Country",
]
EXPECTED_DATE_MIN = "2009-12-01"
EXPECTED_DATE_MAX = "2011-12-09"

# ----------------------------------------------------------------------------
# Line-type classification
#
# The file mixes genuine product sale lines with shipping charges, accounting
# adjustments, gift vouchers and test rows. Treating all of them as "sales"
# inflates revenue and corrupts basket/AOV metrics, so each is classified.
# ----------------------------------------------------------------------------

# Shipping / carriage recovery: real cash, but not a product sale.
SHIPPING_CODES = {"POST", "DOT", "C2", "C3"}

# Accounting and operational adjustments: not demand.
ADMIN_CODES = {
    "M", "D", "S", "BANK CHARGES", "ADJUST", "ADJUST2",
    "AMAZONFEE", "CRUK", "B",
}

# Test rows deliberately entered by the retailer.
TEST_CODES = {"TEST001", "TEST002"}

# Gift-voucher sales: a liability/instrument, not product demand.
VOUCHER_CODE_PREFIX = "gift_0001_"
VOUCHER_CODES = {"GIFT"}

# ----------------------------------------------------------------------------
# Analysis parameters
# ----------------------------------------------------------------------------
# Replenishment: a customer needs this many completed orders before their own
# inter-purchase interval is treated as a stable personal cadence.
MIN_ORDERS_FOR_CADENCE = 3

# A customer is "overdue" when days since their last order exceed their own
# median interval by this multiple.
OVERDUE_MULTIPLE = 1.5

# RFM scoring uses quintiles (1..5).
RFM_BINS = 5

# Analysis "as of" date is the last timestamp observed in the data, never
# today's date - the dataset is historical and fixed.
ANALYSIS_ASOF = None  # resolved at runtime from the data
