"""Statusbericht der openEO-Jobs von drought-radar (letzte 24 h).

  python scripts/job_status.py            # Tabelle
  python scripts/job_status.py --summary  # eine Zeile je Sensor
"""
import collections
import datetime as dt
import sys

from drought_radar.openeo_common import connect, retry

con = connect()
now = dt.datetime.now(dt.timezone.utc)
jobs = []
for j in retry(con.list_jobs):
    t = j.get("title") or ""
    created = dt.datetime.fromisoformat(j["created"].replace("Z", "+00:00"))
    if "drought-radar" in t and (now - created).total_seconds() < 24 * 3600 and "_n" not in t:
        jobs.append((t, j, (now - created).total_seconds() / 60))

if "--summary" in sys.argv:
    by = collections.defaultdict(collections.Counter)
    for t, j, _ in jobs:
        sensor = t.split()[1][:2].upper() if len(t.split()) > 1 else "?"
        if sensor in ("S1", "S2"):
            by[sensor][j["status"]] += 1
    print(" | ".join(f"{s}: " + ", ".join(f"{n} {k}" for k, n in sorted(c.items()))
                     for s, c in sorted(by.items())), flush=True)
else:
    for t, j, mins in jobs:
        prog = j.get("progress")
        print(f"{t[:45]:45s} {j['status']:9s} {'' if prog is None else f'{prog:>3}%'}"
              f"  seit {mins:4.0f} min  {j.get('costs') or ''}")
