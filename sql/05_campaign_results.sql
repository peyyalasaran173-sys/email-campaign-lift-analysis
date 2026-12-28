-- 05_campaign_results.sql
-- Business question (the main one): did the emails cause extra spend, or would
-- customers have bought anyway?
--
-- The No E-Mail arm shows what "anyway" looks like. Every average is over ALL
-- customers in the arm, including the many who spent nothing. Averaging over
-- buyers only would compare groups that the email itself helped to select.

CREATE VIEW v_campaign_results AS
WITH totals AS (
    SELECT arm,
           COUNT(*)           AS n,
           SUM(visit)         AS visitors,
           SUM(conversion)    AS buyers,
           SUM(spend)         AS total_spend,
           SUM(spend * spend) AS total_spend_squared
    FROM customers
    GROUP BY arm
),
metrics AS (
    SELECT arm, n, visitors, buyers,
           1.0 * visitors / n AS visit_rate,
           1.0 * buyers / n   AS conversion_rate,
           total_spend,
           total_spend / n    AS mean_spend,
           -- sample variance from sums; Python uses it for the Welch t-test
           (total_spend_squared - total_spend * total_spend / n) / (n - 1) AS spend_variance
    FROM totals
),
control AS (
    SELECT * FROM metrics WHERE arm = 'No E-Mail'
)
-- Lift columns are NULL on the control row: it is the yardstick, not a result.
-- *_pp = percentage points; *_rel_pct = relative change in percent.
SELECT
    m.arm, m.n, m.visitors, m.buyers,
    m.visit_rate, m.conversion_rate, m.total_spend, m.mean_spend, m.spend_variance,
    CASE WHEN m.arm <> c.arm THEN m.mean_spend - c.mean_spend END                      AS spend_lift,
    CASE WHEN m.arm <> c.arm THEN 100.0 * (m.mean_spend / c.mean_spend - 1) END        AS spend_lift_rel_pct,
    CASE WHEN m.arm <> c.arm THEN 100.0 * (m.conversion_rate - c.conversion_rate) END  AS conversion_lift_pp,
    CASE WHEN m.arm <> c.arm THEN 100.0 * (m.conversion_rate / c.conversion_rate - 1) END AS conversion_lift_rel_pct,
    CASE WHEN m.arm <> c.arm THEN 100.0 * (m.visit_rate - c.visit_rate) END            AS visit_lift_pp,
    CASE WHEN m.arm <> c.arm THEN 100.0 * (m.visit_rate / c.visit_rate - 1) END        AS visit_lift_rel_pct
FROM metrics AS m
CROSS JOIN control AS c;
