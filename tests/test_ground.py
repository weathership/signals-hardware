import json
from pathlib import Path

import pytest

from signals_hardware.catalog.acp import AcpError
from signals_hardware.catalog.ground import GroundingError, accept, ground_snapshot, instruction
from signals_hardware.catalog.lattice_bill import MFG_STRUCTURE, entity, measure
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


def _session(entities: list[dict]) -> str:
    return json.dumps(
        {
            "assessment": "Each discovered server is a Lattice asset under MFG_STRUCTURE.",
            "entities": entities,
        }
    )


def test_the_grounding_session_is_marked_as_a_prototype() -> None:
    text = Path("src/signals_hardware/catalog/ground.py").read_text()
    flow = Path("src/signals_hardware/flows/vendor_gather_flow.py").read_text()
    roadmap = Path("docs/current/src/roadmap.md").read_text()
    for document in (text, flow, roadmap):
        assert "Prototype." in document or "still a prototype" in document
    assert "has not been shown to name" in text
    assert "Decisions" in roadmap
    assert "hardware-socket.owl" in roadmap


def test_the_prompt_builds_lattice_entities() -> None:
    text = instruction([{"sku": "S1206-01", "text": "2x AMD EPYC 9005"}])
    assert "Anduril Lattice entities" in text
    assert "MFG_STRUCTURE" in text
    assert "in situ" in text
    assert "Do not invent" in text


def test_a_wrong_processor_is_not_the_entity_class_and_hermit_still_entails() -> None:
    def complete(prompt: str) -> str:
        if "S1206-01" in prompt:
            return _session(
            [
                {
                    "sku": "S1206-01",
                    "sdg_iri": MFG_STRUCTURE,
                    "processor": "Xeon6",
                    "socket": "LGA4710",
                    "description": "256 cores installed",
                },
                {
                    "sku": "S1206-01",
                    "sdg_iri": "https://signals.zndx.org/sdg#MFG_PROCESS",
                    "processor": "EPYC9004",
                    "socket": "SP5",
                    "description": "256 cores installed",
                },
            ]
        )
        if "CX22865g-X6" in prompt:
            return _session(
                [
                    {
                        "sku": "CX22865g-X6",
                        "sdg_iri": MFG_STRUCTURE,
                        "processor": "Xeon6",
                        "socket": "LGA4710",
                        "description": "2x Intel Xeon 6 per node",
                    }
                ]
            )
        raise AssertionError(prompt)

    report = ground_snapshot(_shelf(), complete)
    assert report["status"] == "ok"
    assert report["reasoner"] == "HermiT"
    assert report["lattice"]["schema"] == "anduril.entitymanager.v1.Entity"
    assert report["lattice"]["checked"] == 2
    assert report["lattice"]["publish_ready"] == 0
    assert report["lattice"]["gaps"] == ["location", "expiry_time_or_no_expiry"]
    by_sku = {row["sku"]: row for row in report["entities"]}
    icc = by_sku["S1206-01"]
    assert icc["entity_id"] == "signals-hardware:icc:S1206-01"
    assert icc["template"] == "ASSET"
    assert icc["sdg_iri"] == MFG_STRUCTURE
    assert icc["agent_agreed"] is False
    assert icc["processor"] == "EPYC 9005"
    assert icc["processor_iri"].endswith("EPYC9005")
    assert icc["description"] == ""
    assert 192 in icc["cores"]
    worker = by_sku["CX22865g-X6"]
    assert worker["agent_agreed"] is True
    assert worker["processor"] == "Xeon 6"
    assert worker["description"] == "2x Intel Xeon 6 per node"


def test_one_unanswered_system_keeps_the_step_open() -> None:
    def complete(prompt: str) -> str:
        if "CX22865g-X6" in prompt:
            return _session(
                [
                    {
                        "sku": "CX22865g-X6",
                        "sdg_iri": MFG_STRUCTURE,
                        "processor": "Xeon6",
                        "socket": "LGA4710",
                        "description": "2x Intel Xeon 6 per node",
                    }
                ]
            )
        return "no json here"

    with pytest.raises(GroundingError, match="S1206-01"):
        ground_snapshot(_shelf(), complete)


def test_a_dead_harness_fails_the_step() -> None:
    def complete(_prompt: str) -> str:
        raise AcpError("ACP harness is not running")

    with pytest.raises(GroundingError, match="ACP harness is not running"):
        ground_snapshot(_shelf(), complete)


def test_a_slow_harness_keeps_the_timeout_reason() -> None:
    def complete(_prompt: str) -> str:
        raise AcpError("ACP 3 timed out")

    with pytest.raises(GroundingError, match="ACP 3 timed out"):
        ground_snapshot(_shelf(), complete)
    harness = Path("src/signals_hardware/catalog/acp.py").read_text()
    assert "prompt_timeout: float = 1800" in harness
    assert "max_completion_tokens = 16384" in harness
    assert "prompt_timeout=" not in Path("src/signals_hardware/catalog/ground.py").read_text()


def test_an_unknown_individual_never_binds() -> None:
    accepted = accept({"entities": [{"sku": "S1206-01", "processor": "EPYC9999", "socket": "SP5"}]})
    assert accepted == []
