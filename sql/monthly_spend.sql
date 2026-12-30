-- Monthly budget vs committed spend by region, with running totals.
WITH monthly_budget AS (
    SELECT region, month, SUM(budget_usd) AS budget_usd
    FROM budget GROUP BY region, month
),
monthly_committed AS (
    SELECT region, month, SUM(amount_usd) AS committed_usd
    FROM quotes WHERE status = 'Approved'
    GROUP BY region, month
)
SELECT b.region, b.month,
       ROUND(b.budget_usd, 2)                         AS budget_usd,
       ROUND(COALESCE(c.committed_usd, 0), 2)         AS committed_usd,
       ROUND(SUM(b.budget_usd) OVER (PARTITION BY b.region ORDER BY b.month), 2)                 AS cumulative_budget_usd,
       ROUND(SUM(COALESCE(c.committed_usd, 0)) OVER (PARTITION BY b.region ORDER BY b.month), 2) AS cumulative_committed_usd
FROM monthly_budget b
LEFT JOIN monthly_committed c ON c.region = b.region AND c.month = b.month
ORDER BY b.region, b.month;
