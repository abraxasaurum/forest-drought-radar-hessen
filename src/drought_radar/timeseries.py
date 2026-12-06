"""Monatliche Punkt-Zeitreihen über openEO (CDSE) für Phase 1.

  python -m drought_radar.timeseries s1 [--limit 20 --start 2018-04-01 --end 2018-06-30]
  python -m drought_radar.timeseries s2 [...]

Sentinel-1 GRD: sigma0 (Ellipsoid), eine Orbitrichtung, Monatsmittel linear;
  dB und VH/VV-Verhältnis werden lokal berechnet. Gelände-Effekte sind je Pixel
  konstant und fallen in den Anomalien heraus -> kein teures gamma0-terrain nötig.
Sentinel-2 L2A: SCL-Wolkenmaske, NDVI & NDMI, Monatsmedian.

Mittelung im 20-m-Puffer um jeden Punkt (Speckle, Mischpixel).
Ergebnis: data/processed/ts_<sensor>.parquet (Long-Format: point_id, date, Bänder)
"""
import argparse

import numpy as np
import pandas as pd

from .config import PROCESSED, load_settings
from .openeo_common import bbox_of, connect, run_point_job
from .points import load_points

SCL_INVALID = [0, 1, 3, 8, 9, 10, 11]  # NoData, defekt, Schatten, Wolken, Cirrus, Schnee


def s1_cube(con, bbox, start, end, cfg):
    s1 = con.load_collection(
        cfg["collection"], spatial_extent=bbox, temporal_extent=[start, end],
        bands=["VV", "VH"],
        properties={"sat:orbit_state": lambda od: od == cfg["orbit_direction"]},
    )
    s1 = s1.sar_backscatter(coefficient=cfg["coefficient"])
    return s1.aggregate_temporal_period(period="month", reducer="mean")


def s2_cube(con, bbox, start, end, cfg):
    s2 = con.load_collection(
        cfg["collection"], spatial_extent=bbox, temporal_extent=[start, end],
        bands=["B04", "B08", "B8A", "B11", "SCL"], max_cloud_cover=cfg["max_cloud_cover"],
    ).resample_spatial(resolution=20)
    scl = s2.band("SCL")
    invalid = scl == SCL_INVALID[0]
    for c in SCL_INVALID[1:]:
        invalid = invalid | (scl == c)
    s2 = s2.filter_bands(["B04", "B08", "B8A", "B11"]).mask(invalid)
    b04, b08, b8a, b11 = (s2.band(b) for b in ["B04", "B08", "B8A", "B11"])
    ndvi = ((b08 - b04) / (b08 + b04)).add_dimension("bands", "NDVI", "bands")
    ndmi = ((b8a - b11) / (b8a + b11)).add_dimension("bands", "NDMI", "bands")
    return ndvi.merge_cubes(ndmi).aggregate_temporal_period(period="month", reducer="median")


def postprocess_s1(df: pd.DataFrame) -> pd.DataFrame:
    vv, vh = df["VV"].astype(float), df["VH"].astype(float)
    valid = (vv > 0) & (vh > 0)
    out = df[["point_id", "date"]].copy()
    out["VV_dB"] = np.where(valid, 10 * np.log10(vv.where(valid)), np.nan)
    out["VH_dB"] = np.where(valid, 10 * np.log10(vh.where(valid)), np.nan)
    out["VHVV_dB"] = out["VH_dB"] - out["VV_dB"]  # Verhältnis in dB
    return out


def run(sensor: str, limit: int | None, start: str | None, end: str | None):
    cfg = load_settings()["phase1"]
    sc = cfg["sentinel1" if sensor == "s1" else "sentinel2"]
    start, end = start or sc["start"], end or sc["end"]
    pts = load_points(limit)
    con = connect()
    bbox = bbox_of(pts)
    if sensor == "s1":
        cube, bands = s1_cube(con, bbox, start, end, sc), ["VV", "VH"]
    else:
        cube, bands = s2_cube(con, bbox, start, end, sc), ["NDVI", "NDMI"]
    tag = f"{sensor}_{start[:7]}_{end[:7]}" + (f"_n{len(pts)}" if limit else "")
    df = run_point_job(cube, pts, bands, title=f"drought-radar {tag}",
                       out_dir=PROCESSED / "openeo_raw" / tag,
                       buffer_m=cfg["sampling"]["buffer_m"])
    if sensor == "s1":
        df = postprocess_s1(df)
    out = PROCESSED / (f"ts_{sensor}.parquet" if not limit else f"ts_{sensor}_test.parquet")
    df.to_parquet(out)
    print(f"-> {out}: {len(df):,} Zeilen, {df['point_id'].nunique()} Punkte, "
          f"{df['date'].min():%Y-%m} .. {df['date'].max():%Y-%m}")
    print(df.drop(columns=["point_id", "date"]).describe().round(3))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("sensor", choices=["s1", "s2"])
    p.add_argument("--limit", type=int, help="Testlauf mit wenigen Punkten")
    p.add_argument("--start")
    p.add_argument("--end")
    a = p.parse_args()
    run(a.sensor, a.limit, a.start, a.end)
