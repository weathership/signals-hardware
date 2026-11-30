from pathlib import Path

import pytest

from signals_hardware.catalog.lattice_bill import entity, relate
from signals_hardware.catalog.lattice_conform import LatticeConformError, check_snapshot, conform
from signals_hardware.catalog.profiles import CAPTURED_AT
from signals_hardware.hwpb.anduril.entitymanager.v1 import entity_pb2
from signals_hardware.hwpb.signals.hardware.v1 import lattice_snapshot_pb2 as snap


def _node(sku: str = "S1206-01"):
    return entity(
        vendor="icc",
        sku=sku,
        name=sku,
        platform_type="compute",
        specific_type=sku,
        data_type="icc",
        source_id=f"https://www.icc-usa.com/products/{sku}",
        source_update_time=CAPTURED_AT,
        description="1U dual-socket EPYC 9005",
    )


def test_official_entity_parses_the_asset_and_records_the_publish_gaps() -> None:
    parent = _node()
    child = _node("dimm")
    relate(parent, child)
    report = conform(parent.entity.SerializeToString())
    assert report["schema"] == "anduril.entitymanager.v1.Entity"
    assert report["source"] == "buf.build/anduril/lattice-sdk"
    assert report["entity_id"] == "signals-hardware:icc:S1206-01"
    assert report["entity_id_guid"] is False
    assert report["template"] == "TEMPLATE_ASSET"
    assert report["name"] == "S1206-01"
    assert report["disposition"] == "DISPOSITION_FRIENDLY"
    assert report["environment"] == "ENVIRONMENT_LAND"
    assert report["integration_name"] == "signals-hardware"
    assert report["data_type"] == "icc"
    assert report["source_update_time"] is True
    assert report["simulated"] is True
    assert report["is_live"] is True
    assert report["relationships"] == [
        {
            "related_entity_id": "signals-hardware:icc:dimm",
            "relationship_id": "group_child:signals-hardware:icc:dimm",
            "type": "group_child",
        }
    ]
    assert report["problems"] == []
    assert report["gaps"] == ["location", "expiry_time_or_no_expiry"]
    assert report["publish_ready"] is False
    assert "no_expiry" in entity_pb2.Entity.DESCRIPTOR.fields_by_name
    assert "location" in entity_pb2.Entity.DESCRIPTOR.fields_by_name


def test_corrupt_bytes_are_not_an_official_entity() -> None:
    with pytest.raises(LatticeConformError):
        conform(b"\xff\xff\xff")


def test_a_snapshot_of_empty_entity_bytes_fails() -> None:
    record = snap.VendorSnapshot(captured_at=CAPTURED_AT)
    record.assets.add()
    with pytest.raises(LatticeConformError, match="entity_id"):
        check_snapshot(record)


def test_the_hardware_protocol_does_not_absorb_the_official_entity_yet() -> None:
    text = Path("proto/signals/hardware/v1/lattice_snapshot.proto").read_text()
    assert "message Entity" not in text
    assert "no_expiry" not in text
    assert "expiry_time" not in text
