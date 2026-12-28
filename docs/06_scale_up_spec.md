# Scale-up spec: 1,000,000 rows (64,000 real + 936,000 simulated)

Adds to `00_project_spec.md`; where they differ on scale, this file wins.

## Decisions (fixed)
1. The REAL 64,000 lead. Headline results, tests, profit, break-even and the recommendation come only from real rows and must not change.
2. SQL and Power BI run on all 1,000,000 rows to show the pipeline works at scale.
3. Simulated customers have the same columns as real ones. No invented fields.
4. Every row carries `data_source` = `Real` or `Simulated`. Every output, chart, page and text that uses simulated rows says so. Never call the 1M rows real customers, and never use them as evidence that the emails worked.

## Simulated data
- 936,000 rows, fixed seed, written to `data/simulated/`. `data/raw/` is never modified. customer_id continues from 64,001.
- Profiles: keep the real joint pattern between columns (for example, resample real profiles, then vary `history` within its own band). Keep the $29.99 floor share. `history_segment` must match `history`; at least one of mens/womens is 1; valid ranges as in the data dictionary.
- Arm: assigned at random with equal probability, independent of profile.
- Outcomes: generated per arm from patterns estimated on the real data, with visit >= conversion, and spend > 0 only if conversion = 1. Spend within the real range (29.99 to 499).
- Keep the method simple enough to explain in one minute, and document it, including what it cannot capture.
- Because outcomes are generated from the real estimates, similar lifts in the simulated rows are true by construction. They are a pipeline check, not a confirmation.

## Statistics on the 1M rows
- Descriptive metrics by data_source x arm are fine. Do NOT report p-values, confidence intervals, profit decisions or recommendations from simulated or combined rows as findings.

## As built

**64,000 rows are real. 936,000 are simulated.** The point is to show that the SQL pipeline works at a larger size, not to learn anything new about the emails. All findings come from the 64,000 real customers.

- **How they are made:** copy a random real customer's pre-send columns, nudge past spend by a few percent within the same band, assign an arm at random, then copy visit, purchase and spend from a real look-alike in that arm. Fixed seed. See `src/simulate_customers.py`.
- **How they are kept apart:** they live in their own table, `customers_simulated`. The view `customers_all` stacks both and labels every row `Real` or `Simulated`. The headline SQL (files 01 to 08) and the Python statistics read real rows only.
- **How they are checked:** row counts and data quality rules for both sources, profile comparisons with the real data, and tests in `tests/test_scale.py`.
- **What it does not show:** similar lifts in the simulated rows are true by construction. No p-values, intervals, profit figures or decisions are taken from simulated or combined rows. The method cannot create new kinds of customer or new spend amounts.

![Real compared with simulated customers: profiles and outcomes](../reports/figures/06_real_vs_simulated.png)

**Index timing.** One query (`SELECT * FROM v_scale_audience`: recent customers with $500 or more past spend, by channel) took a median of **about 150 ms without** the index `idx_simulated_history` and **about 50 ms with** it (7 runs each, on this laptop, database on the local disk). This is one selective query, not a general speed-up, and the figures change between runs and machines. The last build's figures are in `data/processed/scale_query_timings.csv`.

### Files

| File | What it holds |
|---|---|
| `src/simulate_customers.py` | Creates the simulated customers |
| `data/simulated/simulated_customers.csv` | The 936,000 simulated rows (about 89 MB, rebuildable) |
| `sql/09_simulated_schema.sql` to `sql/14_scale_queries.sql` | Simulated table, `customers_all`, quality, profile, metrics and audience queries, index |
| `data/processed/scale_*.csv` | Results that include simulated rows |
| `src/scale_chart.py`, `reports/figures/06_real_vs_simulated.png` | Comparison chart |
| `tests/test_scale.py` | Checks for the simulated rows and the large database |
| `docs/06_scale_up_spec.md` | This file: rules and details for the scale-up |
