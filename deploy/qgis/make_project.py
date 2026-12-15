"""Build the QGIS project deploy/qgis/waldschaden_hessen.qgz.

Run with the system Python that ships PyQGIS, while docker compose is up:
    /usr/bin/python3 deploy/qgis/make_project.py

The project only references services (GeoServer WMS/WFS on localhost:8080, OpenStreetMap),
so it contains no local paths and no passwords.
"""
import sys
from pathlib import Path

from qgis.core import (QgsApplication, QgsCoordinateReferenceSystem, QgsFillSymbol,
                       QgsGraduatedSymbolRenderer, QgsHueSaturationFilter, QgsPalLayerSettings,
                       QgsProject, QgsRasterLayer, QgsReferencedRectangle, QgsRendererRange,
                       QgsSingleSymbolRenderer, QgsTextFormat, QgsVectorLayer,
                       QgsVectorLayerSimpleLabeling)
from qgis.PyQt.QtGui import QColor, QFont

GS = "http://localhost:8080/geoserver/forest"
OUT = Path(__file__).with_name("waldschaden_hessen.qgz")

app = QgsApplication([], False)
app.initQgis()
prj = QgsProject.instance()
prj.setCrs(QgsCoordinateReferenceSystem("EPSG:25832"))
prj.setTitle("Waldschäden Hessen – Kronenverlust 2017–2025 (DLR FCCL)")

osm = QgsRasterLayer("type=xyz&url=https://tile.openstreetmap.org/{z}/{x}/{y}.png&zmax=19&zmin=0",
                     "OpenStreetMap", "wms")


def wms_layer(layer, title):
    return QgsRasterLayer(
        f"contextualWMSLegend=0&crs=EPSG:25832&dpiMode=7&format=image/png&layers={layer}"
        f"&styles=&transparent=true&url={GS}/wms", title, "wms")


def districts(name):
    return QgsVectorLayer(
        f"pagingEnabled='true' restrictToRequestBBOX='0' srsname='EPSG:25832' "
        f"typename='forest:district_summary' url='{GS}/wfs' version='2.0.0'", name, "WFS")


wms = wms_layer("forest_status", "Kronenverlust nach Jahr (10 m, WMS)")
heat = wms_layer("loss_share", "Heatmap: verlorene Waldfläche je km² (WMS)")
outline = districts("Kreise: Grenzen und Kronenverlust in %")
share = districts("Kreise: Kronenverlust in % (Flächenfarbe)")

for lyr in (osm, wms, heat, outline, share):
    if not lyr.isValid():
        sys.exit(f"layer not valid: {lyr.name()} – is docker compose up?")

# quiet background, so the loss years stand out
osm.setOpacity(0.45)
osm.hueSaturationFilter().setGrayscaleMode(QgsHueSaturationFilter.GrayscaleLuminosity)

outline.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple(
    {"style": "no", "outline_color": "#333333", "outline_width": "0.4"})))
ranges = []
for lo, hi, col, label in [(0, 2, "#fee5d9", "< 2 %"), (2, 5, "#fcae91", "2–5 %"),
                           (5, 10, "#fb6a4a", "5–10 %"), (10, 100, "#cb181d", "≥ 10 %")]:
    sym = QgsFillSymbol.createSimple({"color": col, "outline_color": "#444444", "outline_width": "0.4"})
    ranges.append(QgsRendererRange(lo, hi, sym, label))
share.setRenderer(QgsGraduatedSymbolRenderer("loss_pct_forest", ranges))

pal = QgsPalLayerSettings()
pal.fieldName = "concat(district, '\\n', format_number(loss_pct_forest, 1), ' %')"
pal.isExpression = True
fmt = QgsTextFormat()
fmt.setFont(QFont("Arial"))          # on Windows by default; QGIS substitutes it elsewhere
fmt.setSize(8)
fmt.buffer().setEnabled(True)
fmt.buffer().setColor(QColor("white"))
pal.setFormat(fmt)
outline.setLabeling(QgsVectorLayerSimpleLabeling(pal))
outline.setLabelsEnabled(True)

root = prj.layerTreeRoot()            # top to bottom
for lyr in (outline, share, heat, wms, osm):
    prj.addMapLayer(lyr, False)
    root.addLayer(lyr)
root.findLayer(share.id()).setItemVisibilityChecked(False)   # switch on for the comparison of districts
# overview first: the heat map hides beyond 1:200,000 and the 10 m raster takes over
heat.setScaleBasedVisibility(True)
heat.setMaximumScale(200_000)
wms.setScaleBasedVisibility(True)
wms.setMinimumScale(200_000)
prj.viewSettings().setDefaultViewExtent(QgsReferencedRectangle(outline.extent(), outline.crs()))
prj.write(str(OUT))
print(f"written {OUT}")
app.exitQgis()
