"""Phase 2: monthly NDMI of intact forest per district (Sentinel-2, openEO on CDSE).

    python -m drought_radar.phase2.ndmi points              # sample points (local)
    python -m drought_radar.phase2.ndmi fetch 2020-07 2020-07   # cost test: one month
    python -m drought_radar.phase2.ndmi fetch 2017-05 2026-09   # May-September of every year
    python -m drought_radar.phase2.ndmi export             # district table + figure
    python -m drought_radar.phase2.ndmi check              # comparison with DWD rainfall, reliability

NDMI is measured at random points in forest without canopy loss up to October 2025 (DLR FCCL), so the
district value reflects canopy moisture and not the area of clear-cuts. One job per year.
"""
import argparse

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
import rasterio.features
from scipy.ndimage import maximum_filter, minimum_filter

from drought_radar.config import AOI_DIR, OUTPUTS, PROCESSED, ROOT, load_settings
from drought_radar.openeo_common import bbox_of, connect, run_point_jobs
from drought_radar.timeseries import SCL_INVALID

PTS = PROCESSED / "phase2_ndmi_points.gpkg"
PER_DISTRICT = 40
WINDOW = 7           # 70 m x 70 m of intact forest around each point
MIN_DIST_PX = 30     # 300 m between points
SEASON = (5, 9)
MIN_POINTS = 15      # fewer cloud-free points in a district and month: no value
TS = PROCESSED / "phase2_ndmi_2017-05_2026-09.parquet"
DWD = "https://opendata.dwd.de/climate_environment/CDC/regional_averages_DE/monthly/precipitation"


def sample_points():
    with rasterio.open(OUTPUTS / "phase2" / "forest_status_hessen.tif") as r:
        a, t, crs = r.read(1), r.transform, r.crs
    ok = (minimum_filter(a, WINDOW) == 1) & (maximum_filter(a, WINDOW) == 1)
    kreise = gpd.read_file(AOI_DIR / "hessen.gpkg", layer="kreise").to_crs(crs).sort_values("AGS")
    ids = rasterio.features.rasterize(((g, i + 1) for i, g in enumerate(kreise.geometry)),
                                      out_shape=a.shape, transform=t, dtype="uint8")
    rng = np.random.default_rng(42)
    rows = []
    for i, ags in enumerate(kreise.AGS):
        cand = np.flatnonzero(ok.ravel() & (ids.ravel() == i + 1))
        cand = rng.choice(cand, min(len(cand), 5000), replace=False)
        kept = []
        for p in cand:
            rc = np.array(divmod(p, a.shape[1]))
            if all(np.hypot(*(rc - k)) >= MIN_DIST_PX for k in kept):
                kept.append(rc)
            if len(kept) == PER_DISTRICT:
                break
        for n, (r_, c_) in enumerate(kept):
            x, y = t * (c_ + 0.5, r_ + 0.5)
            rows.append((f"{ags}_{n:02d}", ags, x, y))
    df = pd.DataFrame(rows, columns=["point_id", "ags", "x", "y"])
    g = gpd.GeoDataFrame(df[["point_id", "ags"]], geometry=gpd.points_from_xy(df.x, df.y), crs=crs)
    g.to_file(PTS, driver="GPKG")
    print(f"{len(g)} points, per district min {g.groupby('ags').size().min()}")


def ndmi_cube(con, bbox, start, end):
    cfg = load_settings()["phase1"]["sentinel2"]
    s2 = con.load_collection(cfg["collection"], spatial_extent=bbox, temporal_extent=[start, end],
                             bands=["B8A", "B11", "SCL"], max_cloud_cover=cfg["max_cloud_cover"])
    s2 = s2.resample_spatial(resolution=20)
    scl = s2.band("SCL")
    bad = scl == SCL_INVALID[0]
    for c in SCL_INVALID[1:]:
        bad = bad | (scl == c)
    s2 = s2.filter_bands(["B8A", "B11"]).mask(bad)
    b8a, b11 = s2.band("B8A"), s2.band("B11")
    return (((b8a - b11) / (b8a + b11)).add_dimension("bands", "NDMI", "bands")
            .aggregate_temporal_period(period="month", reducer="median"))


def fetch(first: str, last: str):
    pts = gpd.read_file(PTS)
    con, bbox = connect(), bbox_of(pts)
    a, b = pd.Period(first, "M"), pd.Period(last, "M")
    tasks = []
    for y in range(a.year, b.year + 1):
        s = max(a, pd.Period(f"{y}-{SEASON[0]:02d}", "M"))
        e = min(b, pd.Period(f"{y}-{SEASON[1]:02d}", "M"))
        # the end of the interval is exclusive in openEO
        cube = ndmi_cube(con, bbox, f"{s}-01", f"{e + 1}-01")
        tag = f"ndmi_{s}_{e}"
        tasks.append((cube, f"drought-radar p2 {tag}", PROCESSED / "openeo_raw" / tag))
    frames = run_point_jobs(tasks, pts, ["NDMI"], buffer_m=20, chunk_size=1100,
                            job_options={"executor-memory": "3G", "executor-memoryOverhead": "3G",
                                         "soft-errors": True})
    df = pd.concat(frames, ignore_index=True)
    df["ags"] = df.point_id.str[:5]
    out = PROCESSED / f"phase2_ndmi_{first}_{last}.parquet"
    df.to_parquet(out)
    print(f"{out}: {len(df)} rows, {df.NDMI.notna().mean():.0%} valid")
    print(df.groupby("date").NDMI.describe().round(3))


def point_anomalies() -> pd.DataFrame:
    """NDMI minus the point's own median for the same calendar month, all years."""
    d = pd.read_parquet(TS)
    d["year"], d["m"] = d.date.dt.year, d.date.dt.month
    d["anom"] = d.NDMI - d.groupby(["point_id", "m"]).NDMI.transform("median")
    return d


def export():
    d = point_anomalies()
    t = d.groupby(["ags", "date"]).agg(ndmi_median=("NDMI", "median"), ndmi_anomaly=("anom", "median"),
                                       n_points=("NDMI", "count")).reset_index()
    t.loc[t.n_points < MIN_POINTS, ["ndmi_median", "ndmi_anomaly"]] = np.nan
    # difference to the typical district of the same month: removes offsets that affect all of Hessen
    t["ndmi_vs_hessen"] = t.ndmi_anomaly - t.groupby("date").ndmi_anomaly.transform("median")
    t = t.rename(columns={"date": "month"})
    out = OUTPUTS / "phase2" / "ndmi_monthly.csv"
    t.round(4).to_csv(out, index=False, date_format="%Y-%m-%d")
    print(f"{out}: {len(t)} rows, {t.ndmi_anomaly.isna().sum()} without value")
    figure(t)


def figure(t: pd.DataFrame):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap

    ink, muted = "#222222", "#666666"
    cmap = LinearSegmentedColormap.from_list("dry_moist", ["#7a4308", "#c98f4a", "#f0efec", "#6fa3cf", "#1d4f8a"])
    k = gpd.read_file(AOI_DIR / "hessen.gpkg", layer="kreise").to_crs(25832)
    k["y"] = k.geometry.centroid.y
    k = k.sort_values("y", ascending=False)                       # north at the top
    city = k.GEN.duplicated(keep=False) & k.BEZ.str.contains("Stadt")
    names = k.GEN.where(~city, k.GEN + " (city)")

    s = t[t.month.dt.month >= 6]
    yr = s.month.dt.year
    top = s.groupby(["ags", yr]).ndmi_anomaly.mean().unstack().median().to_frame().T
    rel = s.groupby(["ags", yr]).ndmi_vs_hessen.mean().unstack().loc[k.AGS]
    fig, ax = plt.subplots(2, 1, figsize=(8, 9.2), height_ratios=[1, 26], sharex=True,
                           gridspec_kw=dict(hspace=0.09), layout=None)
    kw = dict(cmap=cmap, vmin=-0.03, vmax=0.03, edgecolors="white", linewidth=1.5)
    ax[0].pcolormesh(range(11), [0, 1], top.values, **kw)
    for j, v in enumerate(top.values[0]):
        ax[0].text(j + 0.5, 0.5, f"{v:+.3f}".replace("-", "\u2212"), ha="center", va="center", fontsize=8,
                   color="white" if abs(v) > 0.018 else ink)
    im = ax[1].pcolormesh(range(11), range(len(k) + 1), rel.values, **kw)
    ax[0].set_yticks([0.5], ["Hessen, all districts"])
    ax[1].set_yticks(np.arange(len(k)) + 0.5, names)
    ax[1].set_xticks(np.arange(10) + 0.5, rel.columns)
    ax[1].invert_yaxis()
    ax[0].set_title("NDMI of intact forest, June–September: deviation from the 2017–2026 median",
                    loc="left", fontsize=11, color=ink, pad=8)
    ax[1].text(0, -0.25, "Districts relative to Hessen in the same month (north to south)", fontsize=9,
               color=muted, va="bottom")
    for a in ax:
        a.tick_params(length=0, labelsize=9, colors=ink)
        a.spines[:].set_visible(False)
    cb = fig.colorbar(im, ax=ax, shrink=0.45, pad=0.02, extend="both")
    cb.set_label("NDMI difference (brown: drier canopy, blue: moister)", fontsize=9, color=ink)
    cb.ax.tick_params(labelsize=8, length=0)
    cb.outline.set_visible(False)
    path = ROOT / "docs" / "figures" / "phase2" / "ndmi_districts.png"
    fig.savefig(path, dpi=150, bbox_inches="tight", facecolor="white")
    print(path)


def check():
    from scipy.stats import spearmanr

    d = point_anomalies()
    d = d[d.m >= 6]
    rain = {}
    for m in range(4, 10):
        x = pd.read_csv(f"{DWD}/regional_averages_rr_{m:02d}.txt", sep=";", skiprows=1)
        x.columns = x.columns.str.strip()
        x = x.set_index("Jahr").Hessen
        rain[m] = 100 * x / x.loc[1991:2020].mean()
    rain = pd.DataFrame(rain)
    hessen = d.groupby(["year", "m"]).anom.median()
    for n in (1, 2, 3):
        r = sum(rain.shift(i, axis=1) for i in range(n)).div(n).stack()
        j = pd.concat([hessen.rename("ndmi"), r.rename("rain")], axis=1).dropna()
        rho, p = spearmanr(j.ndmi, j.rain)
        print(f"NDMI anomaly vs. rainfall of the last {n} month(s), % of 1991-2020: rho {rho:.2f}, p {p:.2f}, n {len(j)}")
    # split-half reliability of the district differences: two random halves of the points
    rng, rs = np.random.default_rng(1), []
    ids = d.point_id.unique()
    for _ in range(50):
        h = d.point_id.isin(rng.choice(ids, len(ids) // 2, replace=False))
        a, b = (x.groupby(["ags", "year"]).anom.median().unstack() for x in (d[h], d[~h]))
        a, b = a - a.median(), b - b.median()
        rs.append(np.corrcoef(a.values.ravel(), b.values.ravel())[0, 1])
    print(f"split-half correlation of district differences (June-Sept means): {np.mean(rs):.2f}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("points")
    f = sub.add_parser("fetch")
    f.add_argument("first")
    f.add_argument("last")
    sub.add_parser("export")
    sub.add_parser("check")
    a = p.parse_args()
    if a.cmd == "fetch":
        fetch(a.first, a.last)
    else:
        {"points": sample_points, "export": export, "check": check}[a.cmd]()
