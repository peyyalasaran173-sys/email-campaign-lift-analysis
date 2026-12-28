-- 07_profit_scenarios.sql
-- Business question: is sending the email worth it, and how expensive or thin
-- could things get before it stops paying (break-even)?
--
-- !!! MARGIN AND EMAIL COST ARE ASSUMPTIONS, NOT DATA. !!!
-- The dataset has neither. Base case: 40% margin and $0.10 per email.
--
--   incremental profit per email = margin x incremental spend - cost
--   break-even cost per email    = margin x incremental spend
--   break-even margin            = cost / incremental spend
--   break-even incremental spend = cost / margin
--
-- ci_low / ci_high carry the uncertainty in incremental spend through each
-- formula. They use the large-sample normal 95% interval (1.96 standard errors,
-- unequal variances, NOT adjusted for making two comparisons). The Welch
-- intervals reported by Python are the statistical reference.

CREATE VIEW v_profit_scenarios AS
WITH
margins (margin) AS (VALUES (0.20), (0.30), (0.40), (0.50), (0.60)),
costs (cost_per_email) AS (VALUES (0.01), (0.05), (0.10), (0.25), (0.50)),
lift AS (
    SELECT t.arm,
           t.spend_lift AS incremental_spend,
           t.spend_lift - 1.959963984540054 * SQRT(t.spend_variance / t.n + c.spend_variance / c.n) AS incremental_spend_ci_low,
           t.spend_lift + 1.959963984540054 * SQRT(t.spend_variance / t.n + c.spend_variance / c.n) AS incremental_spend_ci_high
    FROM v_campaign_results AS t
    JOIN v_campaign_results AS c ON c.arm = 'No E-Mail'
    WHERE t.arm <> 'No E-Mail'
)
SELECT
    'ASSUMED margin and cost' AS scenario_basis,
    l.arm, m.margin, k.cost_per_email,
    CASE WHEN m.margin = 0.40 AND k.cost_per_email = 0.10 THEN 1 ELSE 0 END AS is_base_case,
    l.incremental_spend, l.incremental_spend_ci_low, l.incremental_spend_ci_high,

    m.margin * l.incremental_spend         - k.cost_per_email AS profit_per_email,
    m.margin * l.incremental_spend_ci_low  - k.cost_per_email AS profit_per_email_ci_low,
    m.margin * l.incremental_spend_ci_high - k.cost_per_email AS profit_per_email_ci_high,

    m.margin * l.incremental_spend         AS breakeven_cost_per_email,
    m.margin * l.incremental_spend_ci_low  AS breakeven_cost_per_email_ci_low,
    m.margin * l.incremental_spend_ci_high AS breakeven_cost_per_email_ci_high,

    -- Break-even margin runs the other way: more lift needs less margin, so the
    -- high lift gives the low bound. NULL means no margin could break even.
    CASE WHEN l.incremental_spend         > 0 THEN k.cost_per_email / l.incremental_spend         END AS breakeven_margin,
    CASE WHEN l.incremental_spend_ci_high > 0 THEN k.cost_per_email / l.incremental_spend_ci_high END AS breakeven_margin_ci_low,
    CASE WHEN l.incremental_spend_ci_low  > 0 THEN k.cost_per_email / l.incremental_spend_ci_low  END AS breakeven_margin_ci_high,

    -- A threshold set purely by the assumptions; compare it with the lift and its interval.
    k.cost_per_email / m.margin AS breakeven_incremental_spend,
    CASE
        WHEN l.incremental_spend_ci_low  > k.cost_per_email / m.margin THEN 'Pays back across the interval'
        WHEN l.incremental_spend_ci_high < k.cost_per_email / m.margin THEN 'Loses across the interval'
        ELSE 'Uncertain: interval includes break-even'
    END AS verdict
FROM lift AS l
CROSS JOIN margins AS m
CROSS JOIN costs AS k;
