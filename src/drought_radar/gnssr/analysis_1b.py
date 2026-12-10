"""Phase-1b-Auswertung mit den Funktionen aus Phase 1 (drought_radar.analysis).

Zwei Einheiten:
  cells  – 5-km-Zellen: CYGNSS-Reflektivität (GR_dB) + ERA5-Land-Bodenfeuchte
  points – Punkte: Sentinel-1 (VV, VH, VH/VV, Bahn 74) + Sentinel-2 (NDVI, NDMI)
Gleiche Methodik: kontroll-normierte z-Werte (gleicher Monat, gleiche Gruppe), Basis-
Offset, Epochenanalyse, Erst-Erkennung (|z| >= 2, 2 Monate), Block-Bootstrap.
Abweichungen: Schadreferenz jährlich -> Schadmonat = Juli des Schadjahrs; Basisjahre
2019–2021 (CYGNSS) bzw. 2020–2021 (S1/S2); Zellen ohne Blatttyp-Trennung.

  python -m drought_radar.gnssr.analysis_1b cells|points
"""
import copy
import sys

import geopandas as gpd
import numpy as np
import pandas as pd
import xarray as xr

from .. import analysis as A
from ..config import load_settings
from ..robustness import bootstrap_skill, early_metrics
from . import DATA_1B, OUT_1B

A.LABELS.update({"GR_dB": "CYGNSS reflectivity", "swvl1": "ERA5-Land soil moisture 0–7 cm",
                 "swvl2": "ERA5-Land soil moisture 7–28 cm"})
A.COLORS.update({"GR_dB": "#7b2cbf", "swvl1": "#8c6d31", "swvl2": "#b08d57"})


def era5_z(lon, lat, ids):
    """ERA5-Land-Monatswerte am nächsten Gitterpunkt, z je Kalendermonat ggü. 1991–2020."""
    import glob
    ds = xr.open_mfdataset(sorted(glob.glob(str(DATA_1B / "era5" / "*.nc"))), combine="by_coords")
    tdim = "valid_time" if "valid_time" in ds.dims else "time"
    sel = ds[["swvl1", "swvl2"]].sel(latitude=xr.DataArray(lat, dims="p"),
                                     longitude=xr.DataArray(lon, dims="p"), method="nearest").load()
    df = sel.to_dataframe().reset_index()
    df["point_id"] = np.asarray(ids)[df["p"]]
    df["date"] = pd.to_datetime(df[tdim]).dt.to_period("M").dt.to_timestamp()
    df["m"] = df["date"].dt.month
    ref = df[df["date"].dt.year.between(1991, 2020)].groupby(["point_id", "m"])[["swvl1", "swvl2"]]
    mu, sd = ref.mean(), ref.std()
    df = df.join(mu, on=["point_id", "m"], rsuffix="_mu").join(sd, on=["point_id", "m"], rsuffix="_sd")
    for v in ("swvl1", "swvl2"):
        df[v] = (df[v] - df[f"{v}_mu"]) / df[f"{v}_sd"]  # Klima-z; danach wie jedes Signal normiert
    return df[["point_id", "date", "swvl1", "swvl2"]]


def blocks_3035(gdf, size=10_000):
    c = gdf.to_crs(3035).geometry.centroid
    return pd.Series(((c.x // size).astype(int).astype(str) + "_" + (c.y // size).astype(int).astype(str)).values,
                     index=gdf["point_id"].values)


def load_cells():
    cells = gpd.read_file(DATA_1B / "cells_cygnss.gpkg")
    g = pd.read_parquet(DATA_1B / "cygnss_cells_monthly.parquet")
    g = g[g["date"].between("2019-01-01", "2023-12-31")]
    n_months = g.groupby("cell_id").size()
    # nur Zellen mit CYGNSS-Daten (>= 36 von 60 Monaten); Randzellen des EFDA-Fensters liegen
    # außerhalb des CYGNSS-Ausschnitts und hätten sonst als „nie erkannt“ gezählt
    f = cells[(cells["forest"] >= 0.3) & ~cells["water_suspect"].astype(bool)
              & cells["cell_id"].isin(n_months[n_months >= 36].index)].copy()
    hi = f["damage_share"].quantile(0.85)
    f["cls"] = np.select([f["damage_share"] >= hi, (f["damage_share"] < 0.002) & (f["other"] / f["forest"] < 0.02)],
                         ["damaged", "stable"], default=None)
    f = f[f["cls"].notna()].copy()
    f["point_id"] = f["cell_id"].astype(str)
    f["leaf"] = "Alle"
    f["loss_month"] = np.where(f["cls"] == "damaged", f["loss_year"].astype(int).astype(str) + "-07", None)
    print(f"Zellen: geschädigt {int((f['cls'] == 'damaged').sum())} (Schadanteil >= {hi:.1%} des Waldes), "
          f"stabil {int((f['cls'] == 'stable').sum())}")
    g["point_id"] = g["cell_id"].astype(str)
    c = f.to_crs(4326).geometry.centroid
    e = era5_z(c.x.values, c.y.values, f["point_id"].values)
    panel = g[["point_id", "date", "GR_dB"]].merge(e, on=["point_id", "date"], how="outer")
    panel = panel[panel["date"].between("2019-01-01", "2023-12-31")]
    signals, base = ["GR_dB", "swvl1"], [2019, 2020, 2021]
    return panel, f, signals, base


def load_points():
    pts = gpd.read_file(DATA_1B / "points.gpkg")
    s1 = pd.read_parquet(DATA_1B / "ts_s1.parquet") if (DATA_1B / "ts_s1.parquet").exists() else None
    s2 = pd.read_parquet(DATA_1B / "ts_s2.parquet") if (DATA_1B / "ts_s2.parquet").exists() else None
    frames = [x for x in (s1, s2) if x is not None]
    panel = frames[0]
    for x in frames[1:]:
        panel = panel.merge(x, on=["point_id", "date"], how="outer")
    panel["date"] = pd.to_datetime(panel["date"]).dt.to_period("M").dt.to_timestamp()
    for v in ("NDVI", "NDMI"):
        if v in panel:
            panel.loc[panel[v].abs() > 1, v] = np.nan
    signals = [v for v in ("VH_dB", "VV_dB", "VHVV_dB", "NDMI", "NDVI") if v in panel]
    return panel, pts, signals, [2020, 2021]


def run(unit: str):
    cfg = copy.deepcopy(load_settings()["phase1"])
    panel, meta, signals, base = load_cells() if unit == "cells" else load_points()
    # Phase-1-Funktionen mit den Phase-1b-Signalen betreiben
    A.RADAR = [s for s in signals if s in ("GR_dB", "VH_dB", "VV_dB", "VHVV_dB")]
    A.OPTICAL = [s for s in signals if s in ("NDMI", "NDVI")]
    A.DIURNAL = [s for s in signals if s.startswith("swvl")]  # Basisjahre wie Mikrowelle
    A.SIGNALS = A.RADAR + A.DIURNAL + A.OPTICAL
    cfg["sentinel1"]["baseline_years"] = base
    cfg["sentinel2"]["baseline_years"] = base
    m = meta[["point_id", "cls", "leaf", "loss_month"]]
    panel = panel.merge(m, on="point_id", how="inner")
    seed = cfg["sampling"]["seed"]
    p = A.add_rel_month(A.control_z(panel, cfg), seed)
    curves = A.epoch_curves(p, cfg["analysis"]["epoch_window_months"])
    out = OUT_1B / unit
    out.mkdir(parents=True, exist_ok=True)
    curves.to_csv(out / "epoch_curves.csv")
    A.fig_epoch(curves, out / f"fig1b_epoch_{unit}.png")
    d = A.detections(p, cfg["analysis"])
    d.to_csv(out / "detections.csv", index=False)
    blk = blocks_3035(meta)
    rows = []
    for leaf, dl in d.groupby("leaf"):
        for v in A.SIGNALS:
            if v in dl and dl[v].notna().any():
                mtr = early_metrics(dl, v)
                lo, hi = bootstrap_skill(dl, v, blk, seed)
                dm = dl.loc[dl["cls"] == "damaged", v]
                rows.append({"unit": unit, "leaf": leaf, "variable": A.LABELS[v], **mtr, "skill_lo": lo, "skill_hi": hi,
                             "detect_damaged": dm.notna().mean(),
                             "false_alarm_any": dl.loc[dl["cls"] == "stable", v].notna().mean(),
                             "median_first": dm.median(), "n_damaged": int((dl["cls"] == "damaged").sum()),
                             "n_stable": int((dl["cls"] == "stable").sum())})
    s = pd.DataFrame(rows)
    s.to_csv(out / "detection_summary.csv", index=False)
    pd.set_option("display.width", 200)
    print(s.round(2).to_string(index=False))
    p.to_parquet(DATA_1B / f"panel_z_{unit}.parquet")


if __name__ == "__main__":
    run(sys.argv[1])
