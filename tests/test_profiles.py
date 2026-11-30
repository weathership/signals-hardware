from signals_hardware.catalog.lattice_bill import children, decode_entity
from signals_hardware.catalog.profiles import hardware_profiles


def _by_id(profile):
    return {decode_entity(asset.entity).entity_id: asset for asset in profile.assets}


def _specs(row) -> dict[str, str]:
    return {item.label: item.value for item in row.specs}


def test_mi350_can_be_priced_with_or_without_the_liqid_matrix() -> None:
    profile = next(row for row in hardware_profiles() if row.profile_id == "mi350-inference")
    assert profile.profile_id == "mi350-inference"
    modes = {item.mode for component in profile.components for item in component.fulfillments}
    assert modes == {"static", "composable"}
    fabric = next(row for row in profile.components if row.role == "fabric")
    assert fabric.fulfillments[0].vendor_specific is True
    assert fabric.fulfillments[0].price_cents.value == 280_950_00
    gpu = next(row for row in profile.components if row.role == "gpu")
    assert gpu.accelerator.product == "AMD Instinct MI350P"
    assert gpu.accelerator.memory[0].kind == "HBM3E"
    assert gpu.accelerator.memory[0].gibibytes.value == 144
    colfax_gpu = next(item for item in gpu.fulfillments if item.vendor == "colfax")
    assert not colfax_gpu.HasField("price_cents")
    assets = _by_id(profile)
    static = "signals-hardware:profile:mi350-static"
    composable = "signals-hardware:profile:mi350-composable"
    hba = "signals-hardware:liqid:hba"
    card = "signals-hardware:liqid:mi350p"
    assert card in children_of(assets, static)
    assert hba not in children_of(assets, static)
    assert {card, hba, "signals-hardware:liqid:ex-series"} <= set(children_of(assets, composable))


def test_the_base_cluster_is_cpu_only_and_keeps_each_vendor_spec() -> None:
    profile = next(row for row in hardware_profiles() if row.profile_id == "cloudera-base-cpu")
    assert hardware_profiles()[0].profile_id == "cloudera-base-cpu"
    worker = next(row for row in profile.components if row.role == "worker")
    by_sku = {item.sku: item for item in worker.fulfillments}
    assert set(by_sku) == {"CX22865g-X6", "CX21460s-NVMe4-E9", "M-02413I-001-V10", "M-02414A-001-V10"}
    assert "2x Intel Xeon 6 per node" in _specs(by_sku["CX22865g-X6"])["cpu"]
    assert "1x Intel Xeon 6 per node" in _specs(by_sku["M-02413I-001-V10"])["cpu"]
    assert "1x AMD EPYC 9005 per node" in _specs(by_sku["M-02414A-001-V10"])["cpu"]
    assert "cores" not in _specs(by_sku["CX22865g-X6"])
    assert "does not open" in _specs(by_sku["CX22865g-X6"])["configuration"]
    assert "84" in _specs(by_sku["CX21460s-NVMe4-E9"])["cpu_cores"]
    assert by_sku["CX22865g-X6"].price_cents.value == 925_650
    assert not by_sku["M-02413I-001-V10"].HasField("price_cents")
    utility = next(row for row in profile.components if row.role == "utility")
    assert utility.fulfillments[0].sku == "CX1150s-S4-X6"
    icc_1u = next(item for item in utility.fulfillments if item.sku == "S1206-01")
    assert _specs(icc_1u)["system_gb"] == "256"
    assert "1U, 1 node" in _specs(icc_1u)["form"]
    assert "Not an HA master" in _specs(utility.fulfillments[0])["role"]
    assert "144" in _specs(utility.fulfillments[0])["cpu_cores"]
    assert "24 TB" in _specs(utility.fulfillments[0])["drive_menu"]
    assert all(item.mode == "static" for component in profile.components for item in component.fulfillments)
    assert "liqid" not in {item.vendor for component in profile.components for item in component.fulfillments}
    assert "M-02414A-001-V10" in {item.sku for item in worker.fulfillments}
    storage = next(row for row in profile.components if row.role == "storage")
    stored = {item.sku: _specs(item) for item in storage.fulfillments}
    assert "2x AMD EPYC 9005, SP5" in stored["S-02124A-002-V10"]["cpu"]
    assert stored["S-02124A-002-V10"]["network"] == "2x RJ45 1GbE"
    assert "2x Intel Xeon 6, LGA 4710" in stored["S-02123I-001-V10"]["cpu"]
    assert "26 NVMe" in stored["S-02123I-001-V10"]["drives"]
    assert all(not item.HasField("price_cents") for item in storage.fulfillments)
    amd = next(row for row in profile.components if row.role == "amd-server")
    amd_specs = _specs(amd.fulfillments[0])
    assert amd.fulfillments[0].sku == "G4101-01"
    assert "EPYC 9005" in amd_specs["cpu"]
    assert "12 DDR5 DIMM sockets" in amd_specs["memory"]
    assert amd_specs["system_gb"] == "256"
    assert amd_specs["expansion"] == "6 full-height x16 slots"
    assert "dimm size" not in amd_specs
    assert not amd.fulfillments[0].HasField("price_cents")


def test_the_hgx_baseboard_is_not_a_liqid_device() -> None:
    profile = next(row for row in hardware_profiles() if row.profile_id == "hgx-b200-static")
    assert {item.mode for item in profile.components[0].fulfillments} == {"static"}
    assert profile.components[0].accelerator.architecture == "Blackwell"
    assert "matrix" in profile.cloudera.lower() or "not a liqid" in profile.cloudera.lower()


def children_of(assets, entity_id: str) -> list[str]:
    row = decode_entity(assets[entity_id].entity)

    class Holder:
        entity = row

    return children(Holder())
