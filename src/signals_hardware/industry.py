"""Manufacturing sites that fall inside a facility's drive-time polygon.

The points are the HIFLD General Manufacturing Facilities layer as republished
by NETL. The browser never calls that service. A site is listed only when its
point is inside the Valhalla polygon for a selected facility.
"""

from __future__ import annotations

import json
import threading
from urllib.parse import urlencode
from urllib.request import Request, urlopen

MANUFACTURING = (
    "https://arcgis.netl.doe.gov/server/rest/services/Hosted/"
    "ManFacNAICS3133_Emissions/FeatureServer/0/query"
)
_FIELDS = "name,facility_address,county,naics_ni_code,naicsdescr,product,emp"
_cache: dict[tuple, list[dict]] = {}
_lock = threading.Lock()


def _ring_contains(x: float, y: float, ring: list) -> bool:
    inside = False
    if len(ring) < 3:
        return False
    previous = ring[-1]
    for current in ring:
        x1, y1 = previous[0], previous[1]
        x2, y2 = current[0], current[1]
        if ((y1 > y) != (y2 > y)) and (x < (x2 - x1) * (y - y1) / ((y2 - y1) or 1e-30) + x1):
            inside = not inside
        previous = current
    return inside


def contains(polygons: list, longitude: float, latitude: float) -> bool:
    """True when the point is inside one polygon and outside its holes."""
    for polygon in polygons:
        if not polygon:
            continue
        if _ring_contains(longitude, latitude, polygon[0]) and not any(
            _ring_contains(longitude, latitude, hole) for hole in polygon[1:]
        ):
            return True
    return False


def polygons_named(collection: dict, name: str) -> list:
    """Polygon coordinate rings from one facility's isochrone features."""
    polygons = []
    for feature in collection.get("features") or []:
        if (feature.get("properties") or {}).get("name") != name:
            continue
        geometry = feature.get("geometry") or {}
        kind = geometry.get("type")
        coordinates = geometry.get("coordinates") or []
        if kind == "Polygon":
            polygons.append(coordinates)
        elif kind == "MultiPolygon":
            polygons.extend(coordinates)
    return polygons


def _envelope(polygons: list) -> tuple[float, float, float, float]:
    longs = [point[0] for polygon in polygons for point in polygon[0]]
    lats = [point[1] for polygon in polygons for point in polygon[0]]
    return min(longs), min(lats), max(longs), max(lats)


def query_manufacturing(west: float, south: float, east: float, north: float) -> list[dict]:
    """HIFLD manufacturing points inside one longitude/latitude box."""
    points = []
    offset = 0
    while offset < 60000:
        body = urlencode(
            {
                "f": "json",
                "where": "1=1",
                "geometry": json.dumps({"xmin": west, "ymin": south, "xmax": east, "ymax": north}),
                "geometryType": "esriGeometryEnvelope",
                "inSR": "4326",
                "spatialRel": "esriSpatialRelIntersects",
                "outFields": _FIELDS,
                "returnGeometry": "true",
                "outSR": "4326",
                "resultRecordCount": "2000",
                "resultOffset": str(offset),
            }
        ).encode()
        request = Request(MANUFACTURING, data=body, headers={"User-Agent": "signals-hardware"})
        with urlopen(request, timeout=60) as response:
            payload = json.loads(response.read().decode())
        if payload.get("error"):
            raise OSError(str(payload["error"]))
        features = payload.get("features") or []
        for feature in features:
            geometry = feature.get("geometry") or {}
            longitude, latitude = geometry.get("x"), geometry.get("y")
            if longitude is None or latitude is None:
                continue
            attributes = feature.get("attributes") or {}
            employees = attributes.get("emp")
            points.append(
                {
                    "name": attributes.get("name") or "",
                    "address": attributes.get("facility_address") or "",
                    "county": attributes.get("county") or "",
                    "naics": attributes.get("naics_ni_code") or "",
                    "what": attributes.get("naicsdescr") or "",
                    "product": attributes.get("product") or "",
                    "employees": int(employees) if isinstance(employees, int) else None,
                    "longitude": float(longitude),
                    "latitude": float(latitude),
                }
            )
        if len(features) < 2000:
            break
        offset += 2000
    return points


def _widest(facility: dict) -> list[dict]:
    """Manufacturing points inside this facility's 120-minute ring."""
    from signals_hardware.gis_proxy import isochrone_collection

    status, body = isochrone_collection([facility], 120)
    if status != 200:
        raise OSError("drive time was not returned")
    polygons = polygons_named(json.loads(body.decode()), facility.get("name") or "")
    if not polygons:
        return []
    west, south, east, north = _envelope(polygons)
    return [
        point
        for point in query_manufacturing(west, south, east, north)
        if contains(polygons, point["longitude"], point["latitude"])
    ]


def candidates_for(facility: dict) -> list[dict]:
    """Cached points that the slider can reach for one facility."""
    key = (
        facility.get("name") or "",
        round(float(facility["latitude"]), 5),
        round(float(facility["longitude"]), 5),
    )
    with _lock:
        cached = _cache.get(key)
    if cached is not None:
        return cached
    loaded = _widest(facility)
    with _lock:
        _cache[key] = loaded
    return loaded


def clear_candidates() -> None:
    with _lock:
        _cache.clear()


def cards_inside(facilities: list[dict], minutes: int) -> tuple[int, bytes]:
    """Sites inside the selected facilities' drive-time polygons."""
    from signals_hardware.gis_proxy import isochrone_collection

    if not facilities:
        return 200, json.dumps({"minutes": minutes, "sites": []}).encode()
    status, body = isochrone_collection(facilities, minutes)
    if status != 200:
        return status, body
    collection = json.loads(body.decode())
    found: dict[tuple, dict] = {}
    order: list[tuple] = []
    try:
        for facility in facilities:
            name = facility.get("name") or ""
            polygons = polygons_named(collection, name)
            if not polygons:
                continue
            for point in candidates_for(facility):
                if not contains(polygons, point["longitude"], point["latitude"]):
                    continue
                key = (point["name"], point["address"])
                row = found.get(key)
                if row is None:
                    row = {
                        "name": point["name"],
                        "address": point["address"],
                        "county": point["county"],
                        "naics": point["naics"],
                        "what": point["what"],
                        "product": point["product"],
                        "employees": point["employees"],
                        "within": [],
                    }
                    found[key] = row
                    order.append(key)
                if name and name not in row["within"]:
                    row["within"].append(name)
    except OSError:
        return 502, b"upstream unavailable\n"
    sites = [found[key] for key in order]
    sites.sort(key=lambda row: (-(row["employees"] or 0), row["name"]))
    return 200, json.dumps({"minutes": minutes, "sites": sites}).encode()
