# Waldschadenskarte Hessen – Kurzanleitung für Forstämter

*Proof of Concept: Die Karte läuft lokal auf einem Rechner und ist kein amtlicher Dienst.*

**Was die Karte zeigt.** Für jeden 10 × 10 m großen Waldbereich in Hessen zeigt sie, ob und in
welchem Jahr das Kronendach dauerhaft verloren ging (2017 bis Oktober 2025). Grundlage ist der
Datensatz „Forest Canopy Cover Loss“ des DLR, der aus Sentinel-2- und Landsat-Bildern
abgeleitet ist. Dazu kommt eine Übersicht je Landkreis: Waldfläche, Schadfläche, Anteil am
Wald und das Jahr mit dem größten Verlust.

## Karte öffnen

Voraussetzung: Der Kartendienst ist gestartet (siehe README, „Run it“).

1. **In QGIS:** die Projektdatei `deploy/qgis/waldschaden_hessen.qgz` öffnen. Die Karte erscheint
   mit Hintergrundkarte, Schadensraster und Landkreisen.
2. **In einem anderen GIS (ArcGIS, ein anderes QGIS-Projekt):** einen WMS-Dienst hinzufügen,
   Adresse `http://localhost:8080/geoserver/forest/wms`. Die Layer heißen `forest_status`
   (Raster, 10 m), `loss_share` (Heatmap, 1 km) und `district_summary` (Landkreise).
3. **Als Tabelle:** Der WFS-Dienst unter derselben Adresse (`…/forest/wfs`) liefert die
   Kreiswerte, die sich in Excel oder LibreOffice weiterverarbeiten lassen.

## Lesen der Farben

In der Übersicht erscheint die Heatmap, ab einem Maßstab von etwa 1:200.000 das genaue Raster.

- **Heatmap (Übersicht):** Anteil der Waldfläche, der je Quadratkilometer seit September 2017
  verloren ging, von Hellgrün (unter 2 %) bis Dunkelrot (über 40 %). So sieht man, welche Teile
  eines Kreises besonders betroffen sind. Felder mit weniger als 10 ha Wald bleiben leer.

Im genauen Raster (10 m) bedeuten die Farben:

- **Hellgrün:** Wald ohne dauerhaften Kronenverlust.
- **Hellblau bis Dunkelviolett:** Jahr des Kronenverlusts, von hell (2017) bis dunkel (2025).
  Dunkel heißt hier später, nicht stärker. Nur Gelb- und Rottöne stehen für das Ausmaß.
- **Landkreise:** Die Beschriftung nennt den Anteil der Waldfläche, der seit September 2017
  verloren ging. Für den direkten Vergleich den Layer „Kreise: Kronenverlust in %
  (Flächenfarbe)“ einschalten: Je kräftiger das Rot, desto größer der Anteil. Ein Klick mit dem Abfragewerkzeug (i) zeigt die Zahlen des Kreises.

## Wofür sie taugt – und wofür nicht

- **Geeignet:** Überblick, wo sich Schäden häufen. Auswahl von Flächen für Begänge und
  Befliegungen. Vergleich zwischen Jahren und Kreisen. Berichte.
- **Nicht geeignet:** Flächengenaue Abrechnung oder Bestandsplanung ohne Prüfung vor Ort.
  Einzelne Pixel können falsch sein, besonders an Waldrändern und bei Wolkenlücken.
- **Ursache nicht enthalten:** Die Karte unterscheidet nicht zwischen Käferholz, Sturmwurf,
  Trockenschaden und planmäßiger Ernte. Sie zeigt, dass das Kronendach fehlt, nicht warum.
- **Nur dauerhafte Verluste:** Kurzzeitige Ausfälle, die das DLR als unsicher einstuft, sind
  nicht als Schaden gezählt.

## Aktualisierung

Gibt das DLR eine neue Version heraus, müssen die
Rasterdaten neu geladen (`python -m drought_radar.fccl`) und die Auswertung neu gestartet werden
(`python -m drought_radar.phase2.products all`, danach `python -m drought_radar.phase2.density`, `python -m drought_radar.phase2.sql_export`
und die Datenbank neu aufsetzen). Die Adressen der Dienste bleiben gleich.

Daten: DLR Forest Canopy Cover Loss (Thonfeld et al. 2026, doi:10.15489/ef9wwc5sff75, CC BY 4.0);
Kreisgrenzen © GeoBasis-DE / BKG (dl-de/by-2-0). Methode: siehe README des Projekts.
