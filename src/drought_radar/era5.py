"""ERA5-Land Monatsmittel (Raster, ~9 km) für Hessen vom Climate Data Store.

Nutzt ~/.cdsapirc. cdsapi stellt die Anfrage, wartet in der CDS-Warteschlange
und lädt das Ergebnis automatisch ab. Ein Request pro Jahr, mehrere parallel;
fertige Jahre werden übersprungen (Abbruch/Neustart jederzeit möglich).

Aufruf:  python -m drought_radar.era5 [--start-year 1991 --end-year 2026 --workers 4]
Ergebnis: data/raw/era5/era5land_hessen_<jahr>.nc
"""
import argparse
import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date

import cdsapi

from .config import RAW, load_settings

# Hessen-BBox mit etwas Puffer: Nord, West, Süd, Ost
AREA = [51.75, 7.6, 49.3, 10.4]
OUT_DIR = RAW / "era5"


def fetch_year(year: int) -> str:
    target = OUT_DIR / f"era5land_hessen_{year}.nc"
    if target.exists():
        return f"{year}: vorhanden"
    s = load_settings()["era5"]
    today = date.today()
    # ERA5-Land hat ~2-3 Monate Verzug; im laufenden Jahr nur verfügbare Monate
    last_month = 12 if year < today.year else max(1, today.month - 3)
    tmp = target.with_suffix(".nc.part")
    cdsapi.Client(quiet=True).retrieve(
        s["dataset"],
        {
            "product_type": ["monthly_averaged_reanalysis"],
            "variable": s["variables"],
            "year": [str(year)],
            "month": [f"{m:02d}" for m in range(1, last_month + 1)],
            "time": ["00:00"],
            "area": AREA,
            "data_format": "netcdf",
            "download_format": "unarchived",
        },
        str(tmp),
    )
    tmp.rename(target)
    return f"{year}: fertig ({target.stat().st_size / 1e6:.1f} MB)"


def download(start_year: int, end_year: int, workers: int):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    years = range(start_year, end_year + 1)
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(fetch_year, y): y for y in years}
        for f in as_completed(futs):
            try:
                print(f.result(), flush=True)
            except Exception as e:  # ein Jahr scheitert -> Rest läuft weiter
                print(f"{futs[f]}: FEHLER {e}", flush=True)


def extract_points():
    """ERA5-Land an den Phase-1-Punkten (nächste Gitterzelle) -> z-Scores ggü. 1991–2020.

    Variablen: swvl1/swvl2 (Bodenfeuchte 0–7 / 7–28 cm), t2m, Wasserbilanz tp + pev
    (pev ist in ERA5 negativ = Verdunstung). Ergebnis: data/processed/era5_points.parquet
    """
    import pandas as pd
    import xarray as xr

    from .config import PROCESSED
    from .points import load_points

    files = sorted(OUT_DIR.glob("era5land_hessen_*.nc"))
    if not files:
        raise SystemExit("Keine ERA5-Dateien – erst `python -m drought_radar.era5` laufen lassen")
    ds = xr.open_mfdataset(files, combine="by_coords")
    tdim = "valid_time" if "valid_time" in ds.dims else "time"
    ds = ds.rename({tdim: "time"})
    ds["wb"] = ds["tp"] + ds["pev"]  # m/Tag, Monatsmittel

    pts = load_points().to_crs(4326)
    sel = ds[["swvl1", "swvl2", "t2m", "wb"]].sel(
        latitude=xr.DataArray(pts.geometry.y.values, dims="point"),
        longitude=xr.DataArray(pts.geometry.x.values, dims="point"),
        method="nearest",
    ).load()
    df = sel.to_dataframe().reset_index()
    df["point_id"] = pts["point_id"].to_numpy()[df["point"]]
    df["date"] = pd.to_datetime(df["time"]).dt.to_period("M").dt.to_timestamp()
    df = df[["point_id", "date", "swvl1", "swvl2", "t2m", "wb"]]

    # z-Score je Punkt & Kalendermonat ggü. Klimanormalperiode 1991–2020
    df["cal_month"] = df["date"].dt.month
    ref = df[(df["date"].dt.year >= 1991) & (df["date"].dt.year <= 2020)]
    stats = ref.groupby(["point_id", "cal_month"])[["swvl1", "swvl2", "t2m", "wb"]].agg(["mean", "std"])
    for v in ["swvl1", "swvl2", "t2m", "wb"]:
        m = stats[(v, "mean")].rename("m")
        s = stats[(v, "std")].rename("s")
        tmp = df.join(m, on=["point_id", "cal_month"]).join(s, on=["point_id", "cal_month"])
        df[f"{v}_z"] = (tmp[v] - tmp["m"]) / tmp["s"]
    out = PROCESSED / "era5_points.parquet"
    df.drop(columns="cal_month").to_parquet(out)
    print(f"-> {out}: {len(df):,} Zeilen")


if __name__ == "__main__":
    logging.basicConfig(level=logging.WARNING)
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "points":
        extract_points()
        sys.exit()
    p = argparse.ArgumentParser()
    # 1991–2020 = WMO-Klimanormalperiode als Referenz für den Dürreindex
    p.add_argument("--start-year", type=int, default=1991)
    p.add_argument("--end-year", type=int, default=date.today().year)
    p.add_argument("--workers", type=int, default=4)
    a = p.parse_args()
    download(a.start_year, a.end_year, a.workers)
