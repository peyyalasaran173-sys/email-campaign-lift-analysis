# Data dictionary

This part describes the **real** data; simulated customers are described [at the end](#simulated-customers-936000).

File: `data/raw/hillstrom_email.csv` (never modified). One row per customer, 64,000 rows, 12 columns, no blank values. Ranges below were read from the file.

Source: Kevin Hillstrom, MineThatData, 2008 ([post](https://blog.minethatdata.com/2008/03/minethatdata-e-mail-analytics-and-data.html)).

## Raw columns
"Before" columns describe the customer before the email and can be used for balance checks and segments. "Outcome" columns are measured in the two weeks after the send.

| Column | Role | Type | Meaning | Allowed values / observed range | Quirks |
|---|---|---|---|---|---|
| `recency` | Before | integer | Months since last purchase | 1 to 12 | 1 is the most common value (8,952 rows) |
| `history_segment` | Before | text | Band of past-year spend | 7 labels, listed below | Labels contain `$`, commas and a numeric prefix |
| `history` | Before | decimal | Dollars spent in the past year | 29.99 to 3,345.93 | 7,947 rows sit exactly at 29.99, which looks like a floor |
| `mens` | Before | 0/1 | Bought mens merchandise in the past year | 0, 1 | Not the email arm |
| `womens` | Before | 0/1 | Bought womens merchandise in the past year | 0, 1 | Not the email arm. No row has both flags 0 |
| `zip_code` | Before | text | Area type, not an actual zip code | `Surburban` (28,776), `Urban` (25,661), `Rural` (9,563) | `Surburban` is misspelled in the source; cleaned to `Suburban` |
| `newbie` | Before | 0/1 | New customer in the past 12 months | 0 (31,856), 1 (32,144) | |
| `channel` | Before | text | Channel used to buy in the past year | `Web` (28,217), `Phone` (28,021), `Multichannel` (7,762) | |
| `segment` | Treatment | text | Randomly assigned arm | `Womens E-Mail` (21,387), `Mens E-Mail` (21,307), `No E-Mail` (21,306) | Despite the name, this is the test arm, not a customer segment |
| `visit` | Outcome | 0/1 | Visited the website | 0, 1 | |
| `conversion` | Outcome | 0/1 | Made a purchase | 0, 1 | |
| `spend` | Outcome | decimal | Dollars spent | 0 to 499 | Mostly zero: 578 rows are above 0 (smallest 29.99). 12 rows are exactly 499, which may be a cap |

### `history_segment` values
| Label | Rows | Observed `history` range |
|---|---|---|
| `1) $0 - $100` | 22,970 | 29.99 to 99.99 |
| `2) $100 - $200` | 14,254 | 100.00 to 199.98 |
| `3) $200 - $350` | 12,289 | 200.00 to 349.96 |
| `4) $350 - $500` | 6,409 | 350.01 to 499.95 |
| `5) $500 - $750` | 4,911 | 500.00 to 749.79 |
| `6) $750 - $1,000` | 1,859 | 750.01 to 999.75 |
| `7) $1,000 +` | 1,308 | 1,000.15 to 3,345.93 |

## File-level quirks
- No customer id. Rows cannot be matched to any other data.
- 6,562 rows are exact copies of an earlier row. With no id and a limited set of values, we cannot tell whether these are repeats or different customers who look alike. They are kept, so the counts match the source.
- `visit`, `conversion` and `spend` are consistent: every purchase has a visit and a spend above 0, and every spend above 0 is a purchase.
- No email cost, margin, currency, send date, open or click data.
- Use a real CSV parser. Splitting on commas breaks `history_segment`.

## Derived fields
Column names here are descriptive; the SQL files are the reference for exact names.

| Field | Type | Definition |
|---|---|---|
| `customer_id` | integer | Generated from row order. Has no meaning outside this project |
| `zip_code` (cleaned) | text | `Surburban` changed to `Suburban` |
| Recency band | text | `1-3`, `4-6`, `7-9`, `10-12` months |
| Prior category | text | Mens only (`mens`=1, `womens`=0), Womens only (0, 1), Both (1, 1) |
| Incremental spend per customer | decimal | Mean spend in an email arm minus mean spend in No E-Mail, over all customers including zeros |
| Conversion lift, visit lift | decimal | Difference in rates (percentage points) and relative change (difference divided by the No E-Mail rate) |
| Standardized mean difference (SMD) | decimal | Gap between an email arm and No E-Mail on a "before" column, in standard deviation units |
| Incremental profit per email | decimal | Margin x incremental spend - cost (assumed margin and cost) |
| Break-even cost, margin, incremental spend | decimal | See [the analysis plan](04_analysis_plan.md) |

## Simulated customers (936,000)
**These are not real people.** They exist to run the pipeline on 1,000,000 rows (64,000 real + 936,000 simulated) and are not evidence about the emails.

| Where | What it holds |
|---|---|
| `data/simulated/simulated_customers.csv` | 936,000 simulated rows |
| Table `customers_simulated` | The same rows in the database |
| Table `customers` | The 64,000 real customers only |
| View `customers_all` | Both, 1,000,000 rows, with `data_source` |

### `data_source`
Text: `Real` or `Simulated`. It is in the simulated table and file and in the `customers_all` view. The `customers` table has no such column because all its rows are real. Always group or filter by it.

### How each column is generated
Seed 42. Columns have the same names, meanings and allowed values as in the cleaned real table. No new fields were invented.

| Column | How it is made |
|---|---|
| `customer_id` | Continues the numbering: 64,001 to 1,000,000 |
| `recency`, `history_segment`, `mens`, `womens`, `zip_code`, `newbie`, `channel` | Copied together from one real customer picked at random, with replacement |
| `recency_band`, `prior_category` | Come with the copied profile |
| `history` | The copied value moved by a few percent (random, about 5%), kept inside its `history_segment` band. Values at the 29.99 floor stay at 29.99 |
| `arm` | One of the three arms with equal chance, independent of the profile |
| `visit`, `conversion`, `spend` | Copied together from a random real customer in the same arm with the same recency band, the same prior category and the same side of $200 past spend |
| `data_source` | Always `Simulated` |

### What the method cannot capture
- No new information: outcomes are copies of real ones, so similar lifts are true by construction.
- Links between outcomes and area, channel, newbie, exact recency or finer spend levels are kept only as far as the matching columns carry them.
- No spend amounts, kinds of customer, dates or retailers beyond the real data.
