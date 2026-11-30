from signals_hardware.catalog.alignment import align_base_cluster
from signals_hardware.catalog.lattice_bill import entity, measure


def _system(vendor: str, sku: str, name: str, specs: list[tuple[str, str]]):
    node = entity(
        vendor=vendor,
        sku=sku,
        name=name,
        platform_type="compute",
        specific_type=sku,
        data_type=vendor,
        source_id=f"https://example.test/{sku}",
        source_update_time="2026-11-30T00:00:00+00:00",
    )
    measure(node, specs=[{"label": label, "value": value} for label, value in specs])
    return node


def test_xeon_workers_align_across_vendors_when_the_socket_count_differs() -> None:
    colfax = _system(
        "colfax",
        "CX22865g-X6",
        "2U 4 nodes",
        [("CPU / Node", "2x Intel Xeon 6 processors"), ("Memory / Node", "16x DIMM sockets"), ("Enclosure", "2U 4 Nodes")],
    )
    icc = _system(
        "icc",
        "M-02413I-001-V10",
        "2U 4-node",
        [("Form Factor", "2U"), ("Nodes", "4 Nodes"), ("CPU", "1x Intel Xeon 6"), ("Memory Slots", "16x DIMM Slots")],
    )
    rows = align_base_cluster([colfax, icc])
    assert len(rows) == 1
    assert rows[0].role == "worker"
    assert rows[0].family == "xeon6"
    assert {item.sku for item in rows[0].vendors} == {"CX22865g-X6", "M-02413I-001-V10"}
    assert "socket count differs" in rows[0].differences


def test_a_gpu_baseboard_is_not_a_base_cluster_match() -> None:
    gpu = _system("colfax", "CX10860s-E9B2", "HGX B200", [("CPU", "2x AMD EPYC 9005"), ("Enclosure", "10U")])
    storage = _system(
        "icc",
        "S-02124A-002-V10",
        "2U storage",
        [("Form Factor", "2U"), ("CPU", "2x AMD EPYC 9005"), ("Total Drive Bays", "24 Total Drive Bays")],
    )
    rows = align_base_cluster([gpu, storage])
    assert [row.role for row in rows] == ["gpu"]
    assert rows[0].family == "hgx-b200"
    assert "base CPU servers" in rows[0].differences


def test_an_inference_rack_keeps_the_cpu_pair_and_adds_the_gpu_system() -> None:
    worker = _system(
        "colfax",
        "CX22865g-X6",
        "2U 4 nodes",
        [("CPU / Node", "2x Intel Xeon 6 processors"), ("Enclosure", "2U 4 Nodes")],
    )
    other = _system(
        "icc",
        "M-02413I-001-V10",
        "2U 4-node",
        [("Form Factor", "2U"), ("Nodes", "4 Nodes"), ("CPU", "1x Intel Xeon 6")],
    )
    gpu = _system("colfax", "CX10860s-E9B2", "HGX B200", [("CPU", "2x AMD EPYC 9005")])
    roles = {row.role for row in align_base_cluster([worker, other, gpu])}
    assert roles == {"worker", "gpu"}


def test_storage_servers_align_on_the_same_socket_and_bay_class() -> None:
    colfax = _system(
        "colfax",
        "CX2275s-NVMe4-S24-E9",
        "2U rackmount",
        [("CPU", "2x AMD EPYC 9005 Series Processors"), ("Memory", "24x DIMM sockets"), ("Drive Bays", "24x 2.5 inch hot-swap NVMe drive bays")],
    )
    icc = _system(
        "icc",
        "S-02124A-002-V10",
        "2U",
        [("Form Factor", "2U"), ("CPU", "2x AMD EPYC 9005"), ("Memory Slots", "24x DIMM Slots"), ("Total Drive Bays", "24 Total Drive Bays")],
    )
    rows = align_base_cluster([colfax, icc])
    assert len(rows) == 1
    assert rows[0].role == "storage"
    assert rows[0].differences == ""
