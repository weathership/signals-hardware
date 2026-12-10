#!/usr/bin/env bash
# Build the Valhalla graph that drive-time isochrones are calculated from.
# Input is the eight Geofabrik state extracts. The planet is not downloaded.
# Tiles stay on the RAID cache. valhalla.json appears only after the tiles exist,
# so a restart during the build does not serve a half-written graph.
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export PATH="${REPO}/.devenv/profile/bin:${PATH}"
CACHE="${HARDWARE_GIS_CACHE:-/raid/signals/zcfg/gis}"
case "$CACHE" in
  */.devenv/*|/home/*)
    echo "valhalla build refused: ${CACHE} is on the system drive" >&2
    exit 1
    ;;
esac

avail() { df -BG --output=avail "$1" | tail -1 | tr -dc '0-9'; }
root_free="$(avail /)"
raid_free="$(avail /raid)"
echo "disk: system ${root_free}G free, raid ${raid_free}G free"
if (( root_free < 8 || raid_free < 40 )); then
  echo "refusing to build: leave 8G on / and 40G on /raid" >&2
  exit 1
fi

OSM="${CACHE}/osm"
STATE="${CACHE}/valhalla"
TMP="${CACHE}/tmp"
TILES="${STATE}/tiles"
CONFIG="${STATE}/valhalla.json"
mkdir -p "$OSM" "$STATE" "$TMP"
export TMPDIR="$TMP"

if [[ -f "$CONFIG" ]] && find "$TILES" -type f -name '*.gph' -print -quit | grep -q .; then
  echo "valhalla graph already built"
  exit 0
fi

sodium="$(nix-store -qR "$(command -v valhalla_build_tiles)" | awk '/-libsodium-/{print; exit}')"
if [[ -n "${sodium}" && -d "${sodium}/lib" ]]; then
  export LD_LIBRARY_PATH="${sodium}/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
fi

# One assignment per local. A combined local expands the later names
# before the earlier assignment, and this environment exports `name`.
fetch() {
  local name="$1"
  local url="$2"
  local dest="${OSM}/${name}.osm.pbf"
  if [[ -s "$dest" ]]; then
    echo "have ${dest}"
    return
  fi
  echo "fetch ${dest}"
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
  -o "$OSM/focus.osm.pbf" --overwrite

rm -rf "$TILES"
mkdir -p "$TILES"
valhalla_build_config \
  --mjolnir-tile-dir "$TILES" \
  --mjolnir-concurrency "${VALHALLA_JOBS:-8}" \
  --mjolnir-timezone "$STATE/tz_world.sqlite" \
  --mjolnir-admin "$STATE/admin.sqlite" \
  --mjolnir-data-processing-use-admin-db false \
  --httpd-service-listen "tcp://127.0.0.1:8002" \
  > "$STATE/valhalla.build.json"

echo "build tiles"
valhalla_build_tiles -c "$STATE/valhalla.build.json" -j "${VALHALLA_JOBS:-8}" "$OSM/focus.osm.pbf"
mv "$STATE/valhalla.build.json" "$CONFIG"
echo "valhalla graph ready"
find "$TILES" -type f -name '*.gph' | wc -l
