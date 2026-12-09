#!/usr/bin/env bash
# GeoServer in the foreground. Publishes PostGIS. Does not route.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DATA="${HARDWARE_GEOSERVER_DATA:-$ROOT/.devenv/state/geoserver}"
PORT="${HARDWARE_GEOSERVER_PORT:-8600}"
mkdir -p "$DATA"
wrapper="$(command -v geoserver-startup)"
home="$(sed -n 's/.*GEOSERVER_HOME="\([^"]*\)".*/\1/p' "$wrapper" | head -1)"
if [[ -z "$home" || ! -f "$home/start.jar" ]]; then
  echo "geoserver start.jar not found under ${home:-the wrapper}" >&2
  exit 1
fi
cd "$home"
export GEOSERVER_HOME="$home"
export GEOSERVER_DATA_DIR="$DATA"
export JAVA_OPTS="${JAVA_OPTS:-} -Djetty.http.port=${PORT} -DGEOSERVER_DATA_DIR=${DATA}"
exec java $JAVA_OPTS -jar "$home/start.jar"
