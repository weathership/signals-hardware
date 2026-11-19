from pathlib import Path

from signals_hardware.catalog.heuristics import Snapshot, evaluate
from signals_hardware.catalog.storage_rules import RULES, choose


def test_the_storage_table_picks_a_class_from_racks_and_capabilities() -> None:
    assert all(rule.prefer and rule.sku and rule.detail for rule in RULES)
    one = choose({"budget": 1, "racks": 1, "material": "tb"})
    assert one.prefer == "storage-server"
    assert one.sku == "CX2220LPs-S12-X9"
    assert one.adds_server is True
    flash = choose({"budget": 1, "racks": 1, "material": "tb", "post_training": True})
    assert flash.prefer == "wd-flash"
    assert flash.sku == "OpenFlex-Data24"
    hbase = choose({"budget": 1, "racks": 2, "material": "tb", "data_science": True})
    assert hbase.prefer == "storage-server"
    assert hbase.sku == "CX2220LPs-S12-X9"
    wide = choose({"budget": 1, "racks": 2, "material": "pb", "graph_analysis": True})
    assert wide.sku == "CX4220LPs-S24-X9"
    assert "4 dedicated cores" in wide.detail
    workers = choose({"budget": 5, "racks": 2, "material": "tb"})
    assert workers.rule == "ozone-ecs"
    assert workers.sku == "CX4220LPs-S24-X9"
    assert workers.priced is False
    self_support = choose({"budget": 0, "racks": 1, "material": "2pb"})
    assert self_support.prefer == "jbod"
    assert self_support.sku == "CX46012s-P12-JBOD"
    petabytes = choose({"budget": 1, "racks": 2, "material": "pb"})
    assert petabytes.sku == "CX46012s-P12-JBOD"
    assert "VAST remains an allowance" in choose({"budget": 5, "racks": 2, "material": "2pb", "vast_allowed": True}).detail
    page = Path("workers/zcfg/src/index.js").read_text()
    for state in (
        {"budget": 1, "racks": 1, "material": "tb"},
        {"budget": 1, "racks": 1, "material": "tb", "post_training": True},
        {"budget": 5, "racks": 2, "material": "tb", "data_science": True},
        {"budget": 5, "racks": 2, "material": "tb"},
        {"budget": 0, "racks": 1, "material": "2pb"},
        {"budget": 1, "racks": 2, "material": "tb", "data_science": True},
    ):
        assert choose(state).detail in page
    firing = {row.heuristic: row for row in evaluate(Snapshot(budget=1, racks=1))}
    assert firing["storage_class"].evidence["prefer"] == "storage-server"
