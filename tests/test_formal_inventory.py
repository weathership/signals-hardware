"""Formal inventory. One product for every vendor, including MassedCompute."""

import json
from pathlib import Path

from signals_hardware.catalog.formal_inventory import (
    PRODUCT_ID,
    build_product,
    read_product,
    write_product,
)
from signals_hardware.catalog.inventory import page


def test_massedcompute_is_a_complete_rental_and_not_a_chassis() -> None:
    product = build_product()
    assert product["product"] == PRODUCT_ID
    assert {row["name"] for row in product["vendors"]} == {
        "Colfax",
        "ICC",
        "Liqid",
        "MassedCompute",
        "Tenstorrent",
        "Cerebras",
        "VAST",
    }
    h100 = next(line for line in product["lines"] if line["sku"] == "gpu_1x_h100")
    assert h100["vendor"] == "massed"
    assert h100["vendor_name"] == "MassedCompute"
    assert h100["entity_id"] == "signals-hardware:massed:gpu_1x_h100"
    assert h100["kind"] == "rental"
    assert h100["fields"]["vram_gb"] == {"status": "published", "value": 80}
    for key in ("supply_w", "cores", "bays", "drives_tb", "rack_u"):
        assert h100["fields"][key]["status"] == "not_applicable"
    assert h100["published_complete"] is True
    assert h100["cpus"] == []
    assert h100["fields"]["cpus"]["status"] == "not_applicable"
    assert "supply_w" not in h100["published"]
    encoded = json.dumps(product)
    assert "MassedCompute" in encoded
    assert "Massed Compute" not in encoded


def test_an_estimate_does_not_become_a_published_spec() -> None:
    product = build_product(
        discovery=[
            {
                "vendor": "colfax",
                "sku": "CX-NEW",
                "name": "CX-NEW",
                "entity_id": "signals-hardware:colfax:cx-new",
                "source": "https://www.colfax-intl.com/Servers/CX-NEW",
                "envelope": {
                    "estimates": {
                        "supply_w": 800,
                        "rack_u": 2,
                        "bays": 8,
                        "cores": [24],
                        "drives_tb": [7.68],
                        "note": "class estimate",
                    }
                },
            }
        ]
    )
    line = next(row for row in product["lines"] if row["sku"] == "CX-NEW")
    assert line["published"] == {}
    assert line["cpus"] == []
    assert line["fields"]["cpus"]["status"] == "missing"
    assert line["fields"]["supply_w"] == {"status": "estimated", "value": 800}
    assert line["complete"] is True
    assert line["published_complete"] is False
    assert line["physical"].startswith("estimated")
    assert line["hidden"] is True
    assert line["offerable"] is False


def test_a_published_chassis_fact_stays_ahead_of_an_estimate() -> None:
    product = build_product(
        discovery=[
            {
                "vendor": "colfax",
                "sku": "CX4220LPs-S24-X9",
                "name": "CX4220",
                "envelope": {"estimates": {"supply_w": 900, "cores": [64]}},
            }
        ]
    )
    line = next(row for row in product["lines"] if row["sku"] == "CX4220LPs-S24-X9")
    assert line["published"]["supply_w"] == 1200
    assert line["fields"]["supply_w"]["status"] == "published"
    assert line["fields"]["cores"]["status"] == "published"
    assert "supply_w" not in line["estimates"]
    assert "cores" not in line["estimates"]
    assert line["published_complete"] is True


def test_a_system_spec_keeps_its_named_cpu_parts() -> None:
    product = build_product()
    utility = next(row for row in product["lines"] if row["sku"] == "CX1150s-S4-X6")
    names = [part["name"] for part in utility["cpus"]]
    assert "1x Intel Xeon 6, LGA 4710, 6700E, 6700P, or 6500P" in names
    chosen = next(part for part in utility["cpus"] if "6511P" in part["name"])
    assert chosen["status"] == "published"
    assert chosen["cores"] == 16
    assert chosen["tdp_w"] == 150
    assert chosen["architecture"] == "Xeon 6"
    assert utility["fields"]["cpus"]["status"] == "published"
    assert 16 in utility["published"]["cores"]
    assert 144 in utility["published"]["cores"]
    storage = next(row for row in product["lines"] if row["sku"] == "CX2275s-NVMe4-S24-E9")
    stored = {part["name"] for part in storage["cpus"]}
    assert any("EPYC 9005" in name for name in stored)
    assert any("EPYC 9255" in name and part["cores"] == 24 for name, part in ((item["name"], item) for item in storage["cpus"]))
    assert any("EPYC 9115" in item["name"] and item["cores"] == 16 for item in storage["cpus"])
    datanode = next(row for row in product["lines"] if row["sku"] == "CX4220LPs-S24-JBOD-X9")
    silver = next(part for part in datanode["cpus"] if "4510" in part["name"])
    assert silver["quantity"] == 2
    assert silver["cores"] == 12
    assert silver["status"] == "published"


def test_a_configurator_choice_is_a_cpu_part_on_the_system() -> None:
    from signals_hardware.catalog.lattice_bill import entity, measure, relate
    from signals_hardware.hwpb.signals.hardware.v1 import lattice_snapshot_pb2 as snap

    when = "2026-12-06T00:00:00+00:00"
    parent = entity(
        vendor="colfax",
        sku="CX-MENU",
        name="CX-MENU",
        platform_type="compute",
        specific_type="CX-MENU",
        data_type="colfax",
        source_id="https://www.colfax-intl.com/Servers/CX-MENU",
        source_update_time=when,
    )
    slot = entity(
        vendor="colfax",
        sku="CX-MENU:primary-cpu",
        name="Primary CPU",
        platform_type="compute",
        specific_type="primary-cpu",
        data_type="colfax",
        source_id=parent.entity.provenance.source_id,
        source_update_time=when,
    )
    option = entity(
        vendor="colfax",
        sku="CX-MENU:opt:6710e",
        name="Intel Xeon 6 6710E 64C/64T 2.4Ghz 205W",
        platform_type="compute",
        specific_type="6710e",
        data_type="colfax",
        source_id=parent.entity.provenance.source_id,
        source_update_time=when,
    )
    measure(option, specs=[{"label": "cores", "value": "64"}, {"label": "tdp_w", "value": "205"}, {"label": "architecture", "value": "Xeon 6"}])
    relate(parent, slot)
    relate(slot, option)
    record = snap.VendorSnapshot(captured_at=when)
    for node in (parent, slot, option):
        record.assets.add().CopyFrom(node.pack())
    line = next(row for row in build_product(record)["lines"] if row["sku"] == "CX-MENU")
    part = next(item for item in line["cpus"] if "6710E" in item["name"])
    assert part["cores"] == 64
    assert part["tdp_w"] == 205
    assert part["architecture"] == "Xeon 6"
    assert part["status"] == "published"
    assert 64 in line["published"]["cores"]
    assert all(item["name"] != "Primary CPU" for item in line["cpus"])
    assert not any(row["sku"] == "6710e" for row in build_product(record)["lines"])


def test_a_crawled_processor_name_is_not_an_estimate() -> None:
    product = build_product(
        discovery=[
            {
                "vendor": "colfax",
                "sku": "CX-CRAWL",
                "name": "CX-CRAWL",
                "envelope": {
                    "cpus": ["AMD EPYC 9255 24C/48T 200W"],
                    "estimates": {"cores": [32], "supply_w": 800, "rack_u": 2, "bays": 4, "drives_tb": [1.92]},
                },
            }
        ]
    )
    line = next(row for row in product["lines"] if row["sku"] == "CX-CRAWL")
    part = line["cpus"][0]
    assert part["name"] == "AMD EPYC 9255 24C/48T 200W"
    assert part["status"] == "published"
    assert part["cores"] == 24
    assert part["tdp_w"] == 200
    assert line["fields"]["cores"]["status"] == "published"
    assert 24 in line["published"]["cores"]
    assert 32 not in line.get("estimates", {}).get("cores", [])


def test_cerebras_blog_pages_are_not_server_chassis() -> None:
    product = build_product(
        previous={
            "lines": [
                {
                    "origin": "discovery",
                    "vendor": "cerebras",
                    "sku": "cerebras-february-2026-highlights",
                    "name": "February highlights",
                }
            ]
        }
    )
    assert not any(row["vendor"] == "cerebras" and row["sku"] != "CS-3" for row in product["lines"])
    cs3 = next(row for row in product["lines"] if row["sku"] == "CS-3")
    assert cs3["kind"] == "disaggregated-inference"
    assert cs3["hardware_class"] == "hw:DisaggregatedInferenceSystem"
    assert cs3["fields"]["wafer_count"] == {"status": "published", "value": 1}
    assert cs3["fields"]["sram_gb"] == {"status": "published", "value": 44}
    assert cs3["fields"]["supply_w"] == {"status": "published", "value": 27000}
    assert cs3["fields"]["rack_u"] == {"status": "published", "value": 16}
    assert cs3["fields"]["cores"]["status"] == "not_applicable"
    assert cs3["fields"]["bays"]["status"] == "not_applicable"
    assert cs3["fields"]["system_count"]["status"] == "not_applicable"
    assert cs3["cpus"] == []
    assert cs3["physical"] == "disaggregated inference · 1 WSE-3 · 44 GB SRAM · no DRAM · 16U · 27 kW max"
    assert "blog" not in cs3["source"]
    assert "900,000" in cs3["known"]
    assert "not CPU cores" in cs3["known"]
    assert "sparse" in cs3["known"]


def test_liqid_and_vast_use_their_own_fields() -> None:
    product = build_product(
        previous={
            "lines": [
                {
                    "origin": "discovery",
                    "vendor": "liqid",
                    "sku": "abaco",
                    "name": "Abaco Shared Memory Architecture",
                }
            ]
        }
    )
    liqid = [row for row in product["lines"] if row["vendor"] == "liqid"]
    assert "abaco" not in {row["sku"] for row in liqid}
    four = next(row for row in liqid if row["sku"] == "ultrastack-mi350p-4")
    ten = next(row for row in liqid if row["sku"] == "ultrastack-mi350p-10")
    assert four["kind"] == "composable-accelerator"
    assert four["fields"]["gpu_count"] == {"status": "published", "value": 4}
    assert four["fields"]["rack_u"] == {"status": "published", "value": 6}
    assert four["fields"]["supply_w"] == {"status": "estimated", "value": 4950}
    assert four["fields"]["bays"]["status"] == "not_applicable"
    assert four["fields"]["cores"]["status"] == "not_applicable"
    assert four["lead_time_days"] is None
    assert four["physical"] == (
        "4× MI350P · 1 Gen5 chassis · 1 expander · server included · "
        "576 GB HBM3E · 6U · estimated 4.95 kW · 4 weeks"
    )
    assert ten["fields"]["rack_u"] == {"status": "published", "value": 6}
    assert ten["fields"]["supply_w"] == {"status": "estimated", "value": 8550}
    assert "1.44 TB HBM3E" in ten["physical"]
    assert "estimated 8.55 kW" in ten["physical"]
    thirty = next(row for row in liqid if row["sku"].endswith("-30"))
    assert thirty["fields"]["rack_u"] == {"status": "published", "value": 14}
    assert "4.32 TB HBM3E" in thirty["physical"]
    assert "estimated 24.15 kW" in thirty["physical"]
    assert "4 weeks" in thirty["physical"]
    stack = next(row for row in liqid if row["sku"] == "smartstack-10")
    assert stack["kind"] == "composable-memory"
    assert stack["fields"]["rack_u"] == {"status": "published", "value": 5}
    assert stack["fields"]["supply_w"]["status"] == "missing"
    assert stack["fields"]["cores"]["status"] == "not_applicable"
    assert stack["physical"] == (
        "10 modules · 80 DIMM · 8× 128 GB DDR5 · 5 hosts · up to 10 TB · "
        "1× EX-5410C · 1× Director · 5U · LIQID Matrix"
    )
    large = next(row for row in liqid if row["sku"] == "smartstack-40")
    assert large["fields"]["rack_u"]["value"] == 19
    assert "4× EX-5410C" in large["physical"]
    assert "2× FX-5015C" in large["physical"]
    chassis = next(row for row in liqid if row["sku"] == "ex-5410c")
    assert chassis["fields"]["rack_u"] == {"status": "published", "value": 4}
    assert chassis["fields"]["supply_w"]["status"] == "missing"
    assert "1500/3000 W" in chassis["physical"]
    switch = next(row for row in liqid if row["sku"] == "fx-5015c")
    assert "300 W typical" in switch["physical"]
    assert switch["fields"]["supply_w"]["status"] == "missing"
    hba = next(row for row in liqid if row["sku"] == "hx-5160c-1c")
    assert hba["kind"] == "cxl-hba"
    assert hba["fields"]["supply_w"] == {"status": "published", "value": 27}
    assert hba["fields"]["rack_u"]["status"] == "not_applicable"
    assert "27 W max" in hba["physical"]
    vast = next(row for row in product["lines"] if row["sku"] == "ceres-v2")
    assert vast["kind"] == "disaggregated-store"
    assert vast["hardware_class"] == "hw:DisaggregatedStore"
    assert vast["fields"]["supply_w"] == {"status": "published", "value": 850}
    assert vast["fields"]["rack_u"] == {"status": "published", "value": 1}
    assert vast["fields"]["capacity_pb"] == {"status": "inferred", "value": [1, 2]}
    assert vast["fields"]["bays"]["status"] == "not_applicable"
    galaxy = next(row for row in product["lines"] if row["sku"] == "galaxy-blackhole")
    assert galaxy["kind"] == "accelerator"
    assert galaxy["fields"]["dram_gb"]["status"] == "published"
    assert galaxy["fields"]["cores"]["status"] == "not_applicable"


def test_icc_servers_publish_height_bays_and_supply_and_drop_cables() -> None:
    product = build_product(
        discovery=[
            {"vendor": "icc", "sku": "cat6a-yellow-14ft", "name": "Cat6a Yellow Cable - 14 feet"},
            {
                "vendor": "icc",
                "sku": "g4101-04",
                "name": "12 Bay 4U SP5 256GB (12DIMMS) 4800MHz – G4101-04",
            },
        ]
    )
    icc = {row["sku"] for row in product["lines"] if row["vendor"] == "icc"}
    assert "cat6a-yellow-14ft" not in icc
    assert "high-density-servers" not in icc
    worker = next(row for row in product["lines"] if row["sku"] == "M-02413I-001-V10")
    assert worker["fields"]["supply_w"] == {"status": "published", "value": 2400}
    assert worker["fields"]["rack_u"] == {"status": "published", "value": 2}
    assert worker["fields"]["bays"] == {"status": "published", "value": 12}
    assert worker["fields"]["cores"]["status"] == "inferred"
    assert worker["fields"]["drives_tb"]["status"] == "missing"
    assert worker["physical"] == "2U · 12 bays · 2400 W · processor-class cores · drive size not published"
    assert "drive size is not on the page" in worker["known"]
    titled = next(row for row in product["lines"] if row["sku"] == "g4101-04")
    assert titled["fields"]["bays"] == {"status": "published", "value": 12}
    assert titled["fields"]["rack_u"] == {"status": "published", "value": 4}
    assert titled["fields"]["supply_w"] == {"status": "published", "value": 3000}
    assert titled["fields"]["cores"]["status"] == "inferred"
    dense = next(
        row
        for row in build_product(
            discovery=[
                {
                    "vendor": "icc",
                    "sku": "m-02215i-001-v10",
                    "name": "M SERIES 12 Bay 2U 2-Node 2xLGA7529 – M-02215I-001-V10",
                }
            ]
        )["lines"]
        if row["sku"] == "m-02215i-001-v10"
    )
    assert dense["fields"]["bays"] == {"status": "published", "value": 6}
    assert dense["fields"]["supply_w"] == {"status": "published", "value": 2400}
    assert dense["fields"]["cores"]["status"] == "inferred"
    amd = next(row for row in product["lines"] if row["sku"] == "G4101-01")
    assert amd["published"]["supply_w"] == 3000
    assert amd["published"]["rack_u"] == 4
    assert amd["published"]["bays"] == 12
    one_u = next(row for row in product["lines"] if row["sku"] == "S1206-01")
    assert one_u["published"]["supply_w"] == 1300
    assert one_u["published"]["rack_u"] == 1
    assert one_u["published"]["bays"] == 12


def test_a_named_motherboard_and_drive_class_are_inferred() -> None:
    product = build_product(
        discovery=[
            {
                "vendor": "colfax",
                "sku": "CX1150a-NVMe5-S4-E9",
                "name": "Server based on ASUS RS501A-E12-RS4U",
            }
        ]
    )
    line = next(row for row in product["lines"] if row["sku"] == "CX1150a-NVMe5-S4-E9")
    assert line["fields"]["rack_u"] == {"status": "inferred", "value": 4}
    assert line["fields"]["bays"] == {"status": "inferred", "value": 4}
    assert line["drive_class"] == "NVMe5"
    assert line["cpus"] == []
    assert "ASUS RS501A-E12-RS4U" in line["basis"]
    assert line["physical"] == "4U · 4 bays · supply not published"


def test_a_published_rack_stays_ahead_of_the_motherboard() -> None:
    product = build_product(
        discovery=[
            {
                "vendor": "colfax",
                "sku": "CX-BOARD",
                "name": "Server based on ASUS RS501A-E12-RS4U",
                "envelope": {"rack_u": 2},
            }
        ]
    )
    line = next(row for row in product["lines"] if row["sku"] == "CX-BOARD")
    assert line["fields"]["rack_u"] == {"status": "published", "value": 2}
    assert "rack_u" not in line["inferred"]


def test_a_chassis_with_only_supply_and_rack_is_incomplete() -> None:
    line = next(row for row in build_product()["lines"] if row["sku"] == "CX22865g-X6")
    assert line["fields"]["supply_w"]["status"] == "published"
    assert line["fields"]["rack_u"]["status"] == "published"
    assert line["complete"] is False
    assert line["offerable"] is False
    assert "2U" in line["physical"]
    assert "3000 W" in line["physical"]
    assert "bays not published" in line["physical"]


def test_a_live_offer_without_memory_stays_incomplete() -> None:
    product = build_product(massed={"status": "ok", "offers": [{"sku": "gpu_1x_new", "gpu": "NEW"}]})
    new = next(row for row in product["lines"] if row["sku"] == "gpu_1x_new")
    assert new["vendor_name"] == "MassedCompute"
    assert new["fields"]["vram_gb"]["status"] == "missing"
    assert new["complete"] is False
    assert any(row["sku"] == "gpu_1x_h100" and row["complete"] for row in product["lines"])


def test_a_rejected_wattage_is_not_an_estimate() -> None:
    product = build_product(
        discovery=[
            {
                "vendor": "colfax",
                "sku": "CX-ODD",
                "name": "CX-ODD",
                "envelope": {
                    "estimates": {
                        "supply_w": 800000,
                        "rack_u": 2,
                        "bays": 4,
                        "cores": [16],
                        "drives_tb": [1.92],
                    }
                },
            }
        ]
    )
    line = next(row for row in product["lines"] if row["sku"] == "CX-ODD")
    assert "supply_w" not in line["estimates"]
    assert line["fields"]["supply_w"]["status"] == "missing"
    assert line["complete"] is False


def test_a_crawl_line_survives_the_next_inventory_refresh(tmp_path: Path) -> None:
    path = tmp_path / "hardware-inventory.json"
    first = build_product(
        discovery=[
            {
                "vendor": "icc",
                "sku": "g9000-01",
                "name": "4 Bay 2U SP5 Found",
                "source": "https://www.icc-usa.com/products/g9000-01",
                "envelope": {"supply_w": 500},
            }
        ]
    )
    write_product(first, path)
    second = build_product(discovery=None, previous=read_product(path))
    found = next(row for row in second["lines"] if row["sku"] == "g9000-01")
    assert found["origin"] == "discovery"
    assert found["fields"]["supply_w"] == {"status": "published", "value": 500}
    assert found["hidden"] is True


def test_the_workflows_refresh_the_formal_inventory() -> None:
    paths = [
        "src/signals_hardware/flows/vendor_gather_flow.py",
        "src/signals_hardware/flows/massed_inventory_flow.py",
        "src/signals_hardware/flows/hardware_discovery_flow.py",
        "src/signals_hardware/flows/catalog_space_flow.py",
    ]
    for path in paths:
        text = Path(path).read_text()
        assert "formal_inventory" in text
        assert "refresh(" in text
    discovery = Path("src/signals_hardware/flows/hardware_discovery_flow.py").read_text()
    assert "MassedCompute is not a crawl seed" in discovery
    assert "ACP is used only" not in discovery
    seeds = Path("src/signals_hardware/catalog/discover.py").read_text()
    assert '"vendor": "massed"' not in seeds


def test_the_inventory_page_leads_with_the_servers_we_rack() -> None:
    import re

    body = page(build_product()).decode()
    assert "What we rack" not in body
    assert 'value="colfax" checked' in body
    assert body.find('value="colfax"') < body.find('value="icc"')

    def module(key: str) -> str:
        match = re.search(
            rf'<section class="app-module" id="{key}" data-app="{key}">(.*?)</section>',
            body,
            re.S,
        )
        assert match, key
        return match.group(1)

    assert "gpu_1x_h100" not in module("colfax")
    assert "gpu_1x_h100" not in module("icc")
    assert "gpu_1x_h100" in module("massed")
    assert "ceres-v2" in module("vast")


def test_the_inventory_page_names_the_product() -> None:
    body = page(build_product()).decode()
    assert PRODUCT_ID in body
    assert "MassedCompute" in body
    assert "Physical" in body
    assert "gpu_1x_h100" in body
    assert "An inferred value is not an installed part." in body
    assert "6511P" in body
    assert "EPYC 9255" in body


def test_a_colfax_sku_links_to_its_configurator() -> None:
    body = page(
        {
            "lines": [
                {
                    "vendor": "colfax",
                    "vendor_name": "Colfax",
                    "sku": "CX10860s-X6B2",
                    "name": "CX10860s-X6B2",
                    "source": "https://www.colfax-intl.com/Servers/CX10860s-X6B2",
                    "physical": "height not published",
                    "cpus": "",
                }
            ]
        }
    ).decode()
    assert 'href="https://www.colfax-intl.com/Servers/CX10860s-X6B2"' in body
    assert ">CX10860s-X6B2</a>" in body


