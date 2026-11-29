# Measured vs Simulated — Project 1

A deliberate, auditable separation between numbers computed from the dataset and numbers produced
by arithmetic on assumptions. Anything in the second table is **not** evidence of business impact.

---

## 1. Measured from the dataset

Every figure below is computed by `src/pipeline.py` from the 1,067,371-row Online Retail II file
and written to `data/processed/pipeline_results.json`. They are reproducible by re-running the
pipeline.

| Metric | Value | Source |
|---|---|---|
| Raw rows | 1,067,371 | `dq_report.json` |
| Exact duplicate rows removed | 34,335 | `dq_report.json` |
| Gross product revenue | £19,643,861.64 | `dq_report.json` |
| Returns value | £716,462.57 | `dq_report.json` |
| Net product revenue | £18,927,399.07 | `dq_report.json` |
| Return rate (% of gross) | 3.65% | `dq_report.json` |
| Rows with no Customer ID | 235,151 (22.76%) | `dq_report.json` |
| Net revenue attributable to known customers | 86.89% | `dq_report.json` |
| Customers in customer universe | 5,852 | `dq_report.json` |
| Orders in customer universe | 36,594 | `dq_report.json` |
| Repeat customers | 72.35% | `pipeline_results.json` |
| One-time buyers | 27.65% | `pipeline_results.json` |
| Top revenue decile share | 63.28% | `10_revenue_concentration.sql` |
| Median / mean order value | £302.55 / £466.43 | `pipeline_results.json` |
| New customers, first 12 observed months | 4,239 | `acquisition_by_month.csv` |
| New customers, next 12 months | 1,585 (−62.61%) | `acquisition_by_month.csv` |
| Pooled retention trough (months 10–11) | 13.57% | `pooled_retention_curve.csv` |
| Pooled retention at month 12 | 18.07% | `pooled_retention_curve.csv` |
| Revenue identity max relative error | 1.32e-16 | `identity_check.csv` |
| LMDI max absolute residual | 0.0 | `lmdi_*.csv` |
| YoY contribution — orders per customer | −£221,644.85 | `lmdi_year_over_year.csv` |
| YoY contribution — average order value | +£146,696.23 | `lmdi_year_over_year.csv` |
| YoY contribution — active customers | −£31,406.92 | `lmdi_year_over_year.csv` |
| Spearman(orders, net revenue) | 0.8573 | `pipeline_results.json` |
| Spearman(orders, AOV) | 0.2086 | `pipeline_results.json` |
| Customers overdue vs own cadence | 668 | `replenishment_opportunities.csv` |
| High-Value Repeat segment | 1,695 customers → 78.76% of revenue | `segment_profile.csv` |
| High-Value Declining segment | 398 customers → 7.71% of revenue | `segment_profile.csv` |
| K-Means best silhouette (k=2) | 0.4379 | `pipeline_results.json` |
| Rule-based segmentation silhouette | 0.1041 | `pipeline_results.json` |

---

## 2. Simulated — assumptions, not evidence

| Output | What it actually is |
|---|---|
| Scenario simulator incremental revenue | Baseline rates measured from the 12-month window 2010-12 to 2011-11 (revenue £8,224,999.56, 17,626 orders, AOV £466.64, 1,034.1 average monthly active customers), multiplied by **uplift percentages the user types in**. |
| "+5% frequency = £411,249.98" example | 881 additional orders × £466.64 baseline AOV. Arithmetic on an assumed 5%, not a forecast and not an observed result. |
| Recommended interventions in the playbook | Judgement informed by the measured segments. No intervention has been executed or tested. |

**The partial final month (December 2011) is excluded** from the simulator baseline — the data
stops on 9 December, so including it would understate monthly rates.

---

## 3. Observed but not causally attributed

| Pattern | Why it is not a conclusion |
|---|---|
| Retention rises from 13.57% to 18.07% at month 12 | With ~24 months of data, cohorts acquired in the autumn peak reach month 12 inside the *next* autumn peak. An anniversary-reorder effect and ordinary seasonality predict the same bump and cannot be separated here. Reported as a pattern worth testing, not as a finding. |
| Acquisition fell 62.61% year-on-year | Measured. The *cause* is not in the data — no marketing spend, channel or pricing history is present. |
| Returns at 3.65% of gross | Measured. Whether that is good or bad requires a sector benchmark the dataset does not contain. |

---

## 4. Nothing in this project is

- an A/B test result,
- a churn prediction or survival model,
- a forecast,
- a measured campaign outcome,
- evidence that any recommendation works.
