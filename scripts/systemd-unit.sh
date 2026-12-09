#!/usr/bin/env bash
# Helpers for signals-hardware.service. Only this checkout.
# Never binds signals Postgres :5455 or RustFS :9010.
: "${ROOT:?systemd-unit.sh: ROOT must be set}"

GRPC_PORT="${SIGNALS_ENGINE_PORT:-50951}"
UI_PORT="${HARDWARE_HTTP_PORT:-9891}"

info() { echo "signals-hardware.service: $*"; }

export_unit_runtime() {
  if [[ -d "/run/user/$(id -u)" ]]; then
    export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
  fi
}

_devenv_lc() {
  export_unit_runtime
  /bin/bash -lc "cd \"$ROOT\" && export PATH=\"/usr/local/bin:\$PATH\" && \
    export NIXPKGS_ALLOW_INSECURE=\"\${NIXPKGS_ALLOW_INSECURE:-1}\" && \
    export XDG_RUNTIME_DIR=\"${XDG_RUNTIME_DIR:-}\" && \
    $*"
}

lattice_up() { _devenv_lc "devenv up -d"; }
lattice_down() { _devenv_lc "devenv processes down || true" || true; }

listener_count() {
  local n=0 port
  for port in "$GRPC_PORT" "$UI_PORT" 8002 8600 3700; do
    n=$((n + $(ss -ltn 2>/dev/null | grep -cE ":${port}\\s" || true)))
  done
  echo "$n"
}

status_ok() {
  _devenv_lc "grpcurl -plaintext -max-time 2 127.0.0.1:${GRPC_PORT} zndx.engine.v1.Engine/Status" >/dev/null 2>&1
}

ui_ok() {
  curl -sf --max-time 2 "http://127.0.0.1:${UI_PORT}/health" >/dev/null 2>&1
}
