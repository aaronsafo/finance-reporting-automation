-- Full-year budget vs committed spend, by region, site and GL code.
-- Committed = approved quotes. Pending = quotes still awaiting approval.
WITH budget_fy AS (
    SELECT region, site, gl_code, gl_name, category, SUM(budget_usd) AS budget_usd
    FROM budget
    GROUP BY region, site, gl_code, gl_name, category
),
quotes_agg AS (
    SELECT site, gl_code,
           SUM(CASE WHEN status = 'Approved'  THEN amount_usd ELSE 0 END) AS committed_usd,
           SUM(CASE WHEN status = 'Submitted' THEN amount_usd ELSE 0 END) AS pending_usd,
           SUM(CASE WHEN status = 'Approved'  THEN 1 ELSE 0 END)          AS approved_quotes
    FROM quotes
    GROUP BY site, gl_code
)
SELECT b.region, b.site, b.gl_code, b.gl_name, b.category,
       ROUND(b.budget_usd, 2)                                            AS budget_usd,
       ROUND(COALESCE(q.committed_usd, 0), 2)                            AS committed_usd,
       ROUND(COALESCE(q.pending_usd, 0), 2)                              AS pending_usd,
       ROUND(b.budget_usd - COALESCE(q.committed_usd, 0), 2)             AS remaining_usd,
       ROUND(100.0 * COALESCE(q.committed_usd, 0) / b.budget_usd, 1)     AS pct_committed,
       COALESCE(q.approved_quotes, 0)                                    AS approved_quotes
FROM budget_fy b
LEFT JOIN quotes_agg q ON q.site = b.site AND q.gl_code = b.gl_code
ORDER BY b.region, b.site, b.gl_code;
