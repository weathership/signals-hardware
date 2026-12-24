import json
from pathlib import Path

from signals_hardware.catalog.lattice_bill import (
    MFG_REQUIREMENT,
    MFG_STRUCTURE,
    blackhole_device,
    children,
    cs3_device,
    decode_entity,
    parents,
    shipping_container,
)
from signals_hardware.catalog.massed_inventory import read_inventory
from signals_hardware.catalog.vendor_gather import (
    gather,
    icc_product_urls,
    massed_lines,
    parse_colfax_product,
    parse_icc_product,
)
from signals_hardware.hwpb.anduril.entitymanager.v1 import entity_pb2
from signals_hardware.hwpb.signals.hardware.v1 import lattice_snapshot_pb2 as snap

FIXTURES = Path("tests/fixtures")


def _specific(nodes, specific: str):
    return next(node for node in nodes if node.entity.ontology.specific_type == specific)


def _asset(snapshot: snap.VendorSnapshot, specific: str):
    for asset in snapshot.assets:
        row = decode_entity(asset.entity)
        if row.ontology.specific_type == specific and row.entity_id.count(":") == 2:
            return asset, row
    raise AssertionError(specific)


def test_colfax_page_is_a_lattice_entity() -> None:
    html = (FIXTURES / "colfax_cx22865_fragment.html").read_text()
    rows = parse_colfax_product(html, "https://www.colfax-intl.com/Servers/CX22865g-X6.aspx", "CX22865g-X6", "2026-11-29T00:00:00+00:00")
    parent = _specific(rows, "CX22865g-X6")
    assert parent.entity.ontology.template == entity_pb2.TEMPLATE_ASSET
    assert parent.entity.is_live is True
    assert not parent.entity.HasField("expiry_time")
    assert not parent.entity.HasField("location")
    assert parent.entity.no_expiry is False
    assert parent.sdg_iri == MFG_STRUCTURE
    assert parent.captured.price_cents.value == 925_650
    assert parent.captured.price_meter == "capital"
    assert parent.captured.power_w.value == 3000
    assert parent.entity.indicators.simulated.value is True
    base = next(node for node in rows if node.entity.aliases.name == "Base Platform")
    assert base.captured.quantity.value == 1
    assert not base.captured.HasField("price_cents")
    assert parents(base) == [parent.entity.entity_id]
    assert base.entity.entity_id in children(parent)
    cpu = next(node for node in rows if "Xeon" in node.entity.aliases.name)
    assert cpu.captured.quantity.value == 2
    assert {"label": "CPU / Node", "value": "Supports CPU TDP up to 270W"} in [
        {"label": spec.label, "value": spec.value} for spec in parent.captured.specs
    ]
    packed = parent.pack().SerializeToString()
    again = snap.Asset()
    again.ParseFromString(packed)
    assert decode_entity(again.entity).entity_id == parent.entity.entity_id


def test_b200_configurator_keeps_the_option_space_and_refuses_a_zero_price() -> None:
    html = (FIXTURES / "colfax_b200_fragment.html").read_text()
    rows = parse_colfax_product(html, "https://www.colfax-intl.com/Servers/CX10860s-E9B2", "CX10860s-E9B2", "2026-11-30T00:00:00+00:00")
    parent = _specific(rows, "CX10860s-E9B2")
    assert parent.captured.price_cents.value == 41_781_177
    assert parent.entity.ontology.platform_type == "inference"
    names = {node.entity.aliases.name for node in rows}
    assert "A option only, no default" not in names
    board = next(node for node in rows if "180gb" in node.entity.aliases.name)
    assert not board.captured.HasField("price_cents")
    assert board.accelerator.kind == "gpu"
    assert board.accelerator.product == "NVIDIA B200"
    assert board.accelerator.architecture == "Blackwell"
    assert board.accelerator.memory[0].kind == "HBM3e"
    assert board.accelerator.memory[0].gibibytes.value == 180
    assert any(spec.label == "gpus" and spec.value == "8" for spec in board.captured.specs)
    cpu = next(node for node in rows if "9555" in node.entity.aliases.name)
    assert any(spec.label == "architecture" and spec.value == "Zen 5" for spec in cpu.captured.specs)
    assert any(spec.label == "cores" and spec.value == "64" for spec in cpu.captured.specs)
    dimm = next(node for node in rows if node.entity.aliases.name == "DDR5 RDIMM 64GB")
    sockets = [node for node in rows if node.entity.aliases.name.startswith("CPU 1 - Socket")]
    assert len(sockets) == 2
    assert all(dimm.entity.entity_id in children(socket) for socket in sockets)


def _values(node) -> dict[str, str]:
    return {spec.label: spec.value for spec in node.captured.specs}


def test_configuration_options_keep_cores_memory_and_drive_capacity() -> None:
    from signals_hardware.catalog.vendor_gather import node_configuration

    html = """
    <select name="ctl00$ContentPlaceHolder1$UCF1$ddlElements">
    <option selected="selected" value="0">Select a NODE from this list</option>
    <option value="1">Node 1</option>
    </select>
    <tr><td><span id="x_lblPCat_0">Base Platform</span>
    <input name="q" value="1" />
    <select name="base"><option value="1|0">Chassis</option></select></td></tr>
    """
    opened = """
    <tr><td><span id="a_lblPCat_1">Primary CPU</span>
    <input name="hfQTY" value="1" />
    <select name="cpu">
    <option value="1|0">A option only, no default</option>
    <option value="2|0">Intel Xeon 6 6710E 64C/64T 2.4Ghz 96mb 205W 5600Mhz 4TB</option>
    </select></td></tr>
    <tr><td><span id="a_lblPCat_2">Memory Socket 1 of 8</span>
    <input name="hfQTY" value="1" />
    <select name="dimm"><option value="3|0">DIMM 64GB 6400 MT/s DR x 4 Registered ECC DDR5</option></select></td></tr>
    <tr><td><span id="a_lblPCat_3">NVM-E Drive 1</span>
    <input name="hfQTY" value="1" />
    <select name="drive"><option value="4|0">Solidigm D7 P5520 1.92TB U.2 Gen4 NVMe SSD</option></select></td></tr>
    <tr><td><span id="a_lblPCat_4">Disk Drive 1</span>
    <input name="hfQTY" value="1" />
    <select name="sata"><option value="5|0">Seagate Exos X24 4KN/512e 8TB 7200 RPM 512mb Cache SATA 6.0Gb/s</option></select></td></tr>
    """

    def post(url, page, select_name, value):
        assert value == "1"
        return opened

    page = node_configuration(html, "https://www.colfax-intl.com/Servers/CX22865g-X6.aspx", post)
    rows = parse_colfax_product(page, "https://www.colfax-intl.com/Servers/CX22865g-X6.aspx", "CX22865g-X6", "2026-11-30T00:00:00+00:00")
    cpu = next(node for node in rows if "6710E" in node.entity.aliases.name)
    assert _values(cpu)["cores"] == "64"
    assert _values(cpu)["architecture"] == "Xeon 6"
    assert _values(cpu)["max_memory_tb"] == "4"
    assert "capacity_tb" not in _values(cpu)
    dimm = next(node for node in rows if "64GB" in node.entity.aliases.name)
    assert _values(dimm)["capacity_gb"] == "64"
    assert _values(dimm)["memory_mhz"] == "6400"
    nvme = next(node for node in rows if "1.92TB" in node.entity.aliases.name)
    assert _values(nvme) == {"capacity_tb": "1.92", "drive": "nvme"}
    sata = next(node for node in rows if "8TB" in node.entity.aliases.name)
    assert _values(sata)["capacity_tb"] == "8"
    assert _values(sata)["drive"] == "sata"

    def closed(url, page, select_name, value):
        return html

    assert node_configuration(html, "https://example.test/x", closed) == html


def test_a_run_prices_the_gpu_system_before_the_shelf_and_stops_at_the_slice() -> None:
    from signals_hardware.catalog.vendor_gather import price_slice, prices_for

    gpu = (FIXTURES / "colfax_b200_fragment.html").read_text()
    shelf = """
    <p>16-bay JBOD</p>
    <p>Cost As Configured $2,574.33</p>
    <tr><td><span id="x_lblPCat_0">Drive</span>
    <select name="drive">
    <option selected="selected" value="0|0">A option only, no default</option>
    <option value="9|0">Cheap disk</option>
    </select></td></tr>
    """
    calls = []

    def post(url, page, select_name, value):
        calls.append((url, value))
        if value.startswith("22871"):
            return "Cost As Configured $421,754.09"
        return "Cost As Configured $9,999.00"

    state = {"prices": {}, "tried": [], "anchors": {}}
    posts = price_slice(
        [
            ("CX10860s-E9B2", "https://www.colfax-intl.com/Servers/CX10860s-E9B2", gpu),
            ("CX31612s-E1-JBOD", "https://www.colfax-intl.com/servers/cx31612s-jbod.aspx", shelf),
        ],
        state,
        post,
        budget=1,
    )
    assert posts == 1
    assert calls[0][0].endswith("CX10860s-E9B2")
    assert prices_for("CX10860s-E9B2", state)[
        "AMD EPYC Zen 5 (Turin) 9555 64C/128T 3.2Ghz 256mb 6000Mhz 360W"
    ] == 394_232
    assert prices_for("CX31612s-E1-JBOD", state) == {}
    again = []

    def post_again(url, page, select_name, value):
        again.append(value)
        return page

    assert price_slice(
        [("CX10860s-E9B2", "https://www.colfax-intl.com/Servers/CX10860s-E9B2", gpu)],
        state,
        post_again,
        budget=8,
    ) == 0
    assert again == []


def test_configurator_price_is_the_change_in_the_configured_total() -> None:
    from signals_hardware.catalog.vendor_gather import configurator_prices

    html = (FIXTURES / "colfax_b200_fragment.html").read_text()
    calls = []

    def post(url, page, select_name, value):
        calls.append(value)
        if value.startswith("22871"):
            return "Cost As Configured $421,754.09"
        return page

    prices = configurator_prices(html, "https://www.colfax-intl.com/Servers/CX10860s-E9B2", post)
    assert prices["AMD EPYC Zen 5 (Turin) 9555 64C/128T 3.2Ghz 256mb 6000Mhz 360W"] == 394_232
    assert "DDR5 RDIMM 64GB" not in prices
    assert all(not str(item).endswith("|0") for item in prices)
    rows = parse_colfax_product(html, "https://www.colfax-intl.com/Servers/CX10860s-E9B2", "CX10860s-E9B2", "2026-11-30T00:00:00+00:00", prices)
    cpu = next(node for node in rows if "9555" in node.entity.aliases.name)
    assert cpu.captured.price_cents.value == 394_232
    assert cpu.captured.price_meter == "capital"


def test_a_truncated_network_field_is_not_stored() -> None:
    html = """
    <title>Server – G4101-01</title>
    <p class="text-gray-900">Network Connectivity</p><p class="text-gray-500">bE</p>
    <span class="text-gray-600">Full Height x16 Slots</span><span class="text-gray-900 text-right ml-4">6</span>
    """
    rows = parse_icc_product(html, "https://www.icc-usa.com/products/g4101-01")
    labels = {spec.label: spec.value for spec in rows[0].captured.specs}
    assert "Network Connectivity" not in labels
    assert labels["Full Height x16 Slots"] == "6"


def test_a_split_redundant_bank_publishes_the_working_side() -> None:
    html = """
    <td class="techspecs-headers">Power Supply</td>
    <td class="techspecs-content">6x 5250W Redundant (3+3) Power Supplies</td>
    """
    rows = parse_colfax_product(html, "https://www.colfax-intl.com/Servers/CX10860s-E9B2", "CX10860s-E9B2")
    parent = _specific(rows, "CX10860s-E9B2")
    assert parent.captured.power_w.value == 15750


def test_two_supply_ratings_stay_in_the_spec() -> None:
    html = """
    <td class="techspecs-headers">Power Supply</td>
    <td class="techspecs-content">600W / 650W 1U Redundant Power Supply</td>
    """
    rows = parse_colfax_product(html, "https://www.colfax-intl.com/servers/cx31612s-jbod.aspx", "CX31612s-E1-JBOD")
    parent = _specific(rows, "CX31612s-E1-JBOD")
    assert not parent.captured.HasField("power_w")
    assert parent.captured.specs[0].value == "600W / 650W 1U Redundant Power Supply"


def test_icc_page_keeps_an_unpublished_quote_and_the_counted_parts() -> None:
    html = (FIXTURES / "icc_product_fragment.html").read_text()
    rows = parse_icc_product(html, "https://www.icc-usa.com/products/m-02413i-001-v10")
    parent = _specific(rows, "M-02413I-001-V10")
    assert not parent.captured.HasField("price_cents")
    assert parent.captured.power_w.value == 2400
    quantities = {node.entity.aliases.name: node.captured.quantity.value for node in rows if node is not parent}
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
    assert lines[0].entity.ontology.specific_type == "gpu_1x_h100"
    assert lines[0].entity.ontology.platform_type == "inference"
    assert lines[0].captured.price_meter == "hour"
    assert lines[0].captured.price_cents.value == 273
    assert lines[0].sdg_iri == MFG_STRUCTURE
    assert list(lines[0].entity.relationships.relationships) == []
    assert any(spec.label == "vram_gb" and spec.value == "80" for spec in lines[0].captured.specs)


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
    _asset_row, chassis = _asset(record, "CX22865g-X6")
    assert chassis.provenance.data_type == "colfax"
    quoted_asset, quoted = _asset(record, "M-02413I-001-V10")
    assert not quoted_asset.captured.HasField("price_cents")
    assert quoted.ontology.template == entity_pb2.TEMPLATE_ASSET
    assert "https://vm.massedcompute.com/api/mcp" in record.absent_url
    assert any("CX22865g-X6" in url for url in seen)


def test_a_shipping_container_publishes_capacity_and_keeps_massed_out_of_the_racks() -> None:
    message = shipping_container("2026-11-29T00:00:00+00:00")
    raw = message.SerializeToString()
    again = snap.ShippingContainer()
    again.ParseFromString(raw)
    container = decode_entity(again.entity)
    assert container.ontology.template == entity_pb2.TEMPLATE_ASSET
    assert container.ontology.platform_type == "Shipping Container"
    assert container.ontology.specific_type == "rsos"
    assert container.mil_view.environment == entity_pb2.ENVIRONMENT_LAND
    assert again.sdg_iri == MFG_STRUCTURE
    assert again.capacity.racks.value == 3
    assert again.capacity.on_prem_gpus.value == 4
    assert again.capacity.power_w.value == 3000 + 4950
    from signals_hardware.catalog.massed_offers import OFFERS

    h100 = next(row for row in OFFERS if row["sku"] == "gpu_1x_h100")
    assert again.capacity.scale_out_sku == "gpu_1x_h100"
    assert again.capacity.scale_out_cents_per_hour.value == h100["cents_per_hour"]
    assert {row.name: row.sdg_iri for row in again.capabilities} == {
        "on-prem inference": MFG_REQUIREMENT,
        "hourly gpu scale-out": MFG_REQUIREMENT,
    }
    decoded = {decode_entity(asset.entity).entity_id: (asset, decode_entity(asset.entity)) for asset in again.assets}
    rack_3 = decoded["signals-hardware:design:rack-3"][1]
    rack_children = [
        link.related_entity_id
        for link in rack_3.relationships.relationships
        if link.relationship_type.WhichOneof("type") == "group_child"
    ]
    assert rack_children == ["signals-hardware:liqid:ultrastack-mi350p-4"]
    container_children = [
        link.related_entity_id
        for link in container.relationships.relationships
        if link.relationship_type.WhichOneof("type") == "group_child"
    ]
    assert "signals-hardware:massed:gpu_1x_h100" in container_children
    assert "signals-hardware:massed:gpu_1x_h100" not in rack_children
    disk = decoded["signals-hardware:colfax:CX22865g-X6:nvme-bay"][0]
    assert disk.captured.quantity.value == 8
    mi350 = decoded["signals-hardware:liqid:mi350p"][0]
    assert mi350.accelerator.kind == "gpu"
    assert mi350.accelerator.product == "AMD Instinct MI350P"
    assert mi350.accelerator.architecture == ""
    assert mi350.accelerator.memory[0].kind == "HBM3E"
    assert mi350.accelerator.memory[0].gibibytes.value == 144
    assert mi350.hosts[0].model == "Mistral Large 4"
    assert mi350.hosts[0].devices_required.value == 8
    assert mi350.hosts[0].hosted.value is False
    h100 = decoded["signals-hardware:massed:gpu_1x_h100"][0]
    assert h100.accelerator.kind == "gpu"
    assert h100.accelerator.product == "NVIDIA H100"
    assert h100.accelerator.architecture == ""
    assert h100.accelerator.memory[0].gibibytes.value == 80
    assert not disk.captured.HasField("price_cents")
    assert disk.sdg_iri == MFG_STRUCTURE
    assert all(asset.sdg_iri == MFG_STRUCTURE for asset in again.assets)


def test_blackhole_names_its_architecture_and_cs3_does_not_invent_a_count() -> None:
    galaxy = blackhole_device("2026-11-30T00:00:00+00:00").pack()
    assert galaxy.accelerator.architecture == "Blackhole"
    assert galaxy.accelerator.memory[0].kind == "GDDR6"
    assert galaxy.accelerator.memory[0].gibibytes.value == 1024
    assert galaxy.accelerator.memory[1].kind == "SRAM"
    assert galaxy.accelerator.memory[1].tenths.value == 62
    assert not galaxy.accelerator.memory[1].HasField("gibibytes")
    assert galaxy.hosts[0].requirement_published is False
    assert not galaxy.hosts[0].HasField("devices_required")
    assert not galaxy.hosts[0].HasField("hosted")
    assert not galaxy.captured.HasField("price_cents")
    wafer = cs3_device("2026-11-30T00:00:00+00:00").pack()
    assert wafer.accelerator.product == "CS-3"
    assert wafer.accelerator.architecture == ""
    assert wafer.hosts[0].role == "decode"
    assert wafer.hosts[0].requirement_published is False
    assert not wafer.hosts[0].HasField("devices_required")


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
    assert "self.record" not in flow
    assert "read_snapshot" in flow


def test_a_snapshot_round_trips_without_pickling_the_message(tmp_path) -> None:
    from signals_hardware.catalog.vendor_gather import read_snapshot, write_snapshot

    record = snap.VendorSnapshot(captured_at="2026-12-24T16:08:14Z", absent_url=["https://example.invalid"])
    loaded = read_snapshot(write_snapshot(record, tmp_path / "vendor.pb"))
    assert loaded.captured_at == "2026-12-24T16:08:14Z"
    assert list(loaded.absent_url) == ["https://example.invalid"]
