# Forest Drought Radar Hessen

Waldtrockenheits-Monitoring für Hessen aus Copernicus-Daten. Bewerbungsprojekt:
- **Phase 1 (Aalborg PhD FROND, Frist 11.12.2026):** Punkt-Zeitreihen, Sentinel-1 vs. Sentinel-2, Vorwarnzeit, RF-Frühwarnmodell
- **Phase 2 (HessenForst, ab 12.12.):** Karten/Kennzahlen je Landkreis (`s2_openeo.py zonal|raster`), später PostGIS + Docker. Diese Module NICHT löschen.

## Umgebung
- `~/miniconda3/envs/drought-radar/bin/python` (Klon von forest-climate + pip), Paket editierbar installiert
- Module: `python -m drought_radar.<modul>`; Ablauf Phase 1: `bash scripts/run_phase1.sh test|full`
- openEO-Login: `python -m drought_radar.openeo_common`

## Pipeline Phase 1
aoi -> fccl (DLR-COG, Hessen-Ausschnitt) -> points candidates/leaftype/balance
-> timeseries s1/s2 (openEO Batch) + era5 / era5 points -> analysis

## Regeln
- User hat begrenztes Datenvolumen: keine großen Downloads ohne Rückfrage; serverseitig rechnen.
- Zugangsdaten nie ins Repo. Projekt-CRS EPSG:25832. Parameter in `config/settings.yaml`.
- Auswertung vor echten Daten mit `scripts/make_synthetic.py` testen (DR_DATA_DIR/DR_OUTPUT_DIR auf temp. Ordner).
