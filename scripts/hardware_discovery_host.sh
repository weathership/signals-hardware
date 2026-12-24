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
# Metaflow refuses the name root, and its config lives under this home.
export HOME=/home/rch
# The devenv profile has the JDK HermiT calls when the survey refreshes the inventory.
export PATH="${ROOT}/.devenv/profile/bin:/home/rch/.local/bin:/home/rch/.grok/bin:${HOME}/.nix-profile/bin:/home/rch/.nix-profile/bin:/nix/var/nix/profiles/default/bin:${PATH:-}"
# ACP reads unexpected crawl records. The binary is static and lives on this home mount.
if [ -x /home/rch/.local/bin/grok ]; then
  export HARDWARE_GROK_BIN=/home/rch/.local/bin/grok
fi
export HARDWARE_DATABASE_URL="${HARDWARE_DATABASE_URL:-postgresql://rch@127.0.0.1:5600/signals_hardware}"
export METAFLOW_DEFAULT_DATASTORE=local
export METAFLOW_DEFAULT_METADATA=local
export PYTHONPATH="${ROOT}/src${PYTHONPATH:+:${PYTHONPATH}}"

# `ls | head -1` can select secretspec 0.8, which cannot take a dotenv URI.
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

# The project .env is optional. The lab file is what actually holds the token.
if [ -f "${ROOT}/.env" ]; then
  PROVIDER="dotenv://${ROOT}/.env"
elif [ -f /home/rch/local/.env ]; then
  PROVIDER="dotenv:///home/rch/local/.env"
else
  echo "No dotenv file holds CLOUDFLARE_BROWSER_USE." >&2
  exit 1
fi

cd "$ROOT"
exec "$SECRETSPEC" run --provider "$PROVIDER" --profile default -- "${ROOT}/.devenv/state/venv/bin/python" \
  src/signals_hardware/flows/hardware_discovery_flow.py \
  --datastore local run
