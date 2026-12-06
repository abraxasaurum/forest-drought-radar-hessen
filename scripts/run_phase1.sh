#!/usr/bin/env bash
# Phase 1 (Aalborg/FROND) – kompletter Ablauf. Einzelne Schritte lassen sich
# auch direkt aufrufen; jeder Schritt überspringt/überschreibt nur seine Ausgabe.
#
#   bash scripts/run_phase1.sh test   # Mini-Testlauf: 20 Punkte, 3 Monate (wenige Credits)
#   bash scripts/run_phase1.sh full   # alles
set -euo pipefail
cd "$(dirname "$0")/.."
PY=~/miniconda3/envs/drought-radar/bin/python
MODE=${1:-test}

step() { echo; echo "=== $* ==="; }

step "1/7 DLR-Schadenskarte, Ausschnitt Hessen (~30 MB)"
[ -f data/raw/fccl/FCCL_HE_P1M.tif ] || $PY -m drought_radar.fccl

step "2/7 Kandidatenpunkte (lokal)"
[ -f data/interim/candidates.gpkg ] || $PY -m drought_radar.points candidates

step "3/7 Blatttyp je Punkt (openEO, klein)"
[ -f data/interim/candidates_leaftype.gpkg ] || $PY -m drought_radar.points leaftype

step "4/7 Stichprobe balancieren"
$PY -m drought_radar.points balance

if [ "$MODE" = "test" ]; then
  step "5/7 TEST: Sentinel-1 + Sentinel-2, 20 Punkte, Apr–Jun 2018"
  $PY -m drought_radar.timeseries s1 --limit 20 --start 2018-04-01 --end 2018-06-30
  $PY -m drought_radar.timeseries s2 --limit 20 --start 2018-04-01 --end 2018-06-30
  echo "Testlauf ok -> Credits im CDSE-Dashboard prüfen, dann: bash scripts/run_phase1.sh full"
  exit 0
fi

step "5/7 Sentinel-1 + Sentinel-2 Zeitreihen (Batch-Jobs, parallel)"
$PY -m drought_radar.timeseries s1 > logs_s1.txt 2>&1 &
$PY -m drought_radar.timeseries s2 > logs_s2.txt 2>&1 &
wait
tail -3 logs_s1.txt logs_s2.txt

step "6/7 ERA5-Land (CDS) + Werte an den Punkten"
$PY -m drought_radar.era5 --start-year 1991 --end-year 2023
$PY -m drought_radar.era5 points

step "7/7 Auswertung"
$PY -m drought_radar.analysis
