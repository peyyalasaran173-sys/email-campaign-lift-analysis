# Product requirements: Email Campaign Lift Analysis

## Problem
A sales report shows that customers who got an email spent money. It does not show that the email caused the spending, because some of them would have bought anyway. This project measures the extra (incremental) effect by comparing emailed customers with a randomly chosen group that got no email.

## Audience and decision
A marketing manager deciding who gets the next email. They need to know:
- whether to send an email at all,
- which one (Mens or Womens),
- whether any customer group deserves a follow-up test,
- what cost and margin make sending worthwhile.

## Business questions
1. Did each email cause extra spend per customer compared with no email?
2. Did each email raise the visit rate and the purchase (conversion) rate?
3. How do the Mens and Womens emails compare with each other?
4. Does the effect differ between customer segments? (Exploratory.)
5. Under assumed margins and costs, does sending make money, and where is break-even?
6. How large must the next test be to detect a given lift?

## Data
Kevin Hillstrom's MineThatData e-mail dataset (2008): 64,000 customers who bought in the prior 12 months, randomly split into Mens E-Mail, Womens E-Mail and No E-Mail, tracked for two weeks. See [the data dictionary](03_data_dictionary.md).

### Scale-up (added 2026-12-27)
A further **936,000 simulated customers**, generated from the real data, bring the pipeline to **1,000,000 rows (64,000 real + 936,000 simulated)**. All findings and the recommendation still come from the real rows only. Rules: [the scale-up spec](06_scale_up_spec.md).

## In scope
- A local SQLite database, with metrics computed in numbered SQL files.
- Statistics in Python: validity checks, significance tests, confidence intervals, segment analysis, test planning.
- Profit and break-even scenarios.
- A notebook that tells the story.
- A five-page Power BI dashboard, with a guide to opening it.
- README.
- Scale-up: 936,000 simulated customers, SQL and Power BI on all 1,000,000 rows, every row labelled `Real` or `Simulated`.

## Out of scope
- Bayesian models, ad platform connectors, a web app.
- Predictive or uplift modelling.
- Cloud hosting or scheduled pipelines.
- Statistical tests, intervals, profit decisions or recommendations from simulated or combined rows.

## Deliverables
| Deliverable | Location |
|---|---|
| Project documents | `docs/` |
| SQL files | `sql/` |
| Simulated customers (936,000) | `data/simulated/` |
| Scale results and comparison chart | `data/processed/scale_*.csv`, `reports/figures/06_real_vs_simulated.png` |
| Python code | `src/` |
| Tests | `tests/` |
| Database and processed data | `data/processed/` |
| Analysis notebook | `notebooks/` |
| Charts | `reports/figures/` |
| Power BI dashboard, its data and guide | `powerbi/` |
| Dashboard as a PDF | `reports/` |
| README | project root |

## Success criteria
- The whole analysis reruns from the untouched raw CSV with `python run_all.py`.
- Row and arm counts match the spec, and tests pass.
- The 1,000,000 rows are 64,000 real and 936,000 simulated, and real results are the same as without the simulated rows.
- SQL and Python agree on the metrics.
- Every primary result has an estimate, a 95% confidence interval and a Holm-adjusted p-value.
- The recommendation follows the decision rule in [the analysis plan](04_analysis_plan.md).
- Every profit figure is labelled as an assumption-based scenario.

## Assumptions
- Assignment to the three arms was random, as the source states. The balance checks look for signs that it was not.
- The `spend` column covers the two-week window for each customer. The source does not name a currency; we treat it as US dollars.
- Margin (base 40%) and cost per email (base $0.10) are invented scenarios, not data.
- One customer's email does not affect another customer's spending.

## Risks and limits
| Risk or limit | What we do |
|---|---|
| Old data (2008), one unnamed retailer | Say results may not transfer to today |
| One send, two-week window | Make no claims about long-term or repeat-send effects |
| No unsubscribes or real costs | Treat profit as scenarios only |
| Few purchasers, so spend is very skewed and noisy | Report intervals and cross-check with a bootstrap |
| Many segments invite false positives | Label exploratory, test interactions, adjust for multiple tests |
| Some outcome averages were seen before the plan was written | Disclose it (see the honesty note) |
| No open or click data | Cannot say why an email worked |
| Simulated rows mistaken for real customers, or a million rows mistaken for stronger evidence | Separate table, `data_source` on every row, say "simulated" wherever those rows are used, no inference from them |
