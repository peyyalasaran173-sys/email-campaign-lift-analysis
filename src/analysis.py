"""Statistics for the email campaign test.

Run:  python src/analysis.py        (after python src/build_database.py)

SQL computes the metrics (counts, rates, means, variances) in the database
views. This file reads those views and adds the statistics: tests, confidence
intervals, profit scenarios, sample sizes and the recommendation. Customer rows
are read only for the bootstrap, which needs them.

Every output is a CSV in data/processed/ whose name starts with stats_, so the
SQL exports are never overwritten. The method is fixed in docs/04_analysis_plan.md.
"""

import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from scipy.optimize import brentq

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / "data" / "processed" / "campaign.db"
OUT_DIR = ROOT / "data" / "processed"

CONTROL = "No E-Mail"
EMAIL_ARMS = ["Mens E-Mail", "Womens E-Mail"]

ALPHA = 0.05
SRM_ALPHA = 0.001
SMD_LIMIT = 0.1
N_BOOTSTRAP = 10_000
SEED = 42

# ASSUMPTIONS, not data: the dataset has no margin and no email cost.
BASE_MARGIN = 0.40
BASE_COST = 0.10
MARGINS = [0.20, 0.30, 0.40, 0.50, 0.60]
COSTS = [0.01, 0.05, 0.10, 0.25, 0.50]

# Planning values for the next test (80% power, two-sided alpha 0.05).
Z_ALPHA = 1.96
Z_BETA = 0.84
CONVERSION_LIFTS_PP = [0.1, 0.2, 0.3, 0.5, 1.0]
SPEND_LIFTS = [0.10, 0.25, 0.50, 0.75, 1.00]

DIMENSIONS = ["recency_band", "history_segment", "channel", "zip_code",
              "newbie", "prior_category"]


def query(sql, db_path=DB_PATH):
    """Run one SQL query against the project database and return a table."""
    if not Path(db_path).exists():
        raise SystemExit("Database not found. Run: python src/build_database.py")
    connection = sqlite3.connect(db_path)
    try:
        return pd.read_sql_query(sql, connection)
    finally:
        connection.close()


def arm_summaries():
    """One row per arm from the SQL view v_campaign_results, indexed by arm."""
    return query("SELECT * FROM v_campaign_results").set_index("arm")


# ---------------------------------------------------------------- checks

def validity_checks():
    """Was the test fair? Sample ratio, covariate balance and data quality."""
    srm_p = query("SELECT srm_p_value FROM v_arm_sizes LIMIT 1").iloc[0, 0]
    max_smd = query("SELECT MAX(ABS(smd)) AS v FROM v_covariate_balance").iloc[0, 0]
    failed = query("SELECT COUNT(*) AS v FROM v_data_quality WHERE status = 'FAIL'").iloc[0, 0]
    return pd.DataFrame([
        {"check": "Sample ratio mismatch (p-value)", "observed": srm_p,
         "rule": f"pass if p >= {SRM_ALPHA}", "passed": bool(srm_p >= SRM_ALPHA)},
        {"check": "Largest absolute standardized mean difference", "observed": max_smd,
         "rule": f"pass if <= {SMD_LIMIT}", "passed": bool(max_smd <= SMD_LIMIT)},
        {"check": "Failed data quality rules", "observed": float(failed),
         "rule": "pass if 0", "passed": bool(failed == 0)},
    ])


# ---------------------------------------------------------------- tests

def welch(mean_a, var_a, n_a, mean_b, var_b, n_b):
    """Difference in means (a - b) with Welch's 95% CI and two-sided p-value.

    Works from summaries (mean, sample variance, count), which SQL provides.
    """
    part_a, part_b = var_a / n_a, var_b / n_b
    difference = mean_a - mean_b
    se = np.sqrt(part_a + part_b)
    df = (part_a + part_b) ** 2 / (part_a ** 2 / (n_a - 1) + part_b ** 2 / (n_b - 1))
    half_width = stats.t.ppf(1 - ALPHA / 2, df) * se
    return {"difference": difference, "se": se, "df": df,
            "ci_low": difference - half_width, "ci_high": difference + half_width,
            "p_value": 2 * stats.t.sf(abs(difference / se), df)}


def two_proportion(successes_a, n_a, successes_b, n_b):
    """Difference in rates (a - b): pooled z-test p-value, unpooled 95% CI."""
    rate_a, rate_b = successes_a / n_a, successes_b / n_b
    difference = rate_a - rate_b
    pooled = (successes_a + successes_b) / (n_a + n_b)
    se_pooled = np.sqrt(pooled * (1 - pooled) * (1 / n_a + 1 / n_b))
    se = np.sqrt(rate_a * (1 - rate_a) / n_a + rate_b * (1 - rate_b) / n_b)
    half_width = stats.norm.ppf(1 - ALPHA / 2) * se
    return {"difference": difference, "se": se,
            "ci_low": difference - half_width, "ci_high": difference + half_width,
            "p_value": 2 * stats.norm.sf(abs(difference / se_pooled))}


def holm(p_values):
    """Holm-adjusted p-values: multiply the smallest by m, the next by m-1, ..."""
    p = np.asarray(p_values, dtype=float)
    order = np.argsort(p)
    stepped = p[order] * (len(p) - np.arange(len(p)))
    adjusted = np.empty(len(p))
    adjusted[order] = np.minimum(np.maximum.accumulate(stepped), 1)
    return adjusted


def benjamini_hochberg(p_values):
    """Benjamini-Hochberg adjusted p-values (controls the false discovery rate)."""
    p = np.asarray(p_values, dtype=float)
    order = np.argsort(p)
    scaled = p[order] * len(p) / np.arange(1, len(p) + 1)
    adjusted = np.empty(len(p))
    adjusted[order] = np.minimum(np.minimum.accumulate(scaled[::-1])[::-1], 1)
    return adjusted


def bootstrap_means(values, n_resamples, rng):
    """Means of n_resamples resamples (with replacement) of one arm's spend.

    Resampling n customers is the same as drawing how often each distinct spend
    value appears, which is one multinomial draw. This is exact and much faster
    than resampling row by row.
    """
    unique, counts = np.unique(np.asarray(values, dtype=float), return_counts=True)
    n = counts.sum()
    draws = rng.multinomial(n, counts / n, size=n_resamples)
    return draws @ unique / n


def bootstrap_lift_cis(spend_by_arm, n_resamples=N_BOOTSTRAP, seed=SEED):
    """Percentile 95% CI of (email mean - control mean) for each email arm."""
    rng = np.random.default_rng(seed)
    control = bootstrap_means(spend_by_arm[CONTROL], n_resamples, rng)
    result = {}
    for arm in EMAIL_ARMS:
        lifts = bootstrap_means(spend_by_arm[arm], n_resamples, rng) - control
        low, high = np.percentile(lifts, [100 * ALPHA / 2, 100 * (1 - ALPHA / 2)])
        result[arm] = (float(low), float(high))
    return result


def spend_welch(arms, arm_a, arm_b):
    """Welch comparison of mean spend between two arms of the summary table."""
    a, b = arms.loc[arm_a], arms.loc[arm_b]
    return welch(a.mean_spend, a.spend_variance, a.n, b.mean_spend, b.spend_variance, b.n)


def primary_tests():
    """PRIMARY: incremental spend per customer, each email against No E-Mail."""
    arms = arm_summaries()
    customers = query("SELECT arm, spend FROM customers ORDER BY customer_id")
    boot = bootstrap_lift_cis({arm: group.spend.to_numpy()
                               for arm, group in customers.groupby("arm")})
    rows = []
    for arm in EMAIL_ARMS:
        test = spend_welch(arms, arm, CONTROL)
        rows.append({
            "arm": arm, "n": int(arms.n[arm]), "control_n": int(arms.n[CONTROL]),
            "mean_spend": arms.mean_spend[arm], "control_mean_spend": arms.mean_spend[CONTROL],
            "spend_lift": test["difference"],
            "spend_lift_rel_pct": 100 * test["difference"] / arms.mean_spend[CONTROL],
            "se": test["se"], "ci_low": test["ci_low"], "ci_high": test["ci_high"],
            "p_value": test["p_value"],
            "boot_ci_low": boot[arm][0], "boot_ci_high": boot[arm][1],
        })
    table = pd.DataFrame(rows)
    table["p_holm"] = holm(table.p_value)
    return table


def secondary_tests():
    """SECONDARY (unadjusted p-values): visit and purchase rates, and Mens vs Womens.

    Rate differences are in percentage points; spend differences are in dollars.
    """
    arms = arm_summaries()
    comparisons = [(arm, CONTROL) for arm in EMAIL_ARMS] + [tuple(EMAIL_ARMS)]
    rows = []
    for a, b in comparisons:
        for metric, column in [("conversion_rate", "buyers"), ("visit_rate", "visitors")]:
            test = two_proportion(arms.loc[a, column], arms.n[a], arms.loc[b, column], arms.n[b])
            rows.append({
                "comparison": f"{a} vs {b}", "metric": metric, "unit": "percentage points",
                "rate_or_mean_a": 100 * arms.loc[a, metric], "rate_or_mean_b": 100 * arms.loc[b, metric],
                "difference": 100 * test["difference"],
                "relative_pct": 100 * test["difference"] / arms.loc[b, metric],
                "ci_low": 100 * test["ci_low"], "ci_high": 100 * test["ci_high"],
                "p_value": test["p_value"],
            })
    a, b = EMAIL_ARMS
    test = spend_welch(arms, a, b)
    rows.append({
        "comparison": f"{a} vs {b}", "metric": "mean_spend", "unit": "dollars",
        "rate_or_mean_a": arms.mean_spend[a], "rate_or_mean_b": arms.mean_spend[b],
        "difference": test["difference"],
        "relative_pct": 100 * test["difference"] / arms.mean_spend[b],
        "ci_low": test["ci_low"], "ci_high": test["ci_high"], "p_value": test["p_value"],
    })
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- segments

def segment_lifts():
    """EXPLORATORY: spend lift with a Welch 95% CI in every segment level."""
    segments = query("SELECT * FROM v_segment_results")
    segments["sort_order"] = segments.dimension.map(DIMENSIONS.index)
    segments = segments.sort_values(["sort_order", "sort_key", "segment_value"], kind="stable")
    control = segments[segments.arm == CONTROL].set_index(["dimension", "segment_value"])
    rows = []
    for row in segments[segments.arm != CONTROL].itertuples():
        base = control.loc[(row.dimension, row.segment_value)]
        test = welch(row.mean_spend, row.spend_variance, row.n,
                     base.mean_spend, base.spend_variance, base.n)
        rows.append({
            "analysis_type": "Exploratory", "dimension": row.dimension,
            "segment_value": row.segment_value, "arm": row.arm,
            "n": row.n, "control_n": int(base.n),
            "spend_lift": test["difference"], "se": test["se"],
            "ci_low": test["ci_low"], "ci_high": test["ci_high"],
            "conversion_lift_pp": row.conversion_lift_pp, "visit_lift_pp": row.visit_lift_pp,
        })
    return pd.DataFrame(rows)


def interaction_test(lifts, standard_errors):
    """Do the lifts differ across the levels of one segment variable?

    Each level is compared with the precision-weighted average lift
    (weight = 1 / SE squared). Q follows chi-square with levels - 1 degrees of
    freedom if the true lift is the same everywhere.
    """
    lifts = np.asarray(lifts, dtype=float)
    weights = 1 / np.asarray(standard_errors, dtype=float) ** 2
    average = np.sum(weights * lifts) / np.sum(weights)
    q = np.sum(weights * (lifts - average) ** 2)
    df = len(lifts) - 1
    return q, df, stats.chi2.sf(q, df)


def interaction_tests(segments=None):
    """The 12 treatment x segment tests with Benjamini-Hochberg correction."""
    segments = segment_lifts() if segments is None else segments
    rows = []
    for dimension in DIMENSIONS:
        for arm in EMAIL_ARMS:
            part = segments[(segments.dimension == dimension) & (segments.arm == arm)]
            q, df, p = interaction_test(part.spend_lift, part.se)
            rows.append({"analysis_type": "Exploratory", "dimension": dimension, "arm": arm,
                         "levels": len(part), "q_statistic": q, "df": df, "p_value": p})
    table = pd.DataFrame(rows)
    table["p_bh"] = benjamini_hochberg(table.p_value)
    table["differs_after_bh"] = table.p_bh < ALPHA
    return table


# ---------------------------------------------------------------- profit

def profit_figures(lift, ci_low, ci_high, margin, cost):
    """Profit and break-even for one email, carrying the spend CI through.

    margin and cost are ASSUMPTIONS. NaN means "no margin can break even";
    infinity means the upper end of the break-even margin has no limit.
    """
    def margin_needed(spend):
        return cost / spend if spend > 0 else None

    at_estimate, at_high, at_low = margin_needed(lift), margin_needed(ci_high), margin_needed(ci_low)
    threshold = cost / margin
    if ci_low > threshold:
        verdict = "Pays back across the interval"
    elif ci_high < threshold:
        verdict = "Loses across the interval"
    else:
        verdict = "Uncertain: interval includes break-even"
    return {
        "profit_per_email": margin * lift - cost,
        "profit_ci_low": margin * ci_low - cost,
        "profit_ci_high": margin * ci_high - cost,
        "breakeven_cost": margin * lift,
        "breakeven_cost_ci_low": margin * ci_low,
        "breakeven_cost_ci_high": margin * ci_high,
        # More lift needs less margin, so the high lift gives the low bound.
        "breakeven_margin": np.nan if at_estimate is None else at_estimate,
        "breakeven_margin_ci_low": np.nan if at_high is None else at_high,
        "breakeven_margin_ci_high": (np.nan if at_high is None
                                     else np.inf if at_low is None else at_low),
        "breakeven_incremental_spend": threshold,
        "verdict": verdict,
    }


def decide(lift, p_holm, profit, profit_ci_low):
    """The decision rule from the analysis plan, for one email."""
    if profit <= 0:
        return "Do not send"
    if lift > 0 and p_holm < ALPHA and profit_ci_low > 0:
        return "Send"
    return "Test again"


def overall_recommendation(decisions, profits, mens_womens_ci):
    """Combine the two per-email decisions into one sentence.

    decisions and profits are dictionaries keyed by email arm; mens_womens_ci is
    the (low, high) 95% CI of Mens spend minus Womens spend.
    """
    send = [arm for arm in decisions if decisions[arm] == "Send"]
    if len(send) == 2:
        best = max(send, key=lambda arm: profits[arm])
        text = f"Both qualify; prefer {best} (higher estimated profit)"
        if mens_womens_ci[0] <= 0 <= mens_womens_ci[1]:
            text += ", but the data does not clearly separate them"
        return text
    if len(send) == 1:
        return f"Send {send[0]}"
    again = [arm for arm in decisions if decisions[arm] == "Test again"]
    if again:
        return "No email qualifies for Send; test again: " + " and ".join(again)
    return "Do not send either email"


def profit_scenarios(primary=None):
    """Profit, break-even and decision for each email across the assumption grid."""
    primary = primary_tests() if primary is None else primary
    rows = []
    for test in primary.itertuples():
        for margin in MARGINS:
            for cost in COSTS:
                figures = profit_figures(test.spend_lift, test.ci_low, test.ci_high, margin, cost)
                rows.append({
                    "scenario_basis": "ASSUMED margin and cost", "arm": test.arm,
                    "margin": margin, "cost_per_email": cost,
                    "is_base_case": margin == BASE_MARGIN and cost == BASE_COST,
                    "incremental_spend": test.spend_lift,
                    "incremental_spend_ci_low": test.ci_low,
                    "incremental_spend_ci_high": test.ci_high,
                    **figures,
                    "decision": decide(test.spend_lift, test.p_holm,
                                       figures["profit_per_email"], figures["profit_ci_low"]),
                })
    return pd.DataFrame(rows)


def recommendations(profit=None, secondary=None):
    """One overall recommendation for every margin and cost combination."""
    profit = profit_scenarios() if profit is None else profit
    secondary = secondary_tests() if secondary is None else secondary
    head_to_head = secondary[secondary.metric == "mean_spend"].iloc[0]
    ci = (head_to_head.ci_low, head_to_head.ci_high)
    rows = []
    for (margin, cost), cell in profit.groupby(["margin", "cost_per_email"]):
        cell = cell.set_index("arm")
        decisions = cell.decision.to_dict()
        rows.append({
            "scenario_basis": "ASSUMED margin and cost",
            "margin": margin, "cost_per_email": cost,
            "is_base_case": margin == BASE_MARGIN and cost == BASE_COST,
            **{arm: decisions[arm] for arm in EMAIL_ARMS},
            "recommendation": overall_recommendation(
                decisions, cell.profit_per_email.to_dict(), ci),
        })
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- planning

def n_per_arm_spend(lift, sd):
    """Customers needed per arm to detect a lift in mean spend (unrounded)."""
    return 2 * sd ** 2 * (Z_ALPHA + Z_BETA) ** 2 / lift ** 2


def n_per_arm_conversion(baseline, lift):
    """Customers needed per arm to detect a lift in a purchase rate (unrounded).

    baseline and lift are fractions (0.01 means 1%).
    """
    treated = baseline + lift
    average = (baseline + treated) / 2
    top = (Z_ALPHA * np.sqrt(2 * average * (1 - average))
           + Z_BETA * np.sqrt(baseline * (1 - baseline) + treated * (1 - treated)))
    return top ** 2 / lift ** 2


def mde_spend(n, sd):
    """Smallest spend lift detectable with n customers per arm."""
    return (Z_ALPHA + Z_BETA) * sd * np.sqrt(2 / n)


def mde_conversion(n, baseline):
    """Smallest purchase-rate lift (fraction) detectable with n per arm."""
    return brentq(lambda lift: n_per_arm_conversion(baseline, lift) - n, 1e-6, 0.5)


def planning_inputs():
    """Baseline rate, spend standard deviation and arm size from the control arm."""
    control = arm_summaries().loc[CONTROL]
    return float(control.conversion_rate), float(np.sqrt(control.spend_variance)), int(control.n)


def sample_sizes():
    """Customers per arm needed for a range of lifts (one comparison)."""
    baseline, sd, _ = planning_inputs()
    rows = [{"metric": "conversion", "lift": pp, "unit": "percentage points",
             "n_per_arm": int(np.ceil(n_per_arm_conversion(baseline, pp / 100)))}
            for pp in CONVERSION_LIFTS_PP]
    rows += [{"metric": "spend", "lift": lift, "unit": "dollars",
              "n_per_arm": int(np.ceil(n_per_arm_spend(lift, sd)))}
             for lift in SPEND_LIFTS]
    return pd.DataFrame(rows)


def minimum_detectable_effects():
    """Smallest lifts this test could reliably detect at its own arm size."""
    baseline, sd, n = planning_inputs()
    return pd.DataFrame([
        {"metric": "conversion", "n_per_arm": n, "mde": 100 * mde_conversion(n, baseline),
         "unit": "percentage points", "baseline": 100 * baseline},
        {"metric": "spend", "n_per_arm": n, "mde": mde_spend(n, sd),
         "unit": "dollars", "baseline": float(arm_summaries().mean_spend[CONTROL])},
    ])


# ---------------------------------------------------------------- run all

def run_analysis():
    """Run every step and return the result tables, keyed by output file name."""
    checks = validity_checks()
    if not checks.passed.all():
        raise SystemExit("A validity check failed; investigate before reading effects:\n"
                         + checks.to_string(index=False))
    primary = primary_tests()
    secondary = secondary_tests()
    segments = segment_lifts()
    profit = profit_scenarios(primary)
    return {
        "stats_validity_checks": checks,
        "stats_primary": primary,
        "stats_secondary": secondary,
        "stats_segments": segments,
        "stats_interactions": interaction_tests(segments),
        "stats_profit": profit,
        "stats_recommendations": recommendations(profit, secondary),
        "stats_sample_size": sample_sizes(),
        "stats_mde": minimum_detectable_effects(),
    }


def main():
    """Run the analysis, save the CSV files and draw the charts."""
    import charts  # imported here because charts.py imports this module

    results = run_analysis()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for name, table in results.items():
        table.to_csv(OUT_DIR / f"{name}.csv", index=False)
    figures = charts.save_all(results)
    print(f"Wrote {len(results)} stats_ CSV files to {OUT_DIR} "
          f"and {len(figures)} charts to {charts.FIGURE_DIR}")


if __name__ == "__main__":
    main()
