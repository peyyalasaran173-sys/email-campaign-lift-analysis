-- 13_scale_metrics.sql
-- Business question: does the pipeline give arm metrics on a million rows, and
-- do the SIMULATED rates resemble the real ones?
--
-- DESCRIPTIVE ONLY. Simulated outcomes are copies of real outcomes, so similar
-- lifts are true by construction. No tests, intervals or profit decisions here:
-- the findings come from the real rows (views 05 to 08).

CREATE VIEW v_scale_arm_metrics AS
WITH metrics AS (
    SELECT data_source, arm,
           COUNT(*)        AS n,
           SUM(visit)      AS visitors,
           SUM(conversion) AS buyers,
           AVG(visit)      AS visit_rate,
           AVG(conversion) AS conversion_rate,
           SUM(spend)      AS total_spend,
           AVG(spend)      AS mean_spend
    FROM customers_all
    GROUP BY data_source, arm
)
SELECT m.*,
       -- each arm against No E-Mail from the SAME source
       CASE WHEN m.arm <> c.arm THEN m.mean_spend - c.mean_spend END                     AS spend_difference,
       CASE WHEN m.arm <> c.arm THEN 100.0 * (m.conversion_rate - c.conversion_rate) END AS conversion_difference_pp,
       CASE WHEN m.arm <> c.arm THEN 100.0 * (m.visit_rate - c.visit_rate) END           AS visit_difference_pp
FROM metrics AS m
JOIN metrics AS c ON c.data_source = m.data_source AND c.arm = 'No E-Mail';
