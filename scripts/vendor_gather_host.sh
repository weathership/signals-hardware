#!/usr/bin/env bash
# Host-side body of the Airflow KubernetesPodOperator.
# The pod mounts this tree and the host network. secretspec injects
# MASSEDCOMPUTE_READ_ONLY from the project env. The value is not in this file.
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
# The ground step names each system through the local grok harness.
export PATH="${ROOT}/.devenv/profile/bin:/home/rch/.local/bin:${HOME}/.nix-profile/bin:/home/rch/.nix-profile/bin:/nix/var/nix/profiles/default/bin:${PATH:-}"
if [ -x /home/rch/.local/bin/grok ]; then
  export HARDWARE_GROK_BIN=/home/rch/.local/bin/grok
fi
export METAFLOW_DEFAULT_DATASTORE=local
export METAFLOW_DEFAULT_METADATA=local
export PYTHONPATH="${ROOT}/src${PYTHONPATH:+:${PYTHONPATH}}"

# The user profile does not link secretspec. 0.8 cannot take a dotenv URI.
SECRETSPEC="$(
  for candidate in /nix/store/*-secretspec-*/bin/secretspec; do
    [ -x "$candidate" ] || continue
    ver="$("$candidate" --version 2>/dev/null | awk '{print $2}')"
    [ -n "$ver" ] || continue
    printf '%s %s\n' "$ver" "$candidate"
  done | sort -V | awk 'END { print $2 }'
)"
if [ -z "$SECRETSPEC" ]; then
  echo "secretspec is not installed." >&2
  exit 1
fi
SECRETSPEC_VERSION="$("$SECRETSPEC" --version | awk '{print $2}')"
oldest="$(printf '%s\n%s\n' "0.17.0" "$SECRETSPEC_VERSION" | sort -V | head -1)"
if [ "$oldest" != "0.17.0" ]; then
  echo "secretspec ${SECRETSPEC_VERSION} cannot load a dotenv URI. Need 0.17 or newer." >&2
  exit 1
fi
export PATH="$(dirname "$SECRETSPEC"):${PATH}"
if ! command -v java >/dev/null 2>&1; then
  echo "java is not on PATH. HermiT needs the devenv JDK." >&2
  exit 1
fi

# A pod has no secretspec global config. The dotenv file is the provider.
if [ -f "${ROOT}/.env" ]; then
  PROVIDER="dotenv://${ROOT}/.env"
elif [ -f /home/rch/local/.env ]; then
  PROVIDER="dotenv:///home/rch/local/.env"
else
  echo "No dotenv file holds the vendor gather secrets." >&2
  exit 1
fi

cd "$ROOT"
# uv --no-project installs only metaflow and cannot import this package.
exec secretspec run --provider "$PROVIDER" --profile default -- \
  "${ROOT}/.devenv/state/venv/bin/python" \
  src/signals_hardware/flows/vendor_gather_flow.py \
  --datastore local run
