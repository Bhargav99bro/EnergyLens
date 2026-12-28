-- Reproducible SQL analysis. Run via Python sqlite3 or SQLite shell.
-- 1. Per-building totals, normalized energy intensity across the entire observation period.
SELECT b.name, COUNT(*) AS observed_hours, ROUND(SUM(r.kwh),2) AS total_kwh,
       ROUND(SUM(r.kwh)/b.floor_area_m2,3) AS period_kwh_per_m2,
       ROUND(MAX(r.kwh),2) AS peak_hour_kw,
       ROUND(100*SUM(CASE WHEN hour<6 OR hour>=22 THEN kwh ELSE 0 END)/SUM(kwh),1) AS night_energy_pct
FROM readings r JOIN buildings b USING (building_id) GROUP BY b.building_id;
-- 2. Coincident site peak, NOT sum of independently occurring building peaks.
SELECT ts,ROUND(SUM(kwh),2) AS coincident_site_kw
FROM readings GROUP BY ts ORDER BY coincident_site_kw DESC LIMIT 10;
-- 3. Daily time-of-use split and illustrative expenditure.
SELECT day,ROUND(SUM(kwh),2) AS kwh,
 ROUND(SUM(CASE WHEN hour>=17 AND hour<22 THEN kwh ELSE 0 END),2) AS expensive_window_kwh,
 ROUND(SUM(illustrative_cost_inr),2) AS illustrative_cost_inr FROM readings GROUP BY day ORDER BY day;
-- 4. Highest absolute robust-baseline deviations; do not treat flags as confirmed failures.
SELECT ts,building_id,kwh,expected_kwh,robust_z,label
FROM readings WHERE phase='test' AND flag=1 ORDER BY ABS(robust_z) DESC LIMIT 20;
-- 5. Coverage counts, duplicates impossible under the primary key.
SELECT building_id,COUNT(*) AS observations,COUNT(DISTINCT ts) AS distinct_hours,MIN(ts) AS start,MAX(ts) AS end
FROM readings GROUP BY building_id;
