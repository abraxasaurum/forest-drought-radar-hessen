"""Phase 1b – CYGNSS-Machbarkeitstest (GNSS-R), Südspanien/Andalusien.

Eigene Daten- und Ausgabeordner (data/phase1b, outputs/phase1b); die Hessen-Ergebnisse
von Phase 1 werden nicht verändert. Methodik wird aus drought_radar.analysis importiert.
"""
from ..config import DATA, OUTPUTS

# Untersuchungsgebiet: Sierra Morena / Huelva / Sevilla / Córdoba, sicher in der
# CYGNSS-Abdeckung (|Breite| <= ~38°)
BBOX = {"west": -7.6, "south": 36.0, "east": -3.0, "north": 37.8}
DATA_1B = DATA / "phase1b"
OUT_1B = OUTPUTS / "phase1b"
DATA_1B.mkdir(parents=True, exist_ok=True)
OUT_1B.mkdir(parents=True, exist_ok=True)
