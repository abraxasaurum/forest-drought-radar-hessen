"""Forest Drought Radar Hessen."""
import os
import sys
from pathlib import Path

# Die Shell setzt ggf. PROJ_DATA/GDAL_DATA der conda-base-Umgebung -> inkompatible
# proj.db. Immer die Daten der aktiven Umgebung verwenden.
for _var, _sub in (("PROJ_DATA", "share/proj"), ("PROJ_LIB", "share/proj"), ("GDAL_DATA", "share/gdal")):
    _p = Path(sys.prefix) / _sub
    if _p.exists():
        os.environ[_var] = str(_p)
