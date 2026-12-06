#!/usr/bin/env bash
# Wartet auf das Ende des Sentinel-1-Laufs und startet dann die Auswertung.
cd "$(dirname "$0")/.."
PY=~/miniconda3/envs/drought-radar/bin/python
while pgrep -f "[p]ython -m drought_radar.timeseries s1" >/dev/null; do sleep 120; done
echo "$(date '+%F %H:%M') S1-Lauf beendet"
if [ -f data/processed/ts_s1.parquet ]; then
  $PY -m drought_radar.analysis && $PY -m drought_radar.lband
  echo "$(date '+%F %H:%M') Auswertung fertig -> outputs/phase1/"
else
  echo "ts_s1.parquet fehlt – siehe logs_s1.txt"
fi
