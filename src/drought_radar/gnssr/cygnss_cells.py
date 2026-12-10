"""CYGNSS-Spiegelpunkte -> monatliche effektive Reflektivität je 5-km-Zelle.

Reflektivität: `reflectivity_peak` aus L1 v3.2 = effektive Oberflächenreflektivität
Γ = (4π)² P (R_t + R_r)² / (λ² G_t P_t G_r) am DDM-Maximum (Chew & Small 2018;
Al-Khaldi et al. 2021) – Antennengewinn, Distanzen und EIRP sind darin bereits korrigiert.

Filter (Land-Literatur, z. B. Chew & Small 2018; Clarizia et al. 2019):
  - Γ > 0, Einfallswinkel ≤ 65°, Empfangsantennengewinn ≥ 0 dBi (wie Chew & Small 2018;
    kein SNR-Filter: er würde gerade die gedämpften Signale über dichtem Wald entfernen)
  - Qualitätsflags: alle Instrument-/Kalibrierfehler-Bits = 0 (Bit 0 „ocean_poor_overall_quality“
    und die Land-Lage-Bits 10–12 sind für Land nicht relevant und werden ignoriert)
Einfallswinkel-Effekt: Γ_dB wird um eine lineare Regression auf den Einfallswinkel
bereinigt (gesamtes Gebiet), danach Median je Zelle im gleitenden 3-Monats-Fenster
(Monat ± 1, mind. 3 Beobachtungen).
Wasser: Binnengewässer (v. a. Stauseen) erzeugen kohärente, sehr hohe Reflexionen und
dominieren GNSS-R. JRC Global Surface Water konnte in der Zeit nicht eingebunden werden;
Ersatz: Zellen werden ausgeschlossen, wenn ihr Median-Γ 2019–2021 über dem
95. Perzentil aller Waldzellen liegt oder > 20 % kohärente Beobachtungen haben.

  python -m drought_radar.gnssr.cygnss_cells
"""
import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from pyproj import Transformer

from . import DATA_1B
from .sample import CELLS, CLS

BAD_BITS = [1, 3, 4, 5, 6, 7, 8, 9, 13, 14, 15, 16, 17, 18, 19, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30]
OUT = DATA_1B / "cygnss_cells_monthly.parquet"


def combine():
    """Alle Granulen-Parquets (Hauptausschnitt + Nordstreifen) zu einer Datei zusammenfassen."""
    files = sorted(DATA_1B.glob("cygnss_l1*/*.parquet"))
    parts = [pd.read_parquet(x) for x in files]
    d = pd.concat([x for x in parts if len(x)], ignore_index=True)
    for c in d.columns:
        if c != "time":
            d[c] = pd.to_numeric(d[c], errors="coerce")
    d = d.drop_duplicates(["time", "sp_lat", "sp_lon"])
    d.to_parquet(DATA_1B / "cygnss_all.parquet")
    print(f"{len(files)} Granulen-Dateien, {len(d):,} Spiegelpunkte")
    return d


def main():
    d = combine()
    n0 = len(d)
    q = d["quality_flags"].fillna(2 ** 31 - 1).astype(np.int64)
    bad = np.bitwise_or.reduce([1 << b for b in BAD_BITS])
    m = ((d["reflectivity_peak"] > 0) & (d["sp_inc_angle"] <= 65) & (d["sp_rx_gain"] >= 0)
         & ((q & bad) == 0))
    d = d[m].copy()
    print(f"{n0:,} Spiegelpunkte, nach Filtern {len(d):,} ({len(d) / n0:.0%})")
    d["G_dB"] = 10 * np.log10(d["reflectivity_peak"])
    a, b = np.polyfit(d["sp_inc_angle"], d["G_dB"], 1)
    d["G_dB"] -= a * (d["sp_inc_angle"] - d["sp_inc_angle"].mean())
    print(f"Einfallswinkel-Steigung {a:.3f} dB/°")
    with rasterio.open(CLS) as f:
        tr, crs = f.transform, f.crs
    x, y = Transformer.from_crs(4326, crs, always_xy=True).transform(d["sp_lon"].to_numpy(), d["sp_lat"].to_numpy())
    k = 5000 // 30
    d["col"] = np.floor((x - tr.c) / (tr.a * k)).astype(int)
    d["row"] = np.floor((y - tr.f) / (tr.e * k)).astype(int)
    d["cell_id"] = d["row"] * 10000 + d["col"]
    d["coh"] = (d["coherency_state"] == 1).astype(float)
    d["date"] = d["time"].dt.to_period("M").dt.to_timestamp()
    cells = gpd.read_file(CELLS)
    d = d[d["cell_id"].isin(cells["cell_id"])]
    # Gleitendes 3-Monats-Fenster (Monat ± 1): bei jedem 2. Tag sind Einzelmonate zu dünn
    # besetzt (Median ≈ 1 Beobachtung pro Zelle und Monat) – Abweichung von Phase 1.
    parts = []
    for shift in (-1, 0, 1):
        x = d[["cell_id", "date", "G_dB"]].copy()
        x["date"] = (x["date"].dt.to_period("M") + shift).dt.to_timestamp()
        parts.append(x)
    w = pd.concat(parts)
    g = w.groupby(["cell_id", "date"]).agg(GR_dB=("G_dB", "median"), n=("G_dB", "size")).reset_index()
    g = g[g["n"] >= 3]
    base = d[d["time"].dt.year <= 2021].groupby("cell_id").agg(G_base=("G_dB", "median"), coh=("coh", "mean"),
                                                                n_obs=("G_dB", "size"))
    cells = cells.merge(base, on="cell_id", how="left")
    forest = cells[cells["forest"] >= 0.3]
    thr = forest["G_base"].quantile(0.95)
    cells["water_suspect"] = (cells["G_base"] > thr) | (cells["coh"] > 0.2)
    cells.to_file(DATA_1B / "cells_cygnss.gpkg", driver="GPKG")
    print(f"Waldzellen (>=30 %): {len(forest)}, davon wasserverdächtig: {int(cells.loc[forest.index, 'water_suspect'].sum())}"
          f" (Schwelle {thr:.1f} dB)")
    print(f"Beobachtungen je Waldzelle 2019–2021: Median {forest['n_obs'].median():.0f}")
    g.to_parquet(OUT)
    fm = g[g["cell_id"].isin(forest["cell_id"])]
    print(f"Zell-Monate (3-Monats-Fenster) mit >=3 Beob.: {len(fm):,}; Monate je Waldzelle: Median {fm.groupby('cell_id').size().median():.0f} von 60")


if __name__ == "__main__":
    main()
