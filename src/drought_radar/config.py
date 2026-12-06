"""Zentrale Pfade und Einstellungen.

DR_DATA_DIR / DR_OUTPUT_DIR überschreiben die Daten- und Ausgabeordner
(z. B. für den Test mit synthetischen Daten).
"""
import os
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
DATA = Path(os.environ.get("DR_DATA_DIR", ROOT / "data"))
RAW = DATA / "raw"
INTERIM = DATA / "interim"
PROCESSED = DATA / "processed"
AOI_DIR = DATA / "aoi"
OUTPUTS = Path(os.environ.get("DR_OUTPUT_DIR", ROOT / "outputs"))


def load_settings() -> dict:
    with open(ROOT / "config" / "settings.yaml") as f:
        return yaml.safe_load(f)
