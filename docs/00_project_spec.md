# Project spec: Email Campaign Lift Analysis

Audience: a marketing manager deciding who gets the next email.
Question: did the emails cause extra spend, or would customers have bought anyway?
Out of scope: Bayesian models, ad connectors and an app.
Everything runs locally. SQL is a main deliverable, not a side step: SQL computes the metrics, Python does the statistics.

## Data
- `data/raw/hillstrom_email.csv`, never modified. SHA256 `0e5893329d8b93cefecc571777672028290ab69865718020c78c7284f291aece`.
- Source: Kevin Hillstrom, MineThatData, 2008. https://blog.minethatdata.com/2008/03/minethatdata-e-mail-analytics-and-data.html
- 64,000 customers who purchased in the prior 12 months, randomized to three arms, outcomes tracked for two weeks. Retailer not named.
- Verified counts: Mens E-Mail 21,307; Womens E-Mail 21,387; No E-Mail 21,306. No blanks.
- Columns: recency, history_segment, history, mens, womens, zip_code, newbie, channel, segment, visit, conversion, spend.
- Quirks: zip_code is spelled `Surburban` in the source (clean to `Suburban`); history_segment labels contain commas (use a real CSV parser); no customer id (generate `customer_id` from row order); no email cost or margin; no open/click data.

## Metrics
- PRIMARY: incremental spend per customer = mean spend (arm) - mean spend (No E-Mail), over ALL customers in the arm, including zero spenders.
- Secondary: purchase (conversion) rate lift, visit rate lift, in percentage points and relative %.
- Never use "revenue per purchaser" as evidence of causal effect: it conditions on an outcome.

## Statistics
- Two primary comparisons: Mens vs No E-Mail, Womens vs No E-Mail. alpha 0.05, two-sided, Holm correction across the two.
- Spend: Welch t-test and 95% CI, cross-checked with a bootstrap CI (10,000 resamples, seed 42, vectorised or via multinomial counts, under a minute).
- Rates: two-proportion z-test, 95% CI for the difference.
- Mens vs Womens directly: secondary comparison, reported with its CI.
- Checks first: sample ratio mismatch (chi-square on equal thirds) and covariate balance (standardized mean differences, flag |SMD| > 0.1).
- Segments are EXPLORATORY: recency band (1-3, 4-6, 7-9, 10-12 months), history_segment, channel, zip_code, newbie, prior category (mens only, womens only, both). Report n, lift and CI for each arm; test treatment x segment interactions; Benjamini-Hochberg across the interaction tests. "Significant here but not there" is NOT evidence of a difference.

## Profit scenarios (ASSUMPTIONS, not data; label them everywhere)
- Base: 40% margin, $0.10 per email. Margin grid 20/30/40/50/60%. Cost grid $0.01/0.05/0.10/0.25/0.50.
- Incremental profit per email = margin x incremental spend - cost.
- Break-even cost per email = margin x incremental spend. Break-even margin = cost / incremental spend. Break-even incremental spend = cost / margin.
- Carry the spend CI through to each of these.

## Future test planning
- 80% power, alpha 0.05 two-sided, 1:1 arms. Sample size per arm for a range of lifts in conversion rate and in spend per customer, plus the MDE at this test's arm size.

## Limits to state
2008, one unnamed retailer, two-week window, one send; no costs, unsubscribes or long-term effects. Results may not transfer to today.

## Honesty note
During the download check, arm-level averages for visit, conversion and spend from roughly the first half of the file were seen before this plan was written. The plan is therefore not a blind pre-registration.

## Technical conventions
- SQLite at `data/processed/campaign.db`; SQL lives in numbered `.sql` files, run through Python's `sqlite3` (assume no sqlite3 CLI). SQLite has no STDDEV: compute sample variance from sums.
- Arm labels in outputs: `Mens E-Mail`, `Womens E-Mail`, `No E-Mail`.
- Python venv outside the slow Windows drive: `$HOME/.venvs/email-campaign`. Project path contains a space: quote it.
