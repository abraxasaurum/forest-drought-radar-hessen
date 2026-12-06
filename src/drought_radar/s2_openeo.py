"""Sentinel-2 Waldfeuchte (NDMI) und Vitalität (NDVI) über openEO auf dem
Copernicus Data Space Ecosystem – gerechnet wird serverseitig, heruntergeladen
werden nur Ergebnisse.

Befehle:
  python -m drought_radar.s2_openeo login
  python -m drought_radar.s2_openeo zonal  [--start 2017-04-01 --end 2026-11-30]
  python -m drought_radar.s2_openeo raster --year 2025 [--res 100]

Waldmaske: ESA WorldCover 10 m (Klasse 10 = Baumbedeckung), direkt im Backend.
"""
import argparse
import json

import openeo

from .config import AOI_DIR, PROCESSED, load_settings

SCL_INVALID = [0, 1, 3, 8, 9, 10, 11]  # NoData, defekt, Schatten, Wolken, Cirrus, Schnee


def connect() -> openeo.Connection:
    s = load_settings()["sentinel2"]
    con = openeo.connect(s["backend"])
    # Gerätecode-Flow: beim ersten Mal Link im Browser öffnen, danach Refresh-Token
    con.authenticate_oidc()
    return con


def _geojson(name: str) -> dict:
    with open(AOI_DIR / name) as f:
        return json.load(f)


def _bbox(gj: dict) -> dict:
    import geopandas as gpd

    xmin, ymin, xmax, ymax = gpd.GeoDataFrame.from_features(gj["features"]).total_bounds
    return {"west": xmin, "south": ymin, "east": xmax, "north": ymax, "crs": "EPSG:4326"}


def build_index_cube(con, start: str, end: str, resolution: int):
    """Monatliche Median-Komposite von NDMI & NDVI, wolken- und waldmaskiert."""
    s = load_settings()["sentinel2"]
    bbox = _bbox(_geojson("hessen_land_4326.geojson"))

    s2 = con.load_collection(
        s["collection"],
        spatial_extent=bbox,
        temporal_extent=[start, end],
        bands=["B04", "B08", "B8A", "B11", "SCL"],
        max_cloud_cover=s["max_cloud_cover"],
    )
    s2 = s2.resample_spatial(resolution=resolution, projection=25832)

    scl = s2.band("SCL")
    cloud = scl == SCL_INVALID[0]
    for c in SCL_INVALID[1:]:
        cloud = cloud | (scl == c)
    s2 = s2.filter_bands(["B04", "B08", "B8A", "B11"]).mask(cloud)

    b04, b08, b8a, b11 = (s2.band(b) for b in ["B04", "B08", "B8A", "B11"])
    ndmi = ((b8a - b11) / (b8a + b11)).add_dimension("bands", "NDMI", "bands")
    ndvi = ((b08 - b04) / (b08 + b04)).add_dimension("bands", "NDVI", "bands")
    idx = ndmi.merge_cubes(ndvi)

    idx = idx.aggregate_temporal_period(period="month", reducer="median")

    # Waldmaske aus ESA WorldCover 2021
    wc = con.load_collection("ESA_WORLDCOVER_10M_2021_V2", spatial_extent=bbox, bands=["MAP"])
    wc = wc.reduce_dimension(dimension="t", reducer="max")
    not_forest = (wc.band("MAP") != 10).resample_cube_spatial(idx, method="mode")
    return idx.mask(not_forest)


def run_zonal(start: str, end: str):
    """Monatliche Mittelwerte über Waldflächen je Landkreis -> JSON/CSV (klein)."""
    con = connect()
    cube = build_index_cube(con, start, end, resolution=20)
    kreise = _geojson("hessen_kreise_4326.geojson")
    ts = cube.aggregate_spatial(geometries=kreise, reducer="mean")
    job = ts.create_job(title=f"drought-radar zonal {start}..{end}", out_format="CSV")
    job.start_and_wait()
    out = PROCESSED / "s2_zonal"
    job.get_results().download_files(out)
    print(f"Ergebnisse in {out}")


def run_raster(year: int, resolution: int):
    """Monatskarten einer Saison als GeoTIFF (Standard 100 m -> wenige hundert MB)."""
    con = connect()
    months = load_settings()["period"]["season_months"]
    start = f"{year}-{months[0]:02d}-01"
    end = f"{year}-{months[-1] + 1:02d}-01"
    cube = build_index_cube(con, start, end, resolution=resolution)
    land = _geojson("hessen_land_4326.geojson")
    cube = cube.filter_spatial(land)
    job = cube.create_job(title=f"drought-radar raster {year}", out_format="GTiff")
    job.start_and_wait()
    out = PROCESSED / "s2_raster" / str(year)
    job.get_results().download_files(out)
    print(f"Ergebnisse in {out}")


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("login")
    pz = sub.add_parser("zonal")
    per = load_settings()["period"]
    pz.add_argument("--start", default=per["start"])
    pz.add_argument("--end", default=per["end"])
    pr = sub.add_parser("raster")
    pr.add_argument("--year", type=int, required=True)
    pr.add_argument("--res", type=int, default=100)
    a = p.parse_args()

    if a.cmd == "login":
        con = connect()
        print("Angemeldet als:", con.describe_account().get("user_id"))
    elif a.cmd == "zonal":
        run_zonal(a.start, a.end)
    elif a.cmd == "raster":
        run_raster(a.year, a.res)


if __name__ == "__main__":
    main()
