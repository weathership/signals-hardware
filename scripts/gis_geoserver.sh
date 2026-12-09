#!/usr/bin/env bash
# GeoServer in the foreground. Publishes PostGIS. Does not route.
# geoserver-startup keeps the Jetty module flags and execs start.jar.
# This directory is the small catalog. OSM extracts and basemap tiles
# belong in the zcfg RustFS prefix gis/osm and gis/tiles, not here.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DATA="${HARDWARE_GEOSERVER_DATA:-$ROOT/.devenv/state/geoserver}"
PORT="${HARDWARE_GEOSERVER_PORT:-8600}"
mkdir -p "$DATA"
wrapper="$(command -v geoserver-startup)"
# The nix wrapper uses single quotes: export GEOSERVER_HOME='...'.
home="$(sed -n "s/.*GEOSERVER_HOME=['\"]\\([^'\"]*\\)['\"].*/\\1/p" "$wrapper" | head -1)"
if [[ -z "$home" || ! -f "$home/start.jar" ]]; then
  echo "geoserver start.jar not found under ${home:-the wrapper}" >&2
  exit 1
fi
# Seed the stock catalog once. Later edits in the state dir stay put.
# The store copy is read-only, so the seed has to be made writable.
if [[ ! -f "$DATA/global.xml" && -f "$home/data_dir/global.xml" ]]; then
  cp -a "$home/data_dir/." "$DATA/"
  chmod -R u+w "$DATA"
fi
export GEOSERVER_HOME="$home"
export GEOSERVER_DATA_DIR="$DATA"
# start.ini ships jetty.http.port=8080. A start.jar argument overrides it.
# A -D system property does not.
export JETTY_OPTS="${JETTY_OPTS:-} jetty.http.port=${PORT}"
exec geoserver-startup
