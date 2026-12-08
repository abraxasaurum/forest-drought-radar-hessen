#!/usr/bin/env bash
# Robust gegen instabiles CDSE: wiederholt den Morgenbahn-Lauf, bis
# data/processed/ts_s1m.parquet existiert. Bereits abgeschickte Server-Jobs
# werden übernommen (keine Doppelrechnung).
cd "$(dirname "$0")/.."
PY=~/miniconda3/envs/drought-radar/bin/python
up() { curl -s -o /dev/null -m 15 -w "%{http_code}" "$1" | grep -q "^[23]"; }
while [ ! -f data/processed/ts_s1m.parquet ]; do
  # nie zwei Läufe parallel
  while pgrep -f "[p]ython -m drought_radar.timeseries s1m" >/dev/null; do sleep 60; done
  [ -f data/processed/ts_s1m.parquet ] && break
  until up https://openeo.dataspace.copernicus.eu/openeo/1.2/ && \
        up https://identity.dataspace.copernicus.eu/auth/realms/CDSE/.well-known/openid-configuration; do
    sleep 120
  done
  echo "$(date '+%F %H:%M') CDSE erreichbar – (Neu-)Start Morgenbahn"
  timeout 6h $PY -m drought_radar.timeseries s1m < /dev/null || { echo "$(date '+%F %H:%M') Abbruch, neuer Versuch in 5 min"; sleep 300; }
done
echo "$(date '+%F %H:%M') Morgenbahn komplett"
