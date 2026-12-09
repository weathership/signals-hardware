#!/usr/bin/env bash
# Vector tiles of PostGIS tables that already have a geometry column.
set -euo pipefail
URL="${HARDWARE_DATABASE_URL:-postgresql://127.0.0.1:5600/signals_hardware}"
PORT="${HARDWARE_MARTIN_PORT:-3700}"
export DATABASE_URL="$URL"
exec martin --listen-addresses "127.0.0.1:${PORT}" "$URL"
