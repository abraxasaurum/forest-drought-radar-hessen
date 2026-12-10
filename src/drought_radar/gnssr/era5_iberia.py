"""ERA5-Land Monatsmittel für das Phase-1b-Gebiet (gleiche Variablen wie Phase 1).

  python -m drought_radar.gnssr.era5_iberia      -> data/phase1b/era5/era5land_iberia_<jahr>.nc
"""
from concurrent.futures import ThreadPoolExecutor, as_completed

import cdsapi

from ..config import load_settings
from . import BBOX, DATA_1B

OUT = DATA_1B / "era5"
AREA = [BBOX["north"] + 0.2, BBOX["west"] - 0.2, BBOX["south"] - 0.2, BBOX["east"] + 0.2]


def fetch(year: int) -> str:
    target = OUT / f"era5land_iberia_{year}.nc"
    if target.exists():
        return f"{year}: vorhanden"
    s = load_settings()["era5"]
    tmp = target.with_suffix(".nc.part")
    cdsapi.Client(quiet=True).retrieve(s["dataset"], {
        "product_type": ["monthly_averaged_reanalysis"], "variable": s["variables"],
        "year": [str(year)], "month": [f"{m:02d}" for m in range(1, 13)], "time": ["00:00"],
        "area": AREA, "data_format": "netcdf", "download_format": "unarchived"}, str(tmp))
    tmp.rename(target)
    return f"{year}: fertig ({target.stat().st_size / 1e6:.1f} MB)"


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = {ex.submit(fetch, y): y for y in range(1991, 2024)}
        for f in as_completed(futs):
            try:
                print(f.result(), flush=True)
            except Exception as e:
                print(f"{futs[f]}: FEHLER {e}", flush=True)
