#!/usr/bin/env bash
# Host-side body of the Airflow KubernetesPodOperator.
# The pod mounts this tree and the host network. secretspec injects
# MASSEDCOMPUTE_READ_ONLY from the project env. The value is not in this file.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
export PATH="${HOME:-}/.nix-profile/bin:/nix/var/nix/profiles/default/bin:${PATH:-}"

if ! command -v secretspec >/dev/null 2>&1; then
  echo "secretspec is not on PATH. Run the flow under the Signals devenv." >&2
  exit 1
fi
if ! command -v uv >/dev/null 2>&1; then
  echo "uv is not on PATH." >&2
  exit 1
fi

cd "$ROOT"
exec secretspec run -- uv run --no-project --with metaflow==2.19.0 \
  python src/signals_hardware/flows/massed_inventory_flow.py \
  --datastore local run
