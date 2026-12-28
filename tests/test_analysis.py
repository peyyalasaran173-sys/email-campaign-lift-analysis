"""Checks on the statistics in src/analysis.py.

Where possible, each result is compared with an independent calculation: scipy
or statsmodels applied to the raw CSV file, a simulation, or a case with a known
answer. Needs data/processed/campaign.db (python src/build_database.py).
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy import stats
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.power import NormalIndPower
from statsmodels.stats.proportion import confint_proportions_2indep, proportions_ztest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import analysis  # noqa: E402

CONTROL = analysis.CONTROL
EMAIL_ARMS = analysis.EMAIL_ARMS
CLOSE = dict(rel=1e-9, abs=1e-12)


@pytest.fixture(scope="module")
def raw():
    """The raw CSV read with pandas only: no SQL, no cleaning code."""
    frame = pd.read_csv(ROOT / "data" / "raw" / "hillstrom_email.csv")
    return frame.rename(columns={"segment": "arm"})


@pytest.fixture(scope="module")
def results():
    return analysis.run_analysis()


def spend(raw, arm):
    return raw.loc[raw.arm == arm, "spend"].to_numpy()


def test_validity_checks_pass(results):
    assert results["stats_validity_checks"].passed.all()


# ---------------------------------------------------------------- tests

def test_primary_welch_matches_scipy_on_raw_data(raw, results):
    table = results["stats_primary"].set_index("arm")
    for arm in EMAIL_ARMS:
        reference = stats.ttest_ind(spend(raw, arm), spend(raw, CONTROL), equal_var=False)
        ci = reference.confidence_interval(0.95)
        row = table.loc[arm]
        assert row.spend_lift == pytest.approx(spend(raw, arm).mean() - spend(raw, CONTROL).mean(), **CLOSE)
        assert row.p_value == pytest.approx(reference.pvalue, rel=1e-8)
        assert row.ci_low == pytest.approx(ci.low, **CLOSE)
        assert row.ci_high == pytest.approx(ci.high, **CLOSE)


def test_mens_vs_womens_spend_matches_scipy(raw, results):
    table = results["stats_secondary"]
    row = table[table.metric == "mean_spend"].iloc[0]
    reference = stats.ttest_ind(spend(raw, EMAIL_ARMS[0]), spend(raw, EMAIL_ARMS[1]), equal_var=False)
    assert row.p_value == pytest.approx(reference.pvalue, rel=1e-8)
    assert row.ci_low == pytest.approx(reference.confidence_interval().low, **CLOSE)
    assert row.ci_high == pytest.approx(reference.confidence_interval().high, **CLOSE)


def test_rate_tests_match_statsmodels(raw, results):
    table = results["stats_secondary"]
    table = table[table.metric.str.endswith("_rate")]
    assert len(table) == 6
    for row in table.itertuples():
        a, b = row.comparison.split(" vs ")
        column = row.metric.removesuffix("_rate")
        counts = [raw.loc[raw.arm == arm, column].sum() for arm in (a, b)]
        sizes = [(raw.arm == arm).sum() for arm in (a, b)]
        _, p_value = proportions_ztest(counts, sizes)
        low, high = confint_proportions_2indep(counts[0], sizes[0], counts[1], sizes[1],
                                               compare="diff", method="wald")
        assert row.p_value == pytest.approx(p_value, rel=1e-8)
        assert row.ci_low == pytest.approx(100 * low, rel=1e-9)
        assert row.ci_high == pytest.approx(100 * high, rel=1e-9)


@pytest.mark.parametrize("p_values", [
    [0.04, 0.03], [0.01, 0.04], [0.03, 0.001], [0.6, 0.7], [0.02, 0.02],
    list(np.random.default_rng(1).uniform(0, 1, 12)),
    list(np.random.default_rng(2).uniform(0, 0.08, 12)),
])
def test_holm_and_bh_match_statsmodels(p_values):
    np.testing.assert_allclose(analysis.holm(p_values), multipletests(p_values, method="holm")[1])
    np.testing.assert_allclose(analysis.benjamini_hochberg(p_values),
                               multipletests(p_values, method="fdr_bh")[1])


def test_reported_adjusted_p_values(results):
    primary, interactions = results["stats_primary"], results["stats_interactions"]
    np.testing.assert_allclose(primary.p_holm, multipletests(primary.p_value, method="holm")[1])
    assert len(interactions) == 12
    np.testing.assert_allclose(interactions.p_bh,
                               multipletests(interactions.p_value, method="fdr_bh")[1])


# ---------------------------------------------------------------- bootstrap

def test_bootstrap_ci_roughly_agrees_with_welch(results):
    for row in results["stats_primary"].itertuples():
        allowed = 0.1 * (row.ci_high - row.ci_low) / 2  # a tenth of the Welch half-width
        assert abs(row.boot_ci_low - row.ci_low) < allowed
        assert abs(row.boot_ci_high - row.ci_high) < allowed


def test_multinomial_bootstrap_matches_row_by_row_resampling():
    values = np.array([0] * 180 + [10] * 12 + [25.5] * 6 + [200] * 2, dtype=float)
    fast = analysis.bootstrap_means(values, 40_000, np.random.default_rng(3))
    rows = np.random.default_rng(4).choice(values, size=(40_000, len(values))).mean(axis=1)
    assert fast.mean() == pytest.approx(rows.mean(), rel=0.02)
    assert fast.std() == pytest.approx(rows.std(), rel=0.02)
    np.testing.assert_allclose(np.percentile(fast, [5, 50, 95]),
                               np.percentile(rows, [5, 50, 95]), rtol=0.04)


def test_bootstrap_is_reproducible(raw):
    data = {arm: spend(raw, arm) for arm in [*EMAIL_ARMS, CONTROL]}
    assert analysis.bootstrap_lift_cis(data) == analysis.bootstrap_lift_cis(data)


# ---------------------------------------------------------------- segments

def test_segment_lifts_match_scipy_on_raw_data(raw, results):
    segments = results["stats_segments"]
    part = segments[segments.dimension == "channel"]
    assert len(part) == 6
    for row in part.itertuples():
        same = raw[raw.channel == row.segment_value]
        reference = stats.ttest_ind(spend(same, row.arm), spend(same, CONTROL), equal_var=False)
        assert row.n == len(spend(same, row.arm))
        assert row.ci_low == pytest.approx(reference.confidence_interval().low, **CLOSE)
        assert row.ci_high == pytest.approx(reference.confidence_interval().high, **CLOSE)


def test_interaction_test_known_cases():
    q, df, p = analysis.interaction_test([0.5, 0.5, 0.5], [0.1, 0.2, 0.3])
    assert (q, df, p) == (pytest.approx(0, abs=1e-20), 2, pytest.approx(1))
    # With two levels, Q is the squared z statistic of their difference.
    q, df, p = analysis.interaction_test([1.0, 0.4], [0.3, 0.2])
    z = (1.0 - 0.4) / np.hypot(0.3, 0.2)
    assert df == 1
    assert q == pytest.approx(z ** 2)
    assert p == pytest.approx(2 * stats.norm.sf(z))


# ---------------------------------------------------------------- profit

@pytest.mark.parametrize("margin", analysis.MARGINS)
@pytest.mark.parametrize("cost", analysis.COSTS)
def test_profit_is_zero_at_each_break_even(margin, cost):
    lift, low, high = 0.77, 0.49, 1.05
    f = analysis.profit_figures(lift, low, high, margin, cost)
    zero = pytest.approx(0, abs=1e-12)

    def profit(spend_lift, m, c):
        return analysis.profit_figures(spend_lift, spend_lift, spend_lift, m, c)["profit_per_email"]

    assert profit(lift, margin, f["breakeven_cost"]) == zero
    assert profit(lift, f["breakeven_margin"], cost) == zero
    assert profit(f["breakeven_incremental_spend"], margin, cost) == zero
    assert profit(low, margin, f["breakeven_cost_ci_low"]) == zero
    assert profit(high, margin, f["breakeven_cost_ci_high"]) == zero
    assert profit(high, f["breakeven_margin_ci_low"], cost) == zero
    assert profit(low, f["breakeven_margin_ci_high"], cost) == zero


def test_break_even_margin_edge_cases():
    crosses_zero = analysis.profit_figures(0.2, -0.1, 0.5, 0.4, 0.10)
    assert crosses_zero["breakeven_margin_ci_high"] == np.inf
    assert crosses_zero["breakeven_margin_ci_low"] == pytest.approx(0.2)
    negative = analysis.profit_figures(-0.2, -0.5, -0.1, 0.4, 0.10)
    for key in ["breakeven_margin", "breakeven_margin_ci_low", "breakeven_margin_ci_high"]:
        assert np.isnan(negative[key])
    assert negative["verdict"] == "Loses across the interval"


def test_profit_agrees_with_sql_scenarios(results):
    """SQL uses a normal approximation: same estimates, very close intervals."""
    sql = analysis.query("SELECT * FROM v_profit_scenarios")
    both = results["stats_profit"].merge(sql, on=["arm", "margin", "cost_per_email"],
                                         suffixes=("", "_sql"))
    assert len(both) == 50
    np.testing.assert_allclose(both.profit_per_email, both.profit_per_email_sql, rtol=1e-9)
    np.testing.assert_allclose(both.profit_ci_low, both.profit_per_email_ci_low, atol=1e-3)
    np.testing.assert_allclose(both.profit_ci_high, both.profit_per_email_ci_high, atol=1e-3)


# ---------------------------------------------------------------- planning

@pytest.mark.parametrize("lift", analysis.SPEND_LIFTS)
def test_spend_sample_size_matches_statsmodels(lift):
    sd = 11.6
    reference = NormalIndPower().solve_power(effect_size=lift / sd, alpha=0.05, power=0.8, ratio=1)
    # The plan rounds z to 1.96 and 0.84, which changes n by well under 0.5%.
    assert analysis.n_per_arm_spend(lift, sd) == pytest.approx(reference, rel=0.005)


@pytest.mark.parametrize("lift", [0.002, 0.005, 0.01])
def test_conversion_sample_size_reaches_80_percent_power(lift):
    baseline, rng, trials = 0.0057, np.random.default_rng(7), 200_000
    n = int(np.ceil(analysis.n_per_arm_conversion(baseline, lift)))
    control = rng.binomial(n, baseline, trials)
    treated = rng.binomial(n, baseline + lift, trials)
    pooled = (control + treated) / (2 * n)
    z = (treated - control) / n / np.sqrt(pooled * (1 - pooled) * 2 / n)
    power = np.mean(np.abs(z) > 1.96)
    # The size must deliver the promised 80% (0.005 allows for simulation noise).
    # The normal approximation oversizes slightly when buyers are rare: exact
    # power is about 81.8% at the +1.0 point lift, so the upper limit is 82.5%.
    assert 0.795 <= power <= 0.825


def test_mde_inverts_sample_size(results):
    baseline, sd, n = analysis.planning_inputs()
    assert analysis.n_per_arm_spend(analysis.mde_spend(n, sd), sd) == pytest.approx(n)
    assert analysis.n_per_arm_conversion(baseline, analysis.mde_conversion(n, baseline)) == pytest.approx(n)


def test_planning_inputs_come_from_control(raw):
    control = raw[raw.arm == CONTROL]
    assert analysis.planning_inputs() == (
        pytest.approx(control.conversion.mean()), pytest.approx(control.spend.std()), len(control))


# ---------------------------------------------------------------- decision rule

@pytest.mark.parametrize("lift, p_holm, profit, profit_low, expected", [
    (0.8, 0.001, 0.20, 0.09, "Send"),
    (0.8, 0.200, 0.20, 0.09, "Test again"),       # not significant
    (0.8, 0.050, 0.20, 0.09, "Test again"),       # p must be strictly below 0.05
    (0.4, 0.001, 0.07, -0.03, "Test again"),      # profit CI reaches below zero
    (0.4, 0.001, 0.07, 0.00, "Test again"),       # lower bound must be above zero
    (0.4, 0.001, 0.00, -0.10, "Do not send"),     # exactly break-even
    (0.4, 0.001, -0.05, -0.15, "Do not send"),
    (-0.3, 0.001, -0.22, -0.30, "Do not send"),
])
def test_decision_rule(lift, p_holm, profit, profit_low, expected):
    assert analysis.decide(lift, p_holm, profit, profit_low) == expected


def test_overall_recommendation():
    mens, womens = EMAIL_ARMS
    profits = {mens: 0.2, womens: 0.3}
    both = {mens: "Send", womens: "Send"}
    text = analysis.overall_recommendation(both, profits, (-0.2, 0.3))
    assert womens in text and "does not clearly separate" in text
    text = analysis.overall_recommendation(both, profits, (0.1, 0.3))
    assert womens in text and "does not clearly separate" not in text
    assert analysis.overall_recommendation(
        {mens: "Send", womens: "Test again"}, profits, (0, 1)) == f"Send {mens}"
    assert "test again" in analysis.overall_recommendation(
        {mens: "Test again", womens: "Do not send"}, profits, (0, 1))
    assert analysis.overall_recommendation(
        {mens: "Do not send", womens: "Do not send"}, profits, (0, 1)) == "Do not send either email"


def test_grid_decisions_follow_the_rule_on_raw_data(raw, results):
    profit = results["stats_profit"]
    assert len(profit) == 50 and len(results["stats_recommendations"]) == 25
    tests = [stats.ttest_ind(spend(raw, arm), spend(raw, CONTROL), equal_var=False) for arm in EMAIL_ARMS]
    adjusted = dict(zip(EMAIL_ARMS, multipletests([t.pvalue for t in tests], method="holm")[1]))
    lows = {arm: t.confidence_interval().low for arm, t in zip(EMAIL_ARMS, tests)}
    for row in profit.itertuples():
        lift = spend(raw, row.arm).mean() - spend(raw, CONTROL).mean()
        if row.margin * lift - row.cost_per_email <= 0:
            expected = "Do not send"
        elif adjusted[row.arm] < 0.05 and row.margin * lows[row.arm] - row.cost_per_email > 0:
            expected = "Send"
        else:
            expected = "Test again"
        assert row.decision == expected, (row.arm, row.margin, row.cost_per_email)


def test_saved_outputs_are_current(results):
    """The stats_ CSVs on disk must equal a fresh run of the analysis."""
    for name, table in results.items():
        path = analysis.OUT_DIR / f"{name}.csv"
        assert path.exists(), "run python src/analysis.py first"
        pd.testing.assert_frame_equal(pd.read_csv(path), table.reset_index(drop=True),
                                      check_dtype=False, rtol=1e-9)
