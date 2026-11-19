from pathlib import Path

from signals_hardware.catalog.acquire import OBJECTIVES
from signals_hardware.catalog.budget import design_path, parse_path
from signals_hardware.catalog.ccu import (
    CLOUD_METER,
    CCU_SOURCES,
    EXAMPLE,
    VAST_NOTE,
    adjustment_cents,
    ccu_units,
    detail,
    lines_for,
)
from signals_hardware.catalog.inspect import WATCHED


def test_ccu_counts_only_server_grade_machines_with_cloudera() -> None:
    assert ccu_units(24, 48) == 8
    assert adjustment_cents({"budget": 5, "workstation_allowed": True}) == 0
    bare = {row.name: row for row in lines_for({"budget": 0, "racks": 2, "workstation_allowed": True})}
    assert bare["Masters"].counts is False
    assert bare["Worker chassis"].counts is False
    assert bare["Workstation"].counts is False
    assert bare["Ceph shelf"].counts is False
    paid = {
        row.name: row
        for row in lines_for(
            {
                "budget": 5,
                "racks": 2,
                "flow": True,
                "workstation_allowed": True,
                "vast_allowed": True,
                "material": "2pb",
            }
        )
    }
    assert paid["Masters"].counts is True
    assert paid["Worker chassis"].quantity == 4
    assert paid["Flow hosts"].counts is True
    assert paid["Workstation"].counts is False
    assert paid["VAST"].counts is False
    assert "Partnership" in paid["VAST"].note
    assert design_path({"budget": 0, "ccu": True}) == "/self-support/ccu"
    assert design_path({"budget": 5, "ccu": True}) == "/5m/ccu"
    assert parse_path("/5m/summary/ccu") is None
    names = {source.name for source in CCU_SOURCES}
    assert names <= {row.name for row in OBJECTIVES}
    assert names <= {row[0] for row in WATCHED}
    page = Path("workers/zcfg/src/index.js").read_text()
    assert detail({"budget": 0}) in page
    assert detail({"budget": 1}) in page
    assert VAST_NOTE in page
    assert EXAMPLE in page
    assert CLOUD_METER in page
    assert "Software rates" in page
    for row in paid.values():
        assert row.note in page
