-- 04_arm_balance.sql
-- Business question: was this a fair test? Before crediting an email for extra
-- spend, the three groups must be the expected size and look alike beforehand.

-- Sample ratio mismatch: the design was equal thirds. The chi-square statistic
-- sums (observed - expected)^2 / expected over the three arms. With 3 arms there
-- are 2 degrees of freedom, where the p-value is exactly EXP(-statistic / 2).
-- A very small p-value would mean the random split itself is suspect.
CREATE VIEW v_arm_sizes AS
WITH sizes AS (
    SELECT arm,
           COUNT(*)                        AS n,
           SUM(COUNT(*)) OVER () / 3.0     AS expected_n,
           1.0 * COUNT(*) / SUM(COUNT(*)) OVER () AS share
    FROM customers
    GROUP BY arm
),
srm AS (
    SELECT SUM((n - expected_n) * (n - expected_n) / expected_n) AS chi_square
    FROM sizes
)
SELECT s.arm, s.n, s.expected_n, s.share,
       r.chi_square             AS srm_chi_square,
       EXP(-r.chi_square / 2.0) AS srm_p_value
FROM sizes AS s
CROSS JOIN srm AS r;

-- Covariate balance: standardised mean difference (SMD) of each pre-send fact,
-- email arm versus No E-Mail:
--     (mean_email - mean_control) / SQRT((var_email + var_control) / 2)
-- |SMD| > 0.1 is flagged. Categories become one 0/1 indicator per level.
CREATE VIEW v_covariate_balance AS
WITH
-- Reshape to one row per customer per covariate so one formula serves them all.
-- x must be REAL (the 1.0 *). SQLite divides two integers as integers, which
-- would silently wreck the variance of a 0/1 column.
long_covariates AS (
    SELECT arm, 'recency' AS covariate, 1.0 * recency AS x FROM customers
    UNION ALL SELECT arm, 'history', history      FROM customers
    UNION ALL SELECT arm, 'mens',    1.0 * mens   FROM customers
    UNION ALL SELECT arm, 'womens',  1.0 * womens FROM customers
    UNION ALL SELECT arm, 'newbie',  1.0 * newbie FROM customers
    UNION ALL
    SELECT c.arm, 'zip_code = ' || l.level, 1.0 * (c.zip_code = l.level)
    FROM customers AS c CROSS JOIN (SELECT DISTINCT zip_code AS level FROM customers) AS l
    UNION ALL
    SELECT c.arm, 'channel = ' || l.level, 1.0 * (c.channel = l.level)
    FROM customers AS c CROSS JOIN (SELECT DISTINCT channel AS level FROM customers) AS l
    UNION ALL
    SELECT c.arm, 'history_segment = ' || l.level, 1.0 * (c.history_segment = l.level)
    FROM customers AS c CROSS JOIN (SELECT DISTINCT history_segment AS level FROM customers) AS l
),
stats AS (
    SELECT covariate, arm,
           AVG(x) AS mean_x,
           -- sample variance from sums (SQLite has no STDDEV)
           (SUM(x * x) - SUM(x) * SUM(x) / COUNT(*)) / (COUNT(*) - 1) AS var_x
    FROM long_covariates
    GROUP BY covariate, arm
),
compared AS (
    SELECT t.covariate, t.arm,
           t.mean_x AS mean_email,
           c.mean_x AS mean_control,
           (t.mean_x - c.mean_x) / SQRT((t.var_x + c.var_x) / 2.0) AS smd
    FROM stats AS t
    JOIN stats AS c ON c.covariate = t.covariate AND c.arm = 'No E-Mail'
    WHERE t.arm <> 'No E-Mail'
)
SELECT covariate, arm, mean_email, mean_control, smd,
       -- a missing SMD must never read as OK
       CASE WHEN ABS(smd) <= 0.1 THEN 'OK' ELSE 'CHECK' END AS balance_flag
FROM compared;
