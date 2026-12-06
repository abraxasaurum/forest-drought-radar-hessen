"""Stichprobe für Phase 1: geschädigte vs. stabile Waldpunkte, Laub vs. Nadel.

Schritte:
  python -m drought_radar.points candidates   # lokal aus FCCL-Rastern
  python -m drought_radar.points leaftype     # openEO: Copernicus Dominant Leaf Type
  python -m drought_radar.points balance      # je (Klasse x Blatttyp) n Punkte

Design:
- geschädigt: FCCL-Schadmonat im Fenster (Standard 2019-01..2021-12),
  konsistenter Verlust (Maske = 1), 5x5-Pixel-Umgebung durchgehend geschädigt
  mit ähnlichem Schadmonat (±3 Monate) -> reine Pixel auch bei 20 m.
- stabil: 5x5-Umgebung durchgehend intakter Wald (FCCL = 0, Maske = 0)
  über den gesamten Zeitraum bis 2025.
- Mindestabstand über ein Raster mit Zufallsversatz (gegen Autokorrelation).
"""
import argparse

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from scipy import ndimage

from .config import INTERIM, PROCESSED, RAW, load_settings
from .fccl import NODATA, fccl_value_to_month, month_to_fccl_value

CAND = INTERIM / "candidates.gpkg"
CAND_LT = INTERIM / "candidates_leaftype.gpkg"
POINTS = PROCESSED / "points.gpkg"
LEAF = {1: "Laub", 2: "Nadel"}


def _read(name):
    with rasterio.open(RAW / "fccl" / name.replace("_DE_", "_HE_")) as src:
        return src.read(1), src.transform, src.crs


def thin_min_distance(r, c, min_px, n_max, rng):
    """Zufällige Reihenfolge, dann gierig Punkte mit Mindestabstand aufnehmen
    (Gitter-Hash: nur Nachbarzellen prüfen)."""
    order = rng.permutation(len(r))
    cell = {}
    keep = []
    d2 = min_px ** 2
    for i in order:
        y, x = r[i], c[i]
        ky, kx = int(y // min_px), int(x // min_px)
        ok = True
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                j = cell.get((ky + dy, kx + dx))
                if j is not None and (r[j] - y) ** 2 + (c[j] - x) ** 2 < d2:
                    ok = False
                    break
            if not ok:
                break
        if ok:
            cell[(ky, kx)] = i
            keep.append(i)
            if len(keep) >= n_max:
                break
    keep = np.array(keep, dtype=int)
    return r[keep], c[keep]


def candidates():
    cfg = load_settings()["phase1"]
    s, f = cfg["sampling"], cfg["fccl"]
    rng = np.random.default_rng(s["seed"])
    loss, transform, crs = _read(f["loss_layer"])
    mask, _, _ = _read(f["mask_layer"])
    w = s["homogeneous_window_px"]

    v0 = month_to_fccl_value(s["damaged_loss_window"][0], f["first_month"])
    v1 = month_to_fccl_value(s["damaged_loss_window"][1], f["first_month"])
    print(f"Schadmonate {s['damaged_loss_window']} = FCCL-Werte {v0}..{v1}")

    # NoData (255) soll in Min/Max-Filtern stören -> bleibt 255
    lmax = ndimage.maximum_filter(loss, size=w)
    lmin = ndimage.minimum_filter(loss, size=w)
    mmax = ndimage.maximum_filter(mask, size=w)
    mmin = ndimage.minimum_filter(mask, size=w)

    damaged = (lmin >= v0) & (lmax <= v1) & (lmax - lmin <= 3) & (mmin == 1) & (mmax == 1)
    stable = (lmax == 0) & (mmax == 0)
    del lmax, lmin, mmax, mmin

    # geschädigter Laubwald ist selten (~3 %) -> dort deutlich mehr Kandidaten
    n_targets = {"damaged": s["max_candidates_damaged"],
                 "stable": s["n_per_stratum"] * 2 * s["oversample_factor"]}
    min_px = s["min_distance_m"] / abs(transform.a)
    rows = []
    for label, cond in (("damaged", damaged), ("stable", stable)):
        r, c = np.nonzero(cond)
        print(f"{label}: {len(r):,} geeignete Pixel")
        r, c = thin_min_distance(r, c, min_px, n_targets[label], rng)
        print(f"{label}: {len(r):,} Punkte mit >= {s['min_distance_m']} m Abstand")
        xs, ys = rasterio.transform.xy(transform, r, c)
        vals = loss[r, c]
        rows.append(pd.DataFrame({
            "cls": label, "x": xs, "y": ys,
            "fccl_value": vals,
        }))
    df = pd.concat(rows, ignore_index=True)
    df["loss_month"] = [
        str(fccl_value_to_month(v, f["first_month"])) if 0 < v < NODATA else None
        for v in df["fccl_value"]
    ]
    df["point_id"] = [f"P{i:05d}" for i in range(len(df))]
    gdf = gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(df.x, df.y), crs=crs)
    gdf = gdf.drop(columns=["x", "y"]).to_crs(25832)
    INTERIM.mkdir(parents=True, exist_ok=True)
    gdf.to_file(CAND, driver="GPKG")
    print(f"-> {CAND}: {gdf['cls'].value_counts().to_dict()}")


def leaftype():
    """Anteile kein Baum / Laub / Nadel im Puffer um jeden Punkt (Batch-Job!).

    Wichtig: synchrones execute() liefert aggregate_spatial-Ergebnisse in
    unbestimmter Reihenfolge (getestet 2026-12-06) -> immer Batch-Job mit
    feature_index verwenden (run_point_job).
    Ein Punkt gilt als Laub/Nadel, wenn >= leaf_purity des Puffers diesen Typ hat.
    """
    from .openeo_common import bbox_of, connect, run_point_job

    cfg = load_settings()["phase1"]
    s = cfg["sampling"]
    gdf = gpd.read_file(CAND)
    con = connect()
    year = cfg["leaf_type_year"]
    dlt = con.load_collection(
        cfg["leaf_type_collection"], spatial_extent=bbox_of(gdf),
        temporal_extent=[f"{year}-01-01", f"{year}-12-31"],
    ).reduce_dimension(dimension="t", reducer="max")
    b = dlt.band("dlt")
    frac = (b == 0).add_dimension("bands", "f_none", "bands")
    for code, name in ((1, "f_broad"), (2, "f_conif")):
        frac = frac.merge_cubes((b == code).add_dimension("bands", name, "bands"))
    df = run_point_job(frac, gdf, ["f_none", "f_broad", "f_conif"], "drought-radar leaftype",
                       INTERIM / "openeo_leaftype", buffer_m=s["buffer_m"], reducer="mean")
    gdf = gdf.merge(df.drop(columns=[c for c in ("date",) if c in df]), on="point_id", how="left")
    p = s.get("leaf_purity", 0.7)
    gdf["leaf"] = np.select([gdf["f_broad"] >= p, gdf["f_conif"] >= p], ["Laub", "Nadel"], default=None)
    gdf.to_file(CAND_LT, driver="GPKG")
    print(pd.crosstab(gdf["cls"], gdf["leaf"].fillna("gemischt/kein Baum")))


def balance():
    s = load_settings()["phase1"]["sampling"]
    gdf = gpd.read_file(CAND_LT)
    gdf = gdf[gdf["leaf"].notna()]
    parts = []
    for (cls, leaf), g in gdf.groupby(["cls", "leaf"]):
        n = min(len(g), s["n_per_stratum"])
        if n < s["n_per_stratum"]:
            print(f"Hinweis: {cls}/{leaf} nur {n} Punkte verfügbar")
        parts.append(g.sample(n, random_state=s["seed"]))
    pts = pd.concat(parts).sort_values("point_id").reset_index(drop=True)
    PROCESSED.mkdir(parents=True, exist_ok=True)
    pts.to_file(POINTS, driver="GPKG")
    print(pd.crosstab(pts["cls"], pts["leaf"], margins=True))
    print(f"-> {POINTS}")


def load_points(limit: int | None = None) -> gpd.GeoDataFrame:
    pts = gpd.read_file(POINTS)
    if limit:
        pts = pts.groupby(["cls", "leaf"], group_keys=False).apply(
            lambda g: g.head(max(1, limit // 4)))
    return pts.reset_index(drop=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("step", choices=["candidates", "leaftype", "balance"])
    a = p.parse_args()
    {"candidates": candidates, "leaftype": leaftype, "balance": balance}[a.step]()
