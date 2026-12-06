"""DLR Forest Canopy Cover Loss (FCCL) – Ausschnitt Hessen.

Die Deutschland-Raster sind Cloud-Optimized GeoTIFFs: per HTTP-Range-Request
wird nur der Hessen-Ausschnitt gelesen (statt 232 + 166 MB komplett).

Quelle: Thonfeld et al. (2026), DLR EOC, CC BY 4.0, DOI 10.15489/ef9wwc5sff75
Aufruf:  python -m drought_radar.fccl [--dry-run]
"""
import argparse

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio.windows import from_bounds

from .config import AOI_DIR, RAW, load_settings

OUT_DIR = RAW / "fccl"
NODATA = 255


def fccl_value_to_month(v: int, first_month: str = "2017-09") -> pd.Period:
    """FCCL-Code (1 = erster Monat) -> Monat als pandas Period.
    int() ist nötig: Rasterwerte sind uint8 und würden sonst überlaufen."""
    return pd.Period(first_month, "M") + (int(v) - 1)


def month_to_fccl_value(month: str, first_month: str = "2017-09") -> int:
    return (pd.Period(month, "M") - pd.Period(first_month, "M")).n + 1


def clip_layer(name: str, dry_run: bool = False):
    cfg = load_settings()["phase1"]["fccl"]
    url = f"/vsicurl/{cfg['base_url']}/{name}"
    land = gpd.read_file(AOI_DIR / "hessen.gpkg", layer="land")
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MULTIRANGE="YES"):
        with rasterio.open(url) as src:
            bounds = land.to_crs(src.crs).buffer(500).total_bounds
            win = from_bounds(*bounds, transform=src.transform).round_offsets().round_lengths()
            print(f"{name}: Fenster {win.width} x {win.height} px")
            if dry_run:
                return
            data = src.read(1, window=win)
            profile = src.profile.copy()
            profile.update(
                width=win.width, height=win.height,
                transform=src.window_transform(win),
                driver="GTiff", compress="deflate", tiled=True,
                blockxsize=512, blockysize=512, nodata=NODATA,
            )
    # alles außerhalb Hessens auf NoData
    from rasterio.features import geometry_mask

    outside = geometry_mask(
        land.to_crs(profile["crs"]).geometry, out_shape=data.shape,
        transform=profile["transform"],
    )
    data[outside] = NODATA
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / name.replace("_DE_", "_HE_")
    with rasterio.open(out, "w", **profile) as dst:
        dst.write(data, 1)
    print(f"-> {out} ({out.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--dry-run", action="store_true", help="nur Ausschnittgröße zeigen")
    a = p.parse_args()
    cfg = load_settings()["phase1"]["fccl"]
    for layer in (cfg["loss_layer"], cfg["mask_layer"]):
        clip_layer(layer, a.dry_run)
