"""L-Band-Vergleich (VODCA v2 L-VOD, 0,25°) – Brücke zu GNSS-R / HydroGNSS.

Fragen:
 (a) Zeigt L-Band-VOD über Hessens Wald die Dürre 2018–2020 – und früher/stärker
     als C-Band (Sentinel-1) und optisch (Sentinel-2)?
 (b) Fällt L-VOD in Zellen mit viel Kronenverlust stärker ab als in Zellen mit wenig?

Je 0,25°-Zelle: Waldanteil und Schadanteil (DLR FCCL, Schaden 2018–2021),
L-VOD-Anomalie (z gegenüber 2011–2017, je Kalendermonat).

  python -m drought_radar.lband
Ergebnisse: outputs/phase1/fig5_lband_*.png, lband_cells.csv
"""
import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio
import xarray as xr
from rasterio.warp import Resampling, reproject

from .config import AOI_DIR, OUTPUTS, PROCESSED, RAW, load_settings
from .fccl import NODATA, month_to_fccl_value

OUT = OUTPUTS / "phase1"
BASE = (2011, 2017)


def cell_fractions(vod: xr.DataArray) -> pd.DataFrame:
    """Wald- und Schadanteil (2018–2021) je VODCA-Zelle aus dem 10-m-FCCL-Raster."""
    f = load_settings()["phase1"]["fccl"]
    v0 = month_to_fccl_value("2018-01", f["first_month"])
    v1 = month_to_fccl_value("2021-12", f["first_month"])
    with rasterio.open(RAW / "fccl" / f["loss_layer"].replace("_DE_", "_HE_")) as src:
        a = src.read(1)
        forest = (a != NODATA).astype("float32")
        damage = ((a >= v0) & (a <= v1)).astype("float32")
        lat, lon = vod["lat"].values, vod["lon"].values
        res_lat, res_lon = abs(lat[1] - lat[0]), abs(lon[1] - lon[0])
        dst_t = rasterio.transform.from_origin(lon.min() - res_lon / 2, lat.max() + res_lat / 2,
                                               res_lon, res_lat)
        out = {}
        for name, arr in (("forest_frac", forest), ("damage_frac", damage)):
            dst = np.zeros((len(lat), len(lon)), "float32")
            reproject(arr, dst, src_transform=src.transform, src_crs=src.crs,
                      dst_transform=dst_t, dst_crs="EPSG:4326", resampling=Resampling.average)
            out[name] = dst
    lat_sorted = np.sort(lat)[::-1]  # Raster von Nord nach Süd
    rows = []
    for i, la in enumerate(lat_sorted):
        for j, lo in enumerate(np.sort(lon)):
            rows.append({"lat": la, "lon": lo, "forest_frac": out["forest_frac"][i, j],
                         "damage_frac": out["damage_frac"][i, j]})
    df = pd.DataFrame(rows)
    df["damage_share_of_forest"] = df["damage_frac"] / df["forest_frac"].where(df["forest_frac"] > 0)
    return df


def vod_anomalies(vod: xr.DataArray) -> xr.DataArray:
    """z-Score je Zelle und Kalendermonat gegenüber 2011–2017 (Monatsmittel)."""
    m = vod.resample(time="MS").mean()
    base = m.sel(time=slice(f"{BASE[0]}-01-01", f"{BASE[1]}-12-31"))
    clim = base.groupby("time.month")
    return (m.groupby("time.month") - clim.mean()).groupby("time.month") / clim.std()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    ds = xr.open_dataset(PROCESSED / "vodca_L_hessen.nc")
    vod = ds["VODCA_L"]
    if "latitude" in vod.dims:
        vod = vod.rename({"latitude": "lat", "longitude": "lon"})
    z = vod_anomalies(vod)
    cells = cell_fractions(vod)
    cells = cells[cells["forest_frac"] > 0.2]  # Zellen mit nennenswert Wald (in Hessen)

    zdf = z.to_dataframe("vod_z").reset_index()[["time", "lat", "lon", "vod_z"]]
    zdf = zdf.merge(cells, on=["lat", "lon"])
    # Klassen: viel vs. wenig Kronenverlust (oberes/unteres Drittel)
    q1, q2 = cells["damage_share_of_forest"].quantile([1 / 3, 2 / 3])
    zdf["damage_class"] = np.select(
        [zdf["damage_share_of_forest"] >= q2, zdf["damage_share_of_forest"] <= q1],
        ["viel Kronenverlust", "wenig Kronenverlust"], default="mittel")

    # (a) Zeitreihe Hessen-Wald (gewichtet nach Waldanteil) + Klassen
    w = zdf.groupby("time").apply(lambda g: np.average(g["vod_z"].fillna(0), weights=g["forest_frac"]
                                                      * g["vod_z"].notna()) if g["vod_z"].notna().any() else np.nan)
    by_cls = zdf.groupby(["time", "damage_class"])["vod_z"].mean().unstack()
    era = pd.read_parquet(PROCESSED / "era5_points.parquet").groupby("date")["swvl2_z"].mean()

    LBL = {"viel Kronenverlust": "high canopy loss", "wenig Kronenverlust": "low canopy loss"}
    fig, ax = plt.subplots(figsize=(11, 4.3))
    sm = lambda s: s.rolling(3, center=True, min_periods=2).mean()
    ax.plot(sm(era.loc["2012":"2021"]), color="#8c6d31", lw=1.2, label="ERA5-Land soil moisture 7–28 cm (z)")
    for c, col in (("viel Kronenverlust", "#b2182b"), ("wenig Kronenverlust", "#2166ac")):
        if c in by_cls:
            ax.plot(sm(by_cls[c]), color=col, lw=2, label=f"L-VOD, cells with {LBL[c]}")
    ax.axhline(0, color="grey", lw=0.6)
    for y in (2018, 2019, 2020):
        ax.axvspan(pd.Timestamp(f"{y}-04-01"), pd.Timestamp(f"{y}-10-01"), color="orange", alpha=0.08)
    ax.set_ylabel("z (vs. 2011–2017)")
    ax.set_title("L-band VOD (VODCA v2, SMOS+SMAP, 0.25°) over Hessen's forests – 3-month mean")
    ax.legend(frameon=False, fontsize=8, loc="lower left")
    fig.tight_layout()
    fig.savefig(OUT / "fig5_lband_timeseries.png", dpi=200)
    plt.close(fig)

    # (b) Zellvergleich: Schadanteil vs. mittlere L-VOD-Anomalie Apr–Okt 2018–2020
    season = zdf[(zdf["time"].dt.year.between(2018, 2020)) & (zdf["time"].dt.month.between(4, 10))]
    per_cell = season.groupby(["lat", "lon"]).agg(
        vod_z=("vod_z", "mean"), damage=("damage_share_of_forest", "first"),
        forest=("forest_frac", "first")).dropna()
    from scipy.stats import spearmanr

    rho, p = spearmanr(per_cell["damage"], per_cell["vod_z"])
    fig, ax = plt.subplots(figsize=(5.5, 4.3))
    sc = ax.scatter(per_cell["damage"] * 100, per_cell["vod_z"], s=per_cell["forest"] * 120,
                    c=per_cell["forest"], cmap="Greens", edgecolor="k", lw=0.4)
    ax.set_xlabel("Canopy loss 2018–2021 [% of cell forest area]")
    ax.set_ylabel("Mean L-VOD anomaly Apr–Oct 2018–2020 (z)")
    ax.set_title(f"25 km cells (n={len(per_cell)}), Spearman ρ = {rho:.2f} (p = {p:.3f})", fontsize=9)
    fig.colorbar(sc, ax=ax, label="Forest fraction")
    fig.tight_layout()
    fig.savefig(OUT / "fig5_lband_cells.png", dpi=200)
    plt.close(fig)

    per_cell.to_csv(OUT / "lband_cells.csv")
    print(f"Hessen-Waldzellen: {len(cells)}; Spearman Schaden vs. L-VOD-Anomalie: rho={rho:.2f}, p={p:.3f}")
    yearly = zdf[zdf["time"].dt.month.between(4, 10)].groupby(zdf["time"].dt.year)["vod_z"].mean().round(2)
    print("L-VOD-Anomalie Apr–Okt (Mittel aller Waldzellen):")
    print(yearly.to_string())


if __name__ == "__main__":
    main()
