"""
End-to-end analytical pipeline.

    python -m src.pipeline

Stages
  1. clean      raw CSV -> cleaned parquet + data-quality report
  2. warehouse  parquet -> DuckDB model + run every business query
  3. analytics  cohorts, RFM, replenishment, revenue decomposition
  4. outputs    CSVs in data/processed/, findings in reports/

Every number written by this pipeline is computed from the dataset. The only
exception is the scenario simulator, whose outputs are explicitly labelled
hypothetical and are recorded in reports/MEASURED_VS_SIMULATED.md.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone

import pandas as pd

from src import clean as clean_mod
from src import config, warehouse
from src.analytics import cohorts, replenishment, revenue, rfm

OUT = config.DATA_PROCESSED


def _save(df: pd.DataFrame, name: str) -> None:
    path = OUT / f"{name}.csv"
    df.to_csv(path, index=False)
    print(f"[pipeline]   -> {path.name} ({len(df):,} rows)")


def main(skip_clean: bool = False) -> int:
    t0 = datetime.now(timezone.utc)
    OUT.mkdir(parents=True, exist_ok=True)
    config.REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    # ---------------- stage 1: clean ----------------
    if not skip_clean or not config.CLEAN_PARQUET.exists():
        print("\n=== STAGE 1: CLEAN ===")
        clean_mod.main()
    else:
        print("\n=== STAGE 1: CLEAN (skipped, parquet present) ===")

    # ---------------- stage 2: warehouse ----------------
    print("\n=== STAGE 2: WAREHOUSE ===")
    con = warehouse.connect()
    warehouse.build(con)
    print()
    warehouse.run_all(con)

    orders = con.execute(
        "SELECT invoice_id, customer_id, order_ts, order_month, order_value, units,"
        " distinct_products, country FROM fct_order"
    ).df()
    customers = con.execute("SELECT * FROM dim_customer").df()
    con.close()

    orders["order_ts"] = pd.to_datetime(orders["order_ts"])
    orders["order_month"] = pd.to_datetime(orders["order_month"])

    results: dict[str, object] = {"generated_utc": t0.isoformat(timespec="seconds")}

    # ---------------- stage 3a: cohorts ----------------
    print("\n=== STAGE 3a: COHORT ANALYSIS ===")
    cf = cohorts.build_cohort_frame(orders)
    _save(cf, "cohort_cells")
    _save(cohorts.retention_matrix(cf).reset_index(), "cohort_retention_matrix")
    _save(cohorts.retention_matrix(cf, "revenue_per_cohort_customer").reset_index(),
          "cohort_revenue_matrix")
    pooled = cohorts.pooled_retention_curve(cf)
    _save(pooled, "pooled_retention_curve")
    summary = cohorts.cohort_summary(cf)
    _save(summary, "cohort_summary")
    acq = cohorts.acquisition_by_month(cf)
    _save(acq, "acquisition_by_month")

    results["annual_repurchase_signal"] = cohorts.annual_repurchase_signal(pooled)
    print(f"[pipeline] annual repurchase signal: {results['annual_repurchase_signal']}")

    # Acquisition: first 12 observed months vs next 12
    acq_sorted = acq.sort_values("cohort_month").reset_index(drop=True)
    y1 = int(acq_sorted.iloc[0:12]["new_customers"].sum())
    y2 = int(acq_sorted.iloc[12:24]["new_customers"].sum())
    results["acquisition_year1"] = y1
    results["acquisition_year2"] = y2
    results["acquisition_change_pct"] = round(100 * (y2 - y1) / y1, 2)
    results["acquisition_year1_window"] = [
        str(acq_sorted.iloc[0]["cohort_month"])[:10], str(acq_sorted.iloc[11]["cohort_month"])[:10]]
    results["acquisition_year2_window"] = [
        str(acq_sorted.iloc[12]["cohort_month"])[:10], str(acq_sorted.iloc[min(23, len(acq_sorted)-1)]["cohort_month"])[:10]]
    print(f"[pipeline] acquisition y1={y1} y2={y2} change={results['acquisition_change_pct']}%")

    # ---------------- stage 3b: RFM ----------------
    print("\n=== STAGE 3b: RFM SEGMENTATION ===")
    scored = rfm.score_rfm(customers)
    _save(scored, "customer_rfm")
    profile = rfm.segment_profile(scored)
    _save(profile, "segment_profile")
    print(profile[["segment", "customers", "pct_of_customers", "pct_of_revenue"]].to_string(index=False))

    print("\n[pipeline] running clustering cross-check ...")
    cc = rfm.clustering_check(scored)
    results["clustering_check"] = cc
    print(f"[pipeline] best k={cc['best_k']} sil={cc['best_silhouette']} "
          f"vs rules {cc['rule_based_silhouette']}")

    results["frequency_value_coupling"] = cohorts.frequency_value_coupling(scored)
    fvc = results["frequency_value_coupling"]
    print(f"[pipeline] freq-vs-spend Spearman={fvc['spearman_orders_vs_net_revenue']}, "
          f"freq-vs-AOV Spearman={fvc['spearman_orders_vs_avg_order_value']}, "
          f"off-diagonal archetypes={fvc['combined_offdiagonal_pct']}%")

    # ---------------- stage 3c: replenishment ----------------
    print("\n=== STAGE 3c: REPLENISHMENT ===")
    cad = replenishment.customer_cadence(orders)
    _save(cad, "customer_cadence")
    bands = replenishment.cadence_band_summary(cad)
    _save(bands, "cadence_band_summary")
    opps = replenishment.replenishment_opportunities(cad)
    _save(opps, "replenishment_opportunities")
    _save(replenishment.intervention_playbook(), "intervention_playbook")
    print(bands[["cadence_band", "customers", "pct_of_customers", "pct_of_revenue"]].to_string(index=False))
    results["replenishment_opportunity_customers"] = int(len(opps))
    results["replenishment_median_gap_days_overall"] = round(
        float(cad.loc[cad["cadence_reliable"], "median_gap_days"].median()), 1)

    # ---------------- stage 3d: revenue decomposition ----------------
    print("\n=== STAGE 3d: REVENUE DECOMPOSITION ===")
    factors = revenue.monthly_factors(orders)
    _save(factors, "monthly_factors")

    ident = revenue.verify_identity(factors)
    _save(ident, "identity_check")
    results["identity_holds_all_months"] = bool(ident["identity_holds"].all())
    results["identity_max_rel_error"] = float(ident["rel_error"].max())
    print(f"[pipeline] revenue identity holds on all {len(ident)} months: "
          f"{results['identity_holds_all_months']} (max rel error {results['identity_max_rel_error']:.2e})")

    mom = revenue.lmdi_month_over_month(factors)
    _save(mom, "lmdi_month_over_month")
    yoy = revenue.lmdi_year_over_year(factors)
    _save(yoy, "lmdi_year_over_year")
    results["lmdi_max_abs_residual"] = float(
        pd.concat([mom["residual"], yoy["residual"]]).abs().max())
    print(f"[pipeline] LMDI max |residual| across all pairs: {results['lmdi_max_abs_residual']:.6f}")

    # Which factor dominates year-over-year, excluding the partial final month?
    yoy_full = yoy[~yoy["target_month"].str.startswith("2011-12")]
    results["yoy_dominant_driver_counts"] = yoy_full["dominant_driver"].value_counts().to_dict()
    results["yoy_total_contributions"] = {
        "active_customers": round(float(yoy_full["contrib_active_customers"].sum()), 2),
        "orders_per_customer": round(float(yoy_full["contrib_orders_per_customer"].sum()), 2),
        "avg_order_value": round(float(yoy_full["contrib_avg_order_value"].sum()), 2),
    }
    print(f"[pipeline] YoY dominant driver counts: {results['yoy_dominant_driver_counts']}")

    # ---------------- stage 3e: scenario baseline ----------------
    sim = revenue.ScenarioSimulator(factors, scored)
    results["scenario_baseline"] = {
        "window": f"{str(sim.factors_used.iloc[0]['month'])[:10]} to {str(sim.factors_used.iloc[-1]['month'])[:10]}",
        "excluded_partial_month": sim.dropped_partial_month,
        "revenue": round(sim.baseline_revenue, 2),
        "orders": int(sim.baseline_orders),
        "aov": round(sim.baseline_aov, 2),
        "avg_monthly_active_customers": round(sim.baseline_avg_monthly_active, 1),
    }
    results["scenario_example_5pct_frequency"] = sim.run(frequency_pct=5.0)
    print(f"[pipeline] scenario baseline: {results['scenario_baseline']}")

    # ---------------- headline metrics ----------------
    dq = json.loads((OUT / "dq_report.json").read_text())
    results["headline"] = {
        "raw_rows": dq["raw_rows"],
        "duplicates_removed": dq["exact_duplicate_rows_removed"],
        "gross_product_revenue": dq["gross_product_revenue"],
        "returns_value": dq["returns_value"],
        "net_product_revenue": dq["net_product_revenue"],
        "return_rate_pct": dq["return_rate_pct_of_gross"],
        "customers": dq["customer_universe_customers"],
        "orders": dq["customer_universe_orders"],
        "revenue_attributable_pct": dq["revenue_attributable_to_known_customers_pct"],
        "one_time_buyer_pct": round(100 * float((scored["orders"] == 1).mean()), 2),
        "repeat_customer_pct": round(100 * float((scored["orders"] > 1).mean()), 2),
        "top_decile_revenue_share_pct": None,  # filled below
        "median_order_value": round(float(orders["order_value"].median()), 2),
        "mean_order_value": round(float(orders["order_value"].mean()), 2),
    }
    conc = pd.read_csv(OUT / "query_results" / "10_revenue_concentration.csv")
    results["headline"]["top_decile_revenue_share_pct"] = float(conc.iloc[0]["pct_of_revenue"])

    (OUT / "pipeline_results.json").write_text(json.dumps(results, indent=2, default=str))
    print(f"\n[pipeline] wrote {OUT / 'pipeline_results.json'}")

    dt = (datetime.now(timezone.utc) - t0).total_seconds()
    print(f"\n=== PIPELINE COMPLETE in {dt:.1f}s ===")
    return 0


if __name__ == "__main__":
    sys.exit(main(skip_clean="--skip-clean" in sys.argv))
