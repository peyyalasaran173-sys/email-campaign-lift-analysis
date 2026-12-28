-- 14_scale_queries.sql
-- Two everyday analyst questions, run on all 1,000,000 rows. Both use only facts
-- known BEFORE the send, and both report how many rows are SIMULATED.

-- Question 1: how concentrated is past spend? (Pareto view)
-- NTILE cuts customers into ten equal groups from highest to lowest past spend,
-- separately for real and simulated rows (PARTITION BY data_source), so the two
-- can be compared. SUM() OVER (... ORDER BY ...) is a running total down the groups.
CREATE VIEW v_scale_value_concentration AS
WITH ranked AS (
    SELECT data_source, history,
           NTILE(10) OVER (PARTITION BY data_source
                           ORDER BY history DESC, customer_id) AS value_decile
    FROM customers_all
),
by_decile AS (
    SELECT data_source, value_decile,
           COUNT(*)     AS customers,
           MIN(history) AS min_history,
           MAX(history) AS max_history,
           SUM(history) AS total_history
    FROM ranked
    GROUP BY data_source, value_decile
)
SELECT data_source, value_decile, customers, min_history, max_history, total_history,
       total_history / SUM(total_history) OVER (PARTITION BY data_source) AS share_of_past_spend,
       SUM(total_history) OVER (PARTITION BY data_source ORDER BY value_decile)
           / SUM(total_history) OVER (PARTITION BY data_source)           AS cumulative_share
FROM by_decile;

-- Question 2: how big is a "recent, high-value" audience in each channel?
-- The WHERE clause keeps only a small share of rows. idx_simulated_history
-- (10_customers_all.sql) holds history, recency and channel, which is every column
-- needed here, so SQLite answers from the index alone (a "covering index") and
-- jumps straight to history >= 500 instead of reading 936,000 rows.
-- The two tables are read directly (not through customers_all) so that the
-- simulated branch can stay inside the index.
-- Check it with:  EXPLAIN QUERY PLAN SELECT * FROM v_scale_audience;
CREATE VIEW v_scale_audience AS
SELECT 'Real' AS data_source, channel, COUNT(*) AS customers, AVG(history) AS mean_history
FROM customers
WHERE history >= 500 AND recency <= 3
GROUP BY channel
UNION ALL
SELECT 'Simulated', channel, COUNT(*), AVG(history)
FROM customers_simulated
WHERE history >= 500 AND recency <= 3
GROUP BY channel;
