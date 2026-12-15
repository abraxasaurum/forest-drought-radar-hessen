#!/bin/sh
# Publish the forest damage layers in GeoServer through its REST API.
# Runs once from docker compose; safe to re-run (existing objects are kept).
set -eu
A="-s -u $GS_USER:$GS_PASS"
WS=forest

post() {  # url content-type body  -> prints HTTP status
  curl $A -o /dev/null -w "%{http_code}" -X POST -H "Content-type: $2" -d "$3" "$GS/rest/$1"
}
put() {
  curl $A -o /dev/null -w "%{http_code}" -X PUT -H "Content-type: $2" -d "$3" "$GS/rest/$1"
}
ok() { case "$2" in 2*|409|500) echo "  $1: $2";; *) echo "  $1: FAILED ($2)"; exit 1;; esac; }
# 500 is what GeoServer returns for "already exists" on some endpoints; the final check below
# fails if a layer is really missing.

echo "Publishing layers to $GS"
ok workspace "$(post workspaces text/xml "<workspace><name>$WS</name></workspace>")"

ok postgis-store "$(post workspaces/$WS/datastores text/xml "<dataStore><name>postgis</name>
  <connectionParameters>
    <host>db</host><port>5432</port><database>forest</database><schema>forest</schema>
    <user>$PG_USER</user><passwd>$PG_PASS</passwd><dbtype>postgis</dbtype>
    <Expose_x0020_primary_x0020_keys>true</Expose_x0020_primary_x0020_keys>
    <Primary_x0020_key_x0020_metadata_x0020_table>forest.gt_pk_metadata</Primary_x0020_key_x0020_metadata_x0020_table>
  </connectionParameters></dataStore>")"

ok district-layer "$(post workspaces/$WS/datastores/postgis/featuretypes text/xml "<featureType>
  <name>district_summary</name><nativeName>district_summary</nativeName>
  <title>Canopy loss per district 2017-2025 (DLR FCCL)</title>
  <srs>EPSG:25832</srs></featureType>")"

ok raster-store "$(post workspaces/$WS/coveragestores text/xml "<coverageStore>
  <name>forest_status</name><type>GeoTIFF</type><enabled>true</enabled>
  <workspace>$WS</workspace><url>file:///data/phase2/forest_status_hessen.tif</url></coverageStore>")"

ok raster-layer "$(post workspaces/$WS/coveragestores/forest_status/coverages text/xml "<coverage>
  <name>forest_status</name><nativeName>forest_status_hessen</nativeName>
  <title>Forest status and year of canopy loss, 10 m (DLR FCCL)</title>
  <srs>EPSG:25832</srs></coverage>")"

ok heatmap-store "$(post workspaces/$WS/coveragestores text/xml "<coverageStore>
  <name>loss_share</name><type>GeoTIFF</type><enabled>true</enabled>
  <workspace>$WS</workspace><url>file:///data/deploy/loss_share_1km.tif</url></coverageStore>")"

ok heatmap-layer "$(post workspaces/$WS/coveragestores/loss_share/coverages text/xml "<coverage>
  <name>loss_share</name><nativeName>loss_share_1km</nativeName>
  <title>Share of forest lost 2017-2025 per 1 km cell (DLR FCCL)</title>
  <srs>EPSG:25832</srs></coverage>")"

for s in forest_status district_loss loss_share; do
  f=/deploy/geoserver/styles/$s.sld
  c=$(curl $A -o /dev/null -w "%{http_code}" -X POST -H "Content-type: application/vnd.ogc.sld+xml" \
      --data-binary @$f "$GS/rest/workspaces/$WS/styles?name=$s")
  # already there: upload the file again so edits are picked up on a re-run
  [ "$c" = 201 ] || c=$(curl $A -o /dev/null -w "%{http_code}" -X PUT \
      -H "Content-type: application/vnd.ogc.sld+xml" --data-binary @$f "$GS/rest/workspaces/$WS/styles/$s")
  ok "style $s" "$c"
done
ok "default style raster" "$(put layers/$WS:forest_status text/xml "<layer><defaultStyle><name>$WS:forest_status</name></defaultStyle></layer>")"
ok "default style heatmap" "$(put layers/$WS:loss_share text/xml "<layer><defaultStyle><name>$WS:loss_share</name></defaultStyle></layer>")"
ok "default style districts" "$(put layers/$WS:district_summary text/xml "<layer><defaultStyle><name>$WS:district_loss</name></defaultStyle></layer>")"

echo "Check:"
for l in forest_status loss_share district_summary; do
  c=$(curl $A -o /dev/null -w "%{http_code}" "$GS/rest/layers/$WS:$l")
  [ "$c" = 200 ] || { echo "  layer $l missing ($c)"; exit 1; }
  echo "  layer $WS:$l ok"
done
# the paged request that QGIS sends
n=$(curl -s "$GS/$WS/wfs?SERVICE=WFS&VERSION=2.0.0&REQUEST=GetFeature&TYPENAMES=$WS:district_summary&STARTINDEX=0&COUNT=1000" \
    | grep -o "<$WS:ags>" | wc -l)
[ "$n" -gt 0 ] || { echo "  WFS returns no districts"; exit 1; }
echo "  WFS: $n districts"
echo "WMS: $GS/$WS/wms?SERVICE=WMS&REQUEST=GetCapabilities"
