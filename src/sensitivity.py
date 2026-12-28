"""Do two data quirks change the answer?  Run: python src/sensitivity.py

1. 6,562 rows exactly repeat an earlier row. They may be real, similar customers.
2. 12 customers spent exactly $499, the maximum, which may be a cap.

These are stress tests added after the main results. They do not replace them:
dropping customers because of what they spent is not a valid main analysis.
"""

import pandas as pd

import analysis

SOURCE_COLUMNS = ("recency, history_segment, history, mens, womens, zip_code, "
                  "newbie, channel, arm, visit, conversion, spend")


def sensitivity():
    customers = analysis.query(f"SELECT {SOURCE_COLUMNS} FROM customers ORDER BY customer_id")
    versions = {
        "All customers (main result)": customers,
        "Exact repeat rows dropped": customers.drop_duplicates(),
        "Customers who spent $499 dropped": customers[customers.spend != 499],
    }
    rows = []
    for name, table in versions.items():
        spend = table.groupby("arm").spend.agg(["mean", "var", "count"])
        tests = {arm: analysis.welch(*spend.loc[arm], *spend.loc[analysis.CONTROL])
                 for arm in analysis.EMAIL_ARMS}
        adjusted = analysis.holm([test["p_value"] for test in tests.values()])
        for (arm, test), p_holm in zip(tests.items(), adjusted):
            profit = analysis.BASE_MARGIN * test["difference"] - analysis.BASE_COST
            profit_low = analysis.BASE_MARGIN * test["ci_low"] - analysis.BASE_COST
            rows.append({
                "version": name, "arm": arm, "n": int(spend.loc[arm, "count"]),
                "spend_lift": test["difference"], "ci_low": test["ci_low"],
                "ci_high": test["ci_high"], "p_holm": p_holm,
                "profit_per_email": profit, "profit_ci_low": profit_low,
                "decision": analysis.decide(test["difference"], p_holm, profit, profit_low),
            })
    return pd.DataFrame(rows)


if __name__ == "__main__":
    table = sensitivity()
    table.to_csv(analysis.OUT_DIR / "stats_sensitivity.csv", index=False)
    print(table.round(3).to_string(index=False))
