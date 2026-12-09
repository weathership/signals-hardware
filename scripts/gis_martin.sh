#!/usr/bin/env bash
# Vector tiles of PostGIS tables that already have a geometry column.
set -euo pipefail
URL="${HARDWARE_DATABASE_URL:-postgresql://127.0.0.1:5600/signals_hardware}"
PORT="${HARDWARE_MARTIN_PORT:-3700}"
TILES="${HARDWARE_GIS_CACHE:-/raid/signals/zcfg/gis}/tiles"
export DATABASE_URL="$URL"
args=("$URL")
# Present only after scripts/gis_build_tiles.sh. Martin names each file from its stem.
if [[ -f "${TILES}/world.pmtiles" ]]; then args+=("${TILES}/world.pmtiles"); fi
if [[ -f "${TILES}/focus.pmtiles" ]]; then args+=("${TILES}/focus.pmtiles"); fi
exec martin --listen-addresses "127.0.0.1:${PORT}" "${args[@]}"
