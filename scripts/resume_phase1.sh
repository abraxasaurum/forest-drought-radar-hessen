#!/usr/bin/env bash
# Nach Neustart des Rechners: Sentinel-1/-2 einsammeln (vorhandene Server-Jobs
# werden übernommen, nichts doppelt gerechnet), dann Auswertung + L-Band.
cd "$(dirname "$0")/.."
PY=~/miniconda3/envs/drought-radar/bin/python
[ -f data/processed/ts_s2.parquet ] || $PY -m drought_radar.timeseries s2 >> logs_s2.txt 2>&1
$PY -m drought_radar.timeseries s1 >> logs_s1.txt 2>&1 && \
  $PY -m drought_radar.analysis && $PY -m drought_radar.lband
