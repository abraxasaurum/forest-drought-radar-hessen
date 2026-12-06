"""Synthetische Testdaten für die Phase-1-Auswertung (ohne Download).

Eingebautes Signal: Radar (VH, VH/VV) fällt 6 Monate vor dem Kronenverlust ab,
optisch (NDMI, NDVI) 2 Monate vorher. Die Auswertung muss das wiederfinden.

  DR_DATA_DIR=<tmp>/data DR_OUTPUT_DIR=<tmp>/out python scripts/make_synthetic.py
  DR_DATA_DIR=<tmp>/data DR_OUTPUT_DIR=<tmp>/out python -m drought_radar.analysis
"""
import shutil

import geopandas as gpd
import numpy as np
import pandas as pd

from drought_radar.config import AOI_DIR, PROCESSED, ROOT

rng = np.random.default_rng(0)
RADAR_LEAD, OPT_LEAD = 6, 2

# AOI aus dem echten Projekt kopieren
AOI_DIR.mkdir(parents=True, exist_ok=True)
for f in (ROOT / "data" / "aoi").glob("hessen*"):
    shutil.copy(f, AOI_DIR / f.name)
land = gpd.read_file(AOI_DIR / "hessen.gpkg", layer="land")

# 400 Punkte in Hessen
n = 400
pts = land.sample_points(n, rng=0).explode(index_parts=False).reset_index(drop=True)
gdf = gpd.GeoDataFrame(geometry=pts, crs=land.crs)
gdf["point_id"] = [f"P{i:05d}" for i in range(n)]
gdf["cls"] = np.where(np.arange(n) % 2 == 0, "damaged", "stable")
gdf["leaf"] = np.where((np.arange(n) // 2) % 2 == 0, "Nadel", "Laub")
loss = pd.period_range("2019-01", "2021-12", freq="M")
gdf["loss_month"] = [str(rng.choice(loss)) if c == "damaged" else None for c in gdf["cls"]]
PROCESSED.mkdir(parents=True, exist_ok=True)
gdf.to_file(PROCESSED / "points.gpkg", driver="GPKG")

months = pd.date_range("2016-01-01", "2023-12-01", freq="MS")
rows = []
for _, r in gdf.iterrows():
    off = rng.normal(0, 1.5)  # Pixel-Offset (Gelände)
    lm = pd.Period(r["loss_month"], "M").to_timestamp() if pd.notna(r["loss_month"]) else None
    for t in months:
        season = np.sin(2 * np.pi * (t.month - 4) / 12)
        weather = 0.5 * np.sin(t.year * 1.7 + t.month)  # gemeinsames Wetter
        rel = None if lm is None else (t.year - lm.year) * 12 + t.month - lm.month
        dr = 0 if rel is None or rel < -RADAR_LEAD else -2.5 * min(1, (rel + RADAR_LEAD + 1) / 3)
        do = 0 if rel is None or rel < -OPT_LEAD else -0.15 * min(1, (rel + OPT_LEAD + 1) / 2)
        vh = -14 + off + 1.0 * season + weather + dr + rng.normal(0, 0.6)
        vv = -8 + off + 0.6 * season + weather + 0.4 * dr + rng.normal(0, 0.6)
        ndvi = 0.75 + 0.1 * season + do + rng.normal(0, 0.03)
        ndmi = 0.35 + 0.08 * season + do + rng.normal(0, 0.03)
        cloudy = t.year >= 2017 and rng.random() < (0.5 if t.month in (11, 12, 1, 2) else 0.15)
        rows.append((r["point_id"], t, vv, vh, np.nan if cloudy or t.year < 2017 else ndvi,
                     np.nan if cloudy or t.year < 2017 else ndmi))
df = pd.DataFrame(rows, columns=["point_id", "date", "VV_dB", "VH_dB", "NDVI", "NDMI"])
df["VHVV_dB"] = df["VH_dB"] - df["VV_dB"]
df[["point_id", "date", "VV_dB", "VH_dB", "VHVV_dB"]].to_parquet(PROCESSED / "ts_s1.parquet")
df[["point_id", "date", "NDVI", "NDMI"]].dropna().to_parquet(PROCESSED / "ts_s2.parquet")

era = df[["point_id", "date"]].copy()
dmg = era["point_id"].map(gdf.set_index("point_id")["cls"]).eq("damaged")
for v in ["swvl1_z", "swvl2_z", "t2m_z", "wb_z"]:
    era[v] = rng.normal(0, 1, len(era)) - 0.4 * dmg
era.to_parquet(PROCESSED / "era5_points.parquet")
print("Synthetische Daten geschrieben nach", PROCESSED)
