"""VODCA v2 L-Band-VOD (SMOS+SMAP, 0.25°, 10-täglich, 2010–2021) – Ausschnitt Hessen.

Liest die globalen Einzelbilder direkt aus der ZIP-Datei (kein Entpacken von
3,6 GB) und schreibt einen kleinen Hessen-Würfel.

Quelle: Zotta, R.-M. et al. (2024): VODCA v2, ESSD 16, 4573–4617,
data DOI 10.48436/t74ty-tcx62, CC BY 4.0

  python -m drought_radar.vodca          # -> data/processed/vodca_L_hessen.nc
"""
import re
import zipfile

import pandas as pd
import xarray as xr

from .config import PROCESSED, RAW

ZIP = RAW / "vodca" / "VODCA_L.zip"
OUT = PROCESSED / "vodca_L_hessen.nc"
# Hessen + eine Zelle Rand (Grad)
LAT = (49.1, 52.0)
LON = (7.5, 10.5)


def extract():
    pieces = []
    with zipfile.ZipFile(ZIP) as zf:
        names = sorted(n for n in zf.namelist() if n.endswith(".nc"))
        for i, n in enumerate(names):
            date = pd.Timestamp(re.search(r"(\d{4}-\d{2}-\d{2})", n).group(1))
            tmp = PROCESSED / "_vodca_tmp.nc"  # netCDF4 braucht eine echte Datei
            tmp.write_bytes(zf.read(n))
            with xr.open_dataset(tmp) as ds:
                lat = "lat" if "lat" in ds.dims else "latitude"
                lon = "lon" if "lon" in ds.dims else "longitude"
                lat_slice = slice(*LAT) if ds[lat][0] < ds[lat][-1] else slice(*LAT[::-1])
                sub = ds.sel({lat: lat_slice, lon: slice(*LON)}).load()
            if "time" in sub.dims:
                sub = sub.isel(time=0, drop=True)
            pieces.append(sub.expand_dims(time=[date]))
            if i % 50 == 0:
                print(f"{i}/{len(names)} {date:%Y-%m-%d}", flush=True)
    tmp.unlink(missing_ok=True)
    cube = xr.concat(pieces, dim="time")
    PROCESSED.mkdir(parents=True, exist_ok=True)
    cube.to_netcdf(OUT)
    print(f"-> {OUT} ({OUT.stat().st_size / 1e6:.1f} MB), Variablen: {list(cube.data_vars)}, "
          f"Gitter {dict(cube.sizes)}")


if __name__ == "__main__":
    extract()
