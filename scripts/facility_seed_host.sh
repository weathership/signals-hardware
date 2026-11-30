#!/usr/bin/env bash
# Host-side body of the ad hoc Airflow task hardware_facility_seed.
# The pod uses the host network, so Postgres on 127.0.0.1:5600 is this host.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
# Metaflow refuses the name root. The pod is uid 0, so name the operator.
export USER="${USER:-rch}"
if [ "$USER" = "root" ]; then export USER=rch; fi
export USERNAME="${USERNAME:-$USER}"
if [ "$USERNAME" = "root" ]; then export USERNAME=rch; fi
export LOGNAME="${LOGNAME:-$USER}"
export HOME="${HOME:-/home/rch}"
export PATH="${HOME}/.nix-profile/bin:/home/rch/.nix-profile/bin:/nix/var/nix/profiles/default/bin:${PATH:-}"
export HARDWARE_DATABASE_URL="${HARDWARE_DATABASE_URL:-postgresql://rch@127.0.0.1:5600/signals_hardware}"
export PYTHONPATH="${ROOT}/src${PYTHONPATH:+:${PYTHONPATH}}"

cd "$ROOT"
exec "${ROOT}/.devenv/state/venv/bin/python" \
  src/signals_hardware/flows/facility_seed_flow.py \
  --datastore local run
