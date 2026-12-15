-- Views used by GeoServer, QGIS and the example queries.

-- Annual loss per district, with share of the district's forest.
CREATE VIEW forest.loss_annual AS
SELECT d.ags,
       d.name,
       extract(year FROM l.month)::int                      AS year,
       sum(l.loss_ha)                                       AS loss_ha,
       round(100 * sum(l.loss_ha) / d.forest_ha, 2)         AS loss_pct_forest,
       extract(year FROM l.month) IN (extract(year FROM p.first_month),
                                      extract(year FROM p.last_month)) AS partial_year
FROM forest.loss_monthly l
JOIN forest.district d USING (ags)
CROSS JOIN (SELECT first_month, last_month FROM forest.data_period WHERE source = 'FCCL') p
GROUP BY d.ags, d.name, d.forest_ha, p.first_month, p.last_month, extract(year FROM l.month);

-- Year-over-year change and rank within Hessen for each year.
CREATE VIEW forest.loss_trend AS
SELECT ags, name, year, loss_ha, loss_pct_forest, partial_year,
       loss_ha - lag(loss_ha) OVER w                           AS change_ha,
       rank() OVER (PARTITION BY year ORDER BY loss_pct_forest DESC) AS rank_in_year
FROM forest.loss_annual
WINDOW w AS (PARTITION BY ags ORDER BY year);

-- One row per district with geometry: the map layer. The column is called "district", not "name":
-- GeoServer drops an attribute called name from WFS 2.0 output because GML reserves gml:name.
CREATE VIEW forest.district_summary AS
WITH p AS (SELECT last_month FROM forest.data_period WHERE source = 'FCCL'),
tot AS (
    SELECT l.ags,
           sum(l.loss_ha)                                                    AS loss_total_ha,
           sum(l.loss_ha) FILTER (WHERE l.month > p.last_month - interval '12 months') AS loss_last12m_ha
    FROM forest.loss_monthly l, p
    GROUP BY l.ags),
peak AS (
    SELECT DISTINCT ON (ags) ags, year AS peak_year, loss_ha AS peak_year_ha
    FROM forest.loss_annual
    ORDER BY ags, loss_ha DESC)
SELECT d.ags AS fid, d.ags, d.name AS district, d.type, d.area_ha, d.forest_ha,
       round(100 * d.forest_ha / d.area_ha, 1)              AS forest_pct,
       coalesce(t.loss_total_ha, 0)                          AS loss_total_ha,
       round(100 * coalesce(t.loss_total_ha, 0) / d.forest_ha, 2) AS loss_pct_forest,
       coalesce(t.loss_last12m_ha, 0)                        AS loss_last12m_ha,
       pk.peak_year, pk.peak_year_ha,
       rank() OVER (ORDER BY coalesce(t.loss_total_ha, 0) / d.forest_ha DESC) AS rank_loss_pct,
       d.geom
FROM forest.district d
LEFT JOIN tot t USING (ags)
LEFT JOIN peak pk USING (ags);

-- GeoServer cannot see a primary key on a view. Without one, paged WFS requests (STARTINDEX, the
-- QGIS default) fail. This table tells it to use fid (= ags) as the
-- key. GeoServer hides the key column from the attributes, so ags is in the view a second time.
CREATE TABLE forest.gt_pk_metadata (
    table_schema varchar(32) NOT NULL,
    table_name   varchar(32) NOT NULL,
    pk_column    varchar(32) NOT NULL,
    pk_column_idx integer,
    pk_policy    varchar(32),
    pk_sequence  varchar(64),
    UNIQUE (table_schema, table_name, pk_column)
);
INSERT INTO forest.gt_pk_metadata VALUES ('forest', 'district_summary', 'fid', NULL, 'assigned', NULL);
