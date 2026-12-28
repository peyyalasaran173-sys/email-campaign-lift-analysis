-- 10_customers_all.sql
-- Business question: how do we query all 1,000,000 rows without ever losing
-- track of which ones are real?
--
-- A view, not a copy: UNION ALL stacks the two tables when queried, so nothing is
-- stored twice. UNION ALL (not UNION) because there is nothing to de-duplicate,
-- and de-duplicating a million rows would cost a sort.
-- ALWAYS group or filter by data_source. Combined rows are not 1,000,000 real
-- customers and are not evidence about the emails.

CREATE VIEW customers_all AS
SELECT customer_id, recency, recency_band, history_segment, history, mens, womens,
       prior_category, zip_code, newbie, channel, arm, visit, conversion, spend,
       'Real' AS data_source
FROM customers
UNION ALL
SELECT customer_id, recency, recency_band, history_segment, history, mens, womens,
       prior_category, zip_code, newbie, channel, arm, visit, conversion, spend,
       -- a literal, not the column, so an index can answer queries on its own
       'Simulated' AS data_source
FROM customers_simulated;

-- Index for "find customers by past spend and recency" (see 14_scale_queries.sql).
-- history comes first because a high-value threshold rules out most rows; recency
-- and channel are included so SQLite can answer from the index alone (a "covering"
-- index). Only the simulated table is indexed: the real table is small and stays
-- exactly as the headline views expect it.
CREATE INDEX idx_simulated_history ON customers_simulated (history, recency, channel);
