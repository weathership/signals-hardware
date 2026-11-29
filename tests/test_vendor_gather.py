import json
from pathlib import Path

from signals_hardware.catalog.lattice_bill import children, parents, three_rack_inference
from signals_hardware.catalog.massed_inventory import read_inventory
from signals_hardware.catalog.vendor_gather import (
    gather,
    icc_product_urls,
    massed_lines,
    parse_colfax_product,
    parse_icc_product,
)

FIXTURES = Path("tests/fixtures")


def _named(rows: list[dict], name: str) -> dict:
    return next(row for row in rows if row["aliases"]["name"] == name)


def test_colfax_page_is_a_lattice_bill() -> None:
    html = (FIXTURES / "colfax_cx22865_fragment.html").read_text()
    rows = parse_colfax_product(html, "https://www.colfax-intl.com/Servers/CX22865g-X6.aspx", "CX22865g-X6", "2026-11-29T00:00:00+00:00")
    parent = next(row for row in rows if row["ontology"]["specificType"] == "CX22865g-X6")
    assert parent["ontology"]["template"] == "TEMPLATE_ASSET"
    assert parent["noExpiry"] is True
    assert "expiryTime" not in parent
    assert "location" not in parent
    assert parent["signalsHardware"]["pricePublished"] is True
    assert parent["signalsHardware"]["priceCents"] == 925_650
    assert parent["signalsHardware"]["priceMeter"] == "capital"
    assert parent["signalsHardware"]["powerPublished"] is True
    assert parent["signalsHardware"]["powerW"] == 3000
    assert "template" not in parent["signalsHardware"]
    base = _named(rows, "Base Platform")
    assert base["signalsHardware"]["quantity"] == 1
    assert base["signalsHardware"]["pricePublished"] is False
    assert parents(base) == [parent["entityId"]]
    assert base["entityId"] in children(parent)
    cpu = next(row for row in rows if "Xeon" in row["aliases"]["name"])
    assert cpu["signalsHardware"]["quantity"] == 2
    assert {"label": "CPU / Node", "value": "Supports CPU TDP up to 270W"} in parent["signalsHardware"]["specs"]
    assert all(row["aliases"]["name"] != "None $0.00" for row in rows)


def test_two_supply_ratings_stay_in_the_spec() -> None:
    html = """
    <td class="techspecs-headers">Power Supply</td>
    <td class="techspecs-content">600W / 650W 1U Redundant Power Supply</td>
    """
    rows = parse_colfax_product(html, "https://www.colfax-intl.com/servers/cx31612s-jbod.aspx", "CX31612s-E1-JBOD")
    parent = next(row for row in rows if row["ontology"]["specificType"] == "CX31612s-E1-JBOD")
    assert parent["signalsHardware"]["powerPublished"] is False
    assert parent["signalsHardware"]["specs"][0]["value"] == "600W / 650W 1U Redundant Power Supply"


def test_icc_page_keeps_an_unpublished_quote_and_the_counted_parts() -> None:
    html = (FIXTURES / "icc_product_fragment.html").read_text()
    rows = parse_icc_product(html, "https://www.icc-usa.com/products/m-02413i-001-v10")
    parent = next(row for row in rows if row["ontology"]["specificType"] == "M-02413I-001-V10")
    assert parent["signalsHardware"]["pricePublished"] is False
    assert parent["signalsHardware"]["priceCents"] == 0
    assert parent["signalsHardware"]["powerW"] == 2400
    quantities = {row["aliases"]["name"]: row["signalsHardware"]["quantity"] for row in rows if row is not parent}
    assert quantities["4 Nodes"] == 4
    assert quantities["1x Intel Xeon 6"] == 1
    assert quantities["16x DIMM Slots"] == 16
    assert quantities["6 NVMe"] == 6
    assert "2U" not in quantities
    urls = icc_product_urls((FIXTURES / "icc_collection_fragment.html").read_text())
    assert urls == ("https://www.icc-usa.com/products/m-02413i-001-v10",)


def test_massed_inventory_map_stays_hourly(monkeypatch) -> None:
    monkeypatch.setenv("MASSEDCOMPUTE_READ_ONLY", "read-only-key")

    def transport(body, key):
        assert body["method"] == "tools/call"
        assert key == "read-only-key"
        payload = {
            "gpu_inventory": {
                "gpu_1x_h100": {
                    "instance_type": {
                        "name": "gpu_1x_h100",
                        "description": "1x H100",
                        "price_cents_per_hour": 273,
                        "specs": {"vram_gb": 80},
                    },
                    "capacity_available": 4,
                }
            }
        }
        return json.dumps({"jsonrpc": "2.0", "id": 1, "result": {"content": [{"type": "text", "text": json.dumps(payload)}]}})

    record = read_inventory(transport)
    assert record["offer_count"] == 1
    lines = massed_lines(record)
    assert lines[0]["ontology"]["specificType"] == "gpu_1x_h100"
    assert lines[0]["ontology"]["platformType"] == "inference"
    assert lines[0]["signalsHardware"]["priceMeter"] == "hour"
    assert lines[0]["signalsHardware"]["priceCents"] == 273
    assert lines[0]["relationships"]["relationships"] == []
    assert {"label": "vram_gb", "value": "80"} in lines[0]["signalsHardware"]["specs"]


def test_gather_reads_the_three_sources_without_a_live_network() -> None:
    colfax = (FIXTURES / "colfax_cx22865_fragment.html").read_text()
    icc = (FIXTURES / "icc_product_fragment.html").read_text()
    collection = (FIXTURES / "icc_collection_fragment.html").read_text()
    seen = []

    def fetch(url: str):
        seen.append(url)
        if "colfax" in url:
            return 200, colfax
        if url.endswith("high-density-servers"):
            return 200, collection
        if "icc-usa.com/products/" in url:
            return 200, icc
        return 0, ""

    record = gather(fetch, lambda: {"status": "unavailable", "reason": "MASSEDCOMPUTE_READ_ONLY is unset", "offers": []})
    chassis = next(row for row in record["entities"] if row["ontology"]["specificType"] == "CX22865g-X6")
    assert chassis["signalsHardware"]["priceCents"] == 925_650
    quoted = next(row for row in record["entities"] if row["ontology"]["specificType"] == "M-02413I-001-V10")
    assert quoted["signalsHardware"]["pricePublished"] is False
    assert any(row["vendor"] == "massed" for row in record["absent"])
    assert any("CX22865g-X6" in url for url in seen)


def test_three_rack_design_keeps_massed_out_of_the_racks() -> None:
    rows = three_rack_inference("2026-11-29T00:00:00+00:00")
    by_id = {row["entityId"]: row for row in rows}
    deployment = by_id["signals-hardware:design:3rack-inference"]
    assert set(children(deployment)) == {
        "signals-hardware:design:rack-1",
        "signals-hardware:design:rack-2",
        "signals-hardware:design:rack-3",
        "signals-hardware:massed:gpu_1x_h100",
    }
    rack_3 = by_id["signals-hardware:design:rack-3"]
    assert children(rack_3) == ["signals-hardware:liqid:ultrastack-mi350p-4"]
    assert "signals-hardware:massed:gpu_1x_h100" not in children(rack_3)
    chassis = by_id["signals-hardware:colfax:CX22865g-X6"]
    assert children(chassis) == [
        "signals-hardware:colfax:CX22865g-X6:dimm-socket",
        "signals-hardware:colfax:CX22865g-X6:nvme-bay",
    ]
    disk = by_id["signals-hardware:colfax:CX22865g-X6:nvme-bay"]
    assert disk["signalsHardware"]["quantityPublished"] is True
    assert disk["signalsHardware"]["pricePublished"] is False
    massed = by_id["signals-hardware:massed:gpu_1x_h100"]
    assert massed["signalsHardware"]["priceMeter"] == "hour"
    assert parents(massed) == [deployment["entityId"]]
    assert all("location" not in row for row in rows)
    assert all("expiryTime" not in row for row in rows)
    assert set(massed) == set(chassis)


def test_the_vendor_gather_dag_follows_the_signals_rke2_pattern() -> None:
    text = Path("flows/hardware_vendor_gather_dag.py").read_text()
    flow = Path("src/signals_hardware/flows/vendor_gather_flow.py").read_text()
    host = Path("scripts/vendor_gather_host.sh").read_text()
    assert 'schedule="@daily"' in text
    assert "KubernetesPodOperator" in text
    assert 'namespace="metaflow"' in text
    assert 'service_account_name="metaflow-task"' in text
    assert "in_cluster=True" in text
    assert "root.platform" in text
    assert "secretspec run" in host
    assert "@schedule(daily=True)" in flow
    assert "secret_key_ref" not in text
    assert "Bearer " not in text
