-- Quotes awaiting approval, with the budget position of their site and GL code,
-- so approvers can see whether there is room in the budget before signing off.
WITH position AS (
    SELECT b.site, b.gl_code,
           SUM(b.budget_usd) AS budget_usd,
           (SELECT COALESCE(SUM(q.amount_usd), 0) FROM quotes q
             WHERE q.site = b.site AND q.gl_code = b.gl_code AND q.status = 'Approved') AS committed_usd
    FROM budget b
    GROUP BY b.site, b.gl_code
)
SELECT q.quote_id, q.created_by, q.created_date, q.region, q.site, q.gl_code, q.gl_name,
       q.vendor, q.description, ROUND(q.amount_usd, 2) AS amount_usd,
       q.lom_status, q.rom_status,
       ROUND(p.budget_usd - p.committed_usd, 2)                        AS budget_remaining_usd,
       CASE WHEN q.amount_usd > p.budget_usd - p.committed_usd
            THEN 'Over budget' ELSE 'Within budget' END                AS budget_check
FROM quotes q
JOIN position p ON p.site = q.site AND p.gl_code = q.gl_code
WHERE q.status = 'Submitted'
ORDER BY budget_check ASC, q.amount_usd DESC;  -- over-budget quotes first
