from pathlib import Path

from signals_hardware.catalog.acquire import OBJECTIVES, objectives_for
from signals_hardware.catalog.budget import design_path, parse_path, respond
from signals_hardware.catalog.heuristics import Snapshot, evaluate
from signals_hardware.catalog.inspect import WATCHED
from signals_hardware.catalog.small_inference import (
    CLOSED,
    MAC_STUDIO_MAX_CENTS,
    MCP_ENDPOINT,
    READ_TOOL,
    SOURCES,
    applies,
    workstation_detail,
)


def test_workstation_inference_is_an_allowance_on_the_first_two_stops() -> None:
    assert applies(0) and applies(1)
    assert not applies(2)
    assert READ_TOOL == "gpu_inventory_list"
    assert MCP_ENDPOINT == "https://vm.massedcompute.com/api/mcp"
    names = {source.name for source in SOURCES}
    assert names <= {row.name for row in OBJECTIVES}
    assert names <= {row[0] for row in WATCHED}
    closed = {row.heuristic: row for row in evaluate(Snapshot(budget=0))}
    opened = {row.heuristic: row for row in evaluate(Snapshot(budget=0, workstation_allowed=True))}
    later = {row.heuristic: row for row in evaluate(Snapshot(budget=2, workstation_allowed=True))}
    assert closed["workstation_step"].detail == CLOSED
    assert closed["workstation_step"].evidence["published_cents"] == 0
    assert opened["workstation_step"].detail == workstation_detail(True, 0)
    assert opened["workstation_step"].evidence["mac_studio_max_cents"] == MAC_STUDIO_MAX_CENTS
    assert opened["workstation_step"].signature == "workstation:step"
    assert later["workstation_step"].signature == "workstation:later"
    assert "Tinybox" in opened["workstation_step"].detail
    assert "Mac Studio" in opened["workstation_step"].detail
    page = Path("workers/zcfg/src/index.js").read_text()
    assert workstation_detail(True, 0) in page
    assert CLOSED in page
    assert "Allow workstation" in page
    assert "gpu_inventory_list" not in page
    design = respond(0, workstation_allowed=True)
    assert design["workstation_allowed"] is True
    assert design["workstation_included"] is False
    assert design["hbom"]["allowed"][0]["name"] == "Workstation inference"
    assert design_path({"budget": 0, "workstation_allowed": True}) == "/self-support/workstation"
    assert parse_path("/5m/workstation") is None


def test_a_watched_small_inference_page_is_its_own_objective() -> None:
    report = {
        "json_catalog": False,
        "watched": [{"name": "small-rented-massed"}],
    }
    assert objectives_for(report) == ("small-rented-massed",)
