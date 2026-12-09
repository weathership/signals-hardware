"""Same-origin door to GeoServer and Martin.

The browser on the admin page must not call 127.0.0.1. WMS and facility
tiles are fetched here and passed through from the local processes.
"""

from __future__ import annotations

import re
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs
from urllib.request import Request, urlopen

GEOSERVER_WMS = "http://127.0.0.1:8600/geoserver/ows"
MARTIN = "http://127.0.0.1:3700"
_TILE = re.compile(r"^/gis/tiles/([a-z0-9_]+)/(\d+)/(\d+)/(\d+)$")
_SOURCES = {"facilities", "world", "focus"}
_WMS_REQUESTS = {"getmap", "getcapabilities"}


def wms_query(query: str) -> str | None:
    """A WMS query string, or None when it is not a map request."""
    if not query or any(char in query for char in "\r\n") or "://" in query:
        return None
    fields = parse_qs(query, keep_blank_values=True)
    request = (fields.get("request") or fields.get("REQUEST") or [""])[0].strip().lower()
    service = (fields.get("service") or fields.get("SERVICE") or ["wms"])[0].strip().lower()
    if request not in _WMS_REQUESTS or service != "wms":
        return None
    return query


def tile_path(path: str) -> str | None:
    """Martin tile URL, or None when the source or indexes are not a tile."""
    match = _TILE.match(path)
    if match is None:
        return None
    source, z_text, x_text, y_text = match.groups()
    if source not in _SOURCES:
        return None
    z, x, y = int(z_text), int(x_text), int(y_text)
    if z > 22 or x >= 2**z or y >= 2**z:
        return None
    return f"{MARTIN}/{source}/{z}/{x}/{y}"


def tile_response(status: int, media: str, body: bytes) -> tuple[int, str, bytes]:
    """Martin uses 204 for a tile with no features. That is an empty tile."""
    if status == 204:
        return 200, "application/x-protobuf", b""
    return status, media or "application/octet-stream", body


def read_upstream(url: str, timeout: float = 20.0) -> tuple[int, str, bytes]:
    """GET one local GIS URL. The status, media type, and body come back as-is."""
    request = Request(url, headers={"User-Agent": "signals-hardware"})
    try:
        with urlopen(request, timeout=timeout) as response:
            media = response.headers.get("Content-Type", "application/octet-stream")
            return response.status, media.split(";", 1)[0].strip(), response.read()
    except HTTPError as exc:
        media = "application/octet-stream"
        if exc.headers is not None:
            media = exc.headers.get("Content-Type", media)
        body = exc.read() if exc.fp is not None else b""
        return exc.code, media.split(";", 1)[0].strip(), body
    except URLError:
        return 502, "text/plain", b"upstream unavailable\n"
