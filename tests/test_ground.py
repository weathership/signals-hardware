from signals_hardware.catalog.ground import accept, ground_snapshot, instruction
from signals_hardware.catalog.lattice_bill import entity, measure
from signals_hardware.catalog.profiles import CAPTURED_AT
from signals_hardware.hwpb.signals.hardware.v1 import lattice_snapshot_pb2 as snap


def _shelf() -> snap.VendorSnapshot:
    icc = entity(
        vendor="icc",
        sku="S1206-01",
        name="S1206-01",
        platform_type="compute",
        specific_type="S1206-01",
        data_type="icc",
        source_id="https://www.icc-usa.com/products/s1206-01",
        source_update_time=CAPTURED_AT,
    )
    measure(icc, specs=[{"label": "cpu", "value": "2x AMD EPYC 9005, SP5"}])
    xeon = entity(
        vendor="colfax",
        sku="CX22865g-X6",
        name="CX22865g-X6",
        platform_type="compute",
        specific_type="CX22865g-X6",
        data_type="colfax",
        source_id="https://www.colfax-intl.com/Servers/CX22865g-X6.aspx",
        source_update_time=CAPTURED_AT,
    )
    measure(xeon, specs=[{"label": "cpu", "value": "2x Intel Xeon 6 per node"}])
    record = snap.VendorSnapshot(captured_at=CAPTURED_AT)
    record.assets.extend([icc.pack(), xeon.pack()])
    return record


def test_a_wrong_processor_from_the_agent_is_dropped_and_hermit_still_entails() -> None:
    def complete(prompt: str) -> str:
        assert "EPYC9005" in prompt
        assert "S1206-01" in prompt
        return json_bindings(
            [
                {"sku": "S1206-01", "processor": "Xeon6", "socket": "LGA4710"},
                {"sku": "CX22865g-X6", "processor": "Xeon6", "socket": "LGA4710"},
                {"sku": "S1206-01", "processor": "EPYC9004", "socket": "SP5"},
            ]
        )

    report = ground_snapshot(_shelf(), complete)
    assert report["status"] == "ok"
    assert report["reasoner"] == "HermiT"
    by_sku = {row["sku"]: row for row in report["grounded"]}
    icc = by_sku["S1206-01"]
    assert icc["agent_agreed"] is False
    assert icc["processor"] == "EPYC 9005"
    assert 64 in icc["cores"]
    assert 192 in icc["cores"]
    assert icc["questions"]["supports_core_16"] is True
    assert icc["questions"]["supports_ddr5_rdimm"] is True
    assert icc["questions"]["supports_module_128_gb"] is True
    worker = by_sku["CX22865g-X6"]
    assert worker["agent_agreed"] is True
    assert worker["processor"] == "Xeon 6"
    assert 144 in worker["cores"]


def test_an_unknown_individual_never_binds() -> None:
    accepted = accept({"bindings": [{"sku": "S1206-01", "processor": "EPYC9999", "socket": "SP5"}]})
    assert accepted == []
    assert "EPYC9005" in instruction([{"sku": "S1206-01", "text": "2x AMD EPYC 9005"}])


def json_bindings(rows: list[dict]) -> str:
    import json

    return json.dumps({"bindings": rows})
