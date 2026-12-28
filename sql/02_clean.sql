-- 02_clean.sql
-- Business question: can we trust and group these customers consistently?
--
-- Cleaning is deliberately small, and every change is listed here:
--   1. Text is cast to numbers.
--   2. The source spelling 'Surburban' becomes 'Suburban'.
--   3. The column 'segment' is renamed 'arm' (it is the email group, not a
--      customer segment, and the two words are easy to confuse).
--   4. Two groupings are derived: recency_band and prior_category.
-- No rows are dropped. An unexpected value is passed through or left NULL so
-- that a constraint in 01_schema.sql rejects it.

INSERT INTO customers (
    customer_id, recency, recency_band, history_segment, history, mens, womens,
    prior_category, zip_code, newbie, channel, arm, visit, conversion, spend
)
SELECT
    customer_id,
    CAST(recency AS INTEGER),
    CASE
        WHEN CAST(recency AS INTEGER) BETWEEN 1 AND 3   THEN '1-3'
        WHEN CAST(recency AS INTEGER) BETWEEN 4 AND 6   THEN '4-6'
        WHEN CAST(recency AS INTEGER) BETWEEN 7 AND 9   THEN '7-9'
        WHEN CAST(recency AS INTEGER) BETWEEN 10 AND 12 THEN '10-12'
    END,
    history_segment,
    CAST(history AS REAL),
    CAST(mens AS INTEGER),
    CAST(womens AS INTEGER),
    CASE
        WHEN mens = '1' AND womens = '1' THEN 'Both'
        WHEN mens = '1' AND womens = '0' THEN 'Mens only'
        WHEN mens = '0' AND womens = '1' THEN 'Womens only'
    END,
    CASE zip_code WHEN 'Surburban' THEN 'Suburban' ELSE zip_code END,
    CAST(newbie AS INTEGER),
    channel,
    segment,
    CAST(visit AS INTEGER),
    CAST(conversion AS INTEGER),
    CAST(spend AS REAL)
FROM raw_customers;

CREATE INDEX idx_customers_arm ON customers (arm);
