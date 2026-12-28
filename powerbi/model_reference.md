# Data queries and base measures: reference

The report generator (`src/build_powerbi_report.py`, used by `src/build_executive_report.py`) reads the Power Query code from this file, and `tests/test_powerbi_export.py` checks the figures quoted in it. To open the finished dashboard, see the [build guide](BUILD_GUIDE.md) instead.

The page layouts below describe an earlier four-page version of the report. The current five-page dashboard is shown in [the README](../README.md).

> **Real and simulated rows.** The customer table holds 1,000,000 rows: 64,000 real and **936,000 SIMULATED**. Pages 1 to 3 of the layout below show real customers only. Page 4 compares the two as a scale check. The simulated rows are not evidence about the emails.

You need: `powerbi\data\` (run `python src/export_powerbi.py` if it is missing), `powerbi\theme.json` and `powerbi\measures.dax.md`.

## 1. Set up (5 minutes)

1. Open Power BI Desktop, start a blank report and save it in the project's `powerbi` folder.
2. In the current file's data load options, turn **off** automatic relationship detection and auto date/time.
3. Import the theme: in the View area, choose to browse for a theme and pick `powerbi\theme.json`.

## 2. Import the data (15 minutes)

The queries below set every column type with the `en-US` locale, so `0.77` is read correctly even if Windows uses a comma as the decimal mark.

1. Open Power Query (the "transform data" button).
2. Create a new **blank query**, open its advanced editor, paste the line below, and name the query exactly `DataFolder`. The path below is the author's own folder: replace it with the full path of `powerbi\data\` on your computer, keeping the final backslash.

```
"D:\saran project\powerbi\data\"
```

3. For each of the 9 blocks below: new blank query, advanced editor, replace everything with the block, and rename the query to the block's title (for example `dim_arm`, without the row count).
4. If asked about privacy levels for the local folder, choose the same level (for example Organizational) for all.
5. Close and apply. In the table view, check the row counts match the titles.

**Size and patience.** `fact_customers.csv` has 1,000,000 rows and is about 106 MB; the other files are tiny. Expect loading, applying changes, refreshing and saving to take noticeably longer than for a small file. Wait for the progress window to finish rather than cancelling. The last step of that query keeps only the five columns the report uses, which keeps the model smaller.

### dim_arm (3 rows)

```m
let
    Source = Csv.Document(
        File.Contents(DataFolder & "dim_arm.csv"),
        [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]
    ),
    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    Typed = Table.TransformColumnTypes(Headers, {
        {"arm", type text},
        {"arm_sort", Int64.Type},
        {"is_email", Int64.Type}
    }, "en-US")
in
    Typed
```

### dim_source (2 rows)

```m
let
    Source = Csv.Document(
        File.Contents(DataFolder & "dim_source.csv"),
        [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]
    ),
    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    Typed = Table.TransformColumnTypes(Headers, {
        {"data_source", type text},
        {"source_sort", Int64.Type}
    }, "en-US")
in
    Typed
```

### fact_customers (1,000,000 rows: 64,000 Real, 936,000 Simulated)

```m
let
    Source = Csv.Document(
        File.Contents(DataFolder & "fact_customers.csv"),
        [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]
    ),
    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    Typed = Table.TransformColumnTypes(Headers, {
        {"customer_id", Int64.Type},
        {"arm", type text},
        {"recency", Int64.Type},
        {"recency_band", type text},
        {"history_segment", type text},
        {"history", type number},
        {"channel", type text},
        {"zip_code", type text},
        {"customer_type", type text},
        {"prior_category", type text},
        {"visit", Int64.Type},
        {"conversion", Int64.Type},
        {"spend", type number},
        {"recency_band_sort", Int64.Type},
        {"history_segment_sort", Int64.Type},
        {"data_source", type text}
    }, "en-US"),
    Kept = Table.SelectColumns(Typed, {"arm", "visit", "conversion", "spend", "data_source"})
in
    Kept
```

### results_primary (2 rows)

```m
let
    Source = Csv.Document(
        File.Contents(DataFolder & "results_primary.csv"),
        [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]
    ),
    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    Typed = Table.TransformColumnTypes(Headers, {
        {"arm", type text},
        {"n", Int64.Type},
        {"control_n", Int64.Type},
        {"mean_spend", type number},
        {"control_mean_spend", type number},
        {"spend_lift", type number},
        {"spend_lift_rel_pct", type number},
        {"ci_low", type number},
        {"ci_high", type number},
        {"p_value", type number},
        {"p_holm", type number},
        {"boot_ci_low", type number},
        {"boot_ci_high", type number}
    }, "en-US")
in
    Typed
```

### results_secondary (4 rows)

```m
let
    Source = Csv.Document(
        File.Contents(DataFolder & "results_secondary.csv"),
        [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]
    ),
    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    Typed = Table.TransformColumnTypes(Headers, {
        {"arm", type text},
        {"metric_label", type text},
        {"metric_sort", Int64.Type},
        {"email_rate_pct", type number},
        {"control_rate_pct", type number},
        {"lift_pp", type number},
        {"relative_pct", type number},
        {"ci_low_pp", type number},
        {"ci_high_pp", type number},
        {"p_value", type number}
    }, "en-US")
in
    Typed
```

### results_head_to_head (3 rows)

```m
let
    Source = Csv.Document(
        File.Contents(DataFolder & "results_head_to_head.csv"),
        [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]
    ),
    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    Typed = Table.TransformColumnTypes(Headers, {
        {"comparison", type text},
        {"metric", type text},
        {"unit", type text},
        {"difference", type number},
        {"ci_low", type number},
        {"ci_high", type number},
        {"p_value", type number}
    }, "en-US")
in
    Typed
```

### results_segments (44 rows)

```m
let
    Source = Csv.Document(
        File.Contents(DataFolder & "results_segments.csv"),
        [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]
    ),
    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    Typed = Table.TransformColumnTypes(Headers, {
        {"analysis_type", type text},
        {"dimension_label", type text},
        {"dimension_sort", Int64.Type},
        {"segment_label", type text},
        {"segment_sort", Int64.Type},
        {"arm", type text},
        {"n", Int64.Type},
        {"control_n", Int64.Type},
        {"spend_lift", type number},
        {"ci_low", type number},
        {"ci_high", type number},
        {"conversion_lift_pp", type number},
        {"visit_lift_pp", type number}
    }, "en-US")
in
    Typed
```

### results_interactions (12 rows)

```m
let
    Source = Csv.Document(
        File.Contents(DataFolder & "results_interactions.csv"),
        [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]
    ),
    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    Typed = Table.TransformColumnTypes(Headers, {
        {"analysis_type", type text},
        {"dimension_label", type text},
        {"dimension_sort", Int64.Type},
        {"arm", type text},
        {"levels", Int64.Type},
        {"p_value", type number},
        {"p_bh", type number},
        {"differs_after_correction", type text}
    }, "en-US")
in
    Typed
```

### results_scenarios (25 rows)

```m
let
    Source = Csv.Document(
        File.Contents(DataFolder & "results_scenarios.csv"),
        [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]
    ),
    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars = true]),
    Typed = Table.TransformColumnTypes(Headers, {
        {"scenario_basis", type text},
        {"margin_pct", Int64.Type},
        {"cost_per_email", type number},
        {"is_base_case", Int64.Type},
        {"mens_decision", type text},
        {"womens_decision", type text},
        {"decisions", type text},
        {"recommendation", type text}
    }, "en-US")
in
    Typed
```


## 3. Relationships (5 minutes)

In the model view, drag the column in the "To" side onto each "From" column below. For each one set: **many-to-one** with the `dim_` table on the "one" side, cross-filter direction **single**, active.

| From (many side) | To (one side) |
|---|---|
| `fact_customers[arm]` | `dim_arm[arm]` |
| `results_primary[arm]` | `dim_arm[arm]` |
| `results_secondary[arm]` | `dim_arm[arm]` |
| `results_segments[arm]` | `dim_arm[arm]` |
| `results_interactions[arm]` | `dim_arm[arm]` |
| `fact_customers[data_source]` | `dim_source[data_source]` |

- `results_primary` has one row per arm, so Power BI may propose one-to-one. Change it to many-to-one, single. If it will not accept that, one-to-one gives the same numbers here.
- `results_head_to_head` and `results_scenarios` stay unconnected. So do the parameter tables. Delete any other relationship.
- Hide the `arm` column in the five "from" tables, so you always use `dim_arm[arm]` in visuals. If you use another arm column, measures return blanks or wrong values.
- Hide `fact_customers[data_source]` too, and use `dim_source[data_source]` on page 4.

## 4. Sort-by columns (5 minutes)

In the table view, select the first column, then set "sort by column" to the second.

| Table | Column | Sort by |
|---|---|---|
| dim_arm | arm | arm_sort |
| dim_source | data_source | source_sort |
| results_secondary | metric_label | metric_sort |
| results_segments | dimension_label | dimension_sort |
| results_segments | segment_label | segment_sort |
| results_interactions | dimension_label | dimension_sort |

Set every `_sort` column to hidden. Set the default summarization of `margin_pct` and `cost_per_email` to "don't summarize".

## 5. Parameters and measures (20 minutes)

1. Create the four calculated tables in section 0 of `measures.dax.md` (`Margin Assumption`, `Cost Assumption`, `Cost Axis`, `_Measures`).
2. Format `'Margin Assumption'[Margin]` as a percentage with 0 decimals, and both cost columns with 2 decimals.
3. Create the measures from `measures.dax.md` in order. Set each format string.
4. Quick check before building pages: put a table visual with `dim_arm[arm]`, `[Customers]`, `[Spend lift]`, `[Spend lift from customers]` and `[Decision]`. The customer total must be **64,000, not 1,000,000**. The two lift columns must match, Mens must say Send and Womens Test again. Then delete the visual. If any of this fails, stop and fix it before building pages.

## General page settings

- Page size 16:9 (1280 x 720). Positions below are approximate (left, top, width x height).
- Colours: in every chart with an arm, set Mens E-Mail `#257de0`, Womens E-Mail `#f47230`, No E-Mail `#666666` by hand. The theme alone may assign them in a different order when an arm is filtered out.
- "Visual filter" means: drag the field into the filter area for **that visual** and tick the values.
- Page titles and fixed notes are text boxes.

## 6. Page 1: Campaign results and recommendation

```
+------------------------------------------------------------------------------+
| A  Title                                                                     |
+------------------------------------------------------------------------------+
| B  Recommendation card                     | C  Assumption label card        |
+---------------------+----------------------+---------------------------------+
| D  Mens lift card   | E  Womens lift card  | F  Mens vs Womens card          |
+---------------------+----------------------+---------------------------------+
| G  Extra spend per customer,   | H  Visit and purchase rate by arm           |
|    with 95% CI                 |                                             |
+--------------------------------+---------------------------------------------+
| I  Table: decision per email   | J  Table: rate lifts with CIs               |
+--------------------------------+---------------------------------------------+
| K  Limits note                                                               |
+------------------------------------------------------------------------------+
```

| Id | Visual | Fields | Title | Settings | Position |
|---|---|---|---|---|---|
| A | Text box | - | "Did the emails cause extra spend? Yes for both; the case for sending is clear only for Mens" | Size 20, bold. Add a second line: "Randomized test, 64,000 customers, two weeks after one send". The title is fixed text and describes the base case. | 20, 10, 1240 x 60 |
| B | Card | `[Overall recommendation]` | "Recommendation (base case)" | Value size 20, word wrap on, category label off | 20, 80, 820 x 80 |
| C | Card | `[Assumption label]` | "Assumptions behind the recommendation" | Word wrap on, size 12 | 850, 80, 410 x 80 |
| D | Card | `[Spend lift summary]` | "Mens E-Mail: extra spend per customer" | Visual filter `dim_arm[arm]` = Mens E-Mail | 20, 170, 400 x 80 |
| E | Card | `[Spend lift summary]` | "Womens E-Mail: extra spend per customer" | Visual filter `dim_arm[arm]` = Womens E-Mail | 430, 170, 400 x 80 |
| F | Card | `[Mens vs Womens spend text]` | "Head to head" | Word wrap on, size 11 | 840, 170, 420 x 80 |
| G | Clustered column chart | X: `dim_arm[arm]`; Y: `[Spend lift]` | "Extra spend per customer vs No E-Mail (95% CI)" | Visual filter: the two email arms. Turn on error bars, set them "by field": upper `[Spend lift CI high]`, lower `[Spend lift CI low]` (absolute values, not offsets). Data labels on, 2 decimals. Y axis starts at 0. Set each column's colour. | 20, 260, 500 x 250 |
| H | Clustered column chart | X: `dim_arm[arm]`; Y: `[Visit rate]`, then as a second small chart `[Purchase rate]` | "Visit rate by arm" / "Purchase rate by arm" | Two charts side by side, because the scales differ about tenfold. Data labels on. Y axis starts at 0. | 530, 260, 360 x 250 and 900, 260, 360 x 250 |
| I | Table | `dim_arm[arm]`, `[Spend lift]`, `[Holm p text]`, `[Profit per email]`, `[Profit per email CI low]`, `[Profit per email CI high]`, `[Decision]` | "Decision per email" | Visual filter: the two email arms. Totals off. | 20, 520, 620 x 140 |
| J | Table | `dim_arm[arm]`, `results_secondary[metric_label]`, `lift_pp`, `ci_low_pp`, `ci_high_pp` | "Rate lifts vs No E-Mail, percentage points (secondary, unadjusted)" | Set each number to "don't summarize", 2 decimals. Rename headers to Lift, CI low, CI high. Totals off. | 650, 520, 610 x 140 |
| K | Text box | - | - | "Real customers only (64,000). 2008 data, one unnamed retailer, one send, two-week window. No unsubscribes or long-term effects. Margin and cost are assumptions." Size 10. | 20, 670, 1240 x 40 |

If your version offers no error bars on the column chart, use a line chart with the same fields and error bars, with the line hidden and markers shown.

Do **not** add margin or cost slicers here, and do not sync page 2's slicers to this page. Page 1 then always shows the base case.

## 7. Page 2: Profit and break-even

```
+------------------------------------------------------------------------------+
| A  Title                                                                     |
+----------------------+----------------------+--------------------------------+
| B  Margin slider     | C  Cost slider       | D  Assumption label            |
+----------------------+----------------------+--------------------------------+
| E  Recommendation at the slider values                                       |
+------------------------------------------------------------------------------+
| F  Table: profit and break-even per email                                    |
+---------------------------------------+--------------------------------------+
| G  Mens: profit vs cost per email     | H  Womens: profit vs cost per email  |
+---------------------------------------+--------------------------------------+
| I  Grid: decisions by margin (rows) and cost (columns)                       |
+------------------------------------------------------------------------------+
```

| Id | Visual | Fields | Title | Settings | Position |
|---|---|---|---|---|---|
| A | Text box | - | "Profit and break-even: margin and cost are ASSUMPTIONS, not data" | Size 20, bold | 20, 10, 1240 x 40 |
| B | Slicer | `'Margin Assumption'[Margin]` | "Assumed margin" | Slider style with a **single value** (not a range), single select. Set to 40%. | 20, 60, 300 x 70 |
| C | Slicer | `'Cost Assumption'[Email cost]` | "Assumed cost per email ($)" | Same as B. Set to 0.10. | 330, 60, 300 x 70 |
| D | Card | `[Assumption label]` | none | Category label off, word wrap on | 640, 60, 620 x 70 |
| E | Card | `[Overall recommendation]` | "Recommendation at these assumptions" | Size 18, word wrap on | 20, 135, 1240 x 65 |
| F | Table | `dim_arm[arm]`, `[Profit per email]`, `[Profit per email CI low]`, `[Profit per email CI high]`, `[Break-even cost]`, `[Break-even margin summary]`, `[Break-even extra spend]`, `[Verdict]`, `[Decision]` | "Per email (scenario)" | Visual filter: the two email arms. Totals off. Word wrap on. | 20, 205, 1240 x 110 |
| G | Line chart | X: `'Cost Axis'[Cost per email]`; Y: `[Curve profit]`, `[Curve profit CI low]`, `[Curve profit CI high]` | "Mens E-Mail: profit per email as cost changes (scenario)" | Visual filter `dim_arm[arm]` = Mens. X axis continuous. All three lines `#257de0`; CI lines dashed and thinner. Add a constant line at y = 0, labelled "break-even". | 20, 320, 610 x 215 |
| H | Line chart | Same fields | "Womens E-Mail: profit per email as cost changes (scenario)" | Filter Womens, colour `#f47230`. Give G and H the **same fixed Y range**, -0.55 to 0.70. | 650, 320, 610 x 215 |
| I | Matrix | Rows: `results_scenarios[margin_pct]`; Columns: `results_scenarios[cost_per_email]`; Values: `[Grid decision]` | "Decisions on the grid: assumed margin % (rows) by assumed cost $ (columns). M = Mens, W = Womens" | Row and column subtotals off. Font size 9. The grid is fixed and ignores the sliders. | 20, 540, 1240 x 170 |

On the chart, break-even cost is where the middle line crosses zero. Range -0.55 to 0.70 holds every slider value (profit runs from about -$0.47 to $0.63).

## 8. Page 3: Customer segments (exploratory)

```
+------------------------------------------------------------------------------+
| A  Title: EXPLORATORY                                                        |
+---------------------------+--------------------------------------------------+
| B  Segment slicer         | C  Warning card                                  |
+---------------------------+--------------------------------------------------+
| D  Extra spend by segment level and email, with 95% CI                       |
+---------------------------------------------+--------------------------------+
| E  Table: n, lift, CI                       | F  Table: interaction tests    |
+---------------------------------------------+--------------------------------+
| G  Reading note                                                              |
+------------------------------------------------------------------------------+
```

| Id | Visual | Fields | Title | Settings | Position |
|---|---|---|---|---|---|
| A | Text box | - | "Customer segments (EXPLORATORY): no clear evidence the email works differently by segment" | Size 20, bold | 20, 10, 1240 x 40 |
| B | Slicer | `results_segments[dimension_label]` | "Segment by" | Single select; choose "Months since purchase" | 20, 60, 320 x 70 |
| C | Card | `[Interaction note]` | none | Word wrap on, size 12, category label off | 350, 60, 910 x 70 |
| D | Clustered column chart | X: `results_segments[segment_label]`; Legend: `dim_arm[arm]`; Y: `[Segment lift]` | "Exploratory: extra spend per customer (95% CI)" | Error bars by field, per series: upper `[Segment lift CI high]`, lower `[Segment lift CI low]`. Sort the axis by segment_label ascending. Set series colours. | 20, 140, 1240 x 260 |
| E | Table | `results_segments[segment_label]`, `dim_arm[arm]`, `n`, `control_n`, `[Segment lift]`, `[Segment lift CI low]`, `[Segment lift CI high]` | "Exploratory detail" | `n` and `control_n` as "don't summarize". Totals off. | 20, 410, 800 x 250 |
| F | Table | `results_interactions[dimension_label]`, `dim_arm[arm]`, `p_value`, `p_bh`, `differs_after_correction` | "Does the lift differ across levels? (all 12 tests)" | Numbers "don't summarize", 3 decimals. Totals off. Turn off B's interaction with this visual (edit interactions) so all 12 rows stay visible. | 830, 410, 430 x 250 |
| G | Text box | - | - | "An interval that excludes zero in one segment but not another is not evidence that the segments differ. Small segments have wide intervals. Do not target or exclude customers from these results alone." | 20, 670, 1240 x 40 |

Keep B's slicer for this page only; it must not be synced to other pages.

## 9. Page 4: Scale check, real vs simulated customers

This page shows that the pipeline runs on 1,000,000 rows. It reports **no findings**: no profit, decisions, p-values or intervals. Use only the `Scale` measures here, and add no slicers synced from other pages.

```
+------------------------------------------------------------------------------+
| A  Title: Scale check: real vs simulated customers                           |
| B  Warning: 936,000 of 1,000,000 rows are SIMULATED                          |
+---------------------+----------------------+---------------------------------+
| C  Total rows       | D  Simulated rows    | E  Share simulated              |
+---------------------+----------------------+---------------------------------+
| F  Table: rows, rates and mean spend by source and email                     |
+------------------------+------------------------+----------------------------+
| G  Visit rate          | H  Purchase rate       | I  Mean spend              |
+------------------------+------------------------+----------------------------+
| J  Reading note                                                              |
+------------------------------------------------------------------------------+
```

| Id | Visual | Fields | Title | Settings | Position |
|---|---|---|---|---|---|
| A | Text box | - | "Scale check: real vs simulated customers" | Size 20, bold | 20, 10, 1240 x 40 |
| B | Text box | - | - | Type exactly: "936,000 of 1,000,000 rows are SIMULATED. Not evidence about the emails." Size 18, bold. | 20, 55, 1240 x 45 |
| C | Card | `[Scale total rows]` | "All rows (real + simulated)" | Display units none | 20, 110, 400 x 80 |
| D | Card | `[Scale simulated rows]` | "SIMULATED rows" | Display units none | 430, 110, 400 x 80 |
| E | Card | `[Scale share simulated]` | "Share SIMULATED" | - | 840, 110, 420 x 80 |
| F | Table | `dim_source[data_source]`, `dim_arm[arm]`, `[Scale rows]`, `[Scale visit rate]`, `[Scale purchase rate]`, `[Scale mean spend]` | "By source and email (descriptive only)" | Totals off. | 20, 200, 1240 x 190 |
| G | Clustered column chart | X: `dim_arm[arm]`; Legend: `dim_source[data_source]`; Y: `[Scale visit rate]` | "Visit rate: Real vs Simulated" | Y axis starts at 0. Real `#333333`, Simulated `#bbbbbb`. Legend on. | 20, 400, 400 x 250 |
| H | Clustered column chart | Same, Y: `[Scale purchase rate]` | "Purchase rate: Real vs Simulated" | Same settings | 430, 400, 400 x 250 |
| I | Clustered column chart | Same, Y: `[Scale mean spend]` | "Mean spend: Real vs Simulated" | Same settings | 840, 400, 420 x 250 |
| J | Text box | - | - | "Simulated customers are generated from patterns in the real 64,000, so similar rates and differences are true by construction. They check the pipeline, not the emails." Size 10. | 20, 670, 1240 x 40 |

## 10. Numbers to check

Pages 1 to 3 (real customers only), with default sliders and no other selection:

| Where | Item | Mens E-Mail | Womens E-Mail | No E-Mail |
|---|---|---|---|---|
| Data | Customers | 21,307 | 21,387 | 21,306 |
| Data | Total spend | $30,311.69 | $23,038.11 | $13,908.33 |
| Page 1 | Mean spend | $1.423 | $1.077 | $0.653 |
| Page 1 | Visit rate | 18.28% | 15.14% | 10.62% |
| Page 1 | Purchase rate | 1.25% | 0.88% | 0.57% |
| Page 1 | Spend lift (95% CI) | $0.770 ($0.485 to $1.055) | $0.424 ($0.169 to $0.680) | - |
| Page 1 | Holm p | < 0.0001 | 0.0011 | - |
| Page 1 | Visit lift, points | 7.66 (7.00 to 8.32) | 4.52 (3.89 to 5.16) | - |
| Page 1 | Purchase lift, points | 0.68 (0.50 to 0.86) | 0.31 (0.15 to 0.47) | - |
| Page 2 | Profit per email | $0.208 ($0.094 to $0.322) | $0.070 (-$0.032 to $0.172) | - |
| Page 2 | Break-even cost | $0.308 | $0.170 | - |
| Page 2 | Break-even margin | 13.0% (9.5% to 20.6%) | 23.6% (14.7% to 59.2%) | - |
| Page 2 | Break-even extra spend | $0.250 | $0.250 | - |
| Page 2 | Decision | Send | Test again | - |
| Page 3 | Lift, 1-3 months | $1.048 ($0.464 to $1.631) | $0.359 (-$0.115 to $0.833) | - |

Also: recommendation = "Send Mens E-Mail"; interaction tests passing = 0 of 12; smallest `p_bh` = 0.213.

Slider spot checks on page 2:

| Margin | Cost | Recommendation |
|---|---|---|
| 60% | $0.10 | Both qualify; prefer Mens E-Mail (higher estimated profit) |
| 20% | $0.10 | No email qualifies for Send; test again: Mens E-Mail |
| 40% | $0.50 | Do not send either email |

Page 4 (scale check, **includes SIMULATED rows**): all rows 1,000,000; simulated rows 936,000; share simulated 93.6%.

| Source | Email | Rows | Visit rate | Purchase rate | Mean spend |
|---|---|---|---|---|---|
| Real | Mens E-Mail | 21,307 | 18.28% | 1.25% | $1.423 |
| Real | Womens E-Mail | 21,387 | 15.14% | 0.88% | $1.077 |
| Real | No E-Mail | 21,306 | 10.62% | 0.57% | $0.653 |
| Simulated | Mens E-Mail | 312,610 | 18.23% | 1.21% | $1.376 |
| Simulated | Womens E-Mail | 311,267 | 15.18% | 0.87% | $1.085 |
| Simulated | No E-Mail | 312,123 | 10.59% | 0.58% | $0.654 |

## 11. Common mistakes

- Using `fact_customers[arm]` or `results_primary[arm]` in a visual. Always use `dim_arm[arm]`.
- A table or card showing "Select one email": it needs one email arm in context (row, legend or visual filter).
- A number column shows a sum of p-values or intervals: set it to "don't summarize".
- Slider left as a range: with several values selected the measures silently fall back to 40% and $0.10. Read `[Assumption label]` to see what is in use.
- Importing by double-clicking the CSVs, which can misread decimals under some regional settings. Use the queries in section 2.
- Slicing page 1 or 2 by customer segment. Profit and intervals are imported for the whole test and will not change, which would mislead.
- Reading page 3 as a targeting rule, or comparing which segments' intervals cross zero.
- Saying Womens E-Mail "does not work". It raised spend; at the assumed base case the profit interval includes break-even, so it is uncertain.
- Removing the "assumption" labels before taking screenshots.
- Using a `Scale` measure on pages 1 to 3, or calling the 1,000,000 rows real customers. Keep the SIMULATED warning in every screenshot of page 4.
