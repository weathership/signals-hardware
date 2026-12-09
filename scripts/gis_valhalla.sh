#!/usr/bin/env bash
# Valhalla when the graph exists. Otherwise hold :8002 and say the graph is absent.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
STATE="${HARDWARE_VALHALLA_STATE:-$ROOT/.devenv/state/valhalla}"
PORT="${HARDWARE_VALHALLA_PORT:-8002}"
CONFIG="$STATE/valhalla.json"
mkdir -p "$STATE"
if [[ -f "$CONFIG" ]]; then
  # The nix valhalla build links libsodium without an RPATH. Use the copy
  # that is already in this binary's closure.
  sodium="$(nix-store -qR "$(command -v valhalla_service)" | awk '/-libsodium-/{print; exit}')"
  if [[ -n "$sodium" && -d "$sodium/lib" ]]; then
    export LD_LIBRARY_PATH="$sodium/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
  fi
  exec valhalla_service "$CONFIG" 1
fi
exec python3 - "$PORT" <<'PY'
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

port = int(sys.argv[1])

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps({"status": "graph-not-built"}).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        return

ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
PY
