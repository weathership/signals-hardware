import json
from pathlib import Path

from signals_hardware.catalog.heuristics import Snapshot, evaluate
from signals_hardware.catalog.storage_rules import RULES, choose


def test_the_storage_table_picks_a_class_from_racks_and_capabilities() -> None:
    assert all(rule.prefer and rule.sku and rule.detail for rule in RULES)
    one = choose({"budget": 1, "racks": 1, "material": "tb"})
    assert one.rule == "server-terabytes"
    assert "Ozone" not in one.detail
    offered = choose({"budget": 1, "racks": 1, "material": "tb", "base": True})
    assert offered.rule == "ozone-ecs"
    assert offered.sku == "CX4220LPs-S24-X9"
    assert one.adds_server is True
    flash = choose({"budget": 0, "racks": 1, "material": "tb", "post_training": True})
    assert flash.prefer == "wd-flash"
    assert flash.sku == "OpenFlex-Data24"
    hbase = choose({"budget": 0, "racks": 2, "material": "tb", "data_science": True})
    assert hbase.prefer == "storage-server"
    assert hbase.sku == "CX2220LPs-S12-X9"
    wide = choose({"budget": 0, "racks": 2, "material": "pb", "graph_analysis": True})
    assert wide.sku == "CX4220LPs-S24-X9"
    assert "4 dedicated cores" in wide.detail
    workers = choose({"budget": 5, "racks": 2, "material": "tb", "base": True})
    assert workers.rule == "ozone-ecs"
    assert workers.sku == "CX4220LPs-S24-X9"
    assert workers.priced is False
    self_support = choose({"budget": 0, "racks": 1, "material": "2pb"})
    assert self_support.prefer == "jbod"
    assert self_support.sku == "CX46012s-P12-JBOD"
    petabytes = choose({"budget": 0, "racks": 2, "material": "pb"})
    assert petabytes.sku == "CX46012s-P12-JBOD"
    vast = choose({"budget": 4, "racks": 3, "material": "pb", "vast_allowed": True, "data_science": True, "post_training": True})
    assert vast.rule != "ozone-ecs"
    assert "Ozone" not in vast.detail
    assert "VAST remains an allowance" in vast.detail
    page = Path("workers/zcfg/src/index.js").read_text()
    assert "store_requirements.json" in page
    assert "includes_ceph" in page
    assert "includes_ozone" in page
    assert "AWC does not offer Ozone" not in page
    catalog = json.loads(Path("workers/zcfg/src/store_requirements.json").read_text())
    assert any(row["product"] == "object-store" and row["quote"] == "Required Ozone Nodes" for row in catalog["requires_ozone"])
    assert any(row["product"] == "cloud-core" and "rook-ceph" in row["quote"] for row in catalog["includes_ceph"])
    assert all(row["product"] != "awc" for row in catalog["includes_ceph"])
    assert any(row["product"] == "base" and row["quote"].startswith("Ozone is typically available") for row in catalog["includes_ozone"])
    for state in (
        {"budget": 1, "racks": 1, "material": "tb", "base": True},
        {"budget": 1, "racks": 1, "material": "tb"},
        {"budget": 0, "racks": 1, "material": "tb", "post_training": True},
        {"budget": 5, "racks": 2, "material": "tb", "base": True},
        {"budget": 0, "racks": 1, "material": "2pb"},
        {"budget": 0, "racks": 2, "material": "tb", "data_science": True},
    ):
        assert choose(state).detail in page
    firing = {row.heuristic: row for row in evaluate(Snapshot(budget=1, racks=1))}
    assert firing["storage_class"].evidence["sku"] == "CX2220LPs-S12-X9"
    offered_firing = {row.heuristic: row for row in evaluate(Snapshot(budget=1, racks=1, base=True))}
    assert offered_firing["storage_class"].evidence["sku"] == "CX4220LPs-S24-X9"
