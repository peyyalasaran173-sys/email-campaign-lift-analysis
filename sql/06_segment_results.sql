-- 06_segment_results.sql
-- Business question: does the email seem to work better for some kinds of
-- customer? (Who might get the next one.)
--
-- EXPLORATORY. Many slices are examined, so some will look strong by chance.
-- A lift that is "significant in one segment but not another" is not evidence
-- that the segments differ; the interaction tests in Python address that.
--
-- One tidy (long) result: one row per dimension x segment value x arm.

CREATE VIEW v_segment_results AS
WITH
-- Stack the six dimensions so the metrics are written once, not six times.
segmented AS (
    SELECT 'recency_band' AS dimension, recency_band AS segment_value,
           MIN(recency) OVER (PARTITION BY recency_band) AS sort_key,
           arm, visit, conversion, spend
    FROM customers
    UNION ALL
    SELECT 'history_segment', history_segment,
           CAST(SUBSTR(history_segment, 1, 1) AS INTEGER), arm, visit, conversion, spend
    FROM customers
    UNION ALL
    SELECT 'channel', channel, 0, arm, visit, conversion, spend FROM customers
    UNION ALL
    SELECT 'zip_code', zip_code, 0, arm, visit, conversion, spend FROM customers
    UNION ALL
    SELECT 'newbie', CASE newbie WHEN 1 THEN 'New customer' ELSE 'Established customer' END,
           newbie, arm, visit, conversion, spend
    FROM customers
    UNION ALL
    SELECT 'prior_category', prior_category, 0, arm, visit, conversion, spend FROM customers
),
totals AS (
    SELECT dimension, segment_value, sort_key, arm,
           COUNT(*)           AS n,
           SUM(visit)         AS visitors,
           SUM(conversion)    AS buyers,
           SUM(spend)         AS total_spend,
           SUM(spend * spend) AS total_spend_squared
    FROM segmented
    GROUP BY dimension, segment_value, sort_key, arm
),
metrics AS (
    SELECT dimension, segment_value, sort_key, arm, n, visitors, buyers,
           1.0 * visitors / n AS visit_rate,
           1.0 * buyers / n   AS conversion_rate,
           total_spend,
           total_spend / n    AS mean_spend,
           (total_spend_squared - total_spend * total_spend / n) / (n - 1) AS spend_variance
    FROM totals
)
-- Each email row is compared with No E-Mail customers in the SAME segment.
SELECT
    m.dimension, m.segment_value, m.sort_key, m.arm, m.n, m.visitors, m.buyers,
    m.visit_rate, m.conversion_rate, m.total_spend, m.mean_spend, m.spend_variance,
    c.n AS control_n,
    CASE WHEN m.arm <> c.arm THEN m.mean_spend - c.mean_spend END                     AS spend_lift,
    CASE WHEN m.arm <> c.arm THEN 100.0 * (m.conversion_rate - c.conversion_rate) END AS conversion_lift_pp,
    CASE WHEN m.arm <> c.arm THEN 100.0 * (m.visit_rate - c.visit_rate) END           AS visit_lift_pp
FROM metrics AS m
JOIN metrics AS c
  ON c.dimension = m.dimension
 AND c.segment_value = m.segment_value
 AND c.arm = 'No E-Mail';
