"""Landing mosaic and editable card types."""

from urllib.error import HTTPError
from urllib.request import Request, urlopen

from signals_hardware.app import serve
from signals_hardware.catalog.cards import mosaic, seed_types
from signals_hardware.catalog.configurations import authored
from signals_hardware.catalog.vendors import roster
from signals_hardware.config_api import ConfigApi
from signals_hardware.store import MemoryStore


def test_a_disabled_type_drops_its_cards() -> None:
    types = seed_types()
    for row in types:
        if row["id"] == "vendor-request":
            row["enabled"] = False
    vendors = roster()
    cards = mosaic(types, vendors=vendors, configurations=authored(), facilities=[{"name": "Elko", "latitude": 40.8, "longitude": -115.8, "messages": 0}])
    assert any(card["type"] == "deployment" and card["title"] == "Elko" for card in cards)
    assert any(card["type"] == "platform" for card in cards)
    assert all(card["type"] != "vendor-request" for card in cards)
    assert any(row["id"] == "liqid" and row["covered"] for row in vendors)


def test_settings_can_rename_and_add_a_card_type() -> None:
    api = ConfigApi(MemoryStore())
    saved = api.save_card_types(
        {
            "types": [
                {"id": "platform", "label": "Peer events", "detail": "Workflows.", "enabled": True},
                {"id": "inventory", "label": "Inventory", "detail": "", "enabled": False},
                {"id": "deployment", "label": "Deployment", "detail": "", "enabled": True},
                {"id": "vendor-request", "label": "Vendor request", "detail": "", "enabled": True},
            ],
            "new_label": "Maintenance",
        }
    )["types"]
    labels = {row["id"]: row for row in saved}
    assert labels["platform"]["label"] == "Peer events"
    assert labels["inventory"]["enabled"] is False
    assert labels["maintenance"]["label"] == "Maintenance"


def test_the_landing_is_a_mosaic_and_settings_edits_types(monkeypatch) -> None:
    store = MemoryStore()
    api = ConfigApi(store)

    class Client:
        def list_card_types(self):
            return api.card_types()["types"]

        def save_card_types(self, payload):
            return api.save_card_types(payload)["types"]

        def list_facilities(self):
            return [{"name": "Elko", "latitude": 40.825, "longitude": -115.7913, "messages": 0}]

        def list_inventory(self):
            return {"verified_at": "2026-11-30T00:00:00Z", "lines": [{"vendor": "icc", "sku": "S1206-01"}]}

        def list_profiles(self):
            return []

    monkeypatch.setattr("signals_hardware.app._client", lambda: Client())
    httpd = serve("127.0.0.1", 0)
    port = httpd.server_address[1]
    try:
        with urlopen(f"http://127.0.0.1:{port}/", timeout=2) as response:
            home = response.read().decode()
        assert "keep-mosaic" in home
        assert "Elko" in home
        assert "hardware_discovery" in home
        assert "hardware_vendor_gather" in home
        assert "127.0.0.1" not in home
        with urlopen(f"http://127.0.0.1:{port}/settings", timeout=2) as response:
            settings = response.read().decode()
        assert "Card types" in settings
        assert "Vendor request" in settings
        body = "id=platform&label=Peer+events&detail=Workflows.&enabled=platform&id=inventory&label=Inventory&detail=&id=deployment&label=Deployment&detail=&enabled=deployment&id=vendor-request&label=Vendor+request&detail=".encode()
        request = Request(f"http://127.0.0.1:{port}/settings", data=body, method="POST")
        with urlopen(request, timeout=2) as response:
            saved = response.read().decode()
        assert "Saved card types." in saved
        assert "Peer events" in saved
        with urlopen(f"http://127.0.0.1:{port}/", timeout=2) as response:
            again = response.read().decode()
        assert "hardware_vendor_gather" in again
        assert "Elko" in again
        assert "Liqid" not in again
        assert "1 listing" not in again
        try:
            urlopen(f"http://127.0.0.1:{port}/?x=1", timeout=2)
            raise AssertionError("query string was accepted")
        except HTTPError as exc:
            assert exc.code == 404
    finally:
        httpd.shutdown()
