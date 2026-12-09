#!/usr/bin/env bash
# Wartet auf die Morgenbahn und rechnet dann Auswertung + Robustheit neu.
cd "$(dirname "$0")/.."
PY=~/miniconda3/envs/drought-radar/bin/python
until [ -f data/processed/ts_s1m.parquet ]; do sleep 120; done
echo "$(date '+%F %H:%M') Morgenbahn da – starte Auswertung"
$PY -m drought_radar.analysis && $PY -m drought_radar.robustness && echo "$(date '+%F %H:%M') AUSWERTUNG_OK"
