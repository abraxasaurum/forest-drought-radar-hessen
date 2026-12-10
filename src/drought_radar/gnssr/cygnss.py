"""CYGNSS L1 v3.2 Spiegelpunkte über dem Phase-1b-Gebiet per OPeNDAP-Subsetting.

Die L1-Dateien sind ~1,1 GB je Satellit und Tag (≈ 9 GB/Tag). Über den OPeNDAP-Dienst
der NASA (opendap.earthdata.nasa.gov, DAP4) werden stattdessen geladen:
  1. sp_lat/sp_lon mit Schrittweite 10 (≈ 0,5 MB) -> Zeitfenster der Überflüge über dem Gebiet
  2. nur für diese Fenster die benötigten Variablen (≈ 0,1 MB je Überflug)
Gemessen: ≈ 0,8 MB und ≈ 9 s je Satellit und Tag.

Zeitliche Ausdünnung: jeder 2. Tag 2019–2023, abgearbeitet in der Reihenfolge
„jeder 4. Tag zuerst“, damit auch ein Teilergebnis den ganzen Zeitraum abdeckt.
Je Granule eine Parquet-Datei -> Neustart setzt fort.

Login: ~/.netrc (NASA Earthdata, vom Nutzer selbst angelegt).

  python -m drought_radar.gnssr.cygnss [--workers 12] [--step 2]
"""
import argparse
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta

import numpy as np
import pandas as pd

from . import BBOX, DATA_1B

COLL = "C2832195379-POCLOUD"  # CYGNSS_L1_V3.2
OPENDAP = f"https://opendap.earthdata.nasa.gov/collections/{COLL}/granules/"
OUT = DATA_1B / "cygnss_l1"
VARS = ["sp_lat", "sp_lon", "reflectivity_peak", "sp_inc_angle", "quality_flags",
        "sp_rx_gain", "ddm_snr", "coherency_ratio", "coherency_state", "sp_land_valid"]
PAD = 0.05  # Grad Puffer um das Gebiet
# netCDF4/HDF5 ist nicht thread-sicher (stiller Absturz bei parallelem Parsen) -> Lock
NC_LOCK = threading.Lock()


def granule_names(d0: date, d1: date) -> list[str]:
    import requests
    names, page = [], 1
    while True:
        r = requests.get("https://cmr.earthdata.nasa.gov/search/granules.json", params={
            "collection_concept_id": COLL, "page_size": 2000, "page_num": page,
            "temporal": f"{d0}T00:00:00Z,{d1}T23:59:59Z"}, timeout=120)
        e = r.json()["feed"]["entry"]
        names += [x["title"] for x in e]
        if len(e) < 2000:
            return names
        page += 1


def _session():
    import earthaccess
    earthaccess.login(strategy="netrc")
    return earthaccess.get_requests_https_session()


def _get(s, name, ce, tries=5):
    import netCDF4
    for k in range(tries):
        try:
            r = s.get(OPENDAP + name + ".dap.nc4", params={"dap4.ce": ce}, timeout=300)
            if r.status_code == 404:
                return None
            r.raise_for_status()
            with NC_LOCK:
                ds = netCDF4.Dataset("mem", memory=r.content)
                data = {k: (np.ma.filled(v[:].astype("float64"), np.nan), getattr(v, "units", ""))
                        for k, v in ds.variables.items()}
                ds.close()
            return data, len(r.content)
        except Exception:
            if k == tries - 1:
                raise
            time.sleep(10 * 2 ** k)


def fetch(s, name: str) -> tuple[str, int, int]:
    out = OUT / f"{name}.parquet"
    if out.exists():
        return name, 0, -1
    import re
    x = s.get(OPENDAP + name + ".dmr.xml", timeout=120)
    x.raise_for_status()
    n_samp = int(re.search(r'<Dimension name="sample" size="(\d+)"', x.text).group(1))
    got = _get(s, name, f"/sp_lat[0:10:{n_samp - 1}][0:1:3];/sp_lon[0:10:{n_samp - 1}][0:1:3]")
    if got is None:
        return name, 0, 0
    ds, nbytes = got
    lat = ds["sp_lat"][0]
    lon = ds["sp_lon"][0]
    lon = np.where(lon > 180, lon - 360, lon)
    inb = ((lat >= BBOX["south"] - PAD) & (lat <= BBOX["north"] + PAD)
           & (lon >= BBOX["west"] - PAD) & (lon <= BBOX["east"] + PAD)).any(1)
    idx = np.flatnonzero(inb) * 10
    frames = []
    if len(idx):
        n_max = n_samp - 1
        for b in np.split(idx, np.flatnonzero(np.diff(idx) > 20) + 1):
            a, z = max(0, b[0] - 10), min(n_max, b[-1] + 10)
            ce = ";".join([f"/{v}[{a}:1:{z}][0:1:3]" for v in VARS] + [f"/ddm_timestamp_utc[{a}:1:{z}]"])
            got = _get(s, name, ce)
            if got is None:
                continue
            d, nb = got
            nbytes += nb
            tv, tu = d["ddm_timestamp_utc"]
            t = pd.to_datetime(tu.split("since")[1].strip()) + pd.to_timedelta(tv, unit="s")
            cols = {v: d[v][0].ravel() for v in VARS}
            df = pd.DataFrame(cols)
            df["time"] = np.repeat(t.values, 4)
            df["sp_lon"] = np.where(df["sp_lon"] > 180, df["sp_lon"] - 360, df["sp_lon"])
            df = df[df["sp_lat"].between(BBOX["south"], BBOX["north"])
                    & df["sp_lon"].between(BBOX["west"], BBOX["east"])]
            frames.append(df)
    df = pd.concat(frames) if frames else pd.DataFrame(columns=VARS + ["time"])
    df["sat"] = int(name[3:5])
    df.to_parquet(out)
    return name, nbytes, len(df)


def day_order(step: int) -> list[date]:
    days = [date(2019, 1, 1) + timedelta(d) for d in range(0, (date(2023, 12, 31) - date(2019, 1, 1)).days + 1, step)]
    return days[::2] + days[1::2]  # erst jeder 2*step-te Tag, dann die Lücken


def main(workers: int, step: int):
    OUT.mkdir(parents=True, exist_ok=True)
    names = granule_names(date(2019, 1, 1), date(2023, 12, 31))
    by_day = {}
    for n in names:
        by_day.setdefault(n.split(".s")[1][:8], []).append(n)
    todo = [n for d in day_order(step) for n in by_day.get(d.strftime("%Y%m%d"), [])]
    print(f"{len(names)} Granulen 2019–2023, ausgewählt (jeder {step}. Tag): {len(todo)}", flush=True)
    s = _session()
    t0, done, mb = time.time(), 0, 0.0
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(fetch, s, n) for n in todo]
        for f in as_completed(futs):
            try:
                _, nb, nrow = f.result()
                mb += nb / 1e6
            except Exception as e:
                print("FEHLER", repr(e)[:200], flush=True)
            done += 1
            if done % 100 == 0:
                el = time.time() - t0
                print(f"{done}/{len(todo)}  {mb:.0f} MB  {el / 60:.0f} min, Rest ≈ {(len(todo) - done) * el / done / 60:.0f} min",
                      flush=True)
    print("FERTIG", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--step", type=int, default=2)
    ap.add_argument("--strip", nargs=2, type=float, metavar=("SOUTH", "NORTH"),
                    help="anderen Breitenstreifen laden (eigener Ordner), z. B. 37.8 38.55")
    a = ap.parse_args()
    if a.strip:
        BBOX.update(south=a.strip[0], north=a.strip[1])
        OUT = DATA_1B / f"cygnss_l1_{a.strip[0]:.2f}_{a.strip[1]:.2f}"
    main(a.workers, a.step)
