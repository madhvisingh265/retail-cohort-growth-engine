# Retail Cohort Revenue & Replenishment Intelligence Engine

An end-to-end analytics system that answers a single commercial question:
**where is this retailer's revenue leaking, and which customers are worth the next intervention?**

Built on the **UCI Online Retail II** dataset — 1,067,371 real transaction lines from a UK
online retailer, December 2009 to December 2011. Every figure in this repository is computed
from that file by the pipeline in `src/`. Nothing is illustrative, and the one component that
produces hypothetical numbers (the scenario simulator) is fenced off and labelled as such in
[`reports/MEASURED_VS_SIMULATED.md`](reports/MEASURED_VS_SIMULATED.md).

---

## Headline findings

| Finding | Figure | Why it matters |
|---|---|---|
| Revenue is extremely concentrated | Top revenue decile = **63.28%** of net revenue | Broad campaigns waste spend; the book is a named-account problem |
| The base is a repeat base | **72.35%** of customers ordered more than once | Retention economics dominate acquisition economics |
| Acquisition collapsed year-on-year | 4,239 → 1,585 new customers (**−62.61%**) | Revenue held up on the existing base, not on new logos |
| Revenue fell because of *frequency*, not price | YoY LMDI: orders/customer **−£221,645**, AOV **+£146,696** | Frequency work beats discounting as the primary lever |
| Value is driven by how often, not how big | Spearman(orders, revenue) = **0.857**; Spearman(orders, AOV) = **0.209** | Prioritise reorder cadence over basket-size programmes |
| A high-value group has gone quiet | **398** "High-Value Declining" customers, **7.71%** of revenue, median recency **368 days** | The single highest-value recovery target |
| Replenishment is measurable per customer | **668** customers overdue against *their own* interval | Timing can be personalised without a churn model |

Full commentary: [`reports/BUSINESS_RECOMMENDATIONS.md`](reports/BUSINESS_RECOMMENDATIONS.md).

---

## Dashboard

Five pages, built with Streamlit and Plotly.

| Page | Question it answers |
|---|---|
| Executive Revenue Overview | What happened to revenue, and which factor moved it? |
| Customer Cohorts and Retention | Which acquisition cohorts hold, and which decay? |
| Customer Segmentation | Who are the customers, and what should be done per segment? |
| Purchase Frequency and Replenishment | Who is overdue relative to their own cadence? |
| Revenue Opportunity Simulator | What would *X%* better frequency / AOV / reactivation be worth? |

![Cohorts and retention](reports/figures/02_cohorts_and_retention.png)

More screenshots in [`reports/figures/`](reports/figures/).

---

## Quick start

```bash
git clone https://github.com/madhvisingh265/retail-cohort-growth-engine.git
cd retail-cohort-growth-engine

python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python -m src.download_data      # fetches Online Retail II from UCI (~95 MB)
python -m src.pipeline           # clean -> DuckDB -> analytics -> outputs
python -m pytest -q              # 52 tests
streamlit run dashboard/app.py
```

The raw data is **not** committed (≈95 MB, and the repository should not redistribute it).
`src.download_data` is the reproducible entry point: it downloads from UCI, verifies the file
against the published row count and column list, and records a SHA-256 in
`data/raw/PROVENANCE.json` so you can confirm you have the same file this analysis used:

```
sha256  32569a66f3842a82b0d8c4d63b263c5d98a76bde5d1f65c6c01bf457e541d3a9
rows    1,067,371
```

If your network blocks UCI, `python -m src.download_data --from-url <direct-csv-url>` accepts a
mirror and runs the same integrity checks.

---

## How it is built

```
data/raw/          Online Retail II (gitignored) + PROVENANCE.json
data/processed/    cleaned parquet, DuckDB file, analysis CSVs (gitignored)
sql/               01_build_model.sql + 10 business queries
src/               download, clean, warehouse, pipeline
src/analytics/     cohorts, rfm, replenishment, revenue
dashboard/         Streamlit app (app.py + views/)
tests/             52 pytest tests incl. independent recomputation
reports/           business recommendations, measured-vs-simulated, figures
docs/              data quality report, data dictionary
notebooks/         exploratory walkthrough
```

Run order: `download_data` → `clean` → `warehouse` → `analytics` → `pipeline` writes
`data/processed/pipeline_results.json`, which is the single source every report and dashboard
reads. No number is typed by hand anywhere.

---

## The analysis, and the decisions behind it

### 1. Data quality — the cleaning is the analysis

Full report: [`docs/DATA_QUALITY_REPORT.md`](docs/DATA_QUALITY_REPORT.md). The decisions that
change the answer:

- **34,335 exact duplicate rows** removed before anything else.
- **The file is not all sales.** 1,027,235 product lines sit alongside 3,789 shipping, 1,894
  admin/adjustment, 101 voucher and 17 test lines. Counting those as revenue inflates it and
  corrupts AOV. Each is classified by `StockCode`, not guessed.
- **Negative quantities are two different things.** 19,103 are genuine cancellations (`C`-prefixed
  invoices). A further 3,393 are inventory write-offs — *all* at zero price. The common shortcut
  "drop every negative quantity" discards both, contaminating the return rate by **15.08%**.
  Returns are netted; write-offs are excluded as non-demand.
- **22.76% of rows have no Customer ID.** They are kept for product-level revenue but excluded
  from every customer-level metric. The customer universe still covers **86.89%** of net revenue,
  which is stated wherever a customer metric is quoted.
- Net revenue is defined once — `quantity × price` on product lines, returns netted, shipping and
  admin excluded — and that definition is used by SQL, Python and tests alike.

### 2. SQL data model

`sql/01_build_model.sql` builds `dim_customer`, `fct_order` and `fct_order_line` in DuckDB.
Ten queries in `sql/queries/` each answer a stated business question — monthly revenue, customer
revenue, purchase frequency, AOV distribution, revenue per active customer, repeat purchase rate,
cohort retention, inter-purchase interval, product contribution, revenue concentration — using
CTEs, window functions and date logic. Line-by-line explanation in the learning material.

### 3. Cohorts and retention

Cohort = calendar month of a customer's **first observed** purchase. Retention at month *m* =
cohort customers active in month *m* ÷ **full original cohort size**. The denominator never
shrinks; this is deliberately not "share of last month's actives", which measures survival and
always looks better.

Two censoring effects are handled rather than hidden:

- **Right-censoring.** A cohort acquired two months before the data ends has no month-6 value.
  That cell is *unknown*, not zero — left blank and excluded from every average.
- **Left-censoring.** The file opens on 1 Dec 2009, so everyone buying that month is labelled
  "new" including customers acquired earlier. That cohort behaves measurably differently
  (35% month-1 retention vs 17–25% for later cohorts) and is excluded from pooled comparisons.

Pooled retention is non-monotonic: it troughs at **13.57%** around months 10–11 and rises to
**18.07%** at month 12. That is reported as an *observed pattern*, not an anniversary-reorder
effect — with ~24 months of data, a cohort reaching month 12 lands inside the next autumn peak,
so seasonality and re-ordering predict the identical bump and cannot be separated.

### 4. RFM segmentation

Eight rule-based segments on recency, frequency and monetary quintiles — High-Value Repeat,
High-Value Declining, At Risk, Frequent Low-Spend, New, Steady Mid-Value, Low-Value Occasional,
Dormant. Each carries a stated meaning and a recommended action.

**K-Means was tested and deliberately rejected as the operating segmentation.** A k-sweep (k=2..6)
found k=2 best by silhouette (0.4379) against 0.1041 for the rules. That is the expected
direction — silhouette rewards the geometric compactness K-Means optimises, while the rules
optimise actionability. Inspecting the clusters settles it: they separate almost entirely on the
monetary axis, which revenue deciles already capture, and they do **not** isolate the
"high value but gone quiet" group that drives the main recommendation. Clustering is kept in the
repository as a cross-check and is reported, not used. This is in `src/analytics/rfm.py`.

### 5. Replenishment intelligence

For each customer with ≥3 orders, the median gap between their own consecutive orders is their
personal cadence. A customer is flagged when days-since-last-order exceeds **1.5×** their own
median. This produces **668** opportunity customers and four cadence bands
(on schedule / slightly overdue / overdue / long overdue), plus a fifth band for the 43.8% of
customers with too few orders to have a cadence at all — those are a second-order problem, not a
replenishment problem, and the playbook says so.

This is explicitly **not** a churn prediction. It is an observed-pattern flag: "this customer is
late against their own history". No survival model is fitted and none is claimed.

### 6. Revenue decomposition

Revenue is decomposed as **Active Customers × Orders per Customer × Average Order Value**.
The identity is verified every month (max relative error **1.3e-16**, i.e. floating-point noise).

Attribution uses **LMDI** (Logarithmic Mean Divisia Index), which splits a multiplicative change
into additive factor contributions with **exactly zero residual** — confirmed at 0.0 across every
month-pair. A naive "hold two constant" attribution leaves an unexplained interaction term; LMDI
does not. Year-on-year, falling order frequency (−£221,645) overwhelms rising AOV (+£146,696),
which is the finding that drives the recommendations.

### 7. Scenario simulator

A page where you move sliders for frequency, AOV, reactivation and repeat rate and see
hypothetical incremental revenue. The baseline rates are measured from the data; the uplifts are
**your assumptions**, and the output is arithmetic on them. It is labelled hypothetical in the
UI, in the JSON and in `reports/MEASURED_VS_SIMULATED.md`. No intervention has been run and no
impact is claimed.

---

## Testing

```bash
python -m pytest -q     # 52 passed
```

Tests cover cleaning rules (line classification, cancellation vs write-off, dedupe), cohort
mechanics (denominator correctness, right-censoring producing NaN not 0, no future leakage), RFM
boundaries, replenishment cadence, and `test_independent_recompute.py` — which recomputes
headline metrics in plain pandas, independently of the DuckDB/SQL path, and asserts the two agree.
That is the guard against a metric being wrong in both the code and its own test.

---

## Limitations

Stated plainly, because the analysis is only as good as its caveats.

1. **This is a UK giftware retailer, not a B2B quick-commerce platform.** Many customers appear to
   be wholesalers, but the dataset does not confirm who is a business. It is used as a
   transferable proxy for retail cohort and replenishment analytics — the *methods* transfer, the
   *numbers* describe this retailer only.
2. **22.76% of rows have no Customer ID** and sit outside every customer metric (86.89% of net
   revenue is covered).
3. **~24 months of data** cannot separate an anniversary effect from annual seasonality.
4. **No causal claims.** Nothing here was A/B tested. Segments, cadence flags and the simulator
   are descriptive and prescriptive, never evidential.
5. **Left-censoring** means "first observed purchase" ≠ "first ever purchase" for the opening cohort.
6. **Product categories are absent** — the file has free-text descriptions, not a category tree, so
   category-level penetration is out of scope here. That question is answered in the companion
   project, [category-brand-growth-experimentation](https://github.com/madhvisingh265/category-brand-growth-experimentation).

---

## Data source and licence

Chen, D. (2012). *Online Retail II*. UCI Machine Learning Repository. DOI: 10.24432/C5CG6D.
<https://archive.ics.uci.edu/dataset/502/online+retail+ii>

Licensed **CC BY 4.0**. The dataset is not redistributed in this repository; `src/download_data.py`
fetches it from the official source. Code in this repository is MIT licensed.
