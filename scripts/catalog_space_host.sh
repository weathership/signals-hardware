#!/usr/bin/env bash
# Host-side body of the Airflow task hardware_catalog_space.
# The scheduler does not have this tree. The pod mounts it.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
export USER="${USER:-rch}"
if [ "$USER" = "root" ]; then export USER=rch; fi
export USERNAME="${USERNAME:-$USER}"
if [ "$USERNAME" = "root" ]; then export USERNAME=rch; fi
export LOGNAME="${LOGNAME:-$USER}"
export HOME=/home/rch
# The devenv profile has the JDK HermiT calls. The user profile does not.
export PATH="${ROOT}/.devenv/profile/bin:${HOME}/.nix-profile/bin:/home/rch/.nix-profile/bin:/nix/var/nix/profiles/default/bin:${PATH:-}"
export METAFLOW_DEFAULT_DATASTORE=local
export METAFLOW_DEFAULT_METADATA=local
export PYTHONPATH="${ROOT}/src${PYTHONPATH:+:${PYTHONPATH}}"
if ! command -v java >/dev/null 2>&1; then
  echo "java is not on PATH. HermiT needs the devenv JDK." >&2
  exit 1
fi

cd "$ROOT"
exec "${ROOT}/.devenv/state/venv/bin/python" \
  src/signals_hardware/flows/catalog_space_flow.py \
  --datastore local run
