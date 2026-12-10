"""Zweite Positivkontrolle: sieht CYGNSS große, abrupte Waldbrände 2022/23?

Vorab festgelegt (bevor die CYGNSS-Werte der Brandzellen angesehen wurden):
  - Brandzellen: 5-km-Zellen mit >= 30 % Wald, in denen >= 5 % des Waldes 2022 oder 2023
    laut EFDA durch Feuer (Agent 2) gestört wurde, ohne Störung 2015–2021. Brandjahr = Jahr
    mit dem größeren Anteil, Referenzmonat Juli (Brände in Andalusien meist Juni–September).
  - Kontrolle: dieselben stabilen Zellen wie in der Hauptauswertung.
  - Erwartung: Nach dem Brand ändert sich die Reflektivität der Brandzellen gegenüber der
    Kontrolle (Krone weg -> weniger Dämpfung -> eher höheres Γ). Getestet wird zweiseitig:
    mittlerer z-Wert Monate +1..+12 minus Monate -24..-13 je Zelle, Brand vs. stabil,
    95-%-Intervall per Block-Bootstrap (10-km-Blöcke). Zum Vergleich dieselbe Größe für
    die Nicht-Feuer-Schadzellen der Hauptauswertung.

  python -m drought_radar.gnssr.fire_1b
"""
import copy

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio
from rasterio.crs import CRS
from rasterio.warp import transform_bounds
from rasterio.windows import from_bounds

from .. import analysis as A
from ..config import load_settings
from . import BBOX, DATA_1B, OUT_1B
from .analysis_1b import blocks_3035, era5_z
from .efda import SRC, year_band

MIN_FIRE = 0.05


def fire_share():
    b = transform_bounds(CRS.from_epsg(4326), CRS.from_epsg(3035), BBOX["west"], BBOX["south"], BBOX["east"], BBOX["north"])
    with rasterio.open(SRC / "forest_mask_spain.tif") as f:
        win = from_bounds(*b, f.transform).round_offsets().round_lengths()
        forest = f.read(1, window=win) == 1
    bands = list(range(year_band(2015), year_band(2023) + 1))
    with rasterio.open(SRC / "annual_disturbances_1985_2023_spain.tif") as f:
        dist = f.read(bands, window=win) == 1
    with rasterio.open(SRC / "disturbance_agent_1985_2023_spain.tif") as f:
        agent = f.read(bands, window=win)
    before = dist[:7].any(0)
    f22 = forest & dist[7] & (agent[7] == 2) & ~before
    f23 = forest & dist[8] & (agent[8] == 2) & ~before & ~dist[7]
    k = 5000 // 30
    H, W = (forest.shape[0] // k) * k, (forest.shape[1] // k) * k
    agg = lambda a: a[:H, :W].reshape(H // k, k, W // k, k).sum((1, 3))
    fo, a22, a23 = agg(forest), agg(f22), agg(f23)
    i, j = np.indices(fo.shape)
    return pd.DataFrame({"cell_id": (i * 10000 + j).ravel(), "fire22": (a22 / np.maximum(fo, 1)).ravel(),
                         "fire23": (a23 / np.maximum(fo, 1)).ravel()})


def prepost(p, v="GR_dB_z"):
    pre = p[p["rel"].between(-24, -13)].groupby("point_id")[v].mean()
    post = p[p["rel"].between(1, 12)].groupby("point_id")[v].mean()
    return (post - pre).dropna()


def boot_diff(d, cls, blk, seed=0, n=1000):
    rng = np.random.default_rng(seed)
    df = pd.DataFrame({"d": d, "cls": cls.reindex(d.index), "blk": blk.reindex(d.index)})
    groups = {b: g for b, g in df.groupby("blk")}
    keys = list(groups)
    out = []
    for _ in range(n):
        s = pd.concat([groups[k] for k in rng.choice(keys, len(keys))])
        m = s.groupby("cls")["d"].mean()
        if {"burned", "stable"} <= set(m.index):
            out.append(m["burned"] - m["stable"])
    return np.percentile(out, [2.5, 97.5])


def main():
    cells = gpd.read_file(DATA_1B / "cells_cygnss.gpkg").merge(fire_share(), on="cell_id", how="left")
    g = pd.read_parquet(DATA_1B / "cygnss_cells_monthly.parquet")
    g = g[g["date"].between("2019-01-01", "2023-12-31")]
    nm = g.groupby("cell_id").size()
    f = cells[(cells["forest"] >= 0.3) & ~cells["water_suspect"].astype(bool)
              & cells["cell_id"].isin(nm[nm >= 36].index)].copy()
    f["fire"] = f["fire22"] + f["fire23"]
    f["cls"] = np.select([f["fire"] >= MIN_FIRE,
                          (f["damage_share"] < 0.002) & (f["other"] / f["forest"] < 0.02)], ["burned", "stable"], None)
    f = f[f["cls"].notna()].copy()
    f["point_id"] = f["cell_id"].astype(str)
    f["leaf"] = "Alle"
    f["loss_month"] = np.where(f["cls"] == "burned", np.where(f["fire22"] >= f["fire23"], "2022-07", "2023-07"), None)
    nb = int((f["cls"] == "burned").sum())
    print(f"Brandzellen (>= {MIN_FIRE:.0%} des Waldes verbrannt): {nb}, stabil: {int((f['cls'] == 'stable').sum())}; "
          f"Brandanteil Median {f.loc[f['cls'] == 'burned', 'fire'].median():.1%}")
    g["point_id"] = g["cell_id"].astype(str)
    panel = g[["point_id", "date", "GR_dB"]]
    panel = panel[panel["date"].between("2019-01-01", "2023-12-31")]
    cfg = copy.deepcopy(load_settings()["phase1"])
    A.RADAR, A.DIURNAL, A.OPTICAL = ["GR_dB"], [], []
    A.SIGNALS = ["GR_dB"]
    cfg["sentinel1"]["baseline_years"] = [2019, 2020, 2021]
    # "burned" wird in den Phase-1-Funktionen wie "damaged" behandelt
    meta = f[["point_id", "cls", "leaf", "loss_month"]].replace({"cls": {"burned": "damaged"}})
    p = A.add_rel_month(A.control_z(panel.merge(meta, on="point_id"), cfg), cfg["sampling"]["seed"])
    p["cls"] = p["cls"].replace({"damaged": "burned"})
    curves = p.groupby(["cls", "rel"])["GR_dB_z"].agg(["median", lambda s: s.quantile(.25), lambda s: s.quantile(.75), "size"])
    curves.columns = ["median", "q25", "q75", "n"]
    out = OUT_1B / "fire"
    out.mkdir(parents=True, exist_ok=True)
    curves.to_csv(out / "epoch_fire.csv")
    d = prepost(p)
    cls = p.drop_duplicates("point_id").set_index("point_id")["cls"]
    blk = blocks_3035(f)
    lo, hi = boot_diff(d, cls, blk)
    m = d.groupby(cls.reindex(d.index)).mean()
    # Vergleich: Nicht-Feuer-Schadzellen der Hauptauswertung
    pc = pd.read_parquet(DATA_1B / "panel_z_cells.parquet")
    dc = prepost(pc)
    cc = pc.drop_duplicates("point_id").set_index("point_id")["cls"]
    mc = dc.groupby(cc.reindex(dc.index)).mean()
    cmeta = gpd.read_file(DATA_1B / "cells_cygnss.gpkg")
    cmeta["point_id"] = cmeta["cell_id"].astype(str)
    lo2, hi2 = boot_diff(dc, cc.replace({"damaged": "burned"}), blocks_3035(cmeta[cmeta["point_id"].isin(dc.index)]))
    res = pd.DataFrame([
        {"group": "burned (fire ≥ 5 % of forest)", "n": int((cls.reindex(d.index) == "burned").sum()),
         "mean_change_z": m.get("burned"), "stable_change_z": m.get("stable"), "diff": m.get("burned") - m.get("stable"),
         "diff_lo": lo, "diff_hi": hi},
        {"group": "non-fire damaged (main analysis)", "n": int((cc.reindex(dc.index) == "damaged").sum()),
         "mean_change_z": mc.get("damaged"), "stable_change_z": mc.get("stable"), "diff": mc.get("damaged") - mc.get("stable"),
         "diff_lo": lo2, "diff_hi": hi2}])
    res.to_csv(out / "prepost.csv", index=False)
    print(res.round(2).to_string(index=False))
    fig, ax = plt.subplots(figsize=(8, 4.4))
    for c, col, ls in (("burned", "#d7301f", "-"), ("stable", "#2166ac", ":")):
        s = curves.loc[c]
        ax.plot(s.index, s["median"], ls, color=col, lw=2 if c == "burned" else 1.2,
                label=f"{'burned cells' if c == 'burned' else 'stable cells'} (n = {int((f['cls'] == c).sum())})")
        if c == "burned":
            ax.fill_between(s.index, s["q25"], s["q75"], color=col, alpha=0.12)
    ax.axvline(0, color="k", lw=1)
    ax.axhline(0, color="grey", lw=0.6)
    ax.axhspan(-2, 2, color="grey", alpha=0.06)
    ax.set_xlim(-24, 12)
    ax.set_xlabel("Months relative to July of the fire year (EFDA, annual)")
    ax.set_ylabel("CYGNSS reflectivity, z vs stable control")
    r = res.iloc[0]
    ax.set_title(f"Forest fires 2022/23: change after − before = {r['diff']:+.2f} z [{r['diff_lo']:+.2f}, {r['diff_hi']:+.2f}]",
                 fontsize=10)
    ax.legend(frameon=False, fontsize=8, loc="upper left")
    fig.tight_layout()
    fig.savefig(OUT_1B / "fig5b_fire_control.png", dpi=200)
    plt.close(fig)


if __name__ == "__main__":
    main()
