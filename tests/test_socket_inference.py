from signals_hardware.catalog.socket_inference import (
    assemble,
    can_host_base,
    certificate,
    classify_listing,
    fit_rack,
    infer,
    published_positions,
    store,
)


def test_hermit_reads_each_tenstorrent_category_and_rejects_a_card_that_is_a_server() -> None:
    from signals_hardware.catalog.socket_inference import category_probe, tenstorrent_specs

    specs = tenstorrent_specs()
    assert specs["consistent"] is True
    assert specs["servers"]["galaxy"]["rack_u"] == 6
    assert specs["servers"]["galaxy"]["supply_w"] == 12000
    assert specs["servers"]["galaxy"]["dram_gib"] == 1024
    assert specs["servers"]["galaxy"]["sram_tenths"] == 62
    assert specs["servers"]["loudbox"] == {"rack_u": 4, "supply_w": 4000, "dram_gib": None, "sram_mb": None, "sram_tenths": None, "ddr5_gib": 768, "tensix_cores": None}
    assert specs["workstations"]["quietbox"]["sram_mb"] == 720
    assert specs["workstations"]["quietbox"]["dram_gib"] == 128
    assert specs["workstations"]["quietbox"]["tensix_cores"] == 480
    assert specs["workstations"]["quietbox"]["rack_u"] is None
    assert specs["cards"]["p100a"]["dram_gib"] == 28
    assert specs["cards"]["p150a"]["dram_gib"] == 32
    assert specs["cards"]["p150a"]["supply_w"] == 300
    assert specs["cards"]["p150a"]["sram_mb"] == 180
    assert specs["cards"]["p150a"]["tensix_cores"] == 120
    assert category_probe() is False


def test_a_partial_harvest_stays_partial_until_the_class_is_entailed() -> None:
    from signals_hardware.catalog.socket_inference import classify_harvest

    partial = classify_harvest("TenstorrentServer", {"rackUnits": 6}, {"hasArchitecture": "Blackhole"})
    assert partial["consistent"] is True
    assert "GalaxySystem" not in partial["classes"]
    assert "supplyWatts" not in partial["entailed"]
    full = classify_harvest(
        "TenstorrentServer",
        {"rackUnits": 6, "supplyWatts": 12000, "dramGibibytes": 1024, "sramTenths": 62},
        {"hasArchitecture": "Blackhole"},
    )
    assert "GalaxySystem" in full["classes"]
    filled = classify_harvest("GalaxySystem")
    assert filled["entailed"]["rackUnits"] == 6
    assert filled["entailed"]["supplyWatts"] == 12000
    assert filled["entailed"]["dramGibibytes"] == 1024
    assert filled["entailed"]["sramTenths"] == 62


def test_hermit_rejects_a_deployment_that_is_both_hosted_and_onsite() -> None:
    from signals_hardware.catalog.socket_inference import deployment_probe

    assert deployment_probe() is False


def test_hermit_entails_the_galaxy_physical_specification_and_rejects_a_gpu() -> None:
    from signals_hardware.catalog.socket_inference import galaxy_physical, galaxy_probe

    spec = galaxy_physical()
    assert spec["consistent"] is True
    assert spec["rack_u"] == 6
    assert spec["supply_w"] == 12000
    assert spec["dram_gib"] == 1024
    assert spec["sram_tenths"] == 62
    assert galaxy_probe("gpu") is False
    assert galaxy_probe("server") is False
    assert galaxy_probe("short") is False


def test_the_public_sheet_uses_the_same_socket_entailments() -> None:
    import json
    from pathlib import Path

    sheet = json.loads(Path("workers/zcfg/src/socket.json").read_text())
    epyc = infer("SP5", "EPYC 9005")
    xeon = infer("LGA 4710", "Xeon 6")
    assert sheet["epyc9005"]["memory_kinds"] == epyc["memory_kinds"]
    assert sheet["epyc9005"]["module_gb"] == epyc["module_gb"]
    assert sheet["epyc9005"]["cores"] == epyc["cores"]
    assert sheet["xeon6"]["cores"] == xeon["cores"]
    assert sheet["xeon6"]["module_gb"] == xeon["module_gb"]
    assert 96 not in sheet["epyc9005"]["module_gb"]


def test_an_sp5_epyc_9005_server_inherits_the_turin_menu_and_the_socket_memory() -> None:
    found = infer("SP5", "EPYC 9005")
    assert found["supported"] is True
    assert found["memory_kinds"] == ["DDR5 LRDIMM", "DDR5 RDIMM"]
    assert found["cores"] == [8, 16, 24, 32, 36, 48, 64, 72, 96, 128, 144, 160, 192]
    assert 96 not in found["module_gb"]
    assert found["module_gb"] == [16, 32, 64, 128]
    assert found["common_sp5_cores"] == [16, 24, 32, 48, 64]
    assert found["common_sp5_module_gb"] == [16, 32, 64, 128]


def test_xeon_6_does_not_inherit_epyc_core_counts() -> None:
    found = infer("LGA 4710", "Xeon 6")
    assert 84 not in found["cores"]
    assert 144 in found["cores"]
    assert found["memory_kinds"] == ["DDR5 LRDIMM", "DDR5 RDIMM"]
    assert 96 in found["module_gb"]


def test_an_icc_epyc_9005_listing_entails_the_turin_core_counts() -> None:
    found = classify_listing("2x AMD EPYC 9005, SP5")
    assert found is not None
    assert found["cores"] == [8, 16, 24, 32, 36, 48, 64, 72, 96, 128, 144, 160, 192]
    assert found["memory_kinds"] == ["DDR5 LRDIMM", "DDR5 RDIMM"]
    assert "installed" not in found


def test_an_unknown_socket_is_not_inferred() -> None:
    assert infer("SP3", "EPYC 9005")["supported"] is False


def test_a_server_is_its_socket_its_processor_and_its_dimm() -> None:
    turin = assemble("SP5", "EPYC 9005", "bus-6400")
    xeon = assemble("LGA 4710", "Xeon 6", "bus-5600")
    assert turin["consistent"] is True
    assert turin["hosts"] == ["SP5Host", "TurinHost"]
    assert xeon["consistent"] is True
    assert xeon["hosts"] == ["LGA4710Host", "Xeon6Host"]
    assert assemble("SP5", "EPYC 9004", "bus-6400")["consistent"] is False
    assert assemble("SP5", "EPYC 9005", "bus-4800")["consistent"] is False
    assert assemble("SP5", "Xeon 6")["consistent"] is False
    assert assemble("LGA 4710", "EPYC 9005")["consistent"] is False
    assert infer("SP5", "Xeon 6")["supported"] is False


def test_published_bays_accept_only_their_drives_and_disks() -> None:
    assert published_positions("CX2275s-NVMe4-S24-E9") == {"bays": {"nvme": 24, "sata": 0}, "slots": {"m2": 2}}
    assert published_positions("CX21460s-NVMe4-E9") == {"bays": {"nvme": 6, "sata": 0}, "slots": {"m2": 2}}
    assert published_positions("CX1150s-S4-X6") == {"bays": {"nvme": 0, "sata": 4}, "slots": {"m2": 2}}
    assert store("CX2275s-NVMe4-S24-E9", [("nvme", "15.36 TB", "CX2275s-nvme-1")])["hosts"] == ["CX2275sHost"]
    assert store("CX21460s-NVMe4-E9", [("m2", "960 GB", "CX21460s-m2-1")])["hosts"] == ["CX21460sHost"]
    assert store("CX1150s-S4-X6", [("sata", "16 TB", "CX1150s-sata-1")])["hosts"] == ["CX1150sHost"]
    assert store("CX2275s-NVMe4-S24-E9", [("sata", "16 TB", "CX1150s-sata-1")])["consistent"] is False
    assert store("CX2275s-NVMe4-S24-E9", [("nvme", "16 TB", "CX2275s-nvme-1")])["consistent"] is False
    assert store("CX21460s-NVMe4-E9", [("m2", "1920 GB", "CX21460s-m2-1")])["consistent"] is False
    assert store("CX2275s-NVMe4-S24-E9", [("nvme", "15.36 TB", "CX21460s-nvme-1")])["consistent"] is False
    assert store(
        "CX1150s-S4-X6",
        [("sata", "16 TB", "CX1150s-sata-1"), ("sata", "8 TB", "CX1150s-sata-1")],
    )["consistent"] is False


def test_an_m2_module_occupies_a_slot_and_not_a_bay() -> None:
    both = store(
        "CX2275s-NVMe4-S24-E9",
        [("nvme", "15.36 TB", "CX2275s-nvme-1"), ("m2", "960 GB", "CX2275s-m2-1")],
    )
    assert both["consistent"] is True
    assert both["hosts"] == ["CX2275sHost"]
    assert store("CX2275s-NVMe4-S24-E9", [("m2", "960 GB", "CX2275s-nvme-1")])["consistent"] is False
    assert store("CX2275s-NVMe4-S24-E9", [("nvme", "1.92 TB", "CX2275s-m2-1")])["consistent"] is False
    assert store("CX2275s-NVMe4-S24-E9", [("m2", "960 GB", "example-dimm-slot")])["consistent"] is False
    assert store("CX2275s-NVMe4-S24-E9", [("m2", "960 GB", "example-pcie-slot")])["consistent"] is False


def test_the_solver_packs_the_units_hermit_publishes() -> None:
    from signals_hardware.catalog.pareto import rack_capacities
    from signals_hardware.catalog.socket_inference import rack_region

    plain = rack_region(False)
    taken = rack_region(True)
    assert rack_capacities(1, False) == [len(plain["units"])]
    assert rack_capacities(1, True) == [len(taken["free"])]
    assert rack_capacities(3, True) == [len(taken["free"]), len(plain["units"]), len(plain["units"])]
    assert set(taken["reserved"]).isdisjoint(taken["free"])
    assert set(taken["reserved"]) | set(taken["free"]) == set(plain["units"])
    packed = fit_rack([21, 21], yard=False)
    assert packed["consistent"] is True
    used = [unit for row in packed["assignment"] for unit in row]
    assert len(used) == len(set(used)) == 42
    assert set(used) <= set(plain["units"])


def test_a_selected_yard_reserves_two_units_under_inference() -> None:
    assert fit_rack(42, yard=False)["consistent"] is True
    assert fit_rack(40, yard=True)["consistent"] is True
    assert fit_rack(41, yard=True)["consistent"] is False
    assert fit_rack(42, yard=True)["consistent"] is False
    assert fit_rack(43, yard=False)["consistent"] is False
    assert fit_rack([21, 21], yard=False)["consistent"] is True
    assert fit_rack([22, 21], yard=False)["consistent"] is False
    assert fit_rack([20, 20], yard=True)["consistent"] is True
    assert fit_rack([21, 20], yard=True)["consistent"] is False


def test_hermit_certifies_the_socket_module_and_the_base_services() -> None:
    verdict = certificate()
    assert verdict["consistent"] is True
    assert verdict["reasoner"] == "HermiT"
    assert verdict["unsatisfiable_classes"] == 0
    assert verdict["xeon6_hosts_base"] is True
    assert verdict["epyc9005_hosts_base"] is True
    assert can_host_base("SP5", "EPYC 9005") is True
    assert can_host_base("SP3", "EPYC 9005") is False
