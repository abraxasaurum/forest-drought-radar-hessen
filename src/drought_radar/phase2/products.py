"""Phase 2: forest damage raster (COG) and district statistics from DLR FCCL.

    python -m drought_radar.phase2.products cog     # outputs/phase2/forest_status_hessen.tif
    python -m drought_radar.phase2.products stats   # outputs/phase2/district_loss_monthly.csv

Raster coding (UInt16, EPSG:25832, 10 m):
    0          no forest / outside Hessen (nodata)
    1          forest without consistent canopy loss
    2017-2025  year of consistent canopy loss (FCCL mask = 1)

Statistics are computed on the native FCCL grid (EPSG:3035, equal area, 1 px = 0.01 ha).
"""
import argparse
import subprocess
import tempfile
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from rasterio import features

from drought_radar.config import AOI_DIR, OUTPUTS, RAW, load_settings

OUT = OUTPUTS / "phase2"
FCCL = RAW / "fccl"
PX_HA = 0.01


def _read_fccl():
    cfg = load_settings()["phase1"]["fccl"]
    with rasterio.open(FCCL / "FCCL_HE_P1M.tif") as r:
        loss, profile = r.read(1), r.profile
    with rasterio.open(FCCL / "FCCL_HE_P1M_MASK.tif") as r:
        mask = r.read(1)
    first = pd.Period(cfg["first_month"], "M")
    return loss, mask, profile, first


def _kreise_raster(profile):
    kreise = gpd.read_file(AOI_DIR / "hessen.gpkg", layer="kreise").to_crs(profile["crs"])
    kreise = kreise.sort_values("AGS").reset_index(drop=True)
    ids = features.rasterize(
        ((g, i + 1) for i, g in enumerate(kreise.geometry)),
        out_shape=(profile["height"], profile["width"]),
        transform=profile["transform"], fill=0, dtype="uint8")
    return kreise, ids


def build_cog():
    loss, mask, profile, first = _read_fccl()
    forest = mask != 255
    consistent = (mask == 1) & (loss > 0) & (loss != 255)
    month0 = first.month - 1                       # 2017-09 -> 8
    year = first.year + (month0 + loss.astype(np.int32) - 1) // 12
    status = np.zeros(loss.shape, np.uint16)
    status[forest] = 1
    status[consistent] = year[consistent]
    _, ids = _kreise_raster(profile)
    status[ids == 0] = 0                           # clip to Hessen
    del loss, mask, year

    OUT.mkdir(parents=True, exist_ok=True)
    dst = OUT / "forest_status_hessen.tif"
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "status_3035.tif"
        p = profile | dict(dtype="uint16", nodata=0, compress="deflate", tiled=True,
                           blockxsize=512, blockysize=512, BIGTIFF="IF_SAFER")
        with rasterio.open(src, "w", **p) as w:
            w.write(status, 1)
        subprocess.run([
            "gdalwarp", "-overwrite", "-q", "-t_srs", "EPSG:25832", "-tr", "10", "10", "-tap",
            "-r", "near", "-of", "COG",
            "-co", "COMPRESS=DEFLATE", "-co", "PREDICTOR=2", "-co", "BLOCKSIZE=512",
            # nearest keeps the share of scattered loss pixels when zoomed out; mode would hide them
            "-co", "OVERVIEW_RESAMPLING=NEAREST", "-co", "NUM_THREADS=ALL_CPUS",
            str(src), str(dst)], check=True)
    print(f"COG: {dst} ({dst.stat().st_size / 1e6:.1f} MB)")


def build_stats():
    loss, mask, profile, first = _read_fccl()
    kreise, ids = _kreise_raster(profile)
    n = len(kreise)
    forest = (mask != 255) & (ids > 0)
    forest_ha = np.bincount(ids[forest], minlength=n + 1)[1:] * PX_HA

    cons = (mask == 1) & (loss > 0) & (loss != 255) & (ids > 0)
    code = ids[cons].astype(np.int32) * 256 + loss[cons]
    u, c = np.unique(code, return_counts=True)
    monthly = pd.DataFrame({"k": u // 256 - 1, "v": u % 256, "loss_ha": c * PX_HA})
    monthly["month"] = [(first + int(v) - 1).to_timestamp() for v in monthly.v]
    monthly["ags"] = kreise.AGS.values[monthly.k]
    monthly = monthly[["ags", "month", "loss_ha"]].sort_values(["ags", "month"])

    districts = kreise[["AGS", "GEN", "BEZ"]].rename(columns=str.lower)
    districts["forest_ha"] = forest_ha.round(2)
    districts["area_ha"] = (kreise.geometry.area / 1e4).round(2)

    OUT.mkdir(parents=True, exist_ok=True)
    districts.to_csv(OUT / "districts.csv", index=False)
    monthly.to_csv(OUT / "district_loss_monthly.csv", index=False, date_format="%Y-%m-%d")
    total = monthly.loss_ha.sum()
    print(f"{n} districts, forest {forest_ha.sum():,.0f} ha, consistent loss {total:,.0f} ha "
          f"({total / forest_ha.sum():.1%}), months {monthly.month.min():%Y-%m}..{monthly.month.max():%Y-%m}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("cmd", choices=["cog", "stats", "all"])
    a = p.parse_args()
    if a.cmd in ("cog", "all"):
        build_cog()
    if a.cmd in ("stats", "all"):
        build_stats()


if __name__ == "__main__":
    main()
