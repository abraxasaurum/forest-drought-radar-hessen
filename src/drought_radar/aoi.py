"""Gebietsgrenzen Hessen (Land + Landkreise) aus BKG VG250 (Open Data, dl-de/by-2-0).

Aufruf:  python -m drought_radar.aoi
Ergebnis: data/aoi/hessen.gpkg mit Layern 'land' und 'kreise' (EPSG:25832)
"""
import io
import zipfile

import geopandas as gpd
import requests

from .config import AOI_DIR, RAW

VG250_URL = (
    "https://daten.gdz.bkg.bund.de/produkte/vg/vg250_ebenen_1231/aktuell/"
    "vg250_12-31.utm32s.gpkg.ebenen.zip"
)
HESSEN_SN_L = "06"


def download_vg250() -> "Path":
    target_dir = RAW / "vg250"
    existing = list(target_dir.rglob("*.gpkg"))
    if existing:
        return existing[0]
    print(f"Lade VG250 von BKG ...")
    r = requests.get(VG250_URL, timeout=300)
    r.raise_for_status()
    target_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(r.content)) as zf:
        zf.extractall(target_dir)
    return next(target_dir.rglob("*.gpkg"))


def build_aoi():
    gpkg = download_vg250()
    land = gpd.read_file(gpkg, layer="vg250_lan")
    kreise = gpd.read_file(gpkg, layer="vg250_krs")

    # GF == 4: Landflächen (ohne Wasserflächen/Bodensee-Sonderfälle)
    land = land[(land["SN_L"] == HESSEN_SN_L) & (land["GF"] == 4)]
    kreise = kreise[(kreise["SN_L"] == HESSEN_SN_L) & (kreise["GF"] == 4)]

    land = land[["GEN", "AGS", "geometry"]].dissolve(by="GEN", as_index=False)
    kreise = kreise[["GEN", "BEZ", "AGS", "geometry"]].reset_index(drop=True)

    out = AOI_DIR / "hessen.gpkg"
    land.to_crs(25832).to_file(out, layer="land", driver="GPKG")
    kreise.to_crs(25832).to_file(out, layer="kreise", driver="GPKG")
    # WGS84-GeoJSON für openEO
    land.to_crs(4326).to_file(AOI_DIR / "hessen_land_4326.geojson", driver="GeoJSON")
    kreise.to_crs(4326).to_file(AOI_DIR / "hessen_kreise_4326.geojson", driver="GeoJSON")

    area_km2 = land.to_crs(25832).area.sum() / 1e6
    print(f"Hessen: {area_km2:,.0f} km², {len(kreise)} Kreise/kreisfreie Städte -> {out}")


if __name__ == "__main__":
    build_aoi()
