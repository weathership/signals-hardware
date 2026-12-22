from signals_hardware.catalog.compose import compose, designs, stock
from signals_hardware.catalog.lattice_bill import entity, measure, relate
from signals_hardware.catalog.prices import liqid_msrp_cents
from signals_hardware.catalog.profiles import CAPTURED_AT
from signals_hardware.hwpb.signals.hardware.v1 import lattice_snapshot_pb2 as snap


def _node(vendor: str, sku: str, *, rack_u: int, power_w: int, price: int | None = None, devices: int | None = None, meter: str = ""):
    row = entity(
        vendor=vendor,
        sku=sku,
        name=sku,
        platform_type="compute",
        specific_type=sku,
        data_type=vendor,
        source_id=f"https://example.test/{sku}",
        source_update_time=CAPTURED_AT,
    )
    specs = [{"label": "gpus", "value": str(devices)}] if devices else None
    measure(row, price_cents=price, price_meter="capital" if price else meter, power_w=power_w, rack_u=rack_u, specs=specs)
    return row


def _profile(rows: list[tuple[str, str, str]]) -> snap.HardwareProfile:
    profile = snap.HardwareProfile(profile_id="test")
    for role, vendor, sku in rows:
        component = profile.components.add(role=role)
        component.fulfillments.add(vendor=vendor, sku=sku)
    return profile


def _shelf(*nodes, roles: list[tuple[str, str, str]]) -> snap.VendorSnapshot:
    record = snap.VendorSnapshot(captured_at=CAPTURED_AT)
    record.profiles.append(_profile(roles))
    record.assets.extend(node.pack() for node in nodes)
    return record


def _base():
    worker = _node("colfax", "worker-a", rack_u=30, power_w=1000, price=100_000)
    other = _node("icc", "worker-b", rack_u=30, power_w=1000)
    storage = _node("icc", "storage-a", rack_u=2, power_w=800, price=50_000)
    utility = _node("colfax", "utility-a", rack_u=1, power_w=200, price=10_000)
    roles = [
        ("worker", "colfax", "worker-a"),
        ("worker", "icc", "worker-b"),
        ("storage", "icc", "storage-a"),
        ("utility", "colfax", "utility-a"),
    ]
    return _shelf(worker, other, storage, utility, roles=roles), worker


def test_a_selected_yard_reserves_two_rack_units() -> None:
    worker = _node("colfax", "worker-a", rack_u=41, power_w=1000, price=100_000)
    shelf = _shelf(worker, roles=[("worker", "colfax", "worker-a")])
    request = {
        "racks": 1,
        "worker_systems": 1,
        "master_hosts": 0,
        "utility_hosts": 0,
        "storage_hosts": 0,
        "gateway_hosts": 0,
    }
    assert compose(shelf, request)["feasible"] is True
    reserved = compose(shelf, {**request, "rsl": True})
    assert reserved["feasible"] is False
    assert "40U" in reserved["summary"]
    assert "yard reserves 2U" in reserved["summary"]


def test_one_rack_cannot_hold_two_tall_workers() -> None:
    shelf, _worker = _base()
    bill = compose(shelf, {"racks": 1, "worker_systems": 2})
    assert bill["feasible"] is False
    assert "42U" in bill["summary"]


def test_two_racks_pack_the_workers_and_keep_the_option_price_off_the_parent() -> None:
    worker = _node("colfax", "worker-a", rack_u=30, power_w=1000, price=100_000)
    slot = entity(
        vendor="colfax",
        sku="worker-a:cpu",
        name="CPU",
        platform_type="compute",
        specific_type="cpu",
        data_type="colfax",
        source_id="https://example.test/worker-a",
        source_update_time=CAPTURED_AT,
    )
    expensive = entity(
        vendor="colfax",
        sku="worker-a:opt:zzz",
        name="zzz",
        platform_type="compute",
        specific_type="zzz",
        data_type="colfax",
        source_id="https://example.test/worker-a",
        source_update_time=CAPTURED_AT,
    )
    cheap_name = entity(
        vendor="colfax",
        sku="worker-a:opt:aaa",
        name="aaa",
        platform_type="compute",
        specific_type="aaa",
        data_type="colfax",
        source_id="https://example.test/worker-a",
        source_update_time=CAPTURED_AT,
    )
    measure(expensive, price_cents=80_000, price_meter="capital")
    relate(worker, slot)
    relate(slot, expensive)
    relate(slot, cheap_name)
    other = _node("icc", "worker-b", rack_u=30, power_w=1100)
    storage = _node("icc", "storage-a", rack_u=2, power_w=800, price=50_000)
    utility = _node("colfax", "utility-a", rack_u=1, power_w=200, price=10_000)
    shelf = _shelf(
        worker,
        slot,
        expensive,
        cheap_name,
        other,
        storage,
        utility,
        roles=[
            ("worker", "colfax", "worker-a"),
            ("worker", "icc", "worker-b"),
            ("storage", "icc", "storage-a"),
            ("utility", "colfax", "utility-a"),
        ],
    )
    bill = compose(
        shelf,
        {"racks": 2, "worker_hosts": 2, "utility_hosts": 2, "gateway_hosts": 0, "storage_hosts": 1, "master_hosts": 0},
    )
    assert bill["feasible"] is True
    assert bill["sub_megawatt"] is True
    assert bill["racks_used"] == 2
    assert bill["published_cents"] == 2 * 100_000 + 50_000 + 2 * 10_000
    workers = [row for row in bill["lines"] if row["role"] == "worker"]
    assert {row["sku"] for row in workers} == {"worker-a"}
    assert sum(row["quantity"] for row in workers) == 2
    assert {row["rack"] for row in workers} == {1, 2}
    assert workers[0]["options"] == [{"slot": "CPU", "choice": "aaa", "alternatives": 1}]
    assert {row["sku"] for row in bill["alternates"]} == {"worker-b"}
    assert bill["gaps"] == []


def test_inference_adds_gpu_systems_without_removing_the_workers() -> None:
    worker = _node("colfax", "worker-a", rack_u=2, power_w=1000, price=100_000)
    storage = _node("icc", "storage-a", rack_u=2, power_w=800, price=50_000)
    utility = _node("colfax", "utility-a", rack_u=1, power_w=200, price=10_000)
    gpu = _node("liqid", "gpu-4", rack_u=6, power_w=4950, price=280_950_00, devices=4)
    shelf = _shelf(
        worker,
        storage,
        utility,
        gpu,
        roles=[
            ("worker", "colfax", "worker-a"),
            ("storage", "icc", "storage-a"),
            ("utility", "colfax", "utility-a"),
            ("gpu", "liqid", "gpu-4"),
        ],
    )
    small = {"worker_hosts": 2, "utility_hosts": 2, "gateway_hosts": 0, "storage_hosts": 1, "master_hosts": 0}
    quiet = compose(shelf, {"racks": 1, **small})
    assert quiet["feasible"] is True
    assert all(row["role"] != "gpu" for row in quiet["lines"])
    armed = compose(shelf, {"racks": 3, "inference": True, "gpu_units": 8, **small})
    assert armed["feasible"] is True
    assert sum(row["quantity"] for row in armed["lines"] if row["role"] == "worker") == 2
    assert sum(row["quantity"] for row in armed["lines"] if row["role"] == "gpu") == 2
    assert armed["published_power_w"] < 1_000_000
    assert "inside those racks" in armed["summary"]


def test_a_megawatt_of_workers_is_refused() -> None:
    worker = _node("colfax", "worker-a", rack_u=2, power_w=600_000, price=100)
    storage = _node("icc", "storage-a", rack_u=2, power_w=100, price=100)
    utility = _node("colfax", "utility-a", rack_u=1, power_w=100, price=100)
    shelf = _shelf(
        worker,
        storage,
        utility,
        roles=[
            ("worker", "colfax", "worker-a"),
            ("storage", "icc", "storage-a"),
            ("utility", "colfax", "utility-a"),
        ],
    )
    bill = compose(
        shelf,
        {"racks": 4, "worker_hosts": 2, "utility_hosts": 2, "gateway_hosts": 0, "storage_hosts": 1, "master_hosts": 0},
    )
    assert bill["feasible"] is True
    assert bill["sub_megawatt"] is False
    assert bill["over_w"] == bill["published_power_w"] - 1_000_000
    assert "over the 1 MW target" in bill["summary"]


def _galaxy_qty(bill: dict) -> int:
    return sum(row["quantity"] for row in bill["lines"] if row["sku"] == "TENSTORRENT-GALAXY")


def test_galaxy_count_follows_the_workload_and_the_configuration() -> None:
    from math import ceil

    from signals_hardware.catalog.budget import ML4_FP8_GB
    from signals_hardware.catalog.extensions import active_bf4_gb
    from signals_hardware.catalog.socket_inference import galaxy_physical

    spec = galaxy_physical()
    fit = max(ceil(ML4_FP8_GB / spec["dram_gib"]), ceil(active_bf4_gb() * 10 / spec["sram_tenths"]))
    worker = _node("colfax", "worker-a", rack_u=2, power_w=1000, price=100)
    storage = _node("icc", "storage-a", rack_u=2, power_w=100, price=100)
    utility = _node("colfax", "utility-a", rack_u=1, power_w=100, price=100)
    gpu = _node("liqid", "gpu-4", rack_u=2, power_w=1000, devices=4)
    shelf = _shelf(
        worker,
        storage,
        utility,
        gpu,
        roles=[
            ("worker", "colfax", "worker-a"),
            ("storage", "icc", "storage-a"),
            ("utility", "colfax", "utility-a"),
            ("gpu", "liqid", "gpu-4"),
        ],
    )
    seats = {"worker_systems": 1, "utility_hosts": 1, "gateway_hosts": 0, "storage_hosts": 1, "master_hosts": 0, "gpu_units": 0}
    quiet = compose(shelf, {"racks": 2, "tenstorrent": True, "graph_analysis": True, **seats})
    assert quiet["feasible"] is True
    assert _galaxy_qty(quiet) == 0
    assert "Intended workloads: graph analysis" in quiet["summary"]
    roomy = compose(shelf, {"racks": 2, "inference": True, "data_science": True, "tenstorrent": True, **seats})
    assert roomy["feasible"] is True
    assert _galaxy_qty(roomy) == fit
    assert all(row["role"] == "appliance" for row in roomy["lines"] if row["sku"] == "TENSTORRENT-GALAXY")
    assert "Intended workloads: inference, data science" in roomy["summary"]
    supply = next(row for row in roomy["power_graph"] if row["label"] == "Supply")
    body = sum(row["quantity"] * row["power_w"] for row in roomy["lines"] if row["sku"] != "TENSTORRENT-GALAXY" and row["role"] != "gpu")
    assert supply["watts"] == body
    tight = _shelf(
        _node("colfax", "worker-a", rack_u=20, power_w=1000, price=100),
        _node("icc", "storage-a", rack_u=2, power_w=100, price=100),
        _node("colfax", "utility-a", rack_u=1, power_w=100, price=100),
        _node("liqid", "gpu-4", rack_u=4, power_w=1000, devices=4),
        roles=[
            ("worker", "colfax", "worker-a"),
            ("storage", "icc", "storage-a"),
            ("utility", "colfax", "utility-a"),
            ("gpu", "liqid", "gpu-4"),
        ],
    )
    packed = compose(tight, {"racks": 1, "inference": True, "tenstorrent": True, **seats})
    assert packed["feasible"] is True
    assert 0 < _galaxy_qty(packed) < fit
    assert any("asks for" in gap for gap in packed["gaps"])
    heavy = _shelf(
        _node("colfax", "worker-a", rack_u=2, power_w=980_000, price=100),
        _node("icc", "storage-a", rack_u=2, power_w=1000, price=100),
        _node("colfax", "utility-a", rack_u=1, power_w=1000, price=100),
        _node("liqid", "gpu-4", rack_u=2, power_w=1000, devices=4),
        roles=[
            ("worker", "colfax", "worker-a"),
            ("storage", "icc", "storage-a"),
            ("utility", "colfax", "utility-a"),
            ("gpu", "liqid", "gpu-4"),
        ],
    )
    limited = compose(heavy, {"racks": 2, "inference": True, "tenstorrent": True, **seats})
    assert limited["feasible"] is True
    assert _galaxy_qty(limited) == 1
    assert limited["sub_megawatt"] is True


def test_galaxy_stays_an_appliance_beside_the_composed_gpu() -> None:
    shelf = stock(snap.VendorSnapshot(captured_at=CAPTURED_AT))
    served = compose(shelf, {"racks": 2, "inference": True, "gpu_units": 4, "tenstorrent": True, "cai": True, "base": True})
    assert served["feasible"] is True
    assert all(row["role"] == "appliance" for row in served["lines"] if row["sku"] == "TENSTORRENT-GALAXY")
    gpu = next(row for row in served["power_graph"] if row["label"] == "GPU")
    supply = next(row for row in served["power_graph"] if row["label"] == "Supply")
    assert gpu["watts"] == 15750
    body = sum(row["quantity"] * row["power_w"] for row in served["lines"] if row["sku"] != "TENSTORRENT-GALAXY" and row["role"] != "gpu")
    assert supply["watts"] == body
    assert "Intended workloads: inference, CAI" in served["summary"]
    pooled = compose(
        shelf,
        {"racks": 2, "inference": True, "gpu_units": 4, "liqid": True, "gpus": 4, "tenstorrent": True, "cai": True, "weathership": True, "base": True},
    )
    roles = {row["sku"] for row in pooled["lines"] if row["role"] == "gpu"}
    assert "mi350-composable" in roles
    assert "CX10860s-E9B2" not in roles
    assert "The solver places" in pooled["summary"]


def test_the_power_heuristic_follows_the_discovered_inventory() -> None:
    from signals_hardware.catalog.power_heuristic import draw, merge_parts, population

    from signals_hardware.catalog.compose import load_shelf, optimize

    bill = optimize({"racks": 1}, load_shelf())
    pop = population(bill["lines"])
    cpu_w, memory_w = draw(pop)
    assert pop["sockets"] > 0 and pop["dimm_slots"] > 0
    assert cpu_w == pop["sockets"] * 270
    assert memory_w == pop["dimm_slots"] * 10
    grown = merge_parts(None, [{"cpus": [{"name": "Xeon 6738P", "cores": 32, "tdp_w": 270}], "dimms": [{"name": "128GB DDR5 RDIMM", "gb": 128, "watts": 10}]}, {"cpus": [{"name": "Xeon 6780E", "cores": 144, "tdp_w": 330}]}])
    moved, same_memory = draw(pop, grown)
    assert moved != cpu_w
    assert same_memory == memory_w
    assert draw({"sockets": 1, "dimm_slots": 8}, {"cpus": [], "dimms": []}) == (0, 0)


def test_the_phone_chart_is_the_one_rack_solution() -> None:
    import json
    from pathlib import Path

    from signals_hardware.catalog.compose import load_shelf, optimize

    charts = json.loads(Path("workers/zcfg/src/charts.json").read_text())
    bill = optimize({"racks": 1}, load_shelf())
    assert charts["1|0|0|0|0"]["graph"] == bill["power_graph"]
    supply = next(row for row in charts["1|0|0|0|0"]["graph"] if row["label"] == "Supply")
    assert supply["watts"] == 37500
    assert supply["published"] is True
    assert charts["1|0|0|0|0"]["population"]["sockets"] > 0


def test_the_liqid_stop_is_an_estimated_gpu_on_the_chart() -> None:
    from signals_hardware.catalog.compose import optimize

    shelf = stock(snap.VendorSnapshot(captured_at=CAPTURED_AT))
    plain = optimize({"racks": 2, "inference": True, "gpu_units": 4, "liqid": True}, shelf)
    sized = optimize({"racks": 2, "inference": True, "gpu_units": 4, "liqid": True, "gpus": 4}, shelf)
    assert plain["published_power_w"] == sized["published_power_w"]
    gpu = next(row for row in sized["power_graph"] if row["label"] == "GPU")
    assert gpu["estimated"] is True
    assert gpu["estimated_w"] == 4950
    assert gpu["published"] is False
    untouched = next(row for row in plain["power_graph"] if row["label"] == "GPU")
    assert untouched["estimated_w"] == 0


def test_the_stocked_profiles_compose_a_sub_megawatt_cluster() -> None:
    shelf = stock(snap.VendorSnapshot(captured_at=CAPTURED_AT))
    plain = compose(shelf, {"racks": 3})
    assert plain["feasible"] is True
    assert plain["racks_available"] == 3
    assert plain["racks_used"] == 3
    assert all(hosts > 0 for hosts in plain["rack_workers"])
    assert plain["sub_megawatt"] is True
    assert plain["published_power_w"] <= 1_000_000
    assert "80" in plain["summary"]
    assert "not purchased" in plain["summary"]
    assert "HermiT" in plain["summary"]
    assert "16 cores" in plain["summary"]
    assert plain["power_graph"][0]["published"] is False
    assert plain["power_graph"][1]["published"] is False
    counts = {}
    for row in plain["lines"]:
        counts[(row["role"], row["sku"])] = counts.get((row["role"], row["sku"]), 0) + row["quantity"]
    assert counts[("worker", "CX22865g-X6")] == 3
    assert sum(row["quantity"] * row["sockets"] for row in plain["lines"] if row["role"] == "worker") == 24
    assert sum(row["quantity"] * row["rack_u"] for row in plain["lines"] if row["role"] == "worker") == 6
    assert counts[("storage", "S-02123I-001-V10")] == 1
    assert counts[("master", "S-02123I-001-V10")] == 3
    assert counts[("utility", "S1206-01")] == 2
    icc = next(row for row in plain["lines"] if row["sku"] == "S1206-01" and row["role"] == "utility")
    assert icc["inferred_cores"] == [8, 16, 24, 32, 36, 48, 64, 72, 96, 128, 144, 160, 192]
    assert counts[("gateway", "S1206-01")] == 1
    assert ("gpu", "CX10860s-E9B2") not in counts
    assert plain["published_cents"] == 3 * 925_650
    assert any(row["sku"] == "M-02413I-001-V10" for row in plain["alternates"])
    assert any(row["sku"] == "CX2275s-NVMe4-S24-E9" for row in plain["unplaceable"])
    assert "3 HA master" in plain["gaps"][0]
    again = stock(shelf)
    assert len(again.profiles) == len(shelf.profiles)
    assert len(again.assets) == len(shelf.assets)
    inference = compose(shelf, {"racks": 2, "inference": True, "gpu_units": 4, "flow": True})
    assert inference["feasible"] is True
    assert inference["racks_used"] == 2
    assert all(hosts > 0 for hosts in inference["rack_workers"])
    gpu = [row for row in inference["lines"] if row["role"] == "gpu"]
    assert sum(row["quantity"] for row in gpu) == 1
    assert gpu[0]["sku"] == "CX10860s-E9B2"
    assert gpu[0]["rack_u"] == 10
    assert gpu[0]["power_w"] == 15750
    assert gpu[0]["devices"] == 8
    pooled = compose(shelf, {"racks": 2, "inference": True, "gpu_units": 4, "flow": True, "liqid": True})
    pooled_gpu = [row for row in pooled["lines"] if row["role"] == "gpu"]
    assert pooled_gpu[0]["sku"] == "mi350-composable"
    assert pooled["published_cents"] == 2 * 925_650 + liqid_msrp_cents(4)
    assert sum(row["quantity"] for row in inference["lines"] if row["role"] == "utility") == 2
    assert sum(row["quantity"] for row in inference["lines"] if row["role"] == "gateway") == 4
    assert sum(row["quantity"] for row in inference["lines"] if row["role"] == "worker") == 2
    assert inference["published_cents"] == 2 * 925_650
    assert "inside those racks" in inference["summary"]
    assert inference["published_rack_u"] <= 2 * 42
    assert inference["residual_u"] == 2 * 42 - inference["published_rack_u"]
    assert sum(row["quantity"] for row in inference["lines"] if row["role"] == "master") == 3


def test_one_rack_holds_the_base_and_rejects_a_gpu_that_does_not_fit() -> None:
    shelf = stock(snap.VendorSnapshot(captured_at=CAPTURED_AT))
    fitted = compose(shelf, {"racks": 1, "inference": True, "gpu_units": 4})
    assert fitted["feasible"] is True
    assert fitted["published_rack_u"] <= 42
    assert fitted["inference_u"] == 10
    assert sum(row["quantity"] for row in fitted["lines"] if row["role"] == "master") == 3
    crowded = _shelf(
        _node("colfax", "worker-a", rack_u=10, power_w=1000, price=100),
        _node("icc", "master-a", rack_u=4, power_w=1000, price=100),
        _node("colfax", "utility-a", rack_u=1, power_w=100, price=100),
        _node("icc", "storage-a", rack_u=2, power_w=100, price=100),
        _node("liqid", "gpu-big", rack_u=16, power_w=1000, price=100, devices=4),
        roles=[
            ("worker", "colfax", "worker-a"),
            ("master", "icc", "master-a"),
            ("utility", "colfax", "utility-a"),
            ("storage", "icc", "storage-a"),
            ("gpu", "liqid", "gpu-big"),
        ],
    )
    bill = compose(crowded, {"racks": 1, "inference": True, "gpu_units": 4, "worker_systems": 1, "master_hosts": 3})
    assert bill["feasible"] is False
    assert "42U" in bill["summary"]
    wider = compose(crowded, {"racks": 2, "inference": True, "gpu_units": 4, "worker_systems": 2, "master_hosts": 3})
    assert wider["feasible"] is True
    assert wider["published_rack_u"] <= 84


def test_the_shelf_builds_one_two_and_three_rack_clusters_with_inference() -> None:
    rows = designs(stock(snap.VendorSnapshot(captured_at=CAPTURED_AT)))
    assert [(row["racks"], row["inference"]) for row in rows] == [
        (1, False),
        (1, True),
        (2, False),
        (2, True),
        (3, False),
        (3, True),
    ]
    for row in rows:
        assert row["feasible"] is True
        assert row["racks_used"] == row["racks"]
        assert all(hosts > 0 for hosts in row["rack_workers"])
        gpus = [line for line in row["lines"] if line["role"] == "gpu"]
        if row["inference"]:
            assert gpus
            assert sum(line["quantity"] for line in row["lines"] if line["role"] == "worker") > 0
        else:
            assert gpus == []
