-- 11_scale_quality.sql
-- Business question: did the million-row load arrive complete and sensible?
-- One row per check per data_source, so a problem can be traced to its source.

CREATE VIEW v_scale_data_quality AS
WITH
summary AS (
    SELECT data_source,
           COUNT(*)                                             AS row_count,
           COUNT(*) - COUNT(DISTINCT customer_id)               AS repeated_ids,
           SUM(conversion > visit)                              AS purchase_without_visit,
           SUM((spend > 0) <> (conversion = 1))                 AS spend_flag_mismatch,
           SUM(mens = 0 AND womens = 0)                         AS bought_neither,
           SUM(NOT CASE SUBSTR(history_segment, 1, 1)
                   WHEN '1' THEN history < 101
                   WHEN '2' THEN history BETWEEN  99 AND 201
                   WHEN '3' THEN history BETWEEN 199 AND 351
                   WHEN '4' THEN history BETWEEN 349 AND 501
                   WHEN '5' THEN history BETWEEN 499 AND 751
                   WHEN '6' THEN history BETWEEN 749 AND 1001
                   WHEN '7' THEN history >= 999
                   ELSE 0
               END)                                             AS history_outside_band,
           SUM(history < 29.99 OR history > 3345.93)            AS history_out_of_range,
           SUM(spend > 0 AND (spend < 29.99 OR spend > 499))    AS spend_out_of_range
    FROM customers_all
    GROUP BY data_source
),
-- Turn the one-row-per-source summary into one row per check.
checks (check_order, check_name, data_source, observed, expected) AS (
    SELECT 1, 'rows', data_source, row_count,
           CASE data_source WHEN 'Real' THEN 64000 ELSE 936000 END FROM summary
    UNION ALL SELECT 2, 'repeated customer ids', data_source, repeated_ids, 0 FROM summary
    UNION ALL SELECT 3, 'purchase without a visit', data_source, purchase_without_visit, 0 FROM summary
    UNION ALL SELECT 4, 'spend and purchase flag disagree', data_source, spend_flag_mismatch, 0 FROM summary
    UNION ALL SELECT 5, 'bought neither mens nor womens', data_source, bought_neither, 0 FROM summary
    UNION ALL SELECT 6, 'history outside its history_segment band', data_source, history_outside_band, 0 FROM summary
    UNION ALL SELECT 7, 'history outside the real range', data_source, history_out_of_range, 0 FROM summary
    UNION ALL SELECT 8, 'spend outside the real range', data_source, spend_out_of_range, 0 FROM summary
    UNION ALL
    -- ids must not collide across the two tables either
    SELECT 9, 'ids present in both real and simulated', 'Both',
           (SELECT COUNT(*) FROM customers JOIN customers_simulated USING (customer_id)), 0
)
SELECT check_order, check_name, data_source, observed, expected,
       CASE WHEN observed = expected THEN 'PASS' ELSE 'FAIL' END AS status
FROM checks;
