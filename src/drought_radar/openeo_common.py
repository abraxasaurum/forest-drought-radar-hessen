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


def run_point_job(cube, gdf, bands, title, out_dir, **kw) -> pd.DataFrame:
    """Ein Datenwürfel -> Punkt-Zeitreihen (siehe run_point_jobs)."""
    return run_point_jobs([(cube, title, out_dir)], gdf, bands, **kw)[0]


def run_point_jobs(tasks, gdf: gpd.GeoDataFrame, bands: list[str], buffer_m: float = 0,
                   reducer: str = "mean", chunk_size: int = 1000,
                   job_options: dict | None = None) -> list[pd.DataFrame]:
    """Mehrere Würfel (z. B. je Jahr) x Punkt-Pakete: erst ALLE Batch-Jobs
    abschicken, dann einsammeln -> parallele Abarbeitung auf dem Server.

    tasks: Liste von (cube, title, out_dir). Rückgabe: je Task ein DataFrame
    mit point_id, [date], <bands...>.

    Batch statt execute(): nur die CSV enthält einen verlässlichen feature_index;
    synchrone Ergebnisse kommen in unbestimmter Reihenfolge zurück.
    Fertig heruntergeladene Pakete werden wiederverwendet (Neustart möglich).
    """
    import shutil

    chunks = [gdf.iloc[i:i + chunk_size] for i in range(0, len(gdf), chunk_size)]
    plan = []  # (task_idx, part, dir, job|None)
    # Bereits abgeschickte Jobs (z. B. vor einem Neustart des Rechners) wiederverwenden,
    # statt sie erneut zu rechnen: Titel -> jüngster nicht fehlgeschlagener Job.
    con = tasks[0][0].connection
    existing = {}
    for j in retry(con.list_jobs):
        if j.get("status") in ("finished", "running", "queued", "created") and j.get("title"):
            existing.setdefault(j["title"], j["id"])  # list_jobs ist neueste zuerst
    for t, (cube, title, out_dir) in enumerate(tasks):
        for k, part in enumerate(chunks):
            d = out_dir / f"part{k:02d}"
            ids = "\n".join(part["point_id"])
            if list(d.glob("*.csv")) and (d / "point_ids.txt").exists() \
                    and (d / "point_ids.txt").read_text() == ids:
                plan.append((t, part, d, None))  # Cache passt exakt
                continue
            if d.exists():
                shutil.rmtree(d)  # veralteter/abgebrochener Cache
            d.mkdir(parents=True)
            (d / "point_ids.txt.pending").write_text(ids)
            jt = f"{title} [{k + 1}/{len(chunks)}]"
            if jt in existing:
                job = con.job(existing[jt])
                print(f"übernehme vorhandenen Job {job.job_id}: {jt}", flush=True)
                plan.append((t, part, d, job))
                continue
            ts = cube.aggregate_spatial(geometries=to_feature_collection(part, buffer_m), reducer=reducer)
            job = retry(ts.create_job, title=f"{title} [{k + 1}/{len(chunks)}]", out_format="CSV",
                        job_options=job_options)
            retry(job.start)
            print(f"gestartet {job.job_id}: {title} [{k + 1}/{len(chunks)}]", flush=True)
            plan.append((t, part, d, job))

    frames = [[] for _ in tasks]
    credits, failed = 0.0, []
    for t, part, d, job in plan:
        if job is not None:
            try:
                _wait(job)
            except RuntimeError as e:
                print(f"FEHLER {e}", flush=True)
                failed.append(str(d))
                continue
            retry(lambda: job.get_results().download_files(d))
            (d / "point_ids.txt.pending").rename(d / "point_ids.txt")
            credits += float(retry(job.describe).get("costs") or 0)
            print(f"fertig {job.job_id} -> {d.parent.name}/{d.name}", flush=True)
        df = _normalize(pd.concat([pd.read_csv(f) for f in sorted(d.glob("*.csv"))],
                                  ignore_index=True), bands)
        df["point_id"] = part["point_id"].to_numpy()[df.pop("feature_index").astype(int)]
        frames[t].append(df)
    print(f"Fertig: {len(plan)} Paket(e), {credits:.0f} Credits", flush=True)
    if failed:
        raise RuntimeError(f"{len(failed)} Paket(e) fehlgeschlagen (Neustart holt nur diese nach): {failed}")
    return [pd.concat(fr, ignore_index=True) for fr in frames]


def retry(fn, *args, tries: int = 8, **kw):
    """openEO-Aufruf mit Backoff bei 429 (Rate-Limit) und 5xx (Server)."""
    import time

    import requests
    from openeo.rest import OpenEoApiPlainError

    for k in range(tries):
        try:
            return fn(*args, **kw)
        except OpenEoApiPlainError as e:  # OpenEoApiError ist Unterklasse
            code = getattr(e, "http_status_code", None)
            if code not in (429, 500, 502, 503, 504) or k == tries - 1:
                raise
            reason = f"openEO {code}"
        except (requests.ConnectionError, requests.Timeout) as e:
            # instabile Internetverbindung: kurze Abbrüche abwarten
            if k == tries - 1:
                raise
            reason = f"Verbindungsfehler ({type(e).__name__})"
        wait = min(300, 15 * 2 ** k)
        print(f"{reason}, neuer Versuch in {wait}s ...", flush=True)
        time.sleep(wait)


def _wait(job, poll: int = 60):
    import time

    while True:
        st = retry(job.status)
        if st == "finished":
            return
        if st in ("error", "canceled"):
            logs = "\n".join(str(l.get("message"))[:300] for l in retry(job.logs, level="error")[-5:])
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
