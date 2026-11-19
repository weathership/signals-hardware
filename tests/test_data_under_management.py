from pathlib import Path

from signals_hardware.catalog.data_under_management import RATE, VAST_CLAUSE, ZERO, adjustment_cents, detail
from signals_hardware.catalog.heuristics import Snapshot, evaluate


def test_data_under_management_covers_every_store_and_vast() -> None:
    assert adjustment_cents({"budget": 5, "vast_allowed": True, "material": "2pb"}) == 0
    assert detail({"budget": 0}) == ZERO
    paid = detail({"budget": 5, "racks": 2, "material": "tb"})
    assert "JBOD (CX31612s-E1-JBOD)" in paid
    assert RATE in paid
    assert "VAST" not in paid
    both = detail({"budget": 5, "racks": 2, "material": "2pb", "vast_allowed": True})
    assert "WD hard-drive platform (Ultrastar-Data102)" in both
    assert VAST_CLAUSE in both
    flash = detail({"budget": 1, "racks": 1, "material": "tb", "post_training": True})
    assert "WD flash platform (OpenFlex-Data24)" in flash
    tables = detail({"budget": 5, "racks": 2, "material": "tb", "data_science": True})
    assert "storage server (CX2220LPs-S12-X9)" in tables
    firing = {row.heuristic: row for row in evaluate(Snapshot(budget=5, racks=2, material="2pb", vast_allowed=True))}
    assert firing["data_under_management"].evidence["adjustment_cents"] == 0
    assert firing["data_under_management"].evidence["vast"] is True
    page = Path("workers/zcfg/src/index.js").read_text()
    assert ZERO in page
    assert RATE in page
    assert VAST_CLAUSE in page
    assert "data_under_management" in page
