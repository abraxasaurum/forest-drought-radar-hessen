-- Example queries (psql -h localhost -p 5433 -U forest forest -f deploy/queries.sql)

-- 1. Districts ranked by canopy loss since 2017, as share of their forest
SELECT rank_loss_pct AS rank, district, type, forest_ha, loss_total_ha, loss_pct_forest, peak_year
FROM forest.district_summary
ORDER BY rank_loss_pct
LIMIT 10;

-- 2. Hessen total per year (2017 and 2025 are incomplete years)
SELECT year, round(sum(loss_ha)) AS loss_ha,
       round(100 * sum(loss_ha) / (SELECT sum(forest_ha) FROM forest.district), 2) AS loss_pct_forest,
       bool_or(partial_year) AS partial_year
FROM forest.loss_annual
GROUP BY year
ORDER BY year;

-- 3. Trend: districts where the loss in the latest full year rose compared with the year before
SELECT name, year, loss_ha, change_ha, rank_in_year
FROM forest.loss_trend
WHERE year = (SELECT max(year) FROM forest.loss_annual WHERE NOT partial_year)
  AND change_ha > 0
ORDER BY change_ha DESC;

-- 4. Loss in the last 12 months of data, per district
SELECT district, type, loss_last12m_ha,
       round(100 * loss_last12m_ha / forest_ha, 2) AS pct_forest_last12m
FROM forest.district_summary
ORDER BY loss_last12m_ha DESC
LIMIT 10;

-- 5. Spatial query: districts within 25 km of a point (here: near Giessen), EPSG:25832
SELECT name, round((ST_Distance(geom, ST_SetSRID(ST_MakePoint(477500, 5605000), 25832)) / 1000)::numeric, 1) AS km
FROM forest.district
WHERE ST_DWithin(geom, ST_SetSRID(ST_MakePoint(477500, 5605000), 25832), 25000)
ORDER BY km;

-- 6. Canopy moisture (NDMI) of intact forest: districts that were driest relative to the rest of
--    Hessen in June-September of the latest year, with their canopy loss for comparison
SELECT s.district, s.type, round(avg(n.ndmi_vs_hessen), 3) AS ndmi_vs_hessen, s.loss_pct_forest
FROM forest.ndmi_monthly n
JOIN forest.district_summary s USING (ags)
WHERE extract(year FROM n.month) = (SELECT max(extract(year FROM month)) FROM forest.ndmi_monthly)
  AND extract(month FROM n.month) >= 6
GROUP BY s.district, s.type, s.loss_pct_forest
ORDER BY ndmi_vs_hessen
LIMIT 10;
