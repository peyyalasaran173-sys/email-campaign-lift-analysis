"""Checks for the SIMULATED rows and the 1,000,000-row database.

The simulation is rerun and a full database is built in a temporary folder on the
local disk, so these tests check the code, then confirm the saved files match.

Tolerances: a simulated share or mean is compared with the value the method
should produce, allowing 4.5 standard errors of random sampling. With about 60
comparisons and a fixed seed, a correct generator passes and a biased one of any
size that matters does not.
"""

import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import build_database  # noqa: E402
import simulate_customers as sim  # noqa: E402

N_REAL, N_SIM = 64_000, 936_000
Z = 4.5
PROFILE = ["recency", "history_segment", "mens", "womens", "prior_category",
           "zip_code", "newbie", "channel"]
MATCH = ["recency_band", "prior_category", "high_history"]


@pytest.fixture(scope="session")
def simulated():
    return sim.simulate()


@pytest.fixture(scope="session")
def real():
    return sim.load_real()


@pytest.fixture(scope="session")
def built(tmp_path_factory, simulated):
    folder = tmp_path_factory.mktemp("scale")
    simulated.to_csv(folder / "simulated.csv", index=False, float_format="%.2f",
                     lineterminator="\n")
    build_database.build(folder, include_simulated=True,
                         simulated_csv=folder / "simulated.csv")
    return folder


@pytest.fixture(scope="session")
def query(built):
    connection = sqlite3.connect(built / "campaign.db")
    yield lambda sql: pd.read_sql_query(sql, connection)
    connection.close()


def test_row_counts_and_unique_ids(query):
    result = query("SELECT data_source, COUNT(*) n, COUNT(DISTINCT customer_id) ids, "
                   "MIN(customer_id) lo, MAX(customer_id) hi FROM customers_all "
                   "GROUP BY data_source").set_index("data_source")
    assert result.loc["Real"].tolist() == [N_REAL, N_REAL, 1, N_REAL]
    assert result.loc["Simulated"].tolist() == [N_SIM, N_SIM, N_REAL + 1, N_REAL + N_SIM]
    total = query("SELECT COUNT(DISTINCT customer_id) n FROM customers_all")
    assert total.n[0] == N_REAL + N_SIM


def test_real_rows_of_customers_all_equal_customers(query):
    columns = ", ".join(c for c in sim.COLUMNS if c != "data_source")
    real_part = f"SELECT {columns} FROM customers_all WHERE data_source = 'Real'"
    table = f"SELECT {columns} FROM customers"
    for a, b in [(real_part, table), (table, real_part)]:
        assert query(f"SELECT COUNT(*) n FROM ({a} EXCEPT {b})").n[0] == 0
    assert query(f"SELECT COUNT(*) n FROM ({real_part})").n[0] == N_REAL


def test_data_source_labels(query, simulated):
    assert set(simulated.data_source) == {"Simulated"}
    wrong = query(f"SELECT COUNT(*) n FROM customers_all WHERE data_source <> "
                  f"CASE WHEN customer_id <= {N_REAL} THEN 'Real' ELSE 'Simulated' END")
    assert wrong.n[0] == 0


def test_valid_values_and_logic(simulated):
    s = simulated
    assert not s.isna().any().any()
    assert s.recency.between(1, 12).all()
    assert s.history.between(29.99, 3345.93).all()
    assert set(s.zip_code) == {"Urban", "Suburban", "Rural"}
    assert set(s.channel) == {"Phone", "Web", "Multichannel"}
    assert set(s.arm) == set(sim.ARMS)
    for column in ["mens", "womens", "newbie", "visit", "conversion"]:
        assert set(s[column]) == {0, 1}, column
    assert ((s.mens + s.womens) >= 1).all()
    assert (s.conversion <= s.visit).all()
    assert ((s.spend > 0) == (s.conversion == 1)).all()
    assert s.spend[s.spend > 0].between(29.99, 499).all()


def test_history_segment_matches_history(simulated):
    edges = [0, 100, 200, 350, 500, 750, 1000, np.inf]
    number = simulated.history_segment.str[0].astype(int).to_numpy()
    low = np.array(edges)[number - 1]
    high = np.array(edges)[number]
    history = simulated.history.to_numpy()
    assert ((history >= low) & (history < high)).all()


def test_derived_columns(simulated):
    bands = pd.cut(simulated.recency, [0, 3, 6, 9, 12], labels=["1-3", "4-6", "7-9", "10-12"])
    assert (bands.astype(str) == simulated.recency_band).all()
    expected = np.where((simulated.mens == 1) & (simulated.womens == 1), "Both",
                        np.where(simulated.mens == 1, "Mens only", "Womens only"))
    assert (simulated.prior_category == expected).all()


def test_every_simulated_outcome_exists_for_a_real_look_alike(simulated, real):
    """Each (arm, matching columns, outcomes) combination must occur in the real data."""
    keys = ["arm", *MATCH, "visit", "conversion", "spend"]
    seen = real.assign(high_history=real.history >= 200)[keys].drop_duplicates()
    made = simulated.assign(high_history=simulated.history >= 200)[keys].drop_duplicates()
    assert len(made.merge(seen, on=keys)) == len(made)


@pytest.mark.parametrize("column", PROFILE)
def test_arm_independent_of_category(simulated, column):
    p = stats.chi2_contingency(pd.crosstab(simulated[column], simulated.arm))[1]
    assert p > 0.001


@pytest.mark.parametrize("column", ["history", "recency"])
def test_arm_independent_of_numbers(simulated, column):
    groups = simulated.groupby("arm")[column]
    spread = groups.mean().max() - groups.mean().min()
    assert spread / simulated[column].std() < 0.015  # far below the 0.1 balance limit


def test_arms_close_to_equal_thirds(simulated):
    assert stats.chisquare(simulated.arm.value_counts()).pvalue > 0.001


@pytest.mark.parametrize("column", PROFILE)
def test_category_shares_match_real(simulated, real, column):
    expected = real[column].value_counts(normalize=True)
    observed = simulated[column].value_counts(normalize=True)
    assert set(observed.index) == set(expected.index)
    allowed = Z * np.sqrt(expected * (1 - expected) / N_SIM)
    assert ((observed[expected.index] - expected).abs() <= allowed).all()


def test_history_distribution_matches_real(simulated, real):
    floor_real = (real.history == 29.99).mean()
    allowed = Z * np.sqrt(floor_real * (1 - floor_real) / N_SIM)
    assert abs((simulated.history == 29.99).mean() - floor_real) <= allowed
    # The jitter is symmetric in relative terms: mean and quartiles within 0.5%.
    assert simulated.history.mean() == pytest.approx(real.history.mean(), rel=0.005)
    for q in [0.25, 0.5, 0.75]:
        assert simulated.history.quantile(q) == pytest.approx(real.history.quantile(q), rel=0.005)


@pytest.mark.parametrize("outcome", sim.OUTCOMES)
@pytest.mark.parametrize("arm", sim.ARMS)
def test_arm_outcomes_match_the_method(simulated, real, arm, outcome):
    """Expected value: real look-alike averages in this arm, weighted by how common
    each profile is among all real customers (any arm)."""
    tagged = real.assign(high_history=real.history >= 200)
    weights = tagged.groupby(MATCH).size() / len(tagged)
    cells = tagged[tagged.arm == arm].groupby(MATCH)[outcome].mean()
    expected = (cells * weights).sum()
    values = simulated.loc[simulated.arm == arm, outcome]
    allowed = Z * values.std() / np.sqrt(len(values))
    assert abs(values.mean() - expected) <= allowed


@pytest.mark.parametrize("arm", sim.ARMS)
def test_arm_outcomes_close_to_raw_real(simulated, real, arm):
    """Also close to the plain real arm figures: within 0.5 percentage points of
    visit rate, 0.1 of purchase rate and $0.08 of mean spend. The allowance covers
    sampling noise plus the small profile differences between real arms."""
    a = simulated[simulated.arm == arm]
    b = real[real.arm == arm]
    assert abs(a.visit.mean() - b.visit.mean()) <= 0.005
    assert abs(a.conversion.mean() - b.conversion.mean()) <= 0.001
    assert abs(a.spend.mean() - b.spend.mean()) <= 0.08


def test_reproducible_from_seed(simulated, real):
    pd.testing.assert_frame_equal(sim.simulate(real=real), simulated)
    small = sim.simulate(1000, real=real)
    assert not small.equals(sim.simulate(1000, seed=sim.SEED + 1, real=real))


def test_saved_simulated_file_is_current(built):
    assert sim.OUT_CSV.exists(), "run python src/simulate_customers.py first"
    assert sim.OUT_CSV.read_bytes() == (built / "simulated.csv").read_bytes()
    assert sim.OUT_CSV.stat().st_size < 200e6


def test_scale_quality_checks_pass(query):
    assert set(query("SELECT status FROM v_scale_data_quality").status) == {"PASS"}


def test_arm_metrics_match_pandas(query, simulated, real):
    sql = query("SELECT * FROM v_scale_arm_metrics").set_index(["data_source", "arm"])
    both = pd.concat([real.assign(data_source="Real"), simulated])
    expected = both.groupby(["data_source", "arm"])[sim.OUTCOMES].mean()
    assert sorted(sql.index) == sorted(expected.index)
    for key, row in expected.iterrows():
        got = sql.loc[key, ["visit_rate", "conversion_rate", "mean_spend"]].astype(float)
        np.testing.assert_allclose(got, row, rtol=1e-9)
    assert not [c for c in sql.columns if "p_value" in c or "ci_" in c or "profit" in c]


def test_profile_shares_and_summary(query, simulated):
    shares = query("SELECT * FROM v_scale_profile_shares")
    for _, part in shares.groupby("dimension"):
        assert part.real_n.sum() == N_REAL and part.simulated_n.sum() == N_SIM
    summary = query("SELECT * FROM v_scale_profile_summary").set_index(["measure", "data_source"])
    row = summary.loc[("history", "Simulated")]
    assert row["mean"] == pytest.approx(simulated.history.mean(), rel=1e-9)
    assert row["median"] == pytest.approx(simulated.history.quantile(0.5, interpolation="lower"))


def test_value_concentration(query):
    result = query("SELECT * FROM v_scale_value_concentration")
    assert result.groupby("data_source").customers.sum().to_dict() == {"Real": N_REAL,
                                                                       "Simulated": N_SIM}
    last = result[result.value_decile == 10]
    np.testing.assert_allclose(last.cumulative_share, 1)


def test_index_is_used_and_changes_no_answer(built, query):
    plan = " ".join(query("EXPLAIN QUERY PLAN SELECT * FROM v_scale_audience").detail)
    assert "COVERING INDEX idx_simulated_history" in plan
    sql = query("SELECT * FROM v_scale_audience WHERE data_source = 'Simulated'")
    scan = query("SELECT channel, COUNT(*) customers FROM customers_simulated NOT INDEXED "
                 "WHERE history >= 500 AND recency <= 3 GROUP BY channel")
    assert dict(zip(sql.channel, sql.customers)) == dict(zip(scan.channel, scan.customers))
    timings = pd.read_csv(built / "scale_query_timings.csv")
    assert timings["index"].tolist() == ["without index", "with index"]


@pytest.mark.parametrize("name", list(build_database.SCALE_EXPORTS))
def test_saved_scale_outputs_are_current(built, name):
    saved = build_database.OUT_DIR / f"{name}.csv"
    assert saved.exists(), "run python run_all.py first"
    assert saved.read_bytes() == (built / f"{name}.csv").read_bytes()
