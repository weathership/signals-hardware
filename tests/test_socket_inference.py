from signals_hardware.catalog.socket_inference import assemble, can_host_base, certificate, classify_listing, infer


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


def test_hermit_certifies_the_socket_module_and_the_base_services() -> None:
    verdict = certificate()
    assert verdict["consistent"] is True
    assert verdict["reasoner"] == "HermiT"
    assert verdict["unsatisfiable_classes"] == 0
    assert verdict["xeon6_hosts_base"] is True
    assert verdict["epyc9005_hosts_base"] is True
    assert can_host_base("SP5", "EPYC 9005") is True
    assert can_host_base("SP3", "EPYC 9005") is False
