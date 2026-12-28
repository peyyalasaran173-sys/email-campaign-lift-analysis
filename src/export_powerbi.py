"""Export the tables the Power BI report imports, to powerbi/data/.

Run:  python src/export_powerbi.py    (after build_database.py and analysis.py)

Nothing is recalculated here. Customer rows come from the database and every
statistic (intervals, p-values, decisions) is copied from the stats_ CSVs. This
file only renames, labels and sorts them.

fact_customers holds all 1,000,000 rows (64,000 Real and 936,000 Simulated),
labelled by data_source. Every results_ table comes from the real rows only.
"""

import shutil
import tempfile
from pathlib import Path

import pandas as pd

from analysis import CONTROL, DB_PATH, DIMENSIONS, EMAIL_ARMS, OUT_DIR, ROOT, query

POWERBI_DIR = ROOT / "powerbi" / "data"

ARMS = [*EMAIL_ARMS, CONTROL]  # display order
SOURCES = ["Real", "Simulated"]  # display order
RECENCY_BANDS = ["1-3", "4-6", "7-9", "10-12"]
DIMENSION_LABELS = {
    "recency_band": "Months since purchase", "history_segment": "Past-year spend",
    "channel": "Past channel", "zip_code": "Area",
    "newbie": "New or established", "prior_category": "Past category",
}
NEWBIE_LABELS = {0: "Established customer", 1: "New customer"}


def read_stats(name, stats_dir):
    path = Path(stats_dir) / f"{name}.csv"
    if not path.exists():
        raise SystemExit(f"{path} not found. Run: python src/analysis.py")
    return pd.read_csv(path)


def history_label(value):
    """'2) $100 - $200' becomes '$100 - $200'; the number is kept for sorting."""
    return value.split(") ", 1)[1]


def dim_arm():
    return pd.DataFrame({
        "arm": ARMS,
        "arm_sort": range(1, len(ARMS) + 1),
        "is_email": [int(arm != CONTROL) for arm in ARMS],
    })


def dim_source():
    return pd.DataFrame({"data_source": SOURCES,
                         "source_sort": range(1, len(SOURCES) + 1)})


def fact_customers(db_path):
    """All customers, real and simulated, from the customers_all view."""
    # Query a local temporary copy: reading a million rows from a mounted
    # Windows drive is slow.
    with tempfile.TemporaryDirectory() as folder:
        local = Path(folder) / "campaign.db"
        if Path(db_path).exists():  # if not, query() explains how to build it
            shutil.copyfile(db_path, local)
        customers = query(
            "SELECT customer_id, arm, recency, recency_band, history_segment, history, "
            "channel, zip_code, newbie, prior_category, visit, conversion, spend, "
            "data_source FROM customers_all ORDER BY customer_id", local)
    customers["recency_band_sort"] = customers.recency_band.map(RECENCY_BANDS.index) + 1
    customers["history_segment_sort"] = customers.history_segment.str.split(")").str[0].astype(int)
    customers["history_segment"] = customers.history_segment.map(history_label)
    customers["newbie"] = customers.newbie.map(NEWBIE_LABELS)
    customers["data_source"] = customers.pop("data_source")  # last column
    return customers.rename(columns={"newbie": "customer_type"})


def results_primary(stats_dir):
    table = read_stats("stats_primary", stats_dir)
    return table[["arm", "n", "control_n", "mean_spend", "control_mean_spend", "spend_lift",
                  "spend_lift_rel_pct", "ci_low", "ci_high", "p_value", "p_holm",
                  "boot_ci_low", "boot_ci_high"]]


def results_secondary(stats_dir):
    """Visit and purchase rate lifts of each email against No E-Mail."""
    table = read_stats("stats_secondary", stats_dir)
    table = table[table.comparison.str.endswith(f" vs {CONTROL}")].copy()
    table["arm"] = table.comparison.str.split(" vs ").str[0]
    table["metric_label"] = table.metric.map({"visit_rate": "Visit rate",
                                              "conversion_rate": "Purchase rate"})
    table["metric_sort"] = table.metric.map({"visit_rate": 1, "conversion_rate": 2})
    table = table.rename(columns={"difference": "lift_pp", "ci_low": "ci_low_pp",
                                  "ci_high": "ci_high_pp", "rate_or_mean_a": "email_rate_pct",
                                  "rate_or_mean_b": "control_rate_pct"})
    return table[["arm", "metric_label", "metric_sort", "email_rate_pct", "control_rate_pct",
                  "lift_pp", "relative_pct", "ci_low_pp", "ci_high_pp", "p_value"]]


def results_head_to_head(stats_dir):
    """Mens E-Mail minus Womens E-Mail. Rates in percentage points, spend in dollars."""
    table = read_stats("stats_secondary", stats_dir)
    table = table[table.comparison == " vs ".join(EMAIL_ARMS)]
    return table[["comparison", "metric", "unit", "difference", "ci_low", "ci_high", "p_value"]]


def results_segments(stats_dir):
    table = read_stats("stats_segments", stats_dir)
    table["dimension_label"] = table.dimension.map(DIMENSION_LABELS)
    table["dimension_sort"] = table.dimension.map(DIMENSIONS.index) + 1
    # stats_segments is already in display order, so number the levels as they appear.
    levels = list(dict.fromkeys(zip(table.dimension, table.segment_value)))
    table["segment_sort"] = [levels.index(key) + 1
                             for key in zip(table.dimension, table.segment_value)]
    table["segment_label"] = [history_label(v) if d == "history_segment" else v
                              for d, v in zip(table.dimension, table.segment_value)]
    return table[["analysis_type", "dimension_label", "dimension_sort", "segment_label",
                  "segment_sort", "arm", "n", "control_n", "spend_lift", "ci_low", "ci_high",
                  "conversion_lift_pp", "visit_lift_pp"]]


def results_interactions(stats_dir):
    table = read_stats("stats_interactions", stats_dir)
    table["dimension_label"] = table.dimension.map(DIMENSION_LABELS)
    table["dimension_sort"] = table.dimension.map(DIMENSIONS.index) + 1
    table["differs_after_correction"] = table.differs_after_bh.map({True: "Yes", False: "No"})
    return table[["analysis_type", "dimension_label", "dimension_sort", "arm", "levels",
                  "p_value", "p_bh", "differs_after_correction"]]


def results_scenarios(stats_dir):
    """The recommendation at each ASSUMED margin and cost on the analysis grid."""
    table = read_stats("stats_recommendations", stats_dir)
    mens, womens = EMAIL_ARMS
    table["decisions"] = "M: " + table[mens] + " | W: " + table[womens]
    table["margin_pct"] = (table.margin * 100).round().astype(int)
    table["is_base_case"] = table.is_base_case.astype(int)
    table = table.rename(columns={mens: "mens_decision", womens: "womens_decision"})
    return table[["scenario_basis", "margin_pct", "cost_per_email", "is_base_case",
                  "mens_decision", "womens_decision", "decisions", "recommendation"]]


def build_tables(db_path=DB_PATH, stats_dir=OUT_DIR):
    """All export tables, keyed by file name."""
    return {
        "dim_arm": dim_arm(),
        "dim_source": dim_source(),
        "fact_customers": fact_customers(db_path),
        "results_primary": results_primary(stats_dir),
        "results_secondary": results_secondary(stats_dir),
        "results_head_to_head": results_head_to_head(stats_dir),
        "results_segments": results_segments(stats_dir),
        "results_interactions": results_interactions(stats_dir),
        "results_scenarios": results_scenarios(stats_dir),
    }


def export(out_dir=POWERBI_DIR, db_path=DB_PATH, stats_dir=OUT_DIR):
    tables = build_tables(db_path, stats_dir)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, table in tables.items():
        if table.empty or table.isna().any().any():
            raise SystemExit(f"Export stopped: {name} is empty or has blank values.")
        table.to_csv(out_dir / f"{name}.csv", index=False, encoding="utf-8")
    return tables


def main():
    tables = export()
    print(f"Wrote {len(tables)} CSV files to {POWERBI_DIR}: "
          + ", ".join(f"{name} ({len(table):,})" for name, table in tables.items()))


if __name__ == "__main__":
    main()
