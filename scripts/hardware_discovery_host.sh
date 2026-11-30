#!/usr/bin/env bash
# Host-side body of the ad hoc Airflow task hardware_discovery.
# secretspec injects CLOUDFLARE_BROWSER_USE. The value is not in this file.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
export USER="${USER:-rch}"
if [ "$USER" = "root" ]; then export USER=rch; fi
export USERNAME="${USERNAME:-$USER}"
if [ "$USERNAME" = "root" ]; then export USERNAME=rch; fi
export LOGNAME="${LOGNAME:-$USER}"
export HOME="${HOME:-/home/rch}"
export PATH="${HOME}/.nix-profile/bin:/home/rch/.nix-profile/bin:/nix/var/nix/profiles/default/bin:${PATH:-}"
export HARDWARE_DATABASE_URL="${HARDWARE_DATABASE_URL:-postgresql://rch@127.0.0.1:5600/signals_hardware}"
export PYTHONPATH="${ROOT}/src${PYTHONPATH:+:${PYTHONPATH}}"

SECRETSPEC="$(command -v secretspec || true)"
if [ -z "$SECRETSPEC" ]; then
  SECRETSPEC="$(ls -d /nix/store/*-secretspec-*/bin/secretspec 2>/dev/null | head -1 || true)"
fi
if [ -z "$SECRETSPEC" ]; then
  echo "secretspec is not on PATH." >&2
  exit 1
fi

cd "$ROOT"
exec "$SECRETSPEC" run -- "${ROOT}/.devenv/state/venv/bin/python" \
  src/signals_hardware/flows/hardware_discovery_flow.py \
  --datastore local run
