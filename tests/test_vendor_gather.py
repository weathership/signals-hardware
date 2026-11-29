import json
from pathlib import Path

from signals_hardware.catalog.hbom import MFG_STRUCTURE
from signals_hardware.catalog.massed_inventory import read_inventory
from signals_hardware.catalog.vendor_gather import (
    gather,
    icc_product_urls,
    massed_lines,
    parse_colfax_product,
    parse_icc_product,
)

FIXTURES = Path("tests/fixtures")


def test_colfax_page_records_the_bill_the_specs_and_the_base_price() -> None:
    html = (FIXTURES / "colfax_cx22865_fragment.html").read_text()
    system = parse_colfax_product(html, "https://www.colfax-intl.com/Servers/CX22865g-X6.aspx", "CX22865g-X6")
    assert system["price_published"] is True
    assert system["price_cents"] == 925_650
    assert system["price_meter"] == "capital"
    assert system["power_published"] is True
    assert system["power_w"] == 3000
    assert system["hbom"]["concept"] == MFG_STRUCTURE
    base = next(row for row in system["hbom"]["parts"] if row["name"] == "Base Platform")
    assert base["quantity"] == 1
    assert base["price_published"] is False
    cpu = next(row for row in system["hbom"]["parts"] if "Xeon" in row["name"])
    assert cpu["quantity"] == 2
    assert {"label": "CPU / Node", "value": "Supports CPU TDP up to 270W"} in system["specs"]
    assert all(row["name"] != "None $0.00" for row in system["hbom"]["parts"])


def test_two_supply_ratings_stay_in_the_spec() -> None:
    html = """
    <td class="techspecs-headers">Power Supply</td>
    <td class="techspecs-content">600W / 650W 1U Redundant Power Supply</td>
    """
    system = parse_colfax_product(html, "https://www.colfax-intl.com/servers/cx31612s-jbod.aspx", "CX31612s-E1-JBOD")
    assert system["power_published"] is False
    assert system["specs"][0]["value"] == "600W / 650W 1U Redundant Power Supply"


def test_icc_page_keeps_an_unpublished_quote_and_the_counted_parts() -> None:
    html = (FIXTURES / "icc_product_fragment.html").read_text()
    system = parse_icc_product(html, "https://www.icc-usa.com/products/m-02413i-001-v10")
    assert system["sku"] == "M-02413I-001-V10"
    assert system["price_published"] is False
    assert system["price_cents"] == 0
    assert system["power_w"] == 2400
    names = {row["name"]: row["quantity"] for row in system["hbom"]["parts"]}
    assert names["4 Nodes"] == 4
    assert names["1x Intel Xeon 6"] == 1
    assert names["16x DIMM Slots"] == 16
    assert names["6 NVMe"] == 6
    assert "2U" not in names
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
    assert lines[0]["sku"] == "gpu_1x_h100"
    assert lines[0]["price_meter"] == "hour"
    assert lines[0]["price_cents"] == 273
    assert lines[0]["hbom"] is None
    assert lines[0]["specs"] == [{"label": "vram_gb", "value": "80"}]


def test_gather_reads_the_three_sources_without_a_live_network(tmp_path) -> None:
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
    assert record["vendors"]["colfax"]["status"] == "ok"
    assert record["vendors"]["colfax"]["systems"][0]["price_cents"] == 925_650
    assert record["vendors"]["icc"]["systems"][0]["price_published"] is False
    assert record["vendors"]["massed"]["status"] == "unavailable"
    assert record["vendors"]["massed"]["offers"] == []
    assert any("CX22865g-X6" in url for url in seen)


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
