-- 03_data_quality.sql
-- Business question: is the data fit to base a spending decision on?
--
-- One row per check. Status is PASS or FAIL for hard rules, and INFO for facts
-- an analyst should know about that are not errors.

CREATE VIEW v_data_quality AS
WITH
-- Groups of rows that are identical on every source column. With no customer id
-- these cannot be told apart from genuinely different but similar customers.
duplicate_groups AS (
    SELECT COUNT(*) AS copies
    FROM raw_customers
    GROUP BY recency, history_segment, history, mens, womens, zip_code,
             newbie, channel, segment, visit, conversion, spend
),
checks (check_order, check_name, observed, expected) AS (
    SELECT 1, 'rows in source', COUNT(*), 64000 FROM raw_customers
    UNION ALL
    SELECT 2, 'rows lost or added by cleaning',
           (SELECT COUNT(*) FROM raw_customers) - (SELECT COUNT(*) FROM customers), 0
    UNION ALL
    SELECT 3, 'blank values in source',
           SUM('' IN (TRIM(recency), TRIM(history_segment), TRIM(history), TRIM(mens),
                      TRIM(womens), TRIM(zip_code), TRIM(newbie), TRIM(channel),
                      TRIM(segment), TRIM(visit), TRIM(conversion), TRIM(spend))), 0
    FROM raw_customers
    UNION ALL
    SELECT 4, 'purchase without a visit', SUM(conversion = 1 AND visit = 0), 0 FROM customers
    UNION ALL
    SELECT 5, 'spend and purchase flag disagree', SUM((spend > 0) <> (conversion = 1)), 0 FROM customers
    UNION ALL
    SELECT 6, 'bought neither mens nor womens', SUM(mens = 0 AND womens = 0), 0 FROM customers
    UNION ALL
    -- The label starts with its band number; check the dollar value sits in that band
    -- (1 dollar of slack because the published edges are rounded).
    SELECT 7, 'history outside its history_segment band',
           SUM(NOT CASE SUBSTR(history_segment, 1, 1)
                   WHEN '1' THEN history < 101
                   WHEN '2' THEN history BETWEEN  99 AND 201
                   WHEN '3' THEN history BETWEEN 199 AND 351
                   WHEN '4' THEN history BETWEEN 349 AND 501
                   WHEN '5' THEN history BETWEEN 499 AND 751
                   WHEN '6' THEN history BETWEEN 749 AND 1001
                   WHEN '7' THEN history >= 999
                   ELSE 0
               END), 0
    FROM customers
)
SELECT check_order, check_name, observed, expected,
       CASE WHEN observed = expected THEN 'PASS' ELSE 'FAIL' END AS status
FROM checks
UNION ALL
SELECT 101, 'rows that are exact copies of an earlier row', SUM(copies - 1), NULL, 'INFO' FROM duplicate_groups
UNION ALL
SELECT 102, 'customers at the minimum history value', COUNT(*), NULL, 'INFO'
FROM customers WHERE history = (SELECT MIN(history) FROM customers)
UNION ALL
SELECT 103, 'minimum history (dollars)', MIN(history), NULL, 'INFO' FROM customers
UNION ALL
SELECT 104, 'maximum history (dollars)', MAX(history), NULL, 'INFO' FROM customers
UNION ALL
SELECT 105, 'customers who spent anything after the send', SUM(spend > 0), NULL, 'INFO' FROM customers
UNION ALL
SELECT 106, 'maximum spend after the send (dollars)', MAX(spend), NULL, 'INFO' FROM customers
UNION ALL
SELECT 107, 'customers at the maximum spend value', COUNT(*), NULL, 'INFO'
FROM customers WHERE spend = (SELECT MAX(spend) FROM customers);
