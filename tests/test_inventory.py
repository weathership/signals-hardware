"""Accepted vendor listings. On hand and lead time stay unset."""

from signals_hardware.catalog.inventory import accept, page
from signals_hardware.catalog.lattice_bill import entity, relate
from signals_hardware.hwpb.signals.hardware.v1 import lattice_snapshot_pb2 as snap
from signals_hardware.store import MemoryStore

WHEN = "2026-11-30T18:00:00Z"


def _shelf() -> snap.VendorSnapshot:
    record = snap.VendorSnapshot(captured_at=WHEN)
    parent = entity(
        vendor="icc",
        sku="S1206-01",
        name="S1206-01",
        platform_type="compute",
        specific_type="S1206-01",
        data_type="icc",
        source_id="https://www.icc-usa.com/products/s1206-01",
        source_update_time=WHEN,
    )
    parent.captured.rack_u.value = 1
    parent.captured.power_w.value = 1300
    child = entity(
        vendor="icc",
        sku="dimm",
        name="DIMM",
        platform_type="memory",
        specific_type="dimm",
        data_type="icc",
        source_id="dimm",
        source_update_time=WHEN,
    )
    relate(parent, child)
    record.assets.add().CopyFrom(parent.pack())
    record.assets.add().CopyFrom(child.pack())
    return record


def test_vendor_listings_are_available_and_verified_at_the_workflow_clock() -> None:
    payload = accept(_shelf(), MemoryStore().inventory_stock())
    assert payload["verified_at"] == WHEN
    by_sku = {line["sku"]: line for line in payload["lines"]}
    line = by_sku["S1206-01"]
    assert line["vendor"] == "icc"
    assert line["available"] is True
    assert line["verified_at"] == WHEN
    assert line["on_hand"] is None
    assert line["lead_time_days"] is None
    assert line["assigned"] is True
    assert line["known"] == "1U · 1300 W"
    assert line["hidden"] is False
    assert line["vendor_name"] == "ICC"
    assert line["fields"]["supply_w"] == {"status": "published", "value": 1300}
    assert line["fields"]["rack_u"] == {"status": "published", "value": 1}
    assert line["complete"] is False
    assert by_sku["CX31612s-E1-JBOD"]["assigned"] is False
    assert by_sku["CX31612s-E1-JBOD"]["hidden"] is True
    assert by_sku["CX46012s-P12-JBOD"]["hidden"] is True
    assert by_sku["galaxy-blackhole"]["assigned"] is False
    assert by_sku["galaxy-blackhole"]["hidden"] is True
    assert by_sku["CS-3"]["assigned"] is False
    assert by_sku["CS-3"]["hidden"] is True
    assert "dimm" not in by_sku


def test_a_hardware_profile_is_not_listed_as_a_vendor() -> None:
    from signals_hardware.catalog.compose import load_shelf
    from signals_hardware.catalog.formal_inventory import build_product

    payload = accept(load_shelf())
    names = {row["vendor"] for row in payload["lines"]} | {row.get("vendor_name") for row in payload["lines"]}
    assert "profile" not in names
    assert "mi350-static" not in {row["sku"] for row in payload["lines"]}
    product = build_product(load_shelf())
    assert "profile" not in {row["id"] for row in product["vendors"]}
    assert "profile" not in {row["vendor"] for row in product["lines"]}
    assert "profile" not in {row["vendor_name"] for row in product["lines"]}


def test_a_stored_count_is_separate_from_the_vendor_list() -> None:
    store = MemoryStore()
    shelf = _shelf()
    ident = "signals-hardware:icc:S1206-01"
    store.remember_inventory(ident, on_hand=2, lead_time_days=21)
    line = next(row for row in accept(shelf, store.inventory_stock())["lines"] if row["sku"] == "S1206-01")
    assert line["on_hand"] == 2
    assert line["lead_time_days"] == 21
    assert line["available"] is True


def test_the_inventory_page_leaves_on_hand_and_lead_time_blank() -> None:
    body = page(accept(_shelf())).decode()
    assert "Inventory" in body
    assert "S1206-01" in body
    assert WHEN in body
    assert ">yes<" in body
    assert "On hand" in body
    assert "Lead time" in body
    assert "Physical" in body
    assert "signals_dataproducts.hardware_inventory" in body
    assert f"<td class='mono'>{WHEN}</td><td class='mono'></td><td class='mono'></td>" in body
