# Email Campaign Lift Analysis

## The business problem

A retailer sends marketing emails to its past customers, and some of those customers go on to buy. The sales report makes the emails look successful, but it cannot show how many of those customers would have bought without one. If the retailer gives the emails credit for every sale, it may keep paying for emails that add little or nothing.

Before planning the next campaign, the marketing manager needs to know:

1. **Did the emails cause customers to spend more**, or would they have spent the same anyway?
2. **Is the extra spend worth the cost** of sending the emails?
3. **Which email should be sent next**, and to whom?

This project answers those questions with data from a real experiment in which some customers were deliberately sent no email, so there is a fair comparison.

## The answer in brief

**Finding:** both emails caused extra spend. In a randomized test of 64,000 customers over two weeks, the men's email added about **$0.77** of spend per customer and the women's email about **$0.42**, compared with getting no email.

**Recommendation:** **roll out** the men's email. **Retest** the women's email with a larger group **before rollout**. This rests on an **assumed** 40% margin and $0.10 cost per email, which are not in the data.

**Data:** every finding and the recommendation come from the **64,000 real customers**. To show that the pipeline works at a larger size, it is also run on 1,000,000 rows, of which **936,000 are simulated** and are not evidence about the emails.

## How the experiment answers it

In 2008 a retailer split 64,000 past customers at random into three groups: one received an email featuring men's products, one received an email featuring women's products, and one received nothing. Because the split was random, the group with no email shows what customers would have done anyway. The difference between the groups is the extra spend the email caused, known as **lift**.

*Data: the public MineThatData email test (Kevin Hillstrom, 2008).*

| Business question | Short answer |
|---|---|
| Did the emails cause extra spend? | Yes, both did. |
| Is the extra spend worth the cost? | For the men's email, yes under the assumed margin and cost. For the women's email, a small loss is still possible. |
| How much can one email cost before it loses money? | About $0.31 for the men's email and $0.17 for the women's, at a 40% margin. |
| Should certain customers be targeted? | Not yet. No group stood out clearly enough. |
| What should happen next? | Confirm the real margin and cost, roll out the men's email with a no-email comparison group, and retest the women's email with more customers. |

### How the work was done

1. **SQL** loads the raw file, cleans it, checks its quality and calculates the results for each group.
2. **Python** tests whether the differences are real or could be chance, and measures how uncertain they are.
3. **A decision rule**, written before the full analysis, turns the numbers into roll out, retest or do not send.
4. **Power BI** presents the findings to a marketing manager, with dropdowns to try other margins and costs.
5. **211 automated tests** check the data, the calculations and the exported results.

**Contents:** [Dashboard](#dashboard) | [Results](#results) | [Method](#method) | [Tools](#tools) | [Run it](#run-it) | [Scale check](#the-1000000-row-scale-check) | [Limits](#limits)

## Dashboard

All five pages of the Power BI dashboard are shown below. Ways to view it:

- **On this page:** the images below. Nothing to install.
- **As a PDF:** [email_campaign_dashboard.pdf](reports/email_campaign_dashboard.pdf), one page per dashboard page. No Power BI needed.
- **Interactive:** download [email_campaign_executive.pbix](powerbi/email_campaign_executive.pbix) and open it in the free Power BI Desktop (Windows). The data is included and the dropdowns work. GitHub cannot preview `.pbix` files, so use the download button on the file's page.

### 1. Summary

The men's email more than doubled average spend per customer against no email ($1.42 against $0.65), so it is marked to roll out, while the women's email is marked to retest before rollout.

![Dashboard page 1, Summary: extra sales, estimated profit, recommendation and next steps](reports/figures/executive_page_1.png)

### 2. Profitability

At an assumed 40% margin, the men's email breaks even at a cost of about $0.31 per email and the women's email at about $0.17, and both assumptions can be changed in the dashboard.

![Dashboard page 2, Profitability: margin and cost dropdowns, profit by cost per email and a decision grid](reports/figures/executive_page_2.png)

### 3. Customer groups

None of the 12 group comparisons was clear enough to act on, so there is no basis yet for targeting particular customers.

![Dashboard page 3, Customer groups: extra sales per 1,000 customers by months since purchase](reports/figures/executive_page_3.png)

### 4. Method

The analysis is set out in six steps, each with the reason for it, followed by the limits of the test.

![Dashboard page 4, Method: the analysis steps and the limits of the test](reports/figures/executive_page_4.png)

### 5. Statistics

This page gives the estimates, confidence ranges and adjusted p-values behind the findings, with the simulated scale check kept separate and labelled.

![Dashboard page 5, Statistics: test results and the data scale check](reports/figures/executive_page_5.png)

## Results

Real customers only (64,000).

| Two weeks after the send | Men's email | Women's email | No email |
|---|---|---|---|
| Customers | 21,307 | 21,387 | 21,306 |
| Visit rate | 18.28% | 15.14% | 10.62% |
| Purchase rate | 1.25% | 0.88% | 0.57% |
| Mean spend per customer | $1.42 | $1.08 | $0.65 |
| **Extra spend vs no email** | **$0.77** | **$0.42** | |
| 95% confidence interval | $0.49 to $1.05 | $0.17 to $0.68 | |
| p-value (Holm-adjusted) | below 0.001 | 0.001 | |
| *Scenario:* extra profit per email | $0.21 ($0.09 to $0.32) | $0.07 (-$0.03 to $0.17) | |

![Extra spend per customer for each email with 95% confidence intervals](reports/figures/01_spend_lift.png)

Each marker is the best estimate and each line is its 95% confidence range. Both ranges sit fully above zero, so chance alone is an unlikely explanation for the extra spend.

### Break-even (scenario, not data)

Extra profit per email = margin x extra spend - cost per email.

| At the assumed base case | Men's email | Women's email |
|---|---|---|
| Approximate cost per email at break-even (40% margin) | $0.31 ($0.19 to $0.42) | $0.17 ($0.07 to $0.27) |
| Lowest margin that still breaks even ($0.10 per email) | about 13% | about 24% |

Both emails need $0.25 of extra spend per customer to break even. The whole interval for the men's email is above that. The interval for the women's email includes it, so although its spend lift is statistically significant, its profit is uncertain.

The recommendation changes with the assumptions. At a $0.01 cost both emails qualify at every margin tried (20% to 60%). At $0.50 neither does. A real decision needs the real margin and cost.

## Method

1. **Design:** customers were randomly assigned to the men's email, the women's email or no email, so the no-email group shows what would have happened anyway.
2. **Checks first:** group sizes match equal thirds (sample ratio mismatch p = 0.90), the groups looked alike before the send (largest standardized mean difference 0.016, limit 0.1), and all data quality rules pass.
3. **Primary metric:** mean spend per customer, including everyone who spent nothing.
4. **Tests:** Welch t-test and 95% CI for spend, cross-checked with a 10,000-resample bootstrap ($0.49 to $1.06 men's, $0.17 to $0.68 women's). Two-proportion z-tests for visit and purchase rates. Holm correction across the two primary comparisons.
5. **Head to head (secondary):** the men's email beat the women's email on spend by $0.35 (95% CI $0.03 to $0.66).
6. **Segments (exploratory):** none of the 12 interaction tests passed Benjamini-Hochberg correction, so there is no evidence yet for targeting a particular group.
7. **Next test:** with 80% power, this test size could detect a spend lift of about $0.31 per customer. Detecting $0.10 would need about 210,562 customers per group.

### Did some customers respond more than others?

![Extra spend by customer group for each email, with 95% confidence intervals](reports/figures/03_segments_exploratory.png)

Some groups look stronger, but their ranges are wide and mostly overlap. After adjusting for the number of comparisons, none of the differences was clear. Acting on the best-looking group would risk chasing luck.

### How large should the next test be?

![Customers needed per group to detect lifts of different sizes](reports/figures/05_sample_size.png)

Smaller effects need far more customers to detect: halving the effect takes about four times as many. This is why the women's email needs a larger retest.

Details: [notebook](notebooks/email_campaign_analysis.ipynb), [analysis plan](docs/04_analysis_plan.md), [data dictionary](docs/03_data_dictionary.md), [requirements](docs/01_prd.md). The data files and code use the source labels `Mens E-Mail`, `Womens E-Mail` and `No E-Mail`.

## Tools

| Tool | Used for |
|---|---|
| SQL (SQLite) | Loading, cleaning, data quality and balance checks, metrics by arm and segment, profit grid and customer value deciles (CTEs, views, `CASE`, window functions), and a covering index on the large table. See [`sql/`](sql/). |
| Python | Significance tests, confidence intervals, bootstrap, multiple-test corrections, sample sizes, the decision rule, charts and automated tests. See [`src/`](src/) and [`tests/`](tests/). |
| Power BI | The five-page dashboard above, for a marketing manager. Its values were checked against the Python results. See the [build guide](powerbi/BUILD_GUIDE.md). |

## Run it

With Python 3.12:

```bash
git clone https://github.com/peyyalasaran173-sys/email-campaign-lift-analysis.git
cd email-campaign-lift-analysis
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt
python run_all.py                # rebuilds every result and chart, about 2 minutes
python -m pytest -q              # 211 tests, about 2 to 3 minutes
```

The real data is included, so there is nothing else to download. To open the dashboard, see [Dashboard](#dashboard).

## The 1,000,000-row scale check

**64,000 rows are real. 936,000 are simulated.** Simulated customers are generated from the real data, are not real people and add no evidence about the emails. All findings come from the 64,000 real customers.

![Real and simulated customers compared on profile and outcomes](reports/figures/06_real_vs_simulated.png)

The simulated customers closely match the real ones because they were built to. How the rows are made, kept apart and checked, with the index timing, is in the [scale-up spec](docs/06_scale_up_spec.md).

## Limits

- 2008 data from one unnamed retailer, one send and a two-week window. Results may not transfer to today.
- The 936,000 simulated rows add no evidence and make no estimate more precise.
- No margin or email cost in the data, so every profit figure is an assumption. The source names no currency; US dollars are assumed.
- No information on unsubscribes, email fatigue or long-term effects.
- Applies to customers who had bought in the previous 12 months.
- Only 578 customers spent anything, so spend is noisy, especially within segments.
- 6,562 rows are exact copies of an earlier row. There is no customer id, so they cannot be checked and are kept. Dropping them, or dropping the 12 customers who spent the $499 maximum, does not change the recommendation (`src/sensitivity.py`).

**A note on the process:** some early averages from about half of the data were seen before the analysis plan was written. The plan was therefore not made completely blind to the results.

## License

The code is under the [MIT License](LICENSE). The MineThatData email dataset is not covered by it and belongs to its original publisher.
