from signals_hardware.catalog.lattice_bill import children, decode_entity
from signals_hardware.catalog.profiles import hardware_profiles


def _by_id(profile):
    return {decode_entity(asset.entity).entity_id: asset for asset in profile.assets}


def test_mi350_can_be_priced_with_or_without_the_liqid_matrix() -> None:
    profile = hardware_profiles()[0]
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


def test_the_dense_worker_is_colfax_and_icc_without_liqid() -> None:
    profile = next(row for row in hardware_profiles() if row.profile_id == "dense-cloudera-worker")
    vendors = {item.vendor for item in profile.components[0].fulfillments}
    assert vendors == {"colfax", "icc"}
    assert all(item.mode == "static" for item in profile.components[0].fulfillments)
    assert profile.components[0].fulfillments[0].price_cents.value == 925_650
    assert not profile.components[0].fulfillments[1].HasField("price_cents")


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
