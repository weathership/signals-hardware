"""Colfax tech-spec sheets publish chassis facts. A range stays a range."""

from signals_hardware.catalog.chassis_spec import apply_sheet, parse_sheet, supply_capacity
from signals_hardware.store import SCHEMA, MemoryStore


def _pairs(*rows: tuple[str, str]) -> list[dict]:
    return [{"label": label, "value": value} for label, value in rows]


E9B2 = _pairs(
    ("Chassis Form Factor", "10U Rackmount"),
    ("Chassis Form Factor", 'Dimension (HxWxD): 17.2" (438.8mm) x 17.6" (438.8mm) x 33.2" (843.28mm)'),
    ("CPU", "Socket SP5 (2x LGA 6096)"),
    ("CPU", "2x AMD EPYC™ 9004/9005 Series Processors"),
    ("CPU", "Supports CPU TDP up to 500W"),
    ("GPU", "Supported GPU"),
    ("GPU", "NVIDIA HGX™ B200 8-GPU Baseboard"),
    ("GPU", "CPU-GPU Interconnect"),
    ("GPU", "PCIe 5.0 x16 CPU-to-GPU Interconnect"),
    ("GPU", "GPU-GPU Interconnect"),
    ("GPU", "NVIDIA NVLink™ with NVSwitch™"),
    ("Memory", "24 DIMM Sockets"),
    ("Memory", "Max Memory (1DPC):"),
    ("Memory", "Up to 9TB 6000MT/s ECC DDR5 RDIMM (AMD EPYC™ 9005)"),
    ("Memory", "Up to 6TB 4800MT/s ECC DDR5 RDIMM (AMD EPYC™ 9004)"),
    ("I/O Expansion", "8x PCIe 5.0 x16 Slots (LP)"),
    ("I/O Expansion", "2x PCIe 5.0 x16 Slots (FHHL)"),
    ("Storage", "Drive Bays"),
    ("Storage", '8x 2.5" hot-swap NVMe + 2x 2.5" hot-swap SATA drive bays'),
    ("Storage", "M.2"),
    ("Storage", "2x M.2 NVMe slots (M-key 22110)"),
    ("Onboard Devices", "Network Controller"),
    ("Onboard Devices", "2x RJ45 10GbE with Intel® X710"),
    ("Input / Output", "1x RJ45 1GbE Dedicated BMC LAN port"),
    ("Power Supply", "6x 5250W Redundant (3+3) Power Supplies"),
    ("Power Supply", "5250W: 200-240Vac / 50-60Hz"),
    ("Power Supply", "80PLUS Titanium Certified"),
    ("System Cooling", "19x 8cm heavy duty fans with optimal fan speed control"),
    ("Management", "SuperCloud Composer"),
    ("Security", "Trusted Platform Module (TPM) 2.0"),
    ("BIOS", "AMI 64MB AMI UEFI"),
)


def test_the_b200_sheet_publishes_height_bays_and_the_working_side() -> None:
    spec = parse_sheet(E9B2)
    assert spec is not None
    assert spec["rack_u"] == 10
    assert spec["dimensions"] == '17.2" (438.8mm) x 17.6" (438.8mm) x 33.2" (843.28mm)'
    assert spec["bays"] == 10
    assert spec["bay_line"] == '8× 2.5" NVMe + 2× 2.5" SATA'
    assert spec["m2"] == 2
    assert spec["supply_w"] == 15750
    assert spec["supply_line"] == "6× 5250 W (3+3)"
    assert spec["cpu_tdp_w"] == 500
    assert "24 DIMM" in spec["memory"]
    assert "up to 9 TB 6000 MT/s (EPYC 9005)" in spec["memory"]
    assert "up to 6 TB 4800 MT/s (EPYC 9004)" in spec["memory"]
    assert "HGX B200" in spec["gpu"]
    assert "NVLink / NVSwitch" in spec["gpu"]
    assert "SuperCloud" not in " ".join(spec["lines"])
    assert spec["identity"].startswith("TPM 2.0")
    assert "438.8mm" in spec["dimensions"]
    assert spec["dimensions"].count("438.8mm") == 2


def test_a_split_bank_is_not_the_nameplate_or_the_sum() -> None:
    assert supply_capacity("6x 5250W Redundant (3+3) Power Supplies") == [15750]
    assert supply_capacity("600W / 650W 1U Redundant Power Supply") == []
    assert supply_capacity("2x 3000W redundant PSUs") == [3000]
    assert supply_capacity("2x 1200W/1600W/2000W/2600W Redundant (1+1)") == []


def test_a_power_range_and_a_per_node_bay_count_stay_off_the_chassis_total() -> None:
    ranged = parse_sheet(
        _pairs(
            ("Chassis Form Factor", "2U Rackmount"),
            ("Storage", "24x 2.5\" hot-swap NVMe drive bays"),
            ("Power Supply", "2x 1200W/1600W/2000W/2600W Redundant (1+1)"),
        )
    )
    assert ranged is not None
    assert ranged["rack_u"] == 2
    assert ranged["bays"] == 24
    assert "supply_w" not in ranged
    assert "1200/1600/2000/2600" in ranged["power_note"]
    per_node = parse_sheet(
        _pairs(
            ("Chassis Form Factor", "2U Rackmount"),
            ("Storage / Node", '6x 2.5" hot-swap NVMe drive bays'),
            ("Power Supply", "2200W Redundant Power Supplies"),
        )
    )
    assert per_node is not None
    assert "bays" not in per_node
    assert "per node" in per_node["bay_phrase"]
    assert per_node["supply_w"] == 2200


def test_the_enclosure_sheet_wins_over_a_one_u_power_supply() -> None:
    spec = parse_sheet(
        _pairs(
            ("Chassis Form Factor", "3U Rackmount"),
            ("Storage", '16x 3.5" hot-swap drive bays'),
            ("Power Supply", "600W / 650W 1U Redundant Power Supply"),
        )
    )
    assert spec is not None
    assert spec["rack_u"] == 3
    assert spec["bays"] == 16
    assert "supply_w" not in spec
    assert "600/650" in spec["power_note"]


def test_two_psu_options_are_not_one_watt_and_a_hybrid_bay_is_not_added() -> None:
    choice = parse_sheet(
        _pairs(
            ("Enclosure", "1U"),
            ("Storage", '4 x 2.5" NVMe/SATA/SAS bays'),
            ("Power Supply", "1+1 redundant 1200W 80 PLUS Platinum PSUs"),
            ("Power Supply", "Or 1+1 redundant 1600W 80 PLUS Titanium PSUs"),
        )
    )
    assert choice is not None
    assert choice["rack_u"] == 1
    assert choice["bays"] == 4
    assert "supply_w" not in choice
    assert "1200" in choice["power_note"] and "1600" in choice["power_note"]
    hybrid = parse_sheet(
        _pairs(
            ("Chassis Form Factor", "4U Rackmount"),
            ("Drive Bays", '24x 3.5" hot-swap SAS/SATA drive bays (6x 2.5" NVMe hybrid)'),
            ("Drive Bays", '2x 2.5" hot-swap SATA drive bays (rear)'),
            ("Drive Bays", "2x M.2 NVMe"),
            ("Power Supply", "1200W Redundant Power Supplies"),
            ("Power Supply", "1000W: 100-127Vac / 50-60Hz"),
            ("Power Supply", "1200W: 200-240Vac / 50-60Hz"),
        )
    )
    assert hybrid is not None
    assert hybrid["bays"] == 26
    assert hybrid["m2"] == 2
    assert "NVMe" not in hybrid["bay_line"]
    assert hybrid["supply_w"] == 1200
    assert "1000 W to 1200 W" in hybrid["power_note"]


def test_a_gen5_bay_line_and_a_split_dimension_label_stay_published() -> None:
    gen = parse_sheet(
        _pairs(
            ("Enclosure", "1U"),
            ("Storage", '12x 2.5" hot-swap SATA/Gen5 NVMe drive bays'),
            ("Power Supply", "1+1 1300W redundant PSUs"),
        )
    )
    assert gen is not None
    assert gen["bays"] == 12
    assert "NVMe" in gen["bay_line"] and "SATA" in gen["bay_line"]
    assert gen["supply_w"] == 1300
    intel = parse_sheet(
        _pairs(
            ("Dimensions (HxWxL)", "1U Rackmount"),
            ("Dimensions (HxWxL)", '1.7" x 17.2" x 30.2"'),
            ("Dimensions (HxWxL)", "43mm x 438.5mm x 767mm"),
            ("Storage Bay", '12 x 2.5" SAS/SATA/NVMe hot swap drive bays'),
            ("Power Supply", "1+1 redundant power, and 2+0 combined power"),
            ("Power Supply", "1 x 1300W or 1600W AC power supply"),
            ("System Fans", "Eight managed 40 mm hot swap capable system fans"),
            ("Security Support", "Trusted platform module 2.0 (accessory option)"),
        )
    )
    assert intel is not None
    assert intel["rack_u"] == 1
    assert intel["bays"] == 12
    assert '1.7" x 17.2" x 30.2"' in intel["dimensions"]
    assert "43mm x 438.5mm x 767mm" in intel["dimensions"]
    assert "supply_w" not in intel
    assert "1300 W or 1600 W" in intel["power_note"]
    assert "Eight 40 mm" in intel["lines"][-2] or any("Eight 40 mm" in line for line in intel["lines"])
    assert "optional TPM 2.0" in intel["identity"]


def test_a_published_range_clears_a_supply_estimate() -> None:
    line = {
        "vendor": "colfax",
        "sku": "CX1265i-NVMe4-S12-X9",
        "published": {},
        "inferred": {},
        "estimates": {"supply_w": 1400, "rack_u": 2},
        "fields": {},
        "hidden": True,
    }
    spec = parse_sheet(
        _pairs(
            ("Dimensions (HxWxL)", "1U Rackmount"),
            ("Storage Bay", '12 x 2.5" SAS/SATA/NVMe hot swap drive bays'),
            ("Power Supply", "1 x 1300W or 1600W AC power supply"),
        )
    )
    apply_sheet(line, spec)
    assert line["fields"]["rack_u"] == {"status": "published", "value": 1}
    assert line["fields"]["supply_w"]["status"] == "missing"
    assert "supply_w" not in line["estimates"]
    assert "supply not published" in line["physical"]


def test_a_sheet_replaces_an_inferred_height() -> None:
    line = {
        "vendor": "colfax",
        "sku": "CX1150a-NVMe5-S4-E9",
        "published": {},
        "inferred": {"rack_u": 4, "bays": 4},
        "estimates": {},
        "fields": {},
        "hidden": True,
    }
    spec = parse_sheet(
        _pairs(
            ("Enclosure", "1U"),
            ("Enclosure", 'Dimension (W x H x D) 17.68" x 1.73" x 33.15" (449 x 43.85 x 842.5 mm)'),
            ("Storage", '4 x 2.5" NVMe/SATA/SAS bays'),
        )
    )
    apply_sheet(line, spec)
    assert line["fields"]["rack_u"] == {"status": "published", "value": 1}
    assert line["published"]["bays"] == 4
    assert "rack_u" not in line["inferred"]
    assert line["physical"].startswith("1U · ")
    assert "842.5 mm" in line["chassis"]["dimensions"]


def test_the_b200_line_names_the_bank_and_the_page_shows_the_sheet() -> None:
    from signals_hardware.catalog.inventory import page

    line = {
        "vendor": "colfax",
        "vendor_name": "Colfax",
        "sku": "CX10860s-E9B2",
        "name": "CX10860s-E9B2",
        "published": {},
        "inferred": {},
        "estimates": {},
        "fields": {},
        "hidden": True,
        "cpus": [],
    }
    apply_sheet(line, parse_sheet(E9B2))
    assert line["physical"] == '10U · 8× 2.5" NVMe + 2× 2.5" SATA · 15750 W · 6× 5250 W (3+3)'
    body = page({"lines": [line]}).decode()
    assert "438.8mm) x 17.6&quot; (438.8mm)" in body or '17.6" (438.8mm)' in body
    assert "6× 5250 W (3+3)" in body
    assert "SuperCloud" not in body
    store = MemoryStore()
    store.save_chassis("signals-hardware:colfax:cx10860s-e9b2", line["chassis"])
    assert store.chassis_for("signals-hardware:colfax:cx10860s-e9b2")["supply_w"] == 15750
    assert "CREATE TABLE IF NOT EXISTS server_chassis" in SCHEMA
