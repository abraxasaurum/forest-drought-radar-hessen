-- Forest damage per district (Landkreis), Hessen.
-- Loaded automatically on the first start of the PostGIS container.
-- Plain SQL + PostGIS functions; portable to other spatial databases (e.g. Oracle Spatial) with small changes.

CREATE EXTENSION IF NOT EXISTS postgis;
CREATE SCHEMA IF NOT EXISTS forest;

-- One row per district. Geometry from BKG VG250 (EPSG:25832).
CREATE TABLE forest.district (
    ags        varchar(5) PRIMARY KEY,           -- official district key
    name       text        NOT NULL,
    type       text        NOT NULL,             -- Landkreis / Kreisfreie Stadt
    area_ha    numeric(12,2) NOT NULL,
    forest_ha  numeric(12,2) NOT NULL,           -- forest area in the DLR FCCL forest mask
    geom       geometry(MultiPolygon, 25832) NOT NULL
);
CREATE INDEX district_geom_idx ON forest.district USING gist (geom);

-- Consistent canopy loss per district and month (DLR FCCL, mask = 1).
CREATE TABLE forest.loss_monthly (
    ags      varchar(5) NOT NULL REFERENCES forest.district (ags),
    month    date       NOT NULL,                -- first day of the month
    loss_ha  numeric(12,2) NOT NULL CHECK (loss_ha >= 0),
    PRIMARY KEY (ags, month)
);

-- Sentinel-2 NDMI (canopy moisture) of intact forest, May-September 2017-2026, 40 points per district.
CREATE TABLE forest.ndmi_monthly (
    ags        varchar(5) NOT NULL REFERENCES forest.district (ags),
    month      date       NOT NULL,
    ndmi_median     numeric(6,4),                -- NULL if fewer than 15 cloud-free points
    ndmi_anomaly    numeric(6,4),                -- vs. the median of the same month, 2017-2026
    ndmi_vs_hessen  numeric(6,4),                -- anomaly minus the median of all districts
    n_points        integer NOT NULL,
    PRIMARY KEY (ags, month)
);

-- Data period: FCCL starts 2017-09 and currently ends 2025-10,
-- so 2017 and 2025 are incomplete years.
CREATE TABLE forest.data_period (
    source      text PRIMARY KEY,
    first_month date NOT NULL,
    last_month  date NOT NULL
);
