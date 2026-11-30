from datetime import datetime, timezone

from signals_hardware.catalog.lattice_bill import shipping_container
from signals_hardware.catalog.zettle import AGENDA, MemoryStore, publish_snapshot
from signals_hardware.hwpb.signals.hardware.v1 import lattice_snapshot_pb2 as snap


def _snapshot() -> snap.VendorSnapshot:
    container = shipping_container("2026-11-30T00:00:00+00:00")
    record = snap.VendorSnapshot(captured_at="2026-11-30T00:00:00+00:00")
    record.assets.extend(container.assets)
    return record


def test_notes_chain_prev_and_next_and_keep_the_protobuf() -> None:
    store = MemoryStore()
    first_at = datetime(2026, 11, 30, 8, 0, 0, tzinfo=timezone.utc)
    second_at = datetime(2026, 11, 30, 9, 15, 0, tzinfo=timezone.utc)
    first = publish_snapshot(_snapshot(), store, first_at)
    second = publish_snapshot(_snapshot(), store, second_at)
    first_text = store.get(first["key"]).decode()
    second_text = store.get(second["key"]).decode()
    assert first_text.startswith(AGENDA + "\nprev: \n")
    assert f"next: [[{second['key']}]]" in first_text
    assert f"prev: [[{first['key']}]]" in second_text
    assert f"wire: [[{first['protobuf']}]]" in first_text
    saved = snap.VendorSnapshot()
    saved.ParseFromString(store.get(first["protobuf"]))
    assert len(saved.assets) == len(_snapshot().assets)
    assert "s3://" not in first_text
    assert "rustfsadmin" not in first_text


def test_a_note_names_the_shipping_container_capacity_iri() -> None:
    store = MemoryStore()
    when = datetime(2026, 11, 30, 12, 0, 0, tzinfo=timezone.utc)
    written = publish_snapshot(_snapshot(), store, when)
    text = store.get(written["key"]).decode()
    assert "MFG_STRUCTURE" in text
    assert "Forward-deployed shipping container" in text
    assert "Shipping Container/rsos" in text
