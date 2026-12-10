"""Phase 1b: Stichprobe (Punkte für Sentinel-1/-2) und CYGNSS-Zellen.

Punkte wie in Phase 1: homogenes Fenster (3x3 Pixel à 30 m ≈ 90 m, statt 5x5 à 10 m),
mindestens 300 m Abstand (zufällige gierige Ausdünnung aus points.thin_min_distance),
nur innerhalb der Sentinel-1-Bahn 74 (aufsteigend), Blatttyp aus dem Copernicus-HRL
(Reinheit >= 0,7 im 20-m-Puffer), dann Ausbalancieren.

Zellen: 5-km-Gitter (EPSG:3035) über dem ganzen Gebiet mit Wald- und Schadanteil.

  python -m drought_radar.gnssr.sample candidates|leaftype|balance|cells
"""
import sys

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from scipy.ndimage import maximum_filter, minimum_filter
from shapely.geometry import box

from ..config import load_settings
from ..points import thin_min_distance
from . import DATA_1B

CLS = DATA_1B / "efda_classes.tif"
CAND = DATA_1B / "candidates.gpkg"
CAND_LT = DATA_1B / "candidates_leaftype.gpkg"
POINTS = DATA_1B / "points.gpkg"
CELLS = DATA_1B / "cells.gpkg"
TRACK = 74
N_PER_STRATUM = 125          # je Klasse x Blatttyp -> bis 250 geschädigt + 250 stabil
CELL_M = 5000


def candidates(seed=42):
    rng = np.random.default_rng(seed)
    with rasterio.open(CLS) as f:
        c = f.read(1)
        tr, crs = f.transform, f.crs
    tracks = gpd.read_file(DATA_1B / "s1_tracks.geojson")
    fp = tracks[(tracks["orbit"] == TRACK)].to_crs(crs).buffer(-2000).union_all()
    parts = []
    for name, codes, n_max in (("damaged", (2, 3), 3000), ("stable", (1,), 3000)):
        m = np.isin(c, codes)
        # homogen: ganzes 3x3-Fenster in derselben Klasse(ngruppe)
        hom = minimum_filter(m.astype(np.uint8), size=3) == 1
        r, col = np.nonzero(hom)
        xs, ys = rasterio.transform.xy(tr, r, col)
        inside = gpd.GeoSeries(gpd.points_from_xy(xs, ys), crs=crs).within(fp).to_numpy()
        r, col = r[inside], col[inside]
        r, col = thin_min_distance(r, col, 10, n_max, rng)  # 10 px = 300 m
        xs, ys = rasterio.transform.xy(tr, r, col)
        g = gpd.GeoDataFrame({"cls": name, "efda_class": c[r, col]},
                             geometry=gpd.points_from_xy(xs, ys), crs=crs)
        parts.append(g)
        print(f"{name}: {len(g)} Kandidaten", flush=True)
    gdf = pd.concat(parts, ignore_index=True)
    gdf["loss_year"] = np.select([gdf["efda_class"] == 2, gdf["efda_class"] == 3], [2022, 2023], 0)
    # Phase-1-Analyse erwartet einen Schadmonat: Mitte des Schadjahrs (jährliche Referenz!)
    gdf["loss_month"] = np.where(gdf["loss_year"] > 0, gdf["loss_year"].astype(str) + "-07", None)
    gdf = gdf.to_crs(4326)
    gdf.insert(0, "point_id", [f"E{i:05d}" for i in range(len(gdf))])  # Strings wie in Phase 1
    gdf.to_file(CAND, driver="GPKG")


def leaftype():
    from ..openeo_common import bbox_of, connect, run_point_job

    cfg = load_settings()["phase1"]
    gdf = gpd.read_file(CAND)
    con = connect()
    y = cfg["leaf_type_year"]
    dlt = con.load_collection(cfg["leaf_type_collection"], spatial_extent=bbox_of(gdf),
                              temporal_extent=[f"{y}-01-01", f"{y}-12-31"]).reduce_dimension(dimension="t", reducer="max")
    b = dlt.band("dlt")
    frac = (b == 0).add_dimension("bands", "f_none", "bands")
    for code, name in ((1, "f_broad"), (2, "f_conif")):
        frac = frac.merge_cubes((b == code).add_dimension("bands", name, "bands"))
    df = run_point_job(frac, gdf, ["f_none", "f_broad", "f_conif"], "drought-radar 1b leaftype",
                       DATA_1B / "openeo_leaftype", buffer_m=20, reducer="mean")
    gdf = gdf.merge(df.drop(columns=[c for c in ("date",) if c in df]), on="point_id", how="left")
    p = cfg["sampling"]["leaf_purity"]
    gdf["leaf"] = np.select([gdf["f_broad"] >= p, gdf["f_conif"] >= p], ["Laub", "Nadel"], default=None)
    gdf.to_file(CAND_LT, driver="GPKG")
    print(pd.crosstab(gdf["cls"], gdf["leaf"].fillna("gemischt/kein Baum")))


def balance(seed=42):
    gdf = gpd.read_file(CAND_LT)
    gdf = gdf[gdf["leaf"].notna()]
    parts = [g.sample(min(len(g), N_PER_STRATUM), random_state=seed) for _, g in gdf.groupby(["cls", "leaf"])]
    pts = pd.concat(parts).sort_values("point_id").reset_index(drop=True)
    pts.to_file(POINTS, driver="GPKG")
    print(pd.crosstab(pts["cls"], pts["leaf"], margins=True))


def cells():
    """5-km-Zellen: Waldanteil, Schadanteil (2022/23, nicht Feuer), Anteil andere Störung."""
    with rasterio.open(CLS) as f:
        c = f.read(1)
        tr, crs = f.transform, f.crs
    k = CELL_M // 30  # ≈ 166 Pixel
    H, W = (c.shape[0] // k) * k, (c.shape[1] // k) * k
    blk = c[:H, :W].reshape(H // k, k, W // k, k)
    n = k * k
    forest = (blk > 0).sum((1, 3)) / n
    dmg = np.isin(blk, (2, 3)).sum((1, 3)) / n
    other = (blk == 4).sum((1, 3)) / n
    d22 = (blk == 2).sum((1, 3)) / n
    rows = []
    for i in range(H // k):
        for j in range(W // k):
            x0, y0 = tr * (j * k, i * k)
            x1, y1 = tr * ((j + 1) * k, (i + 1) * k)
            rows.append({"cell_id": i * 10000 + j, "forest": forest[i, j], "damage": dmg[i, j],
                         "other": other[i, j], "d22": d22[i, j], "row": i, "col": j, "geometry": box(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))})
    g = gpd.GeoDataFrame(rows, crs=crs)
    g["damage_share"] = g["damage"] / g["forest"].where(g["forest"] > 0)
    g["loss_year"] = np.where(g["d22"] >= g["damage"] / 2, 2022, 2023)
    g.to_file(CELLS, driver="GPKG")
    f = g[g["forest"] >= 0.3]
    print(f"{len(g)} Zellen, davon {len(f)} mit >= 30 % Wald")
    print(f["damage_share"].describe(percentiles=[.5, .75, .9, .95]).round(4))


if __name__ == "__main__":
    {"candidates": candidates, "leaftype": leaftype, "balance": balance, "cells": cells}[sys.argv[1]]()
