-- 12_scale_profile.sql
-- Business question: do the SIMULATED customers look like the real ones?

-- Share of customers in each category, real beside simulated.
CREATE VIEW v_scale_profile_shares AS
WITH
-- Count every combination of the columns once (one pass over 1,000,000 rows),
-- then work from these few thousand counted rows instead of scanning eight times.
combinations AS MATERIALIZED (
    SELECT data_source, recency, history_segment, history = 29.99 AS at_floor,
           prior_category, zip_code, newbie, channel, arm,
           COUNT(*) AS n
    FROM customers_all
    GROUP BY data_source, recency, history_segment, at_floor,
             prior_category, zip_code, newbie, channel, arm
),
long_profile AS (
    SELECT data_source, 'recency' AS dimension, CAST(recency AS TEXT) AS level, recency AS sort_key, n FROM combinations
    UNION ALL SELECT data_source, 'history_segment', history_segment, 0, n FROM combinations
    UNION ALL SELECT data_source, 'at_history_floor', CASE WHEN at_floor THEN 'yes' ELSE 'no' END, 0, n FROM combinations
    UNION ALL SELECT data_source, 'prior_category', prior_category, 0, n FROM combinations
    UNION ALL SELECT data_source, 'zip_code', zip_code, 0, n FROM combinations
    UNION ALL SELECT data_source, 'newbie', CAST(newbie AS TEXT), 0, n FROM combinations
    UNION ALL SELECT data_source, 'channel', channel, 0, n FROM combinations
    UNION ALL SELECT data_source, 'arm', arm, 0, n FROM combinations
),
counts AS (
    SELECT dimension, level, sort_key, data_source, SUM(n) AS n
    FROM long_profile
    GROUP BY dimension, level, sort_key, data_source
),
shares AS (
    -- window function: each count divided by the total for its dimension and source
    SELECT *, 1.0 * n / SUM(n) OVER (PARTITION BY dimension, data_source) AS share
    FROM counts
)
-- conditional aggregation pivots the two sources into two columns
SELECT dimension, level, MIN(sort_key) AS sort_key,
       SUM(CASE WHEN data_source = 'Real'      THEN n ELSE 0 END)     AS real_n,
       SUM(CASE WHEN data_source = 'Simulated' THEN n ELSE 0 END)     AS simulated_n,
       SUM(CASE WHEN data_source = 'Real'      THEN share ELSE 0 END) AS real_share,
       SUM(CASE WHEN data_source = 'Simulated' THEN share ELSE 0 END) AS simulated_share,
       100.0 * (SUM(CASE WHEN data_source = 'Simulated' THEN share ELSE 0 END)
              - SUM(CASE WHEN data_source = 'Real'      THEN share ELSE 0 END)) AS difference_pp
FROM shares
GROUP BY dimension, level;

-- history and recency summaries. SQLite has no MEDIAN, so count how often each
-- value occurs, keep a running total with a window function, and take the first
-- value at which the running total reaches each position.
CREATE VIEW v_scale_profile_summary AS
WITH
value_counts AS (
    SELECT data_source, 'history' AS measure, history AS x, COUNT(*) AS n
    FROM customers_all
    GROUP BY data_source, history
    UNION ALL
    SELECT data_source, 'recency', 1.0 * recency, COUNT(*)
    FROM customers_all
    GROUP BY data_source, recency
),
running AS (
    SELECT data_source, measure, x, n,
           SUM(n) OVER (PARTITION BY measure, data_source ORDER BY x) AS rows_up_to_here,
           SUM(n) OVER (PARTITION BY measure, data_source)            AS total
    FROM value_counts
)
SELECT measure, data_source,
       SUM(n)          AS n,
       SUM(x * n) / SUM(n) AS mean,
       MIN(x)          AS minimum,
       MIN(CASE WHEN rows_up_to_here >= 0.25 * total THEN x END) AS p25,
       MIN(CASE WHEN rows_up_to_here >= 0.50 * total THEN x END) AS median,
       MIN(CASE WHEN rows_up_to_here >= 0.75 * total THEN x END) AS p75,
       MIN(CASE WHEN rows_up_to_here >= 0.99 * total THEN x END) AS p99,
       MAX(x)          AS maximum
FROM running
GROUP BY measure, data_source;
