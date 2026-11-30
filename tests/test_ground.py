import json

import pytest

from signals_hardware.catalog.acp import AcpError
from signals_hardware.catalog.ground import GroundingError, accept, ground_snapshot, instruction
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


def _session(bindings: list[dict]) -> str:
    return json.dumps(
        {
            "assessment": "S1206-01 is base-capable EPYC 9005. CX22865 is the Xeon worker.",
            "place": [
                {"sku": "S1206-01", "role": "base"},
                {"sku": "CX22865g-X6", "role": "base"},
            ],
            "bindings": bindings,
            "questions": ["supports_core_16", "supports_ddr5_rdimm", "made_up"],
        }
    )


def test_the_prompt_asks_for_a_deployment_judgment() -> None:
    text = instruction([{"sku": "S1206-01", "text": "2x AMD EPYC 9005"}])
    assert "Weathership" in text
    assert "HermiT" in text
    assert "Do not invent" in text


def test_a_wrong_processor_from_the_agent_is_dropped_and_hermit_still_entails() -> None:
    def complete(prompt: str) -> str:
        assert "EPYC9005" in prompt
        assert "S1206-01" in prompt
        return _session(
            [
                {"sku": "S1206-01", "processor": "Xeon6", "socket": "LGA4710"},
                {"sku": "CX22865g-X6", "processor": "Xeon6", "socket": "LGA4710"},
                {"sku": "S1206-01", "processor": "EPYC9004", "socket": "SP5"},
            ]
        )

    report = ground_snapshot(_shelf(), complete)
    assert report["status"] == "ok"
    assert report["questions"] == ["supports_core_16", "supports_ddr5_rdimm"]
    by_sku = {row["sku"]: row for row in report["grounded"]}
    icc = by_sku["S1206-01"]
    assert icc["agent_agreed"] is False
    assert icc["role"] == "base"
    assert icc["processor"] == "EPYC 9005"
    assert 192 in icc["cores"]
    assert icc["questions"] == {"supports_core_16": True, "supports_ddr5_rdimm": True}
    worker = by_sku["CX22865g-X6"]
    assert worker["agent_agreed"] is True
    assert worker["processor"] == "Xeon 6"


def test_a_dead_harness_fails_the_step() -> None:
    def complete(_prompt: str) -> str:
        raise AcpError("ACP harness is not running")

    with pytest.raises(GroundingError):
        ground_snapshot(_shelf(), complete)


def test_an_unknown_individual_never_binds() -> None:
    accepted = accept({"bindings": [{"sku": "S1206-01", "processor": "EPYC9999", "socket": "SP5"}]})
    assert accepted == []
