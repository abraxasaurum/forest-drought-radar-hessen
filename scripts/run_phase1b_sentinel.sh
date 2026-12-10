#!/usr/bin/env bash
# Phase 1b: Blatttyp -> Ausbalancieren -> Sentinel-1 und -2 parallel (openEO)
cd "$(dirname "$0")/.."
PY=~/miniconda3/envs/drought-radar/bin/python
[ -f data/phase1b/candidates_leaftype.gpkg ] || $PY -m drought_radar.gnssr.sample leaftype || exit 1
$PY -m drought_radar.gnssr.sample balance || exit 1
echo "$(date '+%H:%M') starte S1 + S2"
$PY -m drought_radar.gnssr.timeseries_1b s1 > logs_1b_s1.txt 2>&1 &
$PY -m drought_radar.gnssr.timeseries_1b s2 > logs_1b_s2.txt 2>&1 &
wait
echo "$(date '+%H:%M') SENTINEL_FERTIG"
