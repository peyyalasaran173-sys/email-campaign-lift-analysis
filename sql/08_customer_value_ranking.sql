-- 08_customer_value_ranking.sql
-- Business question: if only some customers can be emailed, does the email add
-- more among those who spent more in the past?
--
-- EXPLORATORY. Each cell holds roughly 2,100 customers and very few buyers, so
-- the decile lifts are noisy. This ranks by past value, which is not the same as
-- ranking by how much the email will change behaviour.
--
-- Decile 1 = highest past spend. history is measured before the send, so using
-- it to group customers does not disturb the randomised comparison.
-- Many customers share the same history value (notably the minimum), and NTILE
-- splits such ties between neighbouring deciles. customer_id is the tie-breaker
-- so the result is reproducible.

CREATE VIEW v_customer_value_rank AS
SELECT
    customer_id, arm, history,
    ROW_NUMBER()    OVER (ORDER BY history DESC, customer_id) AS value_rank,
    NTILE(10)       OVER (ORDER BY history DESC, customer_id) AS value_decile,
    visit, conversion, spend
FROM customers;

CREATE VIEW v_decile_lift AS
WITH by_decile AS (
    SELECT value_decile, arm,
           COUNT(*)        AS n,
           MIN(history)    AS min_history,
           MAX(history)    AS max_history,
           SUM(visit)      AS visitors,
           SUM(conversion) AS buyers,
           SUM(spend)      AS total_spend
    FROM v_customer_value_rank
    GROUP BY value_decile, arm
),
metrics AS (
    SELECT *,
           -- dollar range of the whole decile, across all three arms
           MIN(min_history) OVER (PARTITION BY value_decile) AS decile_min_history,
           MAX(max_history) OVER (PARTITION BY value_decile) AS decile_max_history,
           1.0 * visitors / n AS visit_rate,
           1.0 * buyers / n   AS conversion_rate,
           total_spend / n    AS mean_spend
    FROM by_decile
)
SELECT
    'Exploratory' AS analysis_type,
    m.value_decile, m.decile_min_history, m.decile_max_history,
    m.arm, m.n, m.visitors, m.buyers,
    m.visit_rate, m.conversion_rate, m.total_spend, m.mean_spend,
    CASE WHEN m.arm <> c.arm THEN m.mean_spend - c.mean_spend END                     AS spend_lift,
    CASE WHEN m.arm <> c.arm THEN 100.0 * (m.conversion_rate - c.conversion_rate) END AS conversion_lift_pp,
    CASE WHEN m.arm <> c.arm THEN 100.0 * (m.visit_rate - c.visit_rate) END           AS visit_lift_pp
FROM metrics AS m
JOIN metrics AS c ON c.value_decile = m.value_decile AND c.arm = 'No E-Mail';
