"""HTTP face for the optimizer. The phone bundle does not contain the catalog.

Cloudflare Containers run this module for UI sessions. The tinybox runs the
recon workflows that refresh the prototext. POST /estimate reads that
snapshot, so a session continues when the tinybox is down. A local process
is the same program: ``python -m signals_hardware.optimize_http``. The
spectrum of unused SKUs stays on this response for an agent. The public
worker strips that list before the browser sees it.
"""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from signals_hardware.catalog_space import estimate

HOST = "0.0.0.0"
PORT = 8080


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        if self.path.split("?", 1)[0] != "/health":
            self._send(404, {"available": False})
            return
        self._send(200, {"available": True})

    def do_POST(self) -> None:  # noqa: N802
        if self.path.split("?", 1)[0] != "/estimate":
            self._send(404, {"available": False})
            return
        length = int(self.headers.get("content-length") or "0")
        raw = self.rfile.read(length) if length else b"{}"
        try:
            request = json.loads(raw.decode() or "{}")
        except json.JSONDecodeError:
            self._send(400, {"available": False, "summary": "The estimate request is not JSON."})
            return
        if not isinstance(request, dict):
            self._send(400, {"available": False, "summary": "The estimate request is not an object."})
            return
        self._send(200, estimate(request))

    def log_message(self, fmt: str, *args) -> None:
        return

    def _send(self, status: int, body: dict) -> None:
        encoded = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("content-type", "application/json; charset=utf-8")
        self.send_header("content-length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)


def main() -> None:
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
