#!/usr/bin/env bash
# Build the basemap on the RAID. The system drive is not a workspace.
# World countries are low zoom. OpenStreetMap detail is the eight-state focus.
# The tiles stay unstyled. OpenLayers paints them dark.
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export PATH="${REPO}/.devenv/profile/bin:${PATH}"
CACHE="${HARDWARE_GIS_CACHE:-/raid/signals/zcfg/gis}"
case "$CACHE" in
  */.devenv/*|/home/*)
    echo "tile build refused: ${CACHE} is on the system drive" >&2
    exit 1
    ;;
esac
OSM="${CACHE}/osm"
TILES="${CACHE}/tiles"
TMP="${CACHE}/tmp"
mkdir -p "$OSM" "$TILES" "$TMP"
export TMPDIR="$TMP"

avail() { df -BG --output=avail "$1" | tail -1 | tr -dc '0-9'; }
root_free="$(avail /)"
raid_free="$(avail /raid)"
echo "disk: system ${root_free}G free, raid ${raid_free}G free"
if (( root_free < 8 || raid_free < 40 )); then
  echo "refusing to build: leave 8G on / and 40G on /raid" >&2
  exit 1
fi

fetch() {
  local name="$1" url="$2" dest="${OSM}/${1}.osm.pbf"
  echo "fetch ${name}"
  curl -fL --retry 3 --retry-delay 2 -C - \
    -A "signals-hardware/gis (ODbL)" \
    -o "$dest" "$url"
}

for state in arizona colorado idaho montana nevada new-mexico utah wyoming; do
  fetch "$state" "https://download.geofabrik.de/north-america/us/${state}-latest.osm.pbf"
done

echo "merge focus extract"
osmium merge \
  "$OSM"/arizona.osm.pbf "$OSM"/colorado.osm.pbf "$OSM"/idaho.osm.pbf \
  "$OSM"/montana.osm.pbf "$OSM"/nevada.osm.pbf "$OSM"/new-mexico.osm.pbf \
  "$OSM"/utah.osm.pbf "$OSM"/wyoming.osm.pbf \
  -o "$TMP/focus.osm.pbf" --overwrite
osmium renumber "$TMP/focus.osm.pbf" -o "$TMP/focus-renumbered.osm.pbf" --overwrite
rm -f "$TMP/focus.osm.pbf"

echo "focus tiles"
rm -rf "$TMP/tilemaker"
mkdir -p "$TMP/tilemaker"
tilemaker \
  --input "$TMP/focus-renumbered.osm.pbf" \
  --output "$TMP/focus.mbtiles" \
  --config "$REPO/scripts/gis_tiles/config.json" \
  --process "$REPO/scripts/gis_tiles/process.lua" \
  --store "$TMP/tilemaker" \
  --threads 4
# Tilemaker writes a zero-area bounds box. PMTiles refuses that.
python3 - "$TMP/focus.mbtiles" <<'PY'
import sqlite3, sys
path = sys.argv[1]
con = sqlite3.connect(path)
con.execute("update metadata set value=? where name='bounds'", ("-120.1,31.3,-102.0,49.1",))
con.execute("update metadata set value=? where name='center'", ("-111.05,40.2,6",))
con.commit()
PY
pmtiles convert "$TMP/focus.mbtiles" "$TILES/focus.pmtiles"
rm -rf "$TMP/tilemaker" "$TMP/focus.mbtiles" "$TMP/focus-renumbered.osm.pbf"

echo "world countries, zoom 0-6"
curl -fsS -m 180 -o "$OSM/countries.geojson" \
  "http://127.0.0.1:8600/geoserver/ows?service=WFS&version=2.0.0&request=GetFeature&typeNames=ne:countries&outputFormat=application/json"
tippecanoe \
  -o "$TMP/world.mbtiles" --force \
  -Z0 -z6 -l country \
  --drop-densest-as-needed --detect-shared-borders \
  --maximum-tile-bytes=2000000 \
  --attribution="Natural Earth" \
  --description="Low zoom countries. The focus carries the detail." \
  "$OSM/countries.geojson"
pmtiles convert "$TMP/world.mbtiles" "$TILES/world.pmtiles"
rm -f "$TMP/world.mbtiles"

echo "tiles ready"
ls -lh "$TILES/world.pmtiles" "$TILES/focus.pmtiles"
echo "disk after: system $(avail /)G free, raid $(avail /raid)G free"
