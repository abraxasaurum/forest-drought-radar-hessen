"""Schadensreferenz Phase 1b aus dem European Forest Disturbance Atlas (EFDA v2.1.1).

Viana-Soto & Senf (2024), DOI 10.5281/zenodo.13333034, CC BY 4.0. 30 m, EPSG:3035,
jährlich 1985–2023 (Band i = Jahr 1984 + i). Agent: 1 Wind/Borkenkäfer, 2 Feuer,
3 Holzernte, 4 gemischt.

Klassenkarte (uint8) für das Phase-1b-Gebiet:
  0 kein Wald / keine Daten
  1 stabil: Wald, keine Störung 2015–2023
  2 geschädigt 2022, 3 geschädigt 2023: Störung in dem Jahr, Agent NICHT Feuer,
    keine Störung 2015–2021.
    Abweichung vom Auftrag: Die EFDA weist im Gebiet 2022/23 KEINE Störung als Wind/Käfer
    (1) oder gemischt (4) aus, nur Feuer (2) und Ernte (3). Dürre-Absterben ist keine
    eigene Agent-Klasse; Räumung/Ernte nach Absterben landet in Klasse 3. Daher wird
    „geschädigt“ = nicht-Feuer-Störung gesetzt (enthält echte Ernte -> Grenze).
  4 andere Störung 2015–2023 (Feuer, Ernte, frühere Störung) -> ausgeschlossen

  python -m drought_radar.gnssr.efda [pfad/zu/spain.zip-Entpackordner]
"""
import sys

import numpy as np
import rasterio
from rasterio.crs import CRS
from rasterio.warp import transform_bounds
from rasterio.windows import from_bounds

from . import BBOX, DATA_1B

SRC = DATA_1B / "efda"
OUT = DATA_1B / "efda_classes.tif"
LAEA = CRS.from_epsg(3035)


def year_band(y: int) -> int:
    return y - 1984


def main(src=SRC):
    b = transform_bounds(CRS.from_epsg(4326), LAEA, BBOX["west"], BBOX["south"], BBOX["east"], BBOX["north"])
    with rasterio.open(src / "forest_mask_spain.tif") as f:
        win = from_bounds(*b, f.transform).round_offsets().round_lengths()
        forest = f.read(1, window=win) == 1
        tr = f.window_transform(win)
    bands = list(range(year_band(2015), year_band(2023) + 1))
    with rasterio.open(src / "annual_disturbances_1985_2023_spain.tif") as f:
        dist = f.read(bands, window=win) == 1
    with rasterio.open(src / "disturbance_agent_1985_2023_spain.tif") as f:
        agent = f.read(bands, window=win)
    i22, i23 = 2022 - 2015, 2023 - 2015
    before = dist[: i22].any(0)
    natural = lambda i: dist[i] & np.isin(agent[i], [1, 3, 4])
    cls = np.zeros(forest.shape, np.uint8)
    any_dist = dist.any(0)
    cls[forest & ~any_dist] = 1
    cls[forest & any_dist] = 4
    cls[forest & natural(i22) & ~before] = 2
    cls[forest & natural(i23) & ~before & ~dist[i22]] = 3
    prof = dict(driver="GTiff", height=cls.shape[0], width=cls.shape[1], count=1, dtype="uint8",
                crs=LAEA, transform=tr, compress="deflate", nodata=0)
    with rasterio.open(OUT, "w", **prof) as d:
        d.write(cls, 1)
    n = {k: int((cls == k).sum()) for k in range(5)}
    ha = 0.09
    print(f"Fenster {cls.shape}, Wald {(cls > 0).sum() * ha / 100:.0f} km²")
    print(f"stabil {n[1] * ha / 100:.0f} km², geschädigt 2022 {n[2] * ha:.0f} ha, 2023 {n[3] * ha:.0f} ha, "
          f"andere Störung {n[4] * ha / 100:.0f} km²")
    # Agenten der Störungen 2022/23 zur Einordnung
    for i, y in ((i22, 2022), (i23, 2023)):
        a = agent[i][forest & dist[i]]
        print(y, {k: int((a == k).sum()) for k in (1, 2, 3, 4)}, "(1 Wind/Käfer, 2 Feuer, 3 Ernte, 4 gemischt)")
    print("->", OUT)


if __name__ == "__main__":
    main(*(sys.argv[1:] and [__import__("pathlib").Path(sys.argv[1])]))
