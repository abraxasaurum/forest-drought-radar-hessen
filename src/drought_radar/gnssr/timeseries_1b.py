"""Sentinel-1/-2-Zeitreihen an den Phase-1b-Punkten (openEO, Code aus Phase 1).

S1: aufsteigende Bahn 74 (≈ 18:18 UTC, deckt 65 % des Gebiets, alle Punkte), 2020–2023.
S2: NDVI/NDMI wie Phase 1, 2020–2023.
Je Sensor 2 Pakete (2020–21, 2022–23) – Auftrag: höchstens 3.

  python -m drought_radar.gnssr.timeseries_1b s1|s2
"""
import sys

import geopandas as gpd

from ..config import load_settings
from ..openeo_common import bbox_of, connect, run_point_jobs
from ..timeseries import postprocess_s1, s1_cube, s2_cube
from . import DATA_1B
from .sample import POINTS, TRACK

PERIODS = [("2020-01-01", "2021-12-31"), ("2022-01-01", "2023-12-31")]


def run(sensor: str):
    cfg = load_settings()["phase1"]
    pts = gpd.read_file(POINTS)
    con = connect()
    bbox = bbox_of(pts)
    if sensor == "s1":
        sc = {**cfg["sentinel1"], "relative_orbit": TRACK, "orbit_direction": "ASCENDING"}
        bands, make = ["VV", "VH"], s1_cube
    else:
        sc, bands, make = cfg["sentinel2"], ["NDVI", "NDMI"], s2_cube
    tasks = [(make(con, bbox, a, b, sc), f"drought-radar 1b {sensor}_{a[:7]}_{b[:7]}",
              DATA_1B / "openeo_raw" / f"{sensor}_{a[:7]}_{b[:7]}") for a, b in PERIODS]
    frames = run_point_jobs(tasks, pts, bands, buffer_m=20, chunk_size=600,
                            job_options={"executor-memory": "3G", "executor-memoryOverhead": "3G",
                                         "soft-errors": True})
    import pandas as pd
    df = pd.concat(frames, ignore_index=True)
    if sensor == "s1":
        df = postprocess_s1(df)
    out = DATA_1B / f"ts_{sensor}.parquet"
    df.to_parquet(out)
    print(f"-> {out}: {len(df):,} Zeilen, {df['point_id'].nunique()} Punkte")


if __name__ == "__main__":
    run(sys.argv[1])
