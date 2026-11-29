# Business Recommendations — Retail Cohort Revenue & Replenishment

Audience: a commercial owner deciding where the next pound of effort goes.
Every figure is computed from the dataset (see [MEASURED_VS_SIMULATED.md](MEASURED_VS_SIMULATED.md)).
No intervention described here has been tested; these are prioritised hypotheses with defined
measurement, not proven outcomes.

---

## The one-paragraph version

Revenue is not an acquisition problem to be fixed with reach — it is a **frequency and
concentration** problem. 63.28% of net revenue sits in the top customer decile, 72.35% of
customers already buy more than once, and the year-on-year decomposition is unambiguous: falling
order frequency cost **−£221,645** while rising average order value added back only **+£146,696**.
Meanwhile 398 customers who historically spent heavily have gone quiet for a median of **368 days**,
carrying 7.71% of revenue. The highest-return work is therefore **recovering and re-timing known
customers**, not discounting and not broad acquisition.

---

## 1. Which cohorts contribute the most revenue?

The earliest cohorts dominate. The December 2009 opening cohort and the 2010 cohorts carry the
revenue base, which is expected — they have had the longest time to accumulate orders — but the
important part is that they are *still* transacting. Later cohorts are both smaller and thinner:
new customers fell from **4,239** in the first twelve observed months to **1,585** in the next
(**−62.61%**).

**Implication.** The business is living off a maturing base. That is survivable while retention
holds, and dangerous the moment it does not.

> Caveat: the opening (Dec 2009) cohort is left-censored — it contains customers acquired before
> the file begins, and shows 35% month-1 retention against 17–25% for genuinely new cohorts. It is
> excluded from pooled comparisons.

## 2. Which cohorts have weakening retention?

Pooled retention settles into a **13–19%** band after the first month, troughs at **13.57%** around
months 10–11, then rises to **18.07%** at month 12. Later-2011 cohorts are additionally
right-censored and must not be read as "collapsing" — their later cells are *unknown*, not zero.

**Implication.** The decay is not catastrophic; it is a slow thinning. The month 10–11 trough is
the natural intervention window — it is the point of maximum observed disengagement before the
month-12 recovery, whatever causes that recovery.

## 3. Which customers have declining purchase frequency?

Two measurements agree.

- **Segment view.** 398 **High-Value Declining** customers (6.80% of customers, **7.71% of
  revenue**) have a median recency of **368.5 days** against a median tenure of 271.5 days. They
  bought heavily, then stopped.
- **Cadence view.** **668** customers are overdue against *their own* median inter-purchase
  interval by more than 1.5×. A further 716 are "long overdue" (>3×), carrying **17.14%** of revenue.

**Implication.** Lateness is measurable per customer without any predictive model. Timing can be
personalised today.

## 4. Which segments have the highest growth potential?

Ranked by revenue at stake against cost to address:

| Rank | Segment | Customers | % of revenue | Why it ranks here |
|---|---|---|---|---|
| 1 | **High-Value Declining** | 398 | 7.71% | Highest revenue per head of any recoverable group; already proven to buy |
| 2 | **At Risk** | 469 | 1.91% | Recency slipping but still reachable — cheap now, expensive later |
| 3 | **High-Value Repeat** | 1,695 | **78.76%** | Not "growth" but **protection**: the entire base depends on it |
| 4 | **New Customer** | 363 | 0.99% | The second-order push; converts acquisition spend already incurred |
| 5 | **Steady Mid-Value** | 722 | 5.58% | Selective cross-sell into categories they have never bought |
| 6 | **Frequent Low-Spend** | 46 | 0.12% | Genuine basket-building target, but tiny — do not over-invest |
| 7 | **Dormant** | 881 | 1.63% | Lowest expected return per contact; low-cost automation only |

## 5. Where should the business prioritise interventions?

**First — protect the 78.76%.** 1,695 High-Value Repeat customers carry nearly four-fifths of
revenue. Nothing else matters if this group slips. Service-level protection and account care, and
specifically **no discounting** — they already buy at full rate, so a discount is pure margin
giveaway.

**Second — run a recovery programme on the 398.** Named, personal follow-up referencing their own
previous order mix. This is the single highest-value action available.

**Third — re-time, do not discount, the 668 overdue customers.** The cadence bands give the timing;
a reorder reminder at the right moment costs nothing and does not erode price.

**Fourth — fix the second order.** 27.65% of customers never ordered twice, and 43.8% have too few
orders to even have a cadence. For them the problem is not replenishment, it is getting to order
two at all.

**What *not* to do:** a broad AOV/basket-size push. Spearman(orders, revenue) = **0.857** while
Spearman(orders, AOV) = **0.209**. In this base, value comes from *how often* customers buy, not
how large each order is. Only 46 customers (0.79%) are genuinely frequent-but-small. Basket-size
work is a segment tactic, not a base strategy.

## 6. What action should be taken for each segment?

| Segment | Action | Explicitly avoid |
|---|---|---|
| High-Value Repeat | Account care, early access, service protection | Any discount |
| High-Value Declining | Named follow-up citing their own previous basket | Generic "we miss you" blast |
| At Risk | Reorder reminder timed to their own interval | Waiting until they are dormant |
| Frequent Low-Spend | Basket-threshold incentive, complementary recommendations | Frequency messaging — they already order often |
| New Customer | Second-order nudge inside the cohort's median days-to-second window | Treating them as lapsed too early |
| Steady Mid-Value | Cross-sell where they have never purchased | Heavy-touch account management |
| Low-Value Occasional | Automated lifecycle messaging only | Manual effort |
| Dormant | Low-cost broad reactivation, tested against a holdout | High-touch programmes |

## 7. Which KPIs should be monitored after an intervention?

Per cadence band, with the measurement already defined in `intervention_playbook.csv`:

| Intervention | Primary KPI | Guardrail |
|---|---|---|
| Reorder reminder (slightly overdue) | Reorder rate within 14 days of prompt | Unsubscribe / complaint rate |
| Targeted reorder + basket build (overdue) | Reactivation rate; incremental orders **vs a holdout** | AOV must not fall |
| Re-engagement offer (long overdue) | Reactivation rate | **Margin after incentive**, not revenue |
| Second-order nudge (new) | Second-order rate within 90 days | Return rate |
| Cross-sell (steady mid-value) | Orders per active customer; AOV | Return rate |
| Account care (high-value repeat) | Retention of the segment; revenue per active customer | — |

**Every one of these requires a holdout.** Without a control group, a reactivation rate is just the
rate at which those customers would have come back anyway — and the month-12 retention bump in
this very dataset shows how easily seasonality imitates a successful campaign.

---

## 8. What this analysis cannot tell you

- **Why** acquisition fell 62.61% — no marketing spend, channel or pricing data exists in the file.
- Whether any recommendation works. None has been tested.
- Whether the month-12 retention rise is an anniversary effect or autumn seasonality — ~24 months
  of data cannot separate them.
- Anything about the 22.76% of rows with no Customer ID beyond their product-level revenue.
- Category-level opportunity: this dataset has free-text descriptions, not a category tree. That
  question is answered in the companion project,
  [category-brand-growth-experimentation](https://github.com/madhvisingh265/category-brand-growth-experimentation).
