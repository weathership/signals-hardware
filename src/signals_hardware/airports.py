"""Airports near a place.

Nominatim locates the place on OpenStreetMap. The airport list is the
OurAirports dataset, cached with the other GIS files. Coordinates are
the ones those sources publish. This module does not invent a runway
or a fix.
"""

from __future__ import annotations

import csv
import io
import json
import math
import os
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

_NOMINATIM = "https://nominatim.openstreetmap.org/search"
_AIRPORTS_URL = "https://davidmegginson.github.io/ourairports-data/airports.csv"
_AGENT = "signals-hardware/facilities (ODbL)"
_RADIUS_M = 80_000
_LIMIT = 5
_OPEN = {"small_airport", "medium_airport", "large_airport"}


class AirportLookupError(RuntimeError):
    """The place or the aerodromes could not be read."""


def _get(url: str, data: bytes | None = None) -> dict | list:
    request = Request(url, data=data, headers={"User-Agent": _AGENT})
    if data is not None:
        request.add_header("Content-Type", "application/x-www-form-urlencoded")
    with urlopen(request, timeout=25) as response:
        return json.loads(response.read().decode())


def geocode(place: str) -> tuple[float, float, str]:
    """Return latitude, longitude, and the display name."""
    query = urlencode({"q": place, "format": "jsonv2", "limit": "1"})
    rows = _get(f"{_NOMINATIM}?{query}")
    if not isinstance(rows, list) or not rows:
        raise AirportLookupError(f"No place matches {place}.")
    row = rows[0]
    return float(row["lat"]), float(row["lon"]), str(row.get("display_name") or place)


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 6_371_000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(a))


def _catalog_path() -> Path:
    override = (os.environ.get("HARDWARE_AIRPORTS_CSV") or "").strip()
    if override:
        return Path(override)
    cache = (os.environ.get("HARDWARE_GIS_CACHE") or "/raid/signals/zcfg/gis").strip()
    return Path(cache) / "airports" / "ourairports.csv"


def _catalog_text() -> str:
    path = _catalog_path()
    if not path.is_file():
        if "/home/" in str(path) or ".devenv" in str(path):
            raise AirportLookupError("The airport list is not on the GIS cache.")
        path.parent.mkdir(parents=True, exist_ok=True)
        request = Request(_AIRPORTS_URL, headers={"User-Agent": _AGENT})
        with urlopen(request, timeout=60) as response:
            path.write_bytes(response.read())
    return path.read_text()


def aerodromes(latitude: float, longitude: float, radius_m: int = _RADIUS_M) -> list[dict]:
    """Open airports within ``radius_m`` of the point, nearest first."""
    found: list[dict] = []
    for row in csv.DictReader(io.StringIO(_catalog_text())):
        kind = row.get("type") or ""
        icao = (row.get("icao_code") or "").strip().upper()
        scheduled = (row.get("scheduled_service") or "").strip().lower() == "yes"
        if kind not in _OPEN:
            continue
        if not (kind in {"medium_airport", "large_airport"} or scheduled or len(icao) == 4):
            continue
        if (row.get("iso_country") or "") not in {"", "US"}:
            continue
        name = (row.get("name") or "").strip()
        ident = icao or (row.get("ident") or "").strip().upper()
        try:
            point = (float(row["latitude_deg"]), float(row["longitude_deg"]))
        except (KeyError, TypeError, ValueError):
            continue
        if not (name or ident):
            continue
        meters = _haversine_m(latitude, longitude, point[0], point[1])
        if meters > radius_m:
            continue
        found.append(
            {
                "ident": ident,
                "name": name or ident,
                "municipality": (row.get("municipality") or "").strip(),
                "latitude": point[0],
                "longitude": point[1],
                "meters": round(meters),
            }
        )
    found.sort(key=lambda item: item["meters"])
    return found[:_LIMIT]


def nearby_airports(place: str) -> tuple[str, list[dict]]:
    """Geocode ``place`` and return its display name plus the nearest aerodromes."""
    latitude, longitude, label = geocode(place)
    return label, aerodromes(latitude, longitude)
