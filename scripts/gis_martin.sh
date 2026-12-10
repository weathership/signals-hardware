#!/usr/bin/env bash
# Vector tiles of PostGIS tables that already have a geometry column.
# Facility tiles include only live rows, so an archive leaves the map.
set -euo pipefail
URL="${HARDWARE_DATABASE_URL:-postgresql://127.0.0.1:5600/signals_hardware}"
PORT="${HARDWARE_MARTIN_PORT:-3700}"
TILES="${HARDWARE_GIS_CACHE:-/raid/signals/zcfg/gis}/tiles"
case "$URL" in
  *$'\n'*|*"'"*) echo "database url is not a single line" >&2; exit 1 ;;
esac
cfg="$(mktemp)"
trap 'rm -f "$cfg"' EXIT
{
  printf "listen_addresses: '127.0.0.1:%s'\n" "$PORT"
  cat <<EOF
cache: disable
postgres:
  connection_string: '${URL}'
  auto_publish: true
  tables:
    facilities:
      schema: public
      table: facilities
      srid: 4326
      geometry_column: position
      geometry_type: Point
      filter: is_live = true
      properties:
        name: text
pmtiles:
  sources:
EOF
  if [[ -f "${TILES}/world.pmtiles" ]]; then printf '    world: %s\n' "${TILES}/world.pmtiles"; fi
  if [[ -f "${TILES}/focus.pmtiles" ]]; then printf '    focus: %s\n' "${TILES}/focus.pmtiles"; fi
} >"$cfg"
exec martin --config "$cfg"
