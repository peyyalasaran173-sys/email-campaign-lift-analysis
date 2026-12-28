"""Checks that the SQL results are complete, consistent and correct.

The database is rebuilt from the raw CSV into a temporary folder, and the SQL
numbers are compared with an independent pandas calculation from that CSV.
"""

import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import build_database  # noqa: E402

CONTROL = "No E-Mail"
EMAIL_ARMS = ["Mens E-Mail", "Womens E-Mail"]
ARM_COUNTS = {"Mens E-Mail": 21307, "Womens E-Mail": 21387, CONTROL: 21306}
DIMENSIONS = ["recency_band", "history_segment", "channel", "zip_code", "newbie", "prior_category"]
TOTAL_COLUMNS = ["n", "visitors", "buyers", "total_spend"]
CLOSE = dict(rel=1e-9, abs=1e-9)


@pytest.fixture(scope="session")
def built(tmp_path_factory):
    out = tmp_path_factory.mktemp("build")
    build_database.build(out)
    return out


@pytest.fixture(scope="session")
def query(built):
    connection = sqlite3.connect(built / "campaign.db")
    yield lambda sql: pd.read_sql_query(sql, connection)
    connection.close()


@pytest.fixture(scope="session")
def raw():
    """Independent view of the data: pandas only, no project SQL."""
    frame = pd.read_csv(build_database.RAW_CSV).rename(columns={"segment": "arm"})
    frame["zip_code"] = frame["zip_code"].replace({"Surburban": "Suburban"})
    frame["recency_band"] = pd.cut(
        frame["recency"], [0, 3, 6, 9, 12], labels=["1-3", "4-6", "7-9", "10-12"]
    ).astype(str)
    frame["prior_category"] = np.select(
        [(frame.mens == 1) & (frame.womens == 1), frame.mens == 1, frame.womens == 1],
        ["Both", "Mens only", "Womens only"],
        default="Neither",
    )
    frame["newbie"] = frame["newbie"].map({1: "New customer", 0: "Established customer"})
    return frame


def summarise(frame, keys):
    return frame.groupby(keys).agg(
        n=("spend", "size"),
        visitors=("visit", "sum"),
        buyers=("conversion", "sum"),
        total_spend=("spend", "sum"),
        visit_rate=("visit", "mean"),
        conversion_rate=("conversion", "mean"),
        mean_spend=("spend", "mean"),
        spend_variance=("spend", "var"),  # pandas uses the sample variance (n - 1)
    )


def test_row_count_and_ids(query):
    row = query("SELECT COUNT(*) n, COUNT(DISTINCT customer_id) ids, MIN(customer_id) lo, "
                "MAX(customer_id) hi FROM customers").iloc[0]
    assert tuple(row) == (64000, 64000, 1, 64000)


def test_arm_counts(query):
    result = query("SELECT arm, n FROM v_arm_sizes")
    assert dict(zip(result.arm, result.n)) == ARM_COUNTS


def test_cleaned_values_match_source(query, raw):
    cleaned = query("SELECT * FROM customers ORDER BY customer_id")
    expected = raw.copy()
    expected["newbie"] = expected["newbie"].eq("New customer").astype(int)
    for column in ["recency", "recency_band", "history_segment", "history", "mens", "womens",
                   "prior_category", "zip_code", "newbie", "channel", "arm", "visit",
                   "conversion", "spend"]:
        assert cleaned[column].tolist() == expected[column].tolist(), column


def test_no_nulls(query):
    assert not query("SELECT * FROM customers").isna().any().any()


@pytest.mark.parametrize("column, allowed", [
    ("arm", set(ARM_COUNTS)),
    ("recency_band", {"1-3", "4-6", "7-9", "10-12"}),
    ("zip_code", {"Urban", "Suburban", "Rural"}),
    ("channel", {"Phone", "Web", "Multichannel"}),
    ("prior_category", {"Mens only", "Womens only", "Both"}),
    ("mens", {0, 1}), ("womens", {0, 1}), ("newbie", {0, 1}),
    ("visit", {0, 1}), ("conversion", {0, 1}),
])
def test_allowed_values(query, column, allowed):
    assert set(query(f"SELECT DISTINCT {column} v FROM customers").v) == allowed


def test_outcome_consistency(query):
    row = query("SELECT SUM(conversion > visit) a, SUM(conversion = 1 AND spend <= 0) b, "
                "SUM(conversion = 0 AND spend <> 0) c, SUM(spend < 0) d FROM customers").iloc[0]
    assert tuple(row) == (0, 0, 0, 0)


def test_data_quality_checks_pass(query):
    result = query("SELECT * FROM v_data_quality")
    assert set(result[result.status != "INFO"].status) == {"PASS"}


@pytest.mark.parametrize("dimension", DIMENSIONS)
def test_segment_totals_reconcile_to_arm_totals(query, dimension):
    segments = query(f"SELECT * FROM v_segment_results WHERE dimension = '{dimension}'")
    totals = segments.groupby("arm")[TOTAL_COLUMNS].sum().sort_index()
    arms = query("SELECT * FROM v_campaign_results").set_index("arm")[TOTAL_COLUMNS].sort_index()
    assert totals.index.tolist() == arms.index.tolist()
    np.testing.assert_allclose(totals.to_numpy(float), arms.to_numpy(float), rtol=1e-12)


def test_campaign_results_match_pandas(query, raw):
    sql = query("SELECT * FROM v_campaign_results").set_index("arm")
    expected = summarise(raw, "arm")
    assert set(sql.index) == set(ARM_COUNTS)
    for arm in ARM_COUNTS:
        for column in expected.columns:
            assert sql.loc[arm, column] == pytest.approx(expected.loc[arm, column], **CLOSE), (arm, column)
    control = expected.loc[CONTROL]
    for arm in EMAIL_ARMS:
        row = expected.loc[arm]
        lifts = {"spend_lift": row.mean_spend - control.mean_spend,
                 "spend_lift_rel_pct": 100 * (row.mean_spend / control.mean_spend - 1)}
        for metric, prefix in [("conversion_rate", "conversion"), ("visit_rate", "visit")]:
            lifts[f"{prefix}_lift_pp"] = 100 * (row[metric] - control[metric])
            lifts[f"{prefix}_lift_rel_pct"] = 100 * (row[metric] / control[metric] - 1)
        for column, value in lifts.items():
            assert sql.loc[arm, column] == pytest.approx(value, **CLOSE), (arm, column)
    assert sql.loc[CONTROL, [c for c in sql.columns if "lift" in c]].isna().all()


@pytest.mark.parametrize("dimension", DIMENSIONS)
def test_segment_results_match_pandas(query, raw, dimension):
    sql = query(f"SELECT * FROM v_segment_results WHERE dimension = '{dimension}'")
    sql = sql.set_index(["segment_value", "arm"])
    expected = summarise(raw, [dimension, "arm"])
    assert sorted(sql.index) == sorted(expected.index)
    for key, row in expected.iterrows():
        for column in expected.columns:
            assert sql.loc[key, column] == pytest.approx(row[column], **CLOSE), (key, column)
        if key[1] != CONTROL:
            control = expected.loc[(key[0], CONTROL)]
            assert sql.loc[key, "control_n"] == control.n
            assert sql.loc[key, "spend_lift"] == pytest.approx(row.mean_spend - control.mean_spend, **CLOSE)
            for metric, column in [("conversion_rate", "conversion_lift_pp"), ("visit_rate", "visit_lift_pp")]:
                assert sql.loc[key, column] == pytest.approx(100 * (row[metric] - control[metric]), **CLOSE)


def test_balance_and_srm_match_independent_calculation(query, raw):
    from scipy.stats import chisquare

    sizes = query("SELECT * FROM v_arm_sizes")
    reference = chisquare(sizes.n)
    assert sizes.srm_chi_square.iloc[0] == pytest.approx(reference.statistic, **CLOSE)
    assert sizes.srm_p_value.iloc[0] == pytest.approx(reference.pvalue, **CLOSE)

    for row in query("SELECT * FROM v_covariate_balance").itertuples():
        name, _, level = row.covariate.partition(" = ")
        if level:
            x = raw[name].eq(level).astype(float)
        elif name == "newbie":
            x = raw[name].eq("New customer").astype(float)
        else:
            x = raw[name].astype(float)
        email, control = x[raw.arm == row.arm], x[raw.arm == CONTROL]
        smd = (email.mean() - control.mean()) / np.sqrt((email.var() + control.var()) / 2)
        assert row.smd == pytest.approx(smd, **CLOSE), (row.covariate, row.arm)


def test_profit_scenarios(query, raw):
    result = query("SELECT * FROM v_profit_scenarios")
    assert len(result) == 2 * 5 * 5
    assert result.is_base_case.sum() == 2
    means = raw.groupby("arm").spend.mean()
    variances, counts = raw.groupby("arm").spend.var(), raw.groupby("arm").size()
    for row in result.itertuples():
        lift = means[row.arm] - means[CONTROL]
        half = 1.959963984540054 * np.sqrt(
            variances[row.arm] / counts[row.arm] + variances[CONTROL] / counts[CONTROL])
        assert row.incremental_spend == pytest.approx(lift, **CLOSE)
        assert row.incremental_spend_ci_low == pytest.approx(lift - half, **CLOSE)
        assert row.incremental_spend_ci_high == pytest.approx(lift + half, **CLOSE)
        assert row.profit_per_email == pytest.approx(row.margin * lift - row.cost_per_email, **CLOSE)
        assert row.breakeven_cost_per_email == pytest.approx(row.margin * lift, **CLOSE)
        assert row.breakeven_incremental_spend == pytest.approx(row.cost_per_email / row.margin, **CLOSE)
        if lift > 0:
            assert row.breakeven_margin == pytest.approx(row.cost_per_email / lift, **CLOSE)


def test_value_deciles(query, raw):
    ranked = raw.assign(customer_id=np.arange(1, len(raw) + 1)).sort_values(
        ["history", "customer_id"], ascending=[False, True])
    ranked["value_decile"] = np.repeat(np.arange(1, 11), 6400)
    expected = summarise(ranked, ["value_decile", "arm"])
    sql = query("SELECT * FROM v_decile_lift").set_index(["value_decile", "arm"])
    assert sorted(sql.index) == sorted(expected.index)
    for key, row in expected.iterrows():
        for column in ["n", "visitors", "buyers", "total_spend", "mean_spend"]:
            assert sql.loc[key, column] == pytest.approx(row[column], **CLOSE), (key, column)
        if key[1] != CONTROL:
            lift = row.mean_spend - expected.loc[(key[0], CONTROL)].mean_spend
            assert sql.loc[key, "spend_lift"] == pytest.approx(lift, **CLOSE)


@pytest.mark.parametrize("name", list(build_database.EXPORTS))
def test_saved_outputs_are_current(built, name):
    """The CSVs in data/processed must equal a fresh build."""
    saved = build_database.OUT_DIR / f"{name}.csv"
    assert saved.exists(), "run python src/build_database.py first"
    assert saved.read_bytes() == (built / f"{name}.csv").read_bytes()
