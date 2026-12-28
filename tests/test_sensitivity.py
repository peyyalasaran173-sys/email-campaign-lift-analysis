"""The sensitivity check must agree with the main result and an independent calculation."""

import sys
from pathlib import Path

import pandas as pd
import pytest
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import analysis
from sensitivity import sensitivity


@pytest.fixture(scope="module")
def table():
    return sensitivity().set_index(["version", "arm"])


def test_main_version_matches_primary_results(table):
    primary = analysis.primary_tests().set_index("arm")
    for arm in analysis.EMAIL_ARMS:
        row = table.loc[("All customers (main result)", arm)]
        for column in ["spend_lift", "ci_low", "ci_high", "p_holm"]:
            assert row[column] == pytest.approx(primary.loc[arm, column])


@pytest.mark.parametrize("version", ["Exact repeat rows dropped", "Customers who spent $499 dropped"])
def test_versions_match_scipy_on_raw_csv(table, version):
    raw = pd.read_csv(ROOT / "data" / "raw" / "hillstrom_email.csv")
    raw = raw.drop_duplicates() if "repeat" in version else raw[raw.spend != 499]
    for arm in analysis.EMAIL_ARMS:
        email, control = (raw[raw.segment == a].spend for a in (arm, analysis.CONTROL))
        interval = stats.ttest_ind(email, control, equal_var=False).confidence_interval()
        row = table.loc[(version, arm)]
        assert row.n == len(email)
        assert (row.ci_low, row.ci_high) == pytest.approx((interval.low, interval.high))
