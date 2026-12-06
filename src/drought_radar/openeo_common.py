"""Gemeinsame openEO-Helfer: Verbindung, Punkt-Zeitreihen als Batch-Job."""
import json
from pathlib import Path

import geopandas as gpd
import openeo
import pandas as pd
import shapely

from .config import load_settings


def connect() -> openeo.Connection:
    con = openeo.connect(load_settings()["openeo"]["backend"])
    # Gerätecode-Flow: beim ersten Mal Link im Browser bestätigen, danach Refresh-Token
    con.authenticate_oidc()
    return con


def bbox_of(gdf: gpd.GeoDataFrame, pad_deg: float = 0.01) -> dict:
    xmin, ymin, xmax, ymax = gdf.to_crs(4326).total_bounds
    return {"west": xmin - pad_deg, "south": ymin - pad_deg,
            "east": xmax + pad_deg, "north": ymax + pad_deg, "crs": "EPSG:4326"}


def to_feature_collection(gdf: gpd.GeoDataFrame, buffer_m: float = 0) -> dict:
    """Punkte (beliebiges CRS) -> GeoJSON in WGS84, optional gepuffert (in m).
    Koordinaten auf 6 Nachkommastellen (~10 cm) gerundet -> kleinere Requests."""
    g = gdf[["point_id", "geometry"]].to_crs(25832)
    if buffer_m > 0:
        g = g.assign(geometry=g.buffer(buffer_m, resolution=3))
    g = g.to_crs(4326)
    g["geometry"] = shapely.set_precision(g.geometry.values, 1e-6)
    return json.loads(g.to_json(drop_id=True))


def run_point_job(cube, gdf: gpd.GeoDataFrame, bands: list[str], title: str,
                  out_dir: Path, buffer_m: float = 0, reducer: str = "mean",
                  chunk_size: int = 1000) -> pd.DataFrame:
    """aggregate_spatial an Punkten -> Batch-Jobs (parallel, je chunk_size Punkte)
    -> CSV -> Long-Format-DataFrame mit Spalten point_id, [date], <bands...>.

    Batch statt execute(): nur die CSV enthält einen verlässlichen feature_index;
    synchrone Ergebnisse kommen in unbestimmter Reihenfolge zurück.
    Bereits heruntergeladene Pakete werden wiederverwendet (Neustart möglich).
    """
    chunks = [gdf.iloc[i:i + chunk_size] for i in range(0, len(gdf), chunk_size)]
    jobs = []
    for k, part in enumerate(chunks):
        d = out_dir / f"part{k:02d}"
        ids = "\n".join(part["point_id"])
        if list(d.glob("*.csv")) and (d / "point_ids.txt").exists() \
                and (d / "point_ids.txt").read_text() == ids:
            jobs.append((part, d, None))  # Cache passt exakt zu diesen Punkten
            continue
        if d.exists():
            import shutil
            shutil.rmtree(d)  # veralteter Cache
        d.mkdir(parents=True)
        (d / "point_ids.txt.pending").write_text(ids)
        ts = cube.aggregate_spatial(geometries=to_feature_collection(part, buffer_m), reducer=reducer)
        job = retry(ts.create_job, title=f"{title} [{k + 1}/{len(chunks)}]", out_format="CSV")
        retry(job.start)
        print(f"Job {job.job_id} gestartet: Paket {k + 1}/{len(chunks)} ({len(part)} Punkte)", flush=True)
        jobs.append((part, d, job))

    frames, credits = [], 0.0
    for part, d, job in jobs:
        if job is not None:
            _wait(job)
            d.mkdir(parents=True, exist_ok=True)
            retry(lambda: job.get_results().download_files(d))
            (d / "point_ids.txt.pending").rename(d / "point_ids.txt")
            credits += float(retry(job.describe).get("costs") or 0)
        csvs = sorted(d.glob("*.csv"))
        if not csvs:
            raise RuntimeError(f"Keine CSV in {d}")
        df = _normalize(pd.concat([pd.read_csv(f) for f in csvs], ignore_index=True), bands)
        df["point_id"] = part["point_id"].to_numpy()[df.pop("feature_index").astype(int)]
        frames.append(df)
    print(f"Fertig: {len(jobs)} Paket(e), {credits:.0f} Credits", flush=True)
    return pd.concat(frames, ignore_index=True)


def retry(fn, *args, tries: int = 8, **kw):
    """openEO-Aufruf mit Backoff bei 429 (Rate-Limit) und 5xx (Server)."""
    import time

    from openeo.rest import OpenEoApiPlainError

    for k in range(tries):
        try:
            return fn(*args, **kw)
        except OpenEoApiPlainError as e:  # OpenEoApiError ist Unterklasse
            code = getattr(e, "http_status_code", None)
            if code not in (429, 500, 502, 503, 504) or k == tries - 1:
                raise
            wait = min(300, 15 * 2 ** k)
            print(f"openEO {code}, neuer Versuch in {wait}s ...", flush=True)
            time.sleep(wait)


def _wait(job, poll: int = 60):
    import time

    while True:
        st = retry(job.status)
        if st == "finished":
            return
        if st in ("error", "canceled"):
            logs = "\n".join(str(l.get("message"))[:300] for l in job.logs(level="error")[-5:])
            raise RuntimeError(f"Job {job.job_id}: {st}\n{logs}")
        time.sleep(poll)


def _normalize(df: pd.DataFrame, bands: list[str]) -> pd.DataFrame:
    """CSV-Spaltennamen der Backends vereinheitlichen."""
    cols = {c.lower(): c for c in df.columns}
    fi = next(cols[c] for c in cols if "feature" in c)
    date = next((cols[c] for c in cols if c in ("date", "t", "time")), None)
    value_cols = [c for c in df.columns if c not in (fi, date)]
    if len(value_cols) != len(bands):
        raise ValueError(f"Erwarte {len(bands)} Bänder, CSV hat {value_cols}")
    out = df.rename(columns={fi: "feature_index", **dict(zip(value_cols, bands))})
    if date:
        out = out.rename(columns={date: "date"})
        out["date"] = pd.to_datetime(out["date"]).dt.tz_localize(None)
    return out


def login(max_poll_time: int = 1800):
    """Einmaliger Login (Gerätecode). Danach genügt der gespeicherte Refresh-Token."""
    con = openeo.connect(load_settings()["openeo"]["backend"])
    con.authenticate_oidc(max_poll_time=max_poll_time)
    print("Angemeldet als:", con.describe_account().get("user_id"), flush=True)


if __name__ == "__main__":
    login()
