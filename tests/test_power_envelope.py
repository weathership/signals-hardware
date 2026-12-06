"""Published watts, cores, and drive sizes flow into a user's power envelope."""

from signals_hardware.catalog.discover import _from_record
from signals_hardware.catalog.power_envelope import parse_envelope, publish_document, user_power
from signals_hardware.store import MemoryStore
from signals_hardware.catalog.discover import store_manifest


def test_publish_sends_the_envelope_catalog_not_a_lab_address(monkeypatch) -> None:
    seen = {}

    def request(method, url, token, data, content_type):
        seen.setdefault("calls", []).append((method, url, data))
        if url.endswith("/accounts"):
            return {"result": [{"id": "acct"}]}
        if url.endswith("/storage/kv/namespaces") and method == "GET":
            return {"result": [{"id": "ns", "title": "ZCFG_PROFILES"}]}
        if "/dns_records" in url and method == "GET":
            return {"result": [{"name": "zcfg.zndx.org"}]}
        if url.endswith("/zones?name=zndx.org"):
            return {"result": [{"id": "zone"}]}
        return {"success": True}

    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "test-token")
    from signals_hardware.catalog.power_envelope import publish_envelopes

    publish_envelopes(request=request)
    put = [call for call in seen["calls"] if call[0] == "PUT"]
    body = put[0][2].decode()
    assert "power-envelopes" in body
    assert "CX4220LPs-S24-X9" in body
    assert "192.168." not in body
    assert "100.96." not in body


def test_a_page_contributes_only_numbers_it_prints() -> None:
    found = parse_envelope("CX4220 4U 24 bays 1200 W. Optional 7.68 TB NVMe. Xeon 12C.")
    assert found["supply_w"] == 1200
    assert found["bays"] == 24
    assert found["drives_tb"] == [7.68]
    assert found["cores"] == [12]
    assert "price" not in found


def test_discovery_keeps_the_envelope_for_inventory() -> None:
    line = _from_record(
        "colfax",
        {
            "url": "https://www.colfax-intl.com/servers/CX4220LPs-S24-X9",
            "markdown": "24 bays and 1200 W",
            "metadata": {"title": "CX4220LPs-S24-X9", "url": "https://www.colfax-intl.com/servers/CX4220LPs-S24-X9"},
        },
    )
    assert line["envelope"]["supply_w"] == 1200
    store = MemoryStore()
    store_manifest(store, {"lines": [{**line, "hidden": True, "assigned": False}]})
    saved = store.inventory_stock()[line["entity_id"]]
    assert saved["envelope"]["bays"] == 24
    published = publish_document([line])
    row = next(item for item in published["options"] if item["sku"] == "CX4220LPs-S24-X9")
    assert 7.68 not in row["drives_tb"]
    assert row["bays"] == 24


def test_a_denser_drive_or_a_named_tdp_changes_the_user_envelope() -> None:
    document = publish_document([{"sku": "CX4220LPs-S24-X9", "envelope": {"drives_tb": [4], "cores": [24]}}])
    base = {"racks": 3, "material": "pb", "millions": 1, "drive_tb": 16, "cores": 12}
    thick = user_power(base, document)
    thin = user_power({**base, "drive_tb": 4}, document)
    unnamed = user_power({**base, "cores": 24}, document)
    assert thin["watts"] > thick["watts"]
    assert unnamed["watts"] < thick["watts"]
    cpu = next(row for row in unnamed["graph"] if row["label"] == "CPU")
    assert cpu["published"] is False
