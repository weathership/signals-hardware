"""Hardware configuration page.

The process binds every interface. A peer on the local network opens it
directly. A Cloudflare WARP client opens it when the tunnel routes the
address the engine advertises.
"""

from __future__ import annotations

import logging
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from html import escape
from urllib.parse import urlparse

import signals_engine

from signals_hardware import __version__
from signals_hardware.advertise import choose_advertise_host

log = logging.getLogger("signals_hardware.app")

HTTP_PORT = 9891


def http_bind() -> str:
    return (os.environ.get("HARDWARE_BIND") or "0.0.0.0").strip() or "0.0.0.0"


def http_port() -> int:
    raw = (os.environ.get("HARDWARE_HTTP_PORT") or str(HTTP_PORT)).strip()
    return int(raw or str(HTTP_PORT))


def engine_target() -> str:
    from signals_hardware.engine import engine_port

    host = choose_advertise_host()
    if not host:
        return ""
    return f"{host}:{engine_port()}"


def page() -> bytes:
    target = engine_target() or "unset"
    body = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Signals hardware</title>
</head>
<body>
  <h1>Signals hardware</h1>
  <p>Configuration peer <code>signals-hardware</code> {escape(__version__)}.</p>
  <p>Lattice target <code>{escape(target)}</code>.</p>
  <p>Protocol <code>{escape(signals_engine.PROTOCOL_SHA)}</code>.</p>
  <p>This page is served on <code>{escape(http_bind())}:{http_port()}</code>.</p>
</body>
</html>
"""
    return body.encode()


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802 — stdlib name
        path = urlparse(self.path).path
        if path == "/health":
            self._send(200, "text/plain; charset=utf-8", b"ok\n")
            return
        if path in {"/", "/index.html"}:
            self._send(200, "text/html; charset=utf-8", page())
            return
        self._send(404, "text/plain; charset=utf-8", b"not found\n")

    def _send(self, status: int, content_type: str, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt: str, *args: object) -> None:
        log.info("%s - %s", self.address_string(), fmt % args)


def serve(host: str, port: int) -> ThreadingHTTPServer:
    """Bind and serve in a daemon thread. ``port`` 0 selects a free port."""
    httpd = ThreadingHTTPServer((host, port), Handler)
    thread = threading.Thread(target=httpd.serve_forever, name="hardware-http", daemon=True)
    thread.start()
    return httpd


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    host = http_bind()
    port = http_port()
    httpd = ThreadingHTTPServer((host, port), Handler)
    log.info("hardware configuration http://%s:%s", host, httpd.server_address[1])
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        httpd.shutdown()


if __name__ == "__main__":
    main()
