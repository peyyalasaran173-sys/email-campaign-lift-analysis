# DAX measures for the executive report

Used only by `report_executive/` (built by `src/build_executive_report.py`). They add wording, colour, unit conversions and table text on top of the measures in `measures.dax.md`. No analysis measure is changed.

"Per 1,000" means the existing per-customer figure multiplied by 1,000. It is a change of unit, not a forecast.

Expected values assume a 40% margin and $0.10 per email. They are recomputed from the exported CSV files by `src/check_executive_report.py`.

Margin and cost are **assumptions**. The data contains neither.

## Measures

### Decision colour

Status colour for the Decision wording: green Send, amber Test again, dark grey otherwise.

- Format: `Text (none)`
- Expected: `#1b6e3a` `#8a5300`

```dax
Decision colour =
SWITCH ( [Decision], "Send", "#1b6e3a", "Test again", "#8a5300", "#44505f" )
```

### Grid colour

Background of one cell of the decision grid: green if either email is Send, else amber if either is Test again, else grey. The cell text carries the words.

- Format: `Text (none)`
- Expected: `#dcefe0` `#fbeccb` `#e6e9ee`

```dax
Grid colour =
VAR Mens = SELECTEDVALUE ( results_scenarios[mens_decision] )
VAR Womens = SELECTEDVALUE ( results_scenarios[womens_decision] )
RETURN
    SWITCH (
        TRUE (),
        ISBLANK ( Mens ), BLANK (),
        Mens = "Send" || Womens = "Send", "#dcefe0",
        Mens = "Test again" || Womens = "Test again", "#fbeccb",
        "#e6e9ee"
    )
```

### Extra sales per 1,000

Extra spend per 1,000 customers emailed, compared with no email.

- Format: `\$#,0;-\$#,0;\$0`
- Expected: `$770` `$424`

```dax
Extra sales per 1,000 =
IF ( NOT ISBLANK ( [Spend lift] ), [Spend lift] * 1000 )
```

### Extra sales per 1,000 low

Low end of the 95% confidence range.

- Format: `\$#,0;-\$#,0;\$0`
- Expected: `$485` `$169`

```dax
Extra sales per 1,000 low =
IF ( NOT ISBLANK ( [Spend lift CI low] ), [Spend lift CI low] * 1000 )
```

### Extra sales per 1,000 high

High end of the 95% confidence range.

- Format: `\$#,0;-\$#,0;\$0`
- Expected: `$1,055` `$680`

```dax
Extra sales per 1,000 high =
IF ( NOT ISBLANK ( [Spend lift CI high] ), [Spend lift CI high] * 1000 )
```

### Profit per 1,000

Estimated profit per 1,000 customers emailed at the assumed margin and cost.

- Format: `\$#,0;-\$#,0;\$0`
- Expected: `$208` `$70`

```dax
Profit per 1,000 =
IF ( NOT ISBLANK ( [Profit per email] ), [Profit per email] * 1000 )
```

### Spend per customer

Average spend per customer in one group, zeros included.

- Format: `\$#,0.00;-\$#,0.00;\$0.00`
- Expected: `$1.42` `$1.08` `$0.65`

```dax
Spend per customer =
[Mean spend]
```

### Extra spend per customer

Extra spend per customer compared with no email.

- Format: `\$#,0.00;-\$#,0.00;\$0.00`
- Expected: `$0.77` `$0.42`

```dax
Extra spend per customer =
[Spend lift]
```

### Break-even cost per email

Highest cost per email at which the estimate still breaks even.

- Format: `\$#,0.00;-\$#,0.00;\$0.00`
- Expected: `$0.31` `$0.17`

```dax
Break-even cost per email =
[Break-even cost]
```

### Sales confidence note

Range under the first headline figure, naming the confidence level.

- Format: `Text (none)`
- Expected: `95% confidence range: $485 to $1,055`

```dax
Sales confidence note =
IF (
    NOT ISBLANK ( [Spend lift] ),
    "95% confidence range: " & FORMAT ( [Extra sales per 1,000 low], "$#,0;-$#,0" ) & " to " & FORMAT ( [Extra sales per 1,000 high], "$#,0;-$#,0" )
)
```

### Sales range note

Range under an extra sales figure.

- Format: `Text (none)`
- Expected: `Range: $169 to $680`

```dax
Sales range note =
IF (
    NOT ISBLANK ( [Spend lift] ),
    "Range: " & FORMAT ( [Extra sales per 1,000 low], "$#,0;-$#,0" ) & " to " & FORMAT ( [Extra sales per 1,000 high], "$#,0;-$#,0" )
)
```

### Profit range note

Range under an estimated profit figure.

- Format: `Text (none)`
- Expected: `Range: $94 to $322`

```dax
Profit range note =
IF (
    NOT ISBLANK ( [Spend lift] ),
    "Range: " & FORMAT ( [Profit per email CI low] * 1000, "$#,0;-$#,0" ) & " to " & FORMAT ( [Profit per email CI high] * 1000, "$#,0;-$#,0" )
)
```

### Break-even range note

Range under the break-even cost figure.

- Format: `Text (none)`
- Expected: `Range: $0.19 to $0.42`

```dax
Break-even range note =
IF (
    NOT ISBLANK ( [Spend lift] ),
    "Range: " & FORMAT ( [Margin value] * [Spend lift CI low], "$0.00" ) & " to " & FORMAT ( [Margin value] * [Spend lift CI high], "$0.00" )
)
```

### Summary assumption line

The one place page 1 states its assumptions.

- Format: `Text (none)`
- Expected: `Profit and break-even figures assume a 40% margin and $0.10 per email. Extra sales are compared with customers who received no email.`

```dax
Summary assumption line =
"Profit and break-even figures assume a " & FORMAT ( [Margin value], "0%" ) & " margin and "
    & FORMAT ( [Cost value], "$0.00" ) & " per email. Extra sales are compared with customers who received no email."
```

### Recommendation headline

The decision for one email in plain words.

- Format: `Text (none)`
- Expected: `Men's email: roll out` `Women's email: retest before rollout`

```dax
Recommendation headline =
IF (
    NOT ISBLANK ( [Spend lift] ),
    SELECTEDVALUE ( dim_arm[group_label] ) & ": "
        & SWITCH ( [Decision], "Send", "roll out", "Test again", "retest before rollout", "Do not send", "do not send" )
)
```

### Recommendation reason

One line explaining the decision.

- Format: `Text (none)`
- Expected: `Estimated profit stays positive across the whole range.` `Estimated profit is positive, but a small loss is possible.`

```dax
Recommendation reason =
VAR Profit = [Profit per email]
VAR Low = [Profit per email CI low]
RETURN
    IF (
        NOT ISBLANK ( [Spend lift] ),
        SWITCH (
            [Decision],
            "Send", "Estimated profit stays positive across the whole range.",
            "Test again",
                IF (
                    Low > 0,
                    "Estimated profit is positive, but the result needs a larger test.",
                    "Estimated profit is positive, but a " & IF ( ABS ( Low ) < Profit, "small " ) & "loss is possible."
                ),
            "Do not send", "Estimated profit is zero or below at these values."
        )
    )
```

### Selected values line

The assumptions behind the live recommendation.

- Format: `Text (none)`
- Expected: `Assumes a 40% margin and $0.10 per email.`

```dax
Selected values line =
VAR MensSends =
    CALCULATE ( [Decision], REMOVEFILTERS ( dim_arm ), dim_arm[arm] = "Mens E-Mail" ) = "Send"
VAR WomensSends =
    CALCULATE ( [Decision], REMOVEFILTERS ( dim_arm ), dim_arm[arm] = "Womens E-Mail" ) = "Send"
VAR MensProfit =
    CALCULATE ( [Profit per email], REMOVEFILTERS ( dim_arm ), dim_arm[arm] = "Mens E-Mail" )
VAR WomensProfit =
    CALCULATE ( [Profit per email], REMOVEFILTERS ( dim_arm ), dim_arm[arm] = "Womens E-Mail" )
RETURN
    "Assumes a " & FORMAT ( [Margin value], "0%" ) & " margin and " & FORMAT ( [Cost value], "$0.00" )
        & " per email."
        & IF (
            MensSends && WomensSends,
            " Both qualify, and the " & IF ( MensProfit >= WomensProfit, "men's", "women's" )
                & " email has the higher estimated profit."
        )
```

### Email comparison sentence

Men's email against women's email.

- Format: `Text (none)`
- Expected: `The men's email brought in $345 more per 1,000 customers than the women's email (range $33 to $658).`

```dax
Email comparison sentence =
VAR Diff =
    CALCULATE ( SELECTEDVALUE ( results_head_to_head[difference] ), results_head_to_head[metric] = "mean_spend" )
VAR Low =
    CALCULATE ( SELECTEDVALUE ( results_head_to_head[ci_low] ), results_head_to_head[metric] = "mean_spend" )
VAR High =
    CALCULATE ( SELECTEDVALUE ( results_head_to_head[ci_high] ), results_head_to_head[metric] = "mean_spend" )
RETURN
    "The men's email brought in " & FORMAT ( Diff * 1000, "$#,0;-$#,0" )
        & " more per 1,000 customers than the women's email (range " & FORMAT ( Low * 1000, "$#,0;-$#,0" )
        & " to " & FORMAT ( High * 1000, "$#,0;-$#,0" ) & ")."
```

### Profit chart heading

Heading of one profit chart. The cost is rounded to the nearest cent, so it is worded as approximate.

- Format: `Text (none)`
- Expected: `Men's email: breaks even at about $0.31 per email` `Women's email: breaks even at about $0.17 per email`

```dax
Profit chart heading =
SELECTEDVALUE ( dim_arm[group_label] ) & ": breaks even at about " & FORMAT ( [Break-even cost], "$0.00" )
    & " per email"
```

### Break-even card heading

Heading of a break-even card.

- Format: `Text (none)`
- Expected: `Men's email: approx. break-even` `Women's email: approx. break-even`

```dax
Break-even card heading =
SELECTEDVALUE ( dim_arm[group_label] ) & ": approx. break-even"
```

### Break-even margin note

Lowest whole-percent margin at which one email still covers its cost. A minimum is rounded up; rounding to six places first stops a binary remainder pushing an exact percent up.

- Format: `Text (none)`
- Expected: `Needs at least a 13% margin at $0.10 per email.` `Needs at least a 24% margin at $0.10 per email.`

```dax
Break-even margin note =
VAR Required = [Break-even margin]
VAR WholePercent = ROUNDUP ( ROUND ( Required * 100, 6 ), 0 )
RETURN
    IF (
        NOT ISBLANK ( [Spend lift] ),
        IF (
            ISBLANK ( Required ) || WholePercent > 100,
            "Cannot break even at " & FORMAT ( [Cost value], "$0.00" ) & " per email.",
            "Needs at least a " & FORMAT ( WholePercent / 100, "0%" ) & " margin at " & FORMAT ( [Cost value], "$0.00" )
                & " per email."
        )
    )
```

### Curve profit per 1,000

Estimated profit line of the profit chart.

- Format: `\$#,0;-\$#,0;\$0`
- Expected: `$208` `$70`

```dax
Curve profit per 1,000 =
IF ( NOT ISBLANK ( [Curve profit] ), [Curve profit] * 1000 )
```

### Curve profit per 1,000 low

Low line of the profit chart.

- Format: `\$#,0;-\$#,0;\$0`
- Expected: `$94` `-$32`

```dax
Curve profit per 1,000 low =
IF ( NOT ISBLANK ( [Curve profit CI low] ), [Curve profit CI low] * 1000 )
```

### Curve profit per 1,000 high

High line of the profit chart.

- Format: `\$#,0;-\$#,0;\$0`
- Expected: `$322` `$172`

```dax
Curve profit per 1,000 high =
IF ( NOT ISBLANK ( [Curve profit CI high] ), [Curve profit CI high] * 1000 )
```

### Grid plain decision

Both decisions for one margin and cost, men's email first.

- Format: `Text (none)`
- Expected: `Roll out / Retest`

```dax
Grid plain decision =
VAR Mens = SELECTEDVALUE ( results_scenarios[mens_decision] )
VAR Womens = SELECTEDVALUE ( results_scenarios[womens_decision] )
RETURN
    IF (
        NOT ISBLANK ( Mens ),
        SWITCH ( Mens, "Send", "Roll out", "Test again", "Retest", Mens ) & " / "
            & SWITCH ( Womens, "Send", "Roll out", "Test again", "Retest", Womens )
    )
```

### Group extra sales

Extra spend per 1,000 customers emailed in one customer group.

- Format: `\$#,0;-\$#,0;\$0`
- Expected: `$1,048` `$359`

```dax
Group extra sales =
IF ( NOT ISBLANK ( [Segment lift] ), [Segment lift] * 1000 )
```

### Group extra sales low

Low end of its range.

- Format: `\$#,0;-\$#,0;\$0`
- Expected: `$464` `-$115`

```dax
Group extra sales low =
IF ( NOT ISBLANK ( [Segment lift CI low] ), [Segment lift CI low] * 1000 )
```

### Group extra sales high

High end of its range.

- Format: `\$#,0;-\$#,0;\$0`
- Expected: `$1,631` `$833`

```dax
Group extra sales high =
IF ( NOT ISBLANK ( [Segment lift CI high] ), [Segment lift CI high] * 1000 )
```

### Group table cell

One cell of the customer group table: estimate, range and number emailed.

- Format: `Text (none)`
- Expected: `$1,048` `$464 to $1,631` `7,469 emailed`

```dax
Group table cell =
IF (
    NOT ISBLANK ( [Segment lift] ),
    FORMAT ( [Group extra sales], "$#,0;-$#,0" ) & UNICHAR ( 10 )
        & FORMAT ( [Group extra sales low], "$#,0;-$#,0" ) & " to "
        & FORMAT ( [Group extra sales high], "$#,0;-$#,0" ) & UNICHAR ( 10 )
        & FORMAT ( SUM ( results_segments[n] ), "#,0" ) & " emailed"
)
```

### Group takeaway

The one sentence to take from the customer group page.

- Format: `Text (none)`
- Expected: `None of the 12 group comparisons was clear enough to act on. Test any targeting idea first.`

```dax
Group takeaway =
VAR Passed =
    COUNTROWS (
        FILTER ( ALL ( results_interactions ), results_interactions[differs_after_correction] = "Yes" )
    ) + 0
VAR Total = COUNTROWS ( ALL ( results_interactions ) )
RETURN
    IF (
        Passed = 0,
        "None of the " & Total & " group comparisons was clear enough to act on. Test any targeting idea first.",
        Passed & " of " & Total & " group comparisons showed a clear difference, which a new test should confirm before any targeting."
    )
```

### Extra spend range text

Range of the extra spend per customer.

- Format: `Text (none)`
- Expected: `$0.49 to $1.05` `$0.17 to $0.68`

```dax
Extra spend range text =
IF (
    NOT ISBLANK ( [Spend lift] ),
    FORMAT ( [Spend lift CI low], "$0.00" ) & " to " & FORMAT ( [Spend lift CI high], "$0.00" )
)
```

### Rate difference

Difference from no email in visit or purchase rate, in percentage points.

- Format: `0.00`
- Expected: `7.66` `0.68` `4.52` `0.31`

```dax
Rate difference =
SELECTEDVALUE ( results_secondary[lift_pp] )
```

### Rate range text

Range of that difference.

- Format: `Text (none)`
- Expected: `7.00 to 8.32` `0.50 to 0.86` `3.89 to 5.16` `0.15 to 0.47`

```dax
Rate range text =
VAR Low = SELECTEDVALUE ( results_secondary[ci_low_pp] )
RETURN
    IF (
        NOT ISBLANK ( Low ),
        FORMAT ( Low, "0.00" ) & " to " & FORMAT ( SELECTEDVALUE ( results_secondary[ci_high_pp] ), "0.00" )
    )
```

### Group adjusted p

Adjusted p-value of one group comparison.

- Format: `0.00`
- Expected: `0.62` `0.87`

```dax
Group adjusted p =
SELECTEDVALUE ( results_interactions[p_bh] )
```

### Profit headline

Headline of the profitability page. It follows the margin control. The cost is rounded to the nearest cent, so it is worded as approximate.

- Format: `Text (none)`
- Expected: `At 40% margin, men's break-even cost is about $0.31`

```dax
Profit headline =
"At " & FORMAT ( [Margin value], "0%" ) & " margin, men's break-even cost is about "
    & FORMAT (
        CALCULATE ( [Break-even cost], REMOVEFILTERS ( dim_arm ), dim_arm[arm] = "Mens E-Mail" ),
        "$0.00"
    )
```

### Header spacer

An empty value for the card whose title carries the profitability headline.

- Format: `Text (none)`
- Expected: ` `

```dax
Header spacer =
" "
```

### Group axis title

Unit of the categories on the customer group chart, following the grouping control.

- Format: `Text (none)`
- Expected: `Months since purchase` `Past-year spend`

```dax
Group axis title =
SELECTEDVALUE ( results_segments[dimension_label], "Customer group" )
```

### Group chart title

Title of the customer group chart.

- Format: `Text (none)`
- Expected: `Extra sales per 1,000 customers emailed, by months since purchase`

```dax
Group chart title =
VAR GroupName = SELECTEDVALUE ( results_segments[dimension_label], "Customer group" )
RETURN
    "Extra sales per 1,000 customers emailed, by "
        & IF ( GroupName = "New or established", "new or established customers", LOWER ( GroupName ) )
```

### Group table title

Title of the customer group table.

- Format: `Text (none)`
- Expected: `Extra sales per 1,000, with range and number emailed, by months since purchase`

```dax
Group table title =
VAR GroupName = SELECTEDVALUE ( results_segments[dimension_label], "Customer group" )
RETURN
    "Extra sales per 1,000, with range and number emailed, by "
        & IF ( GroupName = "New or established", "new or established customers", LOWER ( GroupName ) )
```
