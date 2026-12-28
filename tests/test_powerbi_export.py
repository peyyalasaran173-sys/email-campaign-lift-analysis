"""Checks on the Power BI exports and the documents that describe them.

The DAX in powerbi/measures.dax.md cannot run here. The "DAX logic" tests
rebuild each formula in Python from the exported CSV files only and compare the
results with the analysis. They check arithmetic and the decision rule, not DAX
syntax. Needs build_database.py and analysis.py to have been run.
"""

import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import charts  # noqa: E402
import export_powerbi  # noqa: E402

POWERBI = ROOT / "powerbi"
PROCESSED = ROOT / "data" / "processed"
MENS, WOMENS, CONTROL = "Mens E-Mail", "Womens E-Mail", "No E-Mail"
EMAILS = [MENS, WOMENS]
MEASURES_TEXT = (POWERBI / "measures.dax.md").read_text(encoding="utf-8")
GUIDE_TEXT = (POWERBI / "model_reference.md").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def out(tmp_path_factory):
    """A fresh export, read back from disk exactly as Power BI would see it."""
    folder = tmp_path_factory.mktemp("powerbi")
    names = export_powerbi.export(folder)
    return {name: pd.read_csv(folder / f"{name}.csv") for name in names}


def real_rows(out):
    fact = out["fact_customers"]
    return fact[fact.data_source == "Real"].reset_index(drop=True)


def stats(name):
    return pd.read_csv(PROCESSED / f"{name}.csv")


def same(actual, expected):
    np.testing.assert_allclose(np.asarray(actual, float), np.asarray(expected, float),
                               rtol=1e-12, atol=1e-12)


# ---------------------------------------------------------------- shape and keys

def test_delivered_files_match_a_fresh_export(out):
    delivered = {path.stem for path in (POWERBI / "data").glob("*.csv")}
    assert delivered == set(out)
    for name, table in out.items():
        pd.testing.assert_frame_equal(pd.read_csv(POWERBI / "data" / f"{name}.csv"), table)


def test_no_blanks_or_infinities(out):
    for name, table in out.items():
        assert len(table), name
        assert not table.isna().any().any(), name
        assert np.isfinite(table.select_dtypes("number").to_numpy()).all(), name
        for column in table.select_dtypes(exclude="number"):
            assert table[column].astype(str).str.strip().ne("").all(), (name, column)


@pytest.mark.parametrize("name, key", [
    ("dim_arm", ["arm"]), ("dim_arm", ["arm_sort"]),
    ("dim_source", ["data_source"]), ("dim_source", ["source_sort"]),
    ("fact_customers", ["customer_id"]), ("results_primary", ["arm"]),
    ("results_secondary", ["arm", "metric_label"]), ("results_head_to_head", ["metric"]),
    ("results_segments", ["segment_label", "arm"]),
    ("results_interactions", ["dimension_label", "arm"]),
    ("results_scenarios", ["margin_pct", "cost_per_email"]),
])
def test_keys_are_unique(out, name, key):
    assert not out[name].duplicated(key).any()


@pytest.mark.parametrize("name", ["fact_customers", "results_primary", "results_secondary",
                                  "results_segments", "results_interactions"])
def test_relationships_have_no_orphans(out, name):
    arms = set(out["dim_arm"].arm)
    assert set(out[name].arm) <= arms
    expected = arms if name == "fact_customers" else set(EMAILS)
    assert set(out[name].arm) == expected


@pytest.mark.parametrize("name, label, sort", [
    ("dim_arm", "arm", "arm_sort"),
    ("dim_source", "data_source", "source_sort"),
    ("fact_customers", "recency_band", "recency_band_sort"),
    ("fact_customers", "history_segment", "history_segment_sort"),
    ("results_secondary", "metric_label", "metric_sort"),
    ("results_segments", "dimension_label", "dimension_sort"),
    ("results_segments", "segment_label", "segment_sort"),
    ("results_interactions", "dimension_label", "dimension_sort"),
])
def test_sort_columns_are_one_to_one(out, name, label, sort):
    pairs = out[name][[label, sort]].drop_duplicates()
    assert pairs[label].is_unique and pairs[sort].is_unique


# ---------------------------------------------------------------- reconciliation

def test_fact_table_reconciles_with_campaign_results(out):
    fact = real_rows(out)
    grouped = fact.groupby("arm").agg(
        n=("customer_id", "size"), visitors=("visit", "sum"), buyers=("conversion", "sum"),
        total_spend=("spend", "sum"), mean_spend=("spend", "mean"),
        spend_variance=("spend", "var"), visit_rate=("visit", "mean"),
        conversion_rate=("conversion", "mean"))
    expected = stats("campaign_results").set_index("arm").loc[grouped.index]
    for column in grouped:
        np.testing.assert_allclose(grouped[column], expected[column], rtol=1e-9)
    assert len(fact) == 64000
    assert len(out["fact_customers"]) == 1_000_000


def test_fact_table_matches_cleaned_customers(out):
    fact, clean = real_rows(out), stats("customers_clean")
    for column in ["customer_id", "arm", "recency", "recency_band", "history", "channel",
                   "zip_code", "prior_category", "visit", "conversion", "spend"]:
        assert (fact[column].to_numpy() == clean[column].to_numpy()).all(), column
    assert (fact.history_segment == clean.history_segment.str.split(") ", n=1, regex=False).str[1]).all()
    assert ((fact.customer_type == "New customer") == (clean.newbie == 1)).all()


def test_primary_copies_the_statistics(out):
    table, source = out["results_primary"], stats("stats_primary")
    assert list(table.arm) == list(source.arm) == EMAILS
    for column in table.columns.drop("arm"):
        same(table[column], source[column])


def test_secondary_and_head_to_head_copy_the_statistics(out):
    source = stats("stats_secondary").set_index(["comparison", "metric"])
    rates = {"Visit rate": "visit_rate", "Purchase rate": "conversion_rate"}
    assert len(out["results_secondary"]) == 4
    for row in out["results_secondary"].itertuples():
        expected = source.loc[(f"{row.arm} vs {CONTROL}", rates[row.metric_label])]
        same([row.email_rate_pct, row.control_rate_pct, row.lift_pp, row.ci_low_pp,
              row.ci_high_pp, row.p_value],
             expected[["rate_or_mean_a", "rate_or_mean_b", "difference", "ci_low",
                       "ci_high", "p_value"]])
    assert len(out["results_head_to_head"]) == 3
    for row in out["results_head_to_head"].itertuples():
        expected = source.loc[(row.comparison, row.metric)]
        same([row.difference, row.ci_low, row.ci_high, row.p_value],
             expected[["difference", "ci_low", "ci_high", "p_value"]])


def test_segments_copy_the_statistics(out):
    table, source = out["results_segments"], stats("stats_segments")
    assert len(table) == len(source)
    for column in ["n", "control_n", "spend_lift", "ci_low", "ci_high",
                   "conversion_lift_pp", "visit_lift_pp"]:
        same(table[column], source[column])
    assert (table.analysis_type == "Exploratory").all()


def test_segment_counts_match_the_fact_table(out):
    columns = {"Months since purchase": "recency_band", "Past-year spend": "history_segment",
               "Past channel": "channel", "Area": "zip_code",
               "New or established": "customer_type", "Past category": "prior_category"}
    fact = real_rows(out)
    for row in out["results_segments"].itertuples():
        level = fact[columns[row.dimension_label]] == row.segment_label
        assert (level & (fact.arm == row.arm)).sum() == row.n
        assert (level & (fact.arm == CONTROL)).sum() == row.control_n


def test_interactions_copy_the_statistics(out):
    table, source = out["results_interactions"], stats("stats_interactions")
    same(table.p_value, source.p_value)
    same(table.p_bh, source.p_bh)
    assert len(table) == 12
    assert (table.differs_after_correction == "No").all()


def test_scenarios_copy_the_recommendations(out):
    table, source = out["results_scenarios"], stats("stats_recommendations")
    assert len(table) == 25
    same(table.margin_pct / 100, source.margin)
    same(table.cost_per_email, source.cost_per_email)
    assert list(table.recommendation) == list(source.recommendation)
    assert list(table.mens_decision) == list(source[MENS])
    assert list(table.womens_decision) == list(source[WOMENS])
    assert table.is_base_case.sum() == 1


# ---------------------------------------------------------------- real and simulated

def test_source_counts(out):
    assert list(out["dim_source"].data_source) == ["Real", "Simulated"]
    counts = out["fact_customers"].data_source.value_counts().to_dict()
    assert counts == {"Real": 64000, "Simulated": 936000}


def test_source_and_arm_have_no_orphans(out):
    fact = out["fact_customers"]
    assert set(fact.data_source) == set(out["dim_source"].data_source)
    for _, rows in fact.groupby("data_source"):
        assert set(rows.arm) == set(out["dim_arm"].arm)


def test_real_rows_equal_the_real_only_table(out):
    """The Real subset is exactly what the fact table was before the scale-up."""
    before = export_powerbi.query(
        "SELECT customer_id, arm, recency, recency_band, history_segment, history, "
        "channel, zip_code, newbie, prior_category, visit, conversion, spend "
        "FROM customers ORDER BY customer_id")
    before["recency_band_sort"] = before.recency_band.map(
        export_powerbi.RECENCY_BANDS.index) + 1
    before["history_segment_sort"] = before.history_segment.str.split(")").str[0].astype(int)
    before["history_segment"] = before.history_segment.map(export_powerbi.history_label)
    before["newbie"] = before.newbie.map(export_powerbi.NEWBIE_LABELS)
    before = before.rename(columns={"newbie": "customer_type"})
    pd.testing.assert_frame_equal(real_rows(out).drop(columns="data_source"), before)


def test_scale_values_match_the_sql_views(out):
    fact = out["fact_customers"]
    got = fact.groupby(["data_source", "arm"]).agg(
        n=("spend", "size"), visit_rate=("visit", "mean"),
        conversion_rate=("conversion", "mean"), mean_spend=("spend", "mean"))
    expected = stats("scale_arm_metrics").set_index(["data_source", "arm"]).loc[got.index]
    for column in got:
        np.testing.assert_allclose(got[column], expected[column], rtol=1e-9)
    for (source, arm), row in got.iterrows():
        line = (f"| {source} | {arm} | {int(row.n):,} | {row.visit_rate:.2%} | "
                f"{row.conversion_rate:.2%} | ${row.mean_spend:.3f} |")
        assert line in GUIDE_TEXT, line


def test_simulated_rows_never_enter_headline_measures():
    """Read the DAX text: nothing used on pages 1 to 3 can reach a simulated row."""
    bodies = {block.split("=", 1)[0].strip(): block.split("=", 1)[1] for block in dax_blocks()}

    def closure(name):
        found = {name}
        for child in re.findall(r"(?<![\w'])\[([^\]]+)\]", bodies[name]):
            if child in bodies:
                found |= closure(child)
        return found

    headline = GUIDE_TEXT[GUIDE_TEXT.index("## 6. Page 1"):GUIDE_TEXT.index("## 9. Page 4")]
    used = set(re.findall(r"`\[([^\]`]+)\]`", headline))
    used |= {"Customers", "Total spend", "Mean spend", "Visit rate", "Purchase rate",
             "Control mean spend", "Spend lift from customers"}
    for name in set().union(*(closure(n) for n in used)):
        assert not name.startswith("Scale"), name
        body = bodies[name]
        # every aggregation over customer rows sits inside its own real-only CALCULATE
        aggregations = len(re.findall(r"\b(?:COUNTROWS|SUM) \( fact_customers", body))
        filters = len(re.findall(
            r'REMOVEFILTERS \( dim_source \),\s+fact_customers\[data_source\] = "Real"', body))
        assert aggregations == filters, name
        assert '"Simulated"' not in body, name


def test_scale_page_is_labelled_and_shows_no_findings():
    page = GUIDE_TEXT[GUIDE_TEXT.index("## 9. Page 4"):GUIDE_TEXT.index("## 10. Numbers")]
    assert "936,000 of 1,000,000 rows are SIMULATED. Not evidence about the emails." in page
    used = set(re.findall(r"`\[([^\]`]+)\]`", page))
    assert used and all(name.startswith("Scale") for name in used), used
    assert "results_" not in page


def test_model_keeps_every_customer_column_the_dax_needs():
    kept = re.search(r"Table\.SelectColumns\(Typed, \{(.*?)\}\)", GUIDE_TEXT).group(1)
    needed = set(re.findall(r"fact_customers\[(\w+)\]", "".join(dax_blocks()))) | {"arm"}
    assert needed <= set(re.findall(r'"(\w+)"', kept))


# ---------------------------------------------------------------- DAX logic, mirrored

def measures(out, arm, margin=0.40, cost=0.10):
    """The measures of sections B, D and E for one email arm."""
    row = out["results_primary"].set_index("arm").loc[arm]
    lift, low, high = row.spend_lift, row.ci_low, row.ci_high
    threshold = cost / margin
    profit, profit_low = margin * lift - cost, margin * low - cost
    if profit <= 0:
        decision = "Do not send"
    elif lift > 0 and row.p_holm < 0.05 and profit_low > 0:
        decision = "Send"
    else:
        decision = "Test again"
    if low > threshold:
        verdict = "Pays back across the interval"
    elif high < threshold:
        verdict = "Loses across the interval"
    else:
        verdict = "Uncertain: interval includes break-even"
    divide = lambda spend: cost / spend if spend > 0 else None  # noqa: E731
    return {
        "profit_per_email": profit, "profit_ci_low": profit_low,
        "profit_ci_high": margin * high - cost,
        "breakeven_cost": margin * lift, "breakeven_cost_ci_low": margin * low,
        "breakeven_cost_ci_high": margin * high,
        "breakeven_margin": divide(lift), "breakeven_margin_ci_low": divide(high),
        "breakeven_margin_ci_high": divide(low),
        "breakeven_incremental_spend": threshold, "verdict": verdict, "decision": decision,
    }


def recommendation(out, margin, cost):
    """[Overall recommendation], written the way the DAX is written."""
    mens, womens = (measures(out, arm, margin, cost) for arm in EMAILS)
    diff = out["results_head_to_head"].set_index("metric").loc["mean_spend"]
    a, b = mens["decision"], womens["decision"]
    best = MENS if mens["profit_per_email"] >= womens["profit_per_email"] else WOMENS
    apart = (", but the data does not clearly separate them"
             if diff.ci_low <= 0 <= diff.ci_high else "")
    again = " and ".join(arm for arm, d in zip(EMAILS, (a, b)) if d == "Test again")
    if a == b == "Send":
        return f"Both qualify; prefer {best} (higher estimated profit){apart}"
    if a == "Send":
        return f"Send {MENS}"
    if b == "Send":
        return f"Send {WOMENS}"
    if again:
        return f"No email qualifies for Send; test again: {again}"
    return "Do not send either email"


def test_dax_logic_matches_every_profit_scenario(out):
    for row in stats("stats_profit").to_dict("records"):
        got = measures(out, row["arm"], row["margin"], row["cost_per_email"])
        for key, value in got.items():
            if isinstance(value, str):
                assert value == row[key], (row["arm"], row["margin"], row["cost_per_email"], key)
            else:
                assert value == pytest.approx(row[key], rel=1e-12, abs=1e-12), key


def test_dax_logic_matches_every_recommendation(out):
    for row in stats("stats_recommendations").itertuples():
        assert recommendation(out, row.margin, row.cost_per_email) == row.recommendation


def test_every_slider_position_gives_a_finite_answer(out):
    lowest, highest = 0.0, 0.0
    for margin in (m / 100 for m in range(20, 61)):
        for cost in (c / 100 for c in range(1, 51)):
            assert recommendation(out, margin, cost)
            for arm in EMAILS:
                got = measures(out, arm, margin, cost)
                assert all(v is not None and (isinstance(v, str) or np.isfinite(v))
                           for v in got.values())
        for arm in EMAILS:
            lowest = min(lowest, measures(out, arm, margin, 0.50)["profit_ci_low"])
            highest = max(highest, measures(out, arm, margin, 0.0)["profit_ci_high"])
    assert -0.55 < lowest and highest < 0.70  # the fixed chart axis in the build guide


def test_dax_lift_from_customers_matches_imported_lift(out):
    means = real_rows(out).groupby("arm").spend.mean()
    for row in out["results_primary"].itertuples():
        assert means[row.arm] - means[CONTROL] == pytest.approx(row.spend_lift, rel=1e-9)


def test_quoted_slider_spot_checks(out):
    for margin, cost in [(0.60, 0.10), (0.20, 0.10), (0.40, 0.50), (0.40, 0.10)]:
        assert recommendation(out, margin, cost) in GUIDE_TEXT


def test_quoted_expected_values(out):
    for arm in EMAILS:
        got = measures(out, arm)
        row = out["results_primary"].set_index("arm").loc[arm]
        money = lambda v: f"{'-' if v < 0 else ''}${abs(v):.3f}"  # noqa: E731
        quoted = [
            f"{money(row.spend_lift)} ({money(row.ci_low)} to {money(row.ci_high)})",
            f"{money(got['profit_per_email'])} ({money(got['profit_ci_low'])} to "
            f"{money(got['profit_ci_high'])})",
            money(got["breakeven_cost"]),
            f"{got['breakeven_margin']:.1%} ({got['breakeven_margin_ci_low']:.1%} to "
            f"{got['breakeven_margin_ci_high']:.1%})",
        ]
        for text in quoted:
            assert text in GUIDE_TEXT, (arm, text)
    assert f"`p_bh` = {out['results_interactions'].p_bh.min():.3f}" in GUIDE_TEXT


# ---------------------------------------------------------------- documents and theme

def dax_blocks():
    return re.findall(r"```dax\n(.*?)```", MEASURES_TEXT, re.S)


def test_dax_references_exist_and_are_defined_first(out):
    columns = {name: set(table.columns) for name, table in out.items()}
    columns.update({"Margin Assumption": {"Margin"}, "Cost Assumption": {"Email cost"},
                    "Cost Axis": {"Cost per email"}})
    defined = set()
    for block in dax_blocks():
        name, body = block.split("=", 1)
        assert body.count("(") == body.count(")"), name
        for quoted, plain, column in re.findall(r"(?:'([^']+)'|\b(\w+))\[([^\]]+)\]", body):
            table = quoted or plain
            assert column in columns[table], (name, table, column)
        for measure in re.findall(r"(?<![\w'])\[([^\]]+)\]", body):
            if measure != "Value":  # the column GENERATESERIES returns
                assert measure in defined, (name, measure)
        defined.add(name.strip())


def test_guide_only_uses_defined_measures():
    defined = {block.split("=", 1)[0].strip() for block in dax_blocks()}
    used = set(re.findall(r"`\[([^\]`]+)\]`", GUIDE_TEXT))
    assert used and used <= defined, used - defined


def test_power_query_blocks_match_the_csv_files(out):
    blocks = re.findall(r'DataFolder & "(\w+)\.csv".*?TransformColumnTypes\(Headers, \{(.*?)\}, "en-US"\)',
                        GUIDE_TEXT, re.S)
    assert {name for name, _ in blocks} == set(out)
    for name, body in blocks:
        typed = re.findall(r'\{"(\w+)", ([\w. ]+)\}', body)
        table = out[name]
        assert [column for column, _ in typed] == list(table.columns), name
        for column, kind in typed:
            expected = {"i": "Int64.Type", "f": "type number"}.get(table[column].dtype.kind, "type text")
            assert kind == expected, (name, column)


def test_theme_is_valid_and_uses_the_chart_colours():
    theme = json.loads((POWERBI / "theme.json").read_text(encoding="utf-8"))
    assert theme["name"]
    assert theme["dataColors"][:3] == [charts.COLORS[MENS], charts.COLORS[WOMENS], charts.MUTED]
    colours = theme["dataColors"] + [theme[k] for k in ("background", "foreground", "tableAccent")]
    assert all(re.fullmatch(r"#[0-9a-fA-F]{6}", c) for c in colours)
