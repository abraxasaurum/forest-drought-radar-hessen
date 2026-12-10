"""Abbildungen Phase 1b: Epochenkurven, Karte, Vergleich mit Hessen.

  python -m drought_radar.gnssr.figs_1b
"""
import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from ..config import OUTPUTS
from . import BBOX, DATA_1B, OUT_1B

LAB = {"GR_dB_z": "CYGNSS reflectivity (L-band GNSS-R)", "swvl1_z": "ERA5-Land soil moisture 0–7 cm",
       "VH_dB_z": "S1 VH", "VV_dB_z": "S1 VV", "VHVV_dB_z": "S1 VH/VV", "NDMI_z": "S2 NDMI", "NDVI_z": "S2 NDVI"}
COL = {"GR_dB_z": "#7b2cbf", "swvl1_z": "#8c6d31", "VH_dB_z": "#1f4e9c", "VV_dB_z": "#6b8fd6",
       "VHVV_dB_z": "#0b1f4d", "NDMI_z": "#c2551b", "NDVI_z": "#e8a33d"}


def _curves(unit):
    c = pd.read_csv(OUT_1B / unit / "epoch_curves.csv", header=[0, 1], index_col=[0, 1, 2])
    return c


def fig_epoch():
    panels = [("cells", "Alle", "5 km cells (CYGNSS)"), ("points", "Laub", "Broadleaf points (S1/S2)"),
              ("points", "Nadel", "Conifer points (S1/S2)")]
    fig, axes = plt.subplots(1, 3, figsize=(17, 4.8), sharey=True)
    for ax, (unit, leaf, title) in zip(axes, panels):
        c = _curves(unit)
        n = None
        for col in [k for k in c["median"].columns if k in LAB]:
            for cls, ls in (("damaged", "-"), ("stable", ":")):
                try:
                    s = c.loc[(cls, leaf)]
                except KeyError:
                    continue
                ax.plot(s.index, s[("median", col)], ls, color=COL[col], lw=2 if cls == "damaged" else 1,
                        label=LAB[col] if cls == "damaged" else None)
                if cls == "damaged":
                    ax.fill_between(s.index, s[("q25", col)], s[("q75", col)], color=COL[col], alpha=0.08)
                    n = int(s[("n", col)].max())
        ax.axvline(0, color="k", lw=1)
        ax.axhline(0, color="grey", lw=0.6)
        ax.axhspan(-2, 2, color="grey", alpha=0.06)
        ax.set_title(f"{title}, n damaged ≈ {n}")
        ax.set_xlabel("Months relative to July of the disturbance year (EFDA, annual)")
        ax.legend(loc="lower left", fontsize=7.5, frameon=False)
    axes[0].set_ylabel("z (deviation from stable control)")
    fig.suptitle("Southern Iberia, disturbances 2022/23 – solid: damaged (median, IQR) · dotted: stable control",
                 fontsize=9)
    fig.tight_layout()
    fig.savefig(OUT_1B / "fig1b_epoch.png", dpi=200)
    plt.close(fig)


def fig_map():
    import rasterio
    from rasterio.plot import show
    cells = gpd.read_file(DATA_1B / "cells_cygnss.gpkg")
    pc = pd.read_parquet(DATA_1B / "panel_z_cells.parquet", columns=["point_id", "cls"]).drop_duplicates()
    cells["point_id"] = cells["cell_id"].astype(str)
    cells = cells.merge(pc, on="point_id", how="left")
    pts = gpd.read_file(DATA_1B / "points.gpkg").to_crs(cells.crs)
    tr = gpd.read_file(DATA_1B / "s1_tracks.geojson")
    tr = tr[tr["orbit"] == 74].to_crs(cells.crs)
    fig, ax = plt.subplots(figsize=(12, 6.2))
    with rasterio.open(DATA_1B / "efda_classes.tif") as f:
        a = f.read(1, out_shape=(f.height // 10, f.width // 10))
        ext = (f.bounds.left, f.bounds.right, f.bounds.bottom, f.bounds.top)
    ax.imshow(np.where(a > 0, 1, np.nan), extent=ext, cmap="Greens", vmin=0, vmax=2.5, alpha=0.6)
    cells[cells["water_suspect"].astype(bool) & (cells["forest"] >= 0.3) & (cells["n_obs"] >= 20)].boundary.plot(
        ax=ax, color="#1f78b4", lw=0.6)
    from shapely.geometry import LineString
    lim = gpd.GeoSeries([LineString([(BBOX["west"] - 1, 37.5), (BBOX["east"] + 1, 37.5)])], crs=4326).to_crs(cells.crs)
    lim.plot(ax=ax, color="#7b2cbf", lw=1.2, ls="--")
    cells[cells["cls"] == "damaged"].plot(ax=ax, facecolor="none", edgecolor="#b2182b", lw=1.2)
    cells[cells["cls"] == "stable"].plot(ax=ax, facecolor="none", edgecolor="#2166ac", lw=0.8, ls="--")
    tr.boundary.plot(ax=ax, color="k", lw=0.8, ls=":")
    for (cls, leaf), g in pts.groupby(["cls", "leaf"]):
        ax.scatter(g.geometry.x, g.geometry.y, s=6, marker="^" if leaf == "Nadel" else "o",
                   color={"damaged": "#ef3b2c", "stable": "#4292c6"}[cls],
                   label=f"point {cls}, {'conifer' if leaf == 'Nadel' else 'broadleaf'} (n={len(g)})")
    from matplotlib.lines import Line2D
    h = ax.get_legend_handles_labels()[0] + [
        Line2D([], [], color="#b2182b", lw=1.2, label=f"5 km cell damaged (n={int((cells['cls'] == 'damaged').sum())})"),
        Line2D([], [], color="#2166ac", lw=0.8, ls="--", label=f"5 km cell stable (n={int((cells['cls'] == 'stable').sum())})"),
        Line2D([], [], color="#1f78b4", lw=0.6, label="cell excluded (water suspect)"),
        Line2D([], [], color="k", lw=0.8, ls=":", label="Sentinel-1 track 74 (ascending)"),
        Line2D([], [], color="#7b2cbf", lw=1.2, ls="--", label="≈ limit of usable CYGNSS data (37.5° N)")]
    x0, y0, x1, y1 = cells.total_bounds
    ax.set_xlim(x0, x1); ax.set_ylim(y0 - 0.35 * (y1 - y0), y1)
    ax.legend(handles=h, loc="lower left", fontsize=7, frameon=True, ncol=2)
    ax.set_title("Phase 1b study area, southern Iberia (forest = EFDA forest mask, green)")
    ax.set_axis_off()
    fig.tight_layout()
    fig.savefig(OUT_1B / "fig2b_map.png", dpi=180)
    plt.close(fig)


def fig_compare():
    he = pd.read_csv(OUTPUTS / "phase1" / "early_skill_ci.csv")
    he["region"] = "Hessen (monthly ref.)"
    ib = pd.concat([pd.read_csv(OUT_1B / u / "detection_summary.csv") for u in ("points", "cells")])
    ib["region"] = "S Iberia (annual ref.)"
    ib["variable"] = ib["variable"].replace({"CYGNSS reflectivity": "CYGNSS reflectivity", })
    allr = pd.concat([he, ib], ignore_index=True)
    allr = allr[~allr["variable"].str.contains("morning|ERA5")]
    order = ["S2 NDMI", "S2 NDVI", "S1 VH", "S1 VV", "S1 VH/VV", "CYGNSS reflectivity"]
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.3), sharey=True)
    for ax, leaf, title in zip(axes, ("Nadel", "Laub", "Alle"), ("Conifer", "Broadleaf", "Mixed 5 km cells")):
        sub = allr[allr["leaf"] == leaf]
        x = np.arange(len(order))
        for k, (reg, col) in enumerate((("Hessen (monthly ref.)", "#555555"), ("S Iberia (annual ref.)", "#c2551b"))):
            s = sub[sub["region"] == reg].set_index("variable").reindex(order)
            ax.errorbar(x + (k - 0.5) * 0.25, s["skill"], yerr=[s["skill"] - s["skill_lo"], s["skill_hi"] - s["skill"]],
                        fmt="o", color=col, capsize=3, label=reg)
        ax.axhline(0, color="grey", lw=0.6)
        ax.set_xticks(x, order, rotation=25, ha="right", fontsize=8)
        ax.set_title(title)
    axes[0].set_ylabel("Early-warning skill ± 95 % CI")
    axes[0].legend(frameon=False, fontsize=8)
    fig.suptitle("Early-warning skill with the same method: Hessen vs southern Iberia", fontsize=10)
    fig.tight_layout()
    fig.savefig(OUT_1B / "fig3b_compare_hessen.png", dpi=200)
    plt.close(fig)


if __name__ == "__main__":
    fig_epoch()
    fig_map()
    fig_compare()
    print("ok")
