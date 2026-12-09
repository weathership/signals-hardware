"""The root map draws GeoServer and the facility tiles above the cards."""

from urllib.error import HTTPError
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
