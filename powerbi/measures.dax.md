# DAX measures

**Every measure in this file was run in Power BI Desktop 2.161 on 2026-12-27 and matched its "Expected" value.** The logic is also reproduced in Python (`tests/test_powerbi_export.py`).

Expected values assume the defaults (40% margin, $0.10 per email) and nothing else filtered. "Mens" means the measure shown with only Mens E-Mail in context (row, legend or visual filter).

Margin and cost are **assumptions**. The data contains neither.

## 0. Calculated tables (create these first)

In the Modeling area choose to create a new **table** (not a measure), once per block. These are the what-if parameters. They stay unrelated to every other table.

**Margin Assumption**: Margin slider, 20% to 60% in 1-point steps, default 40%. Format the column as percentage, no decimals.

```dax
Margin Assumption =
SELECTCOLUMNS ( GENERATESERIES ( 20, 60, 1 ), "Margin", DIVIDE ( [Value], 100 ) )
```

**Cost Assumption**: Cost slider, $0.01 to $0.50 in 1-cent steps, default $0.10. Format the column with 2 decimals.

```dax
Cost Assumption =
SELECTCOLUMNS ( GENERATESERIES ( 1, 50, 1 ), "Email cost", DIVIDE ( [Value], 100 ) )
```

**Cost Axis**: X axis for the profit chart, separate so the cost slider does not cut the lines down to one point.

```dax
Cost Axis =
SELECTCOLUMNS ( GENERATESERIES ( 0, 50, 1 ), "Cost per email", DIVIDE ( [Value], 100 ) )
```

**_Measures**: Empty holder so all measures sit together. Hide its column.

```dax
_Measures =
ROW ( "Holder", 0 )
```

## Measures

Create them in this order (later ones use earlier ones), with the `_Measures` table selected. Set each format in the measure's format box; a custom format string can be pasted as written.

## A. Counts and rates (from REAL customer rows)

The imported table holds 1,000,000 rows, of which 936,000 are simulated. Every measure in this section is **real-only by construction**: `fact_customers[data_source] = "Real"` is written inside the formula (or inside the measures it is built from), and `REMOVEFILTERS ( dim_source )` stops a source slicer changing the answer. Keep both lines.

### Customers

Real customers in the current selection.

- Format: `#,0`
- Expected: Mens 21,307; Womens 21,387; No E-Mail 21,306; total 64,000

```dax
Customers =
CALCULATE (
    COUNTROWS ( fact_customers ),
    REMOVEFILTERS ( dim_source ),
    fact_customers[data_source] = "Real"
)
```

### Total spend

Spend in the two weeks after the send.

- Format: `\$#,0.00;-\$#,0.00;\$0.00`
- Expected: Mens $30,311.69; Womens $23,038.11; No E-Mail $13,908.33

```dax
Total spend =
CALCULATE (
    SUM ( fact_customers[spend] ),
    REMOVEFILTERS ( dim_source ),
    fact_customers[data_source] = "Real"
)
```

### Mean spend

Spend per customer, zeros included.

- Format: `\$#,0.000;-\$#,0.000;\$0.000`
- Expected: Mens $1.423; Womens $1.077; No E-Mail $0.653

```dax
Mean spend =
DIVIDE ( [Total spend], [Customers] )
```

### Visit rate

Share of customers who visited the site.

- Format: `0.00%`
- Expected: Mens 18.28%; Womens 15.14%; No E-Mail 10.62%

```dax
Visit rate =
VAR Visitors =
    CALCULATE (
        SUM ( fact_customers[visit] ),
        REMOVEFILTERS ( dim_source ),
        fact_customers[data_source] = "Real"
    )
RETURN
    DIVIDE ( Visitors, [Customers] )
```

### Purchase rate

Share of customers who bought.

- Format: `0.00%`
- Expected: Mens 1.25%; Womens 0.88%; No E-Mail 0.57%

```dax
Purchase rate =
VAR Buyers =
    CALCULATE (
        SUM ( fact_customers[conversion] ),
        REMOVEFILTERS ( dim_source ),
        fact_customers[data_source] = "Real"
    )
RETURN
    DIVIDE ( Buyers, [Customers] )
```

### Control mean spend

Spend per customer without an email, whatever arm is selected.

- Format: `\$#,0.000;-\$#,0.000;\$0.000`
- Expected: $0.653 on every row

```dax
Control mean spend =
CALCULATE ( [Mean spend], REMOVEFILTERS ( dim_arm ), dim_arm[arm] = "No E-Mail" )
```

### Spend lift from customers

Lift rebuilt from customer rows, to cross-check the imported figure. Blank unless one email arm is in context.

- Format: `\$#,0.000;-\$#,0.000;\$0.000`
- Expected: Mens $0.770; Womens $0.424

```dax
Spend lift from customers =
IF (
    SELECTEDVALUE ( dim_arm[is_email] ) = 1,
    [Mean spend] - [Control mean spend]
)
```

## B. Primary result (imported statistics, not recalculated)

### Spend lift

Extra spend per customer against No E-Mail. Blank unless one email arm is in context.

- Format: `\$#,0.000;-\$#,0.000;\$0.000`
- Expected: Mens $0.770; Womens $0.424

```dax
Spend lift =
SELECTEDVALUE ( results_primary[spend_lift] )
```

### Spend lift CI low

Lower end of the 95% Welch interval. Blank unless one email arm is in context.

- Format: `\$#,0.000;-\$#,0.000;\$0.000`
- Expected: Mens $0.485; Womens $0.169

```dax
Spend lift CI low =
SELECTEDVALUE ( results_primary[ci_low] )
```

### Spend lift CI high

Upper end of the 95% Welch interval. Blank unless one email arm is in context.

- Format: `\$#,0.000;-\$#,0.000;\$0.000`
- Expected: Mens $1.055; Womens $0.680

```dax
Spend lift CI high =
SELECTEDVALUE ( results_primary[ci_high] )
```

### Holm adjusted p

p-value adjusted for the two primary comparisons.

- Format: `0.0000`
- Expected: Mens 0.0000 (really 0.00000023); Womens 0.0011

```dax
Holm adjusted p =
SELECTEDVALUE ( results_primary[p_holm] )
```

### Holm p text

The same p-value, readable when very small.

- Format: `Text (none)`
- Expected: Mens < 0.0001; Womens 0.0011

```dax
Holm p text =
VAR P = [Holm adjusted p]
RETURN
    IF (
        NOT ISBLANK ( P ),
        IF ( P < 0.0001, "< 0.0001", FORMAT ( P, "0.0000" ) )
    )
```

### Spend lift summary

One line with estimate and interval.

- Format: `Text (none)`
- Expected: Mens $0.77 (95% CI $0.49 to $1.05); Womens $0.42 (95% CI $0.17 to $0.68)

```dax
Spend lift summary =
IF (
    NOT ISBLANK ( [Spend lift] ),
    FORMAT ( [Spend lift], "$0.00" ) & " (95% CI " & FORMAT ( [Spend lift CI low], "$0.00" )
        & " to " & FORMAT ( [Spend lift CI high], "$0.00" ) & ")",
    "Select one email"
)
```

## C. Assumptions (what-if parameters)

### Margin value

ASSUMED margin from the slider; 40% if nothing or several values are selected.

- Format: `0%`
- Expected: 40%

```dax
Margin value =
SELECTEDVALUE ( 'Margin Assumption'[Margin], 0.40 )
```

### Cost value

ASSUMED cost per email from the slider; $0.10 if nothing or several values are selected.

- Format: `\$#,0.00;-\$#,0.00;\$0.00`
- Expected: $0.10

```dax
Cost value =
SELECTEDVALUE ( 'Cost Assumption'[Email cost], 0.10 )
```

### Assumption label

Label that must sit on every page that shows profit.

- Format: `Text (none)`
- Expected: ASSUMPTIONS, not data: 40% margin, $0.10 per email

```dax
Assumption label =
"ASSUMPTIONS, not data: " & FORMAT ( [Margin value], "0%" ) & " margin, "
    & FORMAT ( [Cost value], "$0.00" ) & " per email"
```

## D. Profit and break-even

### Profit per email

Margin x extra spend - cost. The blank check stops a missing lift showing as minus the cost.

- Format: `\$#,0.000;-\$#,0.000;\$0.000`
- Expected: Mens $0.208; Womens $0.070 (at 40% margin and $0.10)

```dax
Profit per email =
VAR Lift = [Spend lift]
RETURN
    IF ( NOT ISBLANK ( Lift ), [Margin value] * Lift - [Cost value] )
```

### Profit per email CI low

Profit at the low end of the interval. The blank check stops a missing lift showing as minus the cost.

- Format: `\$#,0.000;-\$#,0.000;\$0.000`
- Expected: Mens $0.094; Womens -$0.032 (at 40% margin and $0.10)

```dax
Profit per email CI low =
VAR Lift = [Spend lift CI low]
RETURN
    IF ( NOT ISBLANK ( Lift ), [Margin value] * Lift - [Cost value] )
```

### Profit per email CI high

Profit at the high end of the interval. The blank check stops a missing lift showing as minus the cost.

- Format: `\$#,0.000;-\$#,0.000;\$0.000`
- Expected: Mens $0.322; Womens $0.172 (at 40% margin and $0.10)

```dax
Profit per email CI high =
VAR Lift = [Spend lift CI high]
RETURN
    IF ( NOT ISBLANK ( Lift ), [Margin value] * Lift - [Cost value] )
```

### Break-even cost

Most you could pay per email and not lose money.

- Format: `\$#,0.000;-\$#,0.000;\$0.000`
- Expected: Mens $0.308; Womens $0.170 (at 40% margin)

```dax
Break-even cost =
VAR Lift = [Spend lift]
RETURN
    IF ( NOT ISBLANK ( Lift ), [Margin value] * Lift )
```

### Break-even margin

Margin needed to cover the cost. Blank if the lift is zero or less.

- Format: `0.0%`
- Expected: Mens 13.0%; Womens 23.6% (at $0.10)

```dax
Break-even margin =
VAR Lift = [Spend lift]
RETURN
    IF ( Lift > 0, DIVIDE ( [Cost value], Lift ) )
```

### Break-even margin CI low

A higher lift needs less margin, so this uses the high lift.

- Format: `0.0%`
- Expected: Mens 9.5%; Womens 14.7% (at $0.10)

```dax
Break-even margin CI low =
VAR Lift = [Spend lift CI high]
RETURN
    IF ( Lift > 0, DIVIDE ( [Cost value], Lift ) )
```

### Break-even margin CI high

Uses the low lift. Blank means there is no upper limit.

- Format: `0.0%`
- Expected: Mens 20.6%; Womens 59.2% (at $0.10)

```dax
Break-even margin CI high =
VAR Lift = [Spend lift CI low]
RETURN
    IF ( Lift > 0, DIVIDE ( [Cost value], Lift ) )
```

### Break-even margin summary

Readable break-even margin, covering the no-limit and over-100% cases.

- Format: `Text (none)`
- Expected: Mens 13.0% (95% CI 9.5% to 20.6%); Womens 23.6% (95% CI 14.7% to 59.2%)

```dax
Break-even margin summary =
VAR Estimate = [Break-even margin]
VAR Low = [Break-even margin CI low]
VAR High = [Break-even margin CI high]
RETURN
    SWITCH (
        TRUE (),
        ISBLANK ( [Spend lift] ), "Select one email",
        ISBLANK ( Estimate ), "No margin can break even",
        Estimate > 1, "Cannot break even (needs over 100% margin)",
        FORMAT ( Estimate, "0.0%" ) & " (95% CI " & FORMAT ( Low, "0.0%" ) & " to "
            & IF ( ISBLANK ( High ), "no upper limit", FORMAT ( High, "0.0%" ) ) & ")"
    )
```

### Break-even extra spend

Extra spend per customer needed to pay for one email. A fixed threshold, the same for both emails.

- Format: `\$#,0.000;-\$#,0.000;\$0.000`
- Expected: $0.250

```dax
Break-even extra spend =
DIVIDE ( [Cost value], [Margin value] )
```

### Verdict

Where the whole interval sits against break-even.

- Format: `Text (none)`
- Expected: Mens: Pays back across the interval; Womens: Uncertain: interval includes break-even

```dax
Verdict =
VAR Threshold = [Break-even extra spend]
RETURN
    SWITCH (
        TRUE (),
        ISBLANK ( [Spend lift] ), "Select one email",
        [Spend lift CI low] > Threshold, "Pays back across the interval",
        [Spend lift CI high] < Threshold, "Loses across the interval",
        "Uncertain: interval includes break-even"
    )
```

## E. Decision and recommendation

### Decision

The analysis plan's rule for one email.

- Format: `Text (none)`
- Expected: Mens Send; Womens Test again; total row: Select one email

```dax
Decision =
VAR Arm = SELECTEDVALUE ( dim_arm[arm] )
VAR Lift = [Spend lift]
VAR P = [Holm adjusted p]
VAR Profit = [Profit per email]
VAR ProfitLow = [Profit per email CI low]
RETURN
    SWITCH (
        TRUE (),
        ISBLANK ( Lift ), IF ( Arm = "No E-Mail", "Baseline (no email)", "Select one email" ),
        Profit <= 0, "Do not send",
        Lift > 0 && P < 0.05 && ProfitLow > 0, "Send",
        "Test again"
    )
```

### Overall recommendation

Combines both decisions. Ignores any arm selection.

- Format: `Text (none)`
- Expected: Send Mens E-Mail (at 40% margin and $0.10)

```dax
Overall recommendation =
VAR MensDecision =
    CALCULATE ( [Decision], REMOVEFILTERS ( dim_arm ), dim_arm[arm] = "Mens E-Mail" )
VAR WomensDecision =
    CALCULATE ( [Decision], REMOVEFILTERS ( dim_arm ), dim_arm[arm] = "Womens E-Mail" )
VAR MensProfit =
    CALCULATE ( [Profit per email], REMOVEFILTERS ( dim_arm ), dim_arm[arm] = "Mens E-Mail" )
VAR WomensProfit =
    CALCULATE ( [Profit per email], REMOVEFILTERS ( dim_arm ), dim_arm[arm] = "Womens E-Mail" )
VAR DiffLow =
    CALCULATE ( SELECTEDVALUE ( results_head_to_head[ci_low] ), results_head_to_head[metric] = "mean_spend" )
VAR DiffHigh =
    CALCULATE ( SELECTEDVALUE ( results_head_to_head[ci_high] ), results_head_to_head[metric] = "mean_spend" )
VAR Best = IF ( MensProfit >= WomensProfit, "Mens E-Mail", "Womens E-Mail" )
VAR NotSeparated =
    IF ( DiffLow <= 0 && DiffHigh >= 0, ", but the data does not clearly separate them", "" )
VAR Again =
    IF (
        MensDecision = "Test again" && WomensDecision = "Test again",
        "Mens E-Mail and Womens E-Mail",
        IF (
            MensDecision = "Test again", "Mens E-Mail",
            IF ( WomensDecision = "Test again", "Womens E-Mail" )
        )
    )
RETURN
    SWITCH (
        TRUE (),
        MensDecision = "Send" && WomensDecision = "Send",
            "Both qualify; prefer " & Best & " (higher estimated profit)" & NotSeparated,
        MensDecision = "Send", "Send Mens E-Mail",
        WomensDecision = "Send", "Send Womens E-Mail",
        NOT ISBLANK ( Again ), "No email qualifies for Send; test again: " & Again,
        "Do not send either email"
    )
```

### Mens vs Womens spend text

Direct comparison of the two emails.

- Format: `Text (none)`
- Expected: Mens minus Womens spend per customer: $0.35 (95% CI $0.03 to $0.66). Secondary comparison.

```dax
Mens vs Womens spend text =
VAR Diff =
    CALCULATE ( SELECTEDVALUE ( results_head_to_head[difference] ), results_head_to_head[metric] = "mean_spend" )
VAR DiffLow =
    CALCULATE ( SELECTEDVALUE ( results_head_to_head[ci_low] ), results_head_to_head[metric] = "mean_spend" )
VAR DiffHigh =
    CALCULATE ( SELECTEDVALUE ( results_head_to_head[ci_high] ), results_head_to_head[metric] = "mean_spend" )
RETURN
    "Mens minus Womens spend per customer: " & FORMAT ( Diff, "$0.00" ) & " (95% CI "
        & FORMAT ( DiffLow, "$0.00" ) & " to " & FORMAT ( DiffHigh, "$0.00" ) & "). Secondary comparison"
        & IF ( DiffLow <= 0 && DiffHigh >= 0, "; the data does not clearly separate them.", "." )
```

## F. Charts, grid and segments

### Curve profit

Profit at each cost on the chart's x axis. Uses the margin slider; ignores the cost slider.

- Format: `\$#,0.000;-\$#,0.000;\$0.000`
- Expected: Mens $0.208; Womens $0.070 at x = 0.10, 40% margin

```dax
Curve profit =
VAR Lift = [Spend lift]
VAR AxisCost = SELECTEDVALUE ( 'Cost Axis'[Cost per email] )
RETURN
    IF (
        NOT ISBLANK ( Lift ) && NOT ISBLANK ( AxisCost ),
        [Margin value] * Lift - AxisCost
    )
```

### Curve profit CI low

Low line of the profit chart. Uses the margin slider; ignores the cost slider.

- Format: `\$#,0.000;-\$#,0.000;\$0.000`
- Expected: Mens $0.094; Womens -$0.032 at x = 0.10, 40% margin

```dax
Curve profit CI low =
VAR Lift = [Spend lift CI low]
VAR AxisCost = SELECTEDVALUE ( 'Cost Axis'[Cost per email] )
RETURN
    IF (
        NOT ISBLANK ( Lift ) && NOT ISBLANK ( AxisCost ),
        [Margin value] * Lift - AxisCost
    )
```

### Curve profit CI high

High line of the profit chart. Uses the margin slider; ignores the cost slider.

- Format: `\$#,0.000;-\$#,0.000;\$0.000`
- Expected: Mens $0.322; Womens $0.172 at x = 0.10, 40% margin

```dax
Curve profit CI high =
VAR Lift = [Spend lift CI high]
VAR AxisCost = SELECTEDVALUE ( 'Cost Axis'[Cost per email] )
RETURN
    IF (
        NOT ISBLANK ( Lift ) && NOT ISBLANK ( AxisCost ),
        [Margin value] * Lift - AxisCost
    )
```

### Grid decision

Both decisions for one margin and cost on the analysis grid (M = Mens, W = Womens).

- Format: `Text (none)`
- Expected: margin 40, cost 0.10: M: Send | W: Test again

```dax
Grid decision =
SELECTEDVALUE ( results_scenarios[decisions] )
```

### Segment lift

Exploratory spend lift for one segment and email.

- Format: `\$#,0.000;-\$#,0.000;\$0.000`
- Expected: 1-3 months: Mens $1.048; Womens $0.359

```dax
Segment lift =
SELECTEDVALUE ( results_segments[spend_lift] )
```

### Segment lift CI low

Low end of its 95% interval.

- Format: `\$#,0.000;-\$#,0.000;\$0.000`
- Expected: 1-3 months: Mens $0.464; Womens -$0.115

```dax
Segment lift CI low =
SELECTEDVALUE ( results_segments[ci_low] )
```

### Segment lift CI high

High end of its 95% interval.

- Format: `\$#,0.000;-\$#,0.000;\$0.000`
- Expected: 1-3 months: Mens $1.631; Womens $0.833

```dax
Segment lift CI high =
SELECTEDVALUE ( results_segments[ci_high] )
```

### Interaction note

The warning for page 3.

- Format: `Text (none)`
- Expected: EXPLORATORY. 0 of 12 interaction tests pass correction. ...

```dax
Interaction note =
VAR Passed =
    COUNTROWS (
        FILTER ( ALL ( results_interactions ), results_interactions[differs_after_correction] = "Yes" )
    ) + 0
RETURN
    "EXPLORATORY. " & Passed & " of " & COUNTROWS ( ALL ( results_interactions ) )
        & " interaction tests pass correction. Use these as ideas for the next test, not as targeting rules."
```

## G. Scale check (page 4 only)

These count **all** rows, real and simulated. Use them on page 4 only, never on pages 1 to 3. 936,000 of the 1,000,000 rows are SIMULATED and are not evidence about the emails. Simulated outcomes are generated from the real data, so similar rates are true by construction.

"By source" means with `dim_source[data_source]` in the row, legend or filter. The three rate and spend measures are blank when both sources are mixed.

### Scale rows

Rows in the current selection, real or simulated.

- Format: `#,0`
- Expected: Real 64,000; Simulated 936,000; total 1,000,000

```dax
Scale rows =
COUNTROWS ( fact_customers )
```

### Scale total rows

All rows from both sources, whatever source is selected.

- Format: `#,0`
- Expected: 1,000,000

```dax
Scale total rows =
CALCULATE ( [Scale rows], REMOVEFILTERS ( dim_source ) )
```

### Scale simulated rows

Simulated rows, whatever source is selected.

- Format: `#,0`
- Expected: 936,000

```dax
Scale simulated rows =
CALCULATE (
    [Scale rows],
    REMOVEFILTERS ( dim_source ),
    fact_customers[data_source] = "Simulated"
)
```

### Scale share simulated

Simulated rows as a share of all rows.

- Format: `0.0%`
- Expected: 93.6%

```dax
Scale share simulated =
DIVIDE ( [Scale simulated rows], [Scale total rows] )
```

### Scale visit rate

Visit rate within one source.

- Format: `0.00%`
- Expected: Mens / Womens / No E-Mail: Real 18.28% / 15.14% / 10.62%; Simulated 18.23% / 15.18% / 10.59%

```dax
Scale visit rate =
IF (
    HASONEVALUE ( dim_source[data_source] ),
    DIVIDE ( SUM ( fact_customers[visit] ), [Scale rows] )
)
```

### Scale purchase rate

Purchase rate within one source.

- Format: `0.00%`
- Expected: Mens / Womens / No E-Mail: Real 1.25% / 0.88% / 0.57%; Simulated 1.21% / 0.87% / 0.58%

```dax
Scale purchase rate =
IF (
    HASONEVALUE ( dim_source[data_source] ),
    DIVIDE ( SUM ( fact_customers[conversion] ), [Scale rows] )
)
```

### Scale mean spend

Spend per customer within one source, zeros included.

- Format: `\$#,0.000;-\$#,0.000;\$0.000`
- Expected: Mens / Womens / No E-Mail: Real $1.423 / $1.077 / $0.653; Simulated $1.376 / $1.085 / $0.654

```dax
Scale mean spend =
IF (
    HASONEVALUE ( dim_source[data_source] ),
    DIVIDE ( SUM ( fact_customers[spend] ), [Scale rows] )
)
```
