#!/usr/bin/env bash
# Start the hardware engine with secretspec-injected CEREBRAS_API_KEY.
# The value is not in this file. The browser never sees it.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export PATH="/home/rch/.local/bin:${HOME:-/home/rch}/.nix-profile/bin:/nix/var/nix/profiles/default/bin:${PATH:-}"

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

if [ -f "${ROOT}/.env" ]; then
  PROVIDER="dotenv://${ROOT}/.env"
elif [ -f /home/rch/local/.env ]; then
  PROVIDER="dotenv:///home/rch/local/.env"
else
  echo "No dotenv file holds CEREBRAS_API_KEY." >&2
  exit 1
fi

cd "$ROOT"
exec "$SECRETSPEC" run --provider "$PROVIDER" --profile default -- \
  "${ROOT}/.devenv/state/venv/bin/python" -m signals_hardware.engine
