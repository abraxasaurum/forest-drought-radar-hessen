"""Phase 2: heat map of canopy loss, share of forest lost per 1 km cell.

    python -m drought_radar.phase2.density   # -> deploy/geoserver/data/loss_share_1km.tif

Input is the 10 m raster from phase2.products. Cell value = 100 * loss pixels / forest pixels.
Cells with less than MIN_FOREST_HA of forest are nodata: a share of almost no forest says nothing.
"""
import numpy as np
import rasterio
from rasterio.transform import from_origin

from drought_radar.config import OUTPUTS, ROOT

SRC = OUTPUTS / "phase2" / "forest_status_hessen.tif"
OUT = ROOT / "deploy" / "geoserver" / "data" / "loss_share_1km.tif"
CELL = 1000
MIN_FOREST_HA = 10
NODATA = -1


def main():
    with rasterio.open(SRC) as r:
        a, t, crs = r.read(1), r.transform, r.crs
    n = int(CELL / t.a)
    # snap the grid to full kilometres
    x0, y0 = np.floor(t.c / CELL) * CELL, np.ceil(t.f / CELL) * CELL
    left, top = round((t.c - x0) / t.a), round((y0 - t.f) / t.a)
    h = -(-(a.shape[0] + top) // n) * n
    w = -(-(a.shape[1] + left) // n) * n
    full = np.zeros((h, w), a.dtype)
    full[top:top + a.shape[0], left:left + a.shape[1]] = a

    def cell_sum(b):
        return b.reshape(h // n, n, w // n, n).sum(axis=(1, 3), dtype=np.int64)

    forest, loss = cell_sum(full > 0), cell_sum(full > 1)
    ok = forest * 0.01 >= MIN_FOREST_HA
    share = np.full(forest.shape, NODATA, np.float32)
    share[ok] = 100 * loss[ok] / forest[ok]

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(OUT, "w", driver="GTiff", dtype="float32", count=1, nodata=NODATA, crs=crs,
                       height=share.shape[0], width=share.shape[1], compress="deflate",
                       transform=from_origin(x0, y0, CELL, CELL)) as d:
        d.write(share, 1)
    v = share[ok]
    print(f"{OUT} ({OUT.stat().st_size / 1e3:.0f} kB): {ok.sum()} cells, forest covered "
          f"{forest[ok].sum() / forest.sum():.1%}, loss {loss.sum() * 0.01:,.0f} ha")
    print("share of forest lost per cell, percentiles 50/75/90/95/99:",
          np.percentile(v, [50, 75, 90, 95, 99]).round(1))


if __name__ == "__main__":
    main()
