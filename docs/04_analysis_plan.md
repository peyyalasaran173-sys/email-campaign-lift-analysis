# Analysis plan

## Honesty note
During the download check, arm-level averages for visit, conversion and spend from roughly the first half of the file were seen before this plan was written. This plan is therefore **not a blind pre-registration**.

## Design
Randomized test with three arms: Mens E-Mail, Womens E-Mail, No E-Mail. The unit is the customer. Every customer stays in the arm they were assigned to, whether or not they visited or bought.

## Hypotheses
For each email arm compared with No E-Mail:
- H0: mean spend per customer is the same.
- H1: mean spend per customer is different (two-sided).

Two-sided, because an email could also reduce spending and we would want to know.

## Metrics
| Level | Metric |
|---|---|
| Primary | Incremental spend per customer: mean spend (arm) - mean spend (No E-Mail), all customers including zeros |
| Secondary | Conversion rate lift, in percentage points and relative % |
| Secondary | Visit rate lift, in percentage points and relative % |
| Secondary | Mens E-Mail vs Womens E-Mail, on the same metrics |

We do not use revenue per purchaser as evidence of causal effect. The email can change who purchases, so purchasers in two arms are no longer comparable groups.

## Checks before looking at effects
| Check | Method | Flag | Why |
|---|---|---|---|
| Sample ratio mismatch | Chi-square test of arm counts against equal thirds | p < 0.001 | A broken split suggests broken randomization or logging. The strict cut-off avoids false alarms |
| Covariate balance | SMD for every "before" column, each email arm vs No E-Mail; categories as 0/1 columns | absolute SMD > 0.1 | Shows whether groups were alike at the start. SMD does not grow just because the sample is large |

SMD = (mean in email arm - mean in control) / sqrt((variance in email arm + variance in control) / 2).

If a check fails, stop and investigate before interpreting any effect.

## Tests and why
| Question | Method | Why |
|---|---|---|
| Spend difference | Welch t-test with 95% CI | "I compare means because total revenue depends on the mean. Welch does not assume equal variances." |
| Is the spend CI trustworthy? | Bootstrap CI, 10,000 resamples, seed 42 | "Spend is mostly zeros with a long tail, so I check the formula-based interval against resampling." |
| Rate differences | Two-proportion z-test; 95% CI for the difference | "The outcome is yes/no and the groups are large, so the normal approximation works." |
| Two primary comparisons | Holm correction | "Two chances to win means more false positives. Holm controls that and is less strict than Bonferroni." |

Why not Mann-Whitney for spend: it does not test the difference in means, which is what the profit calculation needs.

- The z-test uses the pooled rate for the p-value and unpooled rates for the CI.
- Alpha is 0.05, two-sided. Holm: compare the smaller p-value with 0.025; only if it passes, compare the other with 0.05.
- The 95% CIs are not adjusted for Holm, so a CI can exclude zero while the adjusted p-value is just above 0.05. The decision rule requires both to pass.
- Secondary results are reported with unadjusted p-values and CIs, labelled as secondary. They support the story; they do not decide it.

## Segment analysis (exploratory)
Segments use only "before" columns:

| Variable | Levels |
|---|---|
| Recency band | 1-3, 4-6, 7-9, 10-12 months |
| History segment | the 7 source bands |
| Channel | Web, Phone, Multichannel |
| Area (`zip_code`) | Urban, Suburban, Rural |
| Newbie | 0, 1 |
| Prior category | Mens only, Womens only, Both |

Rules:
1. For each level and email arm, report n (email and control), spend lift and 95% CI. Conversion and visit lifts may be shown as description.
2. Test whether the lift differs across levels (treatment x segment interaction) on spend, one test per variable per email arm: 12 tests.
3. The interaction test compares each level's lift with the precision-weighted average lift: Q = sum of w x (level lift - weighted average)², where w = 1 / standard error² of that level's lift. Under no difference, Q follows a chi-square distribution with (levels - 1) degrees of freedom.
4. Apply Benjamini-Hochberg at 0.05 across the 12 tests. It limits the expected share of false discoveries.
5. "Significant in one segment but not in another" is **not** evidence of a difference. Only the interaction test speaks to that.
6. Any segment finding is an idea for the next test, not a proven targeting rule. Small segments have wide intervals.

## Profit and break-even (assumptions, not data)
The data has no margin or cost. Label every figure here as a scenario.

- Base case: margin m = 40%, cost c = $0.10 per email.
- Margin grid: 20, 30, 40, 50, 60%. Cost grid: $0.01, 0.05, 0.10, 0.25, 0.50.
- D = incremental spend per customer, with 95% CI [L, U].

| Quantity | Formula | Interval |
|---|---|---|
| Incremental profit per email | m x D - c | [m x L - c, m x U - c] |
| Break-even cost per email | m x D | [m x L, m x U] |
| Break-even margin | c / D | [c / U, c / L] |
| Break-even incremental spend | c / m | A fixed threshold with no sampling error; compare D and [L, U] with it |

- Break-even margin has no meaning if D is zero or negative. If L is zero or negative, the upper end has no limit. A result above 100% means the email cannot break even.
- Assumes the same margin on all incremental spend and no other costs (discounts, unsubscribes, fatigue).

## Planning the next test
80% power, alpha 0.05 two-sided, equal arm sizes. z(alpha/2) = 1.96, z(beta) = 0.84.

- Spend: n per arm = 2 x sd² x (1.96 + 0.84)² / lift².
- Conversion: n per arm = (1.96 x sqrt(2 x p x (1-p)) + 0.84 x sqrt(p0 x (1-p0) + p1 x (1-p1)))² / lift², where p0 is the baseline, p1 = p0 + lift and p = (p0 + p1) / 2.
- Baseline rate and spend standard deviation come from the No E-Mail arm.
- Lifts to tabulate (planning choices): conversion +0.1, 0.2, 0.3, 0.5, 1.0 percentage points; spend +$0.10, 0.25, 0.50, 0.75, 1.00.
- MDE (smallest lift this test could reliably detect) at about 21,300 per arm: for spend, (1.96 + 0.84) x sd x sqrt(2 / n). For conversion, solve the formula above for the lift.
- This is planning for one comparison. A next test with two primary comparisons would need somewhat more customers to allow for the correction.

## Decision rule
Applied separately to each email, using the base case:

| Result | Recommendation |
|---|---|
| Spend lift positive, Holm-adjusted p < 0.05, and lower CI bound of incremental profit above 0 | **Send** |
| Estimated incremental profit above 0, but either of the other conditions fails | **Test again** with a larger sample |
| Estimated incremental profit 0 or below | **Do not send** |

- If both emails qualify for Send, prefer the one with the higher estimated profit. If the Mens vs Womens CI includes zero, say the data does not clearly separate them.
- Show how the recommendation changes across the margin and cost grid.
- Do not exclude or target segments on exploratory results alone.
- The recommendation applies to customers like these: purchased in the prior 12 months, one send, two-week window.

## Limits
2008 data from one unnamed retailer, a two-week window and one send. No costs, unsubscribes or long-term effects. Results may not transfer to today.

## Addendum, 2026-12-27: simulated rows
936,000 simulated customers were added to show the pipeline on 1,000,000 rows (64,000 real + 936,000 simulated). **Simulated rows are never used for inference.** All tests, confidence intervals, profit and break-even figures, segment results, test planning and the decision rule use the 64,000 real customers only. Simulated or combined rows are reported only as descriptive figures split by `data_source`. The rules above are unchanged.
