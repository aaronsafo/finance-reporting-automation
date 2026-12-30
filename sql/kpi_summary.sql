-- KPI performance by region and month: average score and number of KPIs below target.
SELECT region, month,
       ROUND(AVG(score_pct), 1)                                   AS avg_score_pct,
       SUM(CASE WHEN score_pct < target_pct THEN 1 ELSE 0 END)    AS kpis_failed,
       COUNT(*)                                                   AS kpis_measured
FROM kpi
GROUP BY region, month
ORDER BY region, month;
