"""The root map draws GeoServer and the facility tiles above the cards."""

import json
from io import BytesIO
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

from signals_hardware.app import serve


class Client:
    def list_card_types(self):
        return []

    def list_facilities(self):
        return [{"name": "Elko", "latitude": 40.825, "longitude": -115.7913, "messages": 0}]

    def list_inventory(self):
        return {"verified_at": "", "lines": []}

    def list_profiles(self):
        return []


def _home(monkeypatch) -> str:
    monkeypatch.setattr("signals_hardware.app._client", lambda: Client())
    httpd = serve("127.0.0.1", 0)
    port = httpd.server_address[1]
    try:
        with urlopen(f"http://127.0.0.1:{port}/", timeout=2) as response:
            return response.read().decode()
    finally:
        httpd.shutdown()


def test_the_map_sits_above_the_mosaic(monkeypatch) -> None:
    home = _home(monkeypatch)
    assert home.find('id="admin-map"') < home.find('class="keep-mosaic"')
    assert "/ol.js" in home
    assert "/ol.css" in home
    assert "/gis/tiles/world/{z}/{x}/{y}" in home
    assert "/gis/tiles/focus/{z}/{x}/{y}" in home
    assert "/gis/tiles/facilities/{z}/{x}/{y}" in home
    assert "Opening the map." not in home
    assert "Fiord tiles are drawing." not in home
    assert "did not load" not in home
    assert "#45516E" in home
    assert "maxZoom: 6" in home
    assert home.find('id="mode-toggle"') < home.find('href="/settings"')
    assert 'class="icon-sun"' in home
    assert 'class="icon-moon"' in home
    assert "M116,36V20" in home
    assert "127.0.0.1" not in home
    assert "Elko" in home
    assert 'data-kumo-component="Slider"' in home
    assert "Drive time" in home
    assert 'id="minutes"' in home
    assert 'min="15"' in home
    assert 'max="120"' in home
    assert 'step="15"' in home
    assert 'value="30"' in home
    assert 'action="/gis/isochrones"' in home
    assert "8002" not in home
    assert home.find('id="admin-map"') < home.find('id="facility-reach"')
    assert home.find('id="facility-reach"') < home.find('id="industry-cards"')
    assert home.find('id="industry-cards"') < home.find('class="keep-mosaic"')
    assert "Industrial sites" in home
    assert 'name="facility"' in home
    assert 'value="Elko"' in home
    assert 'role="switch"' in home
    assert "arcgis.netl" not in home


def test_a_new_facility_mark_follows_the_zoom(monkeypatch) -> None:
    home = _home(monkeypatch)
    assert "var facilityMark" in home
    assert home.count("style: facilityMark") == 2
    assert "updateWhileAnimating: true" in home
    assert "updateWhileInteracting: true" in home
    assert home.find("source: reach") < home.find("source: added")
    assert "layer !== addedLayer" in home
    assert "hardwareArchiveFacility" in home


def test_facility_tiles_skip_archived_rows() -> None:
    script = open("scripts/gis_martin.sh").read()
    assert "filter: is_live = true" in script
    assert "cache: disable" in script
    assert "--config" in script
    assert "password" not in script


def test_wms_and_facility_tiles_are_proxied(monkeypatch) -> None:
    seen: list[str] = []

    def fake(url: str, timeout: float = 20.0):
        del timeout
        seen.append(url)
        if "GetMap" in url:
            return 200, "image/png", b"\x89PNG-map"
        return 200, "application/vnd.mapbox-vector-tile", b"mvt-tile"

    monkeypatch.setattr("signals_hardware.gis_proxy.read_upstream", fake)
    monkeypatch.setattr("signals_hardware.app._client", lambda: Client())
    httpd = serve("127.0.0.1", 0)
    port = httpd.server_address[1]
    base = f"http://127.0.0.1:{port}"
    try:
        with urlopen(
            f"{base}/gis/wms?service=WMS&request=GetMap&layers=ne:countries&version=1.1.1",
            timeout=2,
        ) as response:
            assert response.status == 200
            assert response.headers.get("Content-Type") == "image/png"
            assert response.read() == b"\x89PNG-map"
        with urlopen(f"{base}/gis/tiles/facilities/4/3/6", timeout=2) as response:
            assert response.read() == b"mvt-tile"
            assert response.headers.get("Cache-Control") == "no-store"
        with urlopen(f"{base}/gis/tiles/facilities/4/3/6?v=2", timeout=2) as response:
            assert response.status == 200
            assert response.read() == b"mvt-tile"
        for blocked in (
            f"{base}/gis/wms",
            f"{base}/gis/wms?service=WMS&request=GetFeatureInfo",
            f"{base}/gis/tiles/other/1/0/0",
            f"{base}/gis/tiles/facilities/40/1/1",
            f"{base}/gis/tiles/facilities/4/3/6?debug=1",
            f"{base}/?x=1",
        ):
            try:
                urlopen(blocked, timeout=2)
            except HTTPError as exc:
                assert exc.code == 404
            else:
                raise AssertionError(blocked)
    finally:
        httpd.shutdown()
    assert seen[0].startswith("http://127.0.0.1:8600/geoserver/ows?")
    assert seen[1] == "http://127.0.0.1:3700/facilities/4/3/6"


def test_an_empty_world_tile_is_a_success(monkeypatch) -> None:
    def fake(url: str, timeout: float = 20.0):
        del url, timeout
        return 204, "application/octet-stream", b""

    monkeypatch.setattr("signals_hardware.gis_proxy.read_upstream", fake)
    monkeypatch.setattr("signals_hardware.app._client", lambda: Client())
    httpd = serve("127.0.0.1", 0)
    port = httpd.server_address[1]
    try:
        with urlopen(f"http://127.0.0.1:{port}/gis/tiles/world/5/4/13", timeout=2) as response:
            assert response.status == 200
            assert response.read() == b""
    finally:
        httpd.shutdown()


def _ring(name: str) -> dict:
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]},
                "properties": {"contour": 30, "name": "from-valhalla"},
            }
        ],
    }


class _Valhalla:
    def __init__(self, payload: dict):
        self.payload = payload

    def read(self) -> bytes:
        return json.dumps(self.payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *args) -> bool:
        return False


class ReachClient(Client):
    def list_facilities(self):
        return [
            {"name": "Elko", "latitude": 40.825, "longitude": -115.7913, "messages": 0},
            {"name": "Unreached", "latitude": 0.0, "longitude": 0.0, "messages": 0},
            {"name": "Unplaced", "messages": 0},
        ]


def test_one_drive_time_is_drawn_around_every_facility(monkeypatch) -> None:
    asked: list[dict] = []

    def fake(request, timeout=8):
        del timeout
        body = json.loads(request.data.decode())
        asked.append(body)
        latitude = body["locations"][0]["lat"]
        if latitude == 0:
            raise HTTPError(request.full_url, 400, "no edge", None, BytesIO(b"{}"))
        assert body["costing"] == "auto"
        assert body["polygons"] is True
        assert body["contours"] == [{"time": body["contours"][0]["time"]}]
        assert body["contours"][0]["time"] in (30, 75)
        assert request.full_url == "http://127.0.0.1:8002/isochrone"
        return _Valhalla(_ring("Elko"))

    monkeypatch.setattr("signals_hardware.gis_proxy.urlopen", fake)
    monkeypatch.setattr("signals_hardware.app._client", lambda: ReachClient())
    httpd = serve("127.0.0.1", 0)
    port = httpd.server_address[1]
    try:
        with urlopen(
            f"http://127.0.0.1:{port}/gis/isochrones",
            data=b"minutes=30",
            timeout=2,
        ) as response:
            assert response.status == 200
            assert response.headers.get("Content-Type") == "application/geo+json"
            body = json.loads(response.read().decode())
        with urlopen(
            f"http://127.0.0.1:{port}/gis/isochrones",
            data=b"minutes=75",
            timeout=2,
        ) as response:
            assert response.status == 200
            farther = json.loads(response.read().decode())
    finally:
        httpd.shutdown()
    assert [item["locations"][0]["lat"] for item in asked] == [40.825, 0.0, 40.825, 0.0]
    assert [item["contours"][0]["time"] for item in asked] == [30, 30, 75, 75]
    assert farther["features"][0]["properties"]["minutes"] == 75
    assert body["type"] == "FeatureCollection"
    assert len(body["features"]) == 1
    assert body["features"][0]["properties"]["name"] == "Elko"
    assert body["features"][0]["properties"]["minutes"] == 30


def test_a_down_router_is_not_an_empty_drive_time(monkeypatch) -> None:
    def fake(request, timeout=60):
        del request, timeout
        raise URLError("graph is not serving")

    monkeypatch.setattr("signals_hardware.gis_proxy.urlopen", fake)
    monkeypatch.setattr("signals_hardware.app._client", lambda: Client())
    httpd = serve("127.0.0.1", 0)
    port = httpd.server_address[1]
    try:
        try:
            urlopen(f"http://127.0.0.1:{port}/gis/isochrones", data=b"minutes=30", timeout=2)
        except HTTPError as exc:
            assert exc.code == 502
            assert exc.read() == b"upstream unavailable\n"
        else:
            raise AssertionError("empty collection was treated as a drive time")
    finally:
        httpd.shutdown()


def test_a_facility_toggle_limits_the_drive_time(monkeypatch) -> None:
    asked: list[float] = []

    def fake(request, timeout=60):
        body = json.loads(request.data.decode())
        asked.append(body["locations"][0]["lat"])
        return _Valhalla(_ring("Elko"))

    monkeypatch.setattr("signals_hardware.gis_proxy.urlopen", fake)
    monkeypatch.setattr("signals_hardware.app._client", lambda: ReachClient())
    httpd = serve("127.0.0.1", 0)
    port = httpd.server_address[1]
    try:
        with urlopen(
            f"http://127.0.0.1:{port}/gis/isochrones",
            data=b"minutes=30&facility=Elko",
            timeout=2,
        ) as response:
            body = json.loads(response.read().decode())
        with urlopen(
            f"http://127.0.0.1:{port}/gis/isochrones",
            data=b"minutes=30&facility=",
            timeout=2,
        ) as response:
            empty = json.loads(response.read().decode())
    finally:
        httpd.shutdown()
    assert asked == [40.825]
    assert body["features"][0]["properties"]["name"] == "Elko"
    assert empty["features"] == []


def test_industrial_cards_follow_the_selected_facilities(monkeypatch) -> None:
    def fake(facilities, minutes):
        assert [row["name"] for row in facilities] == ["Elko"]
        assert minutes == 30
        return 200, json.dumps(
            {"minutes": 30, "sites": [{"name": "P&H MinePro", "within": ["Elko"]}]}
        ).encode()

    monkeypatch.setattr("signals_hardware.industry.cards_inside", fake)
    monkeypatch.setattr("signals_hardware.app._client", lambda: ReachClient())
    httpd = serve("127.0.0.1", 0)
    port = httpd.server_address[1]
    try:
        with urlopen(
            f"http://127.0.0.1:{port}/gis/industry",
            data=b"minutes=30&facility=Elko",
            timeout=2,
        ) as response:
            assert response.headers.get("Content-Type") == "application/json"
            body = json.loads(response.read().decode())
    finally:
        httpd.shutdown()
    assert body["sites"][0]["name"] == "P&H MinePro"
    assert body["sites"][0]["within"] == ["Elko"]


def test_a_drive_time_off_the_slider_is_not_a_radius(monkeypatch) -> None:
    def fake(request, timeout=8):
        del request, timeout
        raise AssertionError("Valhalla was called")

    monkeypatch.setattr("signals_hardware.gis_proxy.urlopen", fake)
    monkeypatch.setattr("signals_hardware.app._client", lambda: Client())
    httpd = serve("127.0.0.1", 0)
    port = httpd.server_address[1]
    try:
        for raw in (b"minutes=10", b"minutes=12", b"minutes=121", b"minutes=abc"):
            try:
                urlopen(f"http://127.0.0.1:{port}/gis/isochrones", data=raw, timeout=2)
            except HTTPError as exc:
                assert exc.code == 404, raw
            else:
                raise AssertionError(raw)
    finally:
        httpd.shutdown()


def test_openlayers_is_served(monkeypatch) -> None:
    monkeypatch.setattr("signals_hardware.app._client", lambda: Client())
    httpd = serve("127.0.0.1", 0)
    port = httpd.server_address[1]
    try:
        with urlopen(f"http://127.0.0.1:{port}/ol.js", timeout=2) as response:
            body = response.read(12)
        assert body.startswith(b"var ol=")
        with urlopen(f"http://127.0.0.1:{port}/ol.css", timeout=2) as response:
            assert response.status == 200
            assert b".ol-scale-line" in response.read()
    finally:
        httpd.shutdown()
