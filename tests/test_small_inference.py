from pathlib import Path

from signals_hardware.catalog.acquire import OBJECTIVES, objectives_for
from signals_hardware.catalog.budget import parse_path, respond
from signals_hardware.catalog.heuristics import Snapshot, evaluate
from signals_hardware.catalog.inspect import WATCHED
from signals_hardware.catalog.small_inference import (
    MAC_STUDIO_MAX_CENTS,
    MCP_ENDPOINT,
    READ_TOOL,
    SOURCES,
    applies,
    enterprise_unlocked,
    workstation_detail,
)


def test_workstation_inference_stays_available_and_is_recommended_until_enterprise() -> None:
    assert applies(0) and applies(5)
    assert not enterprise_unlocked(0)
    assert not enterprise_unlocked(1)
    assert enterprise_unlocked(2)
    assert READ_TOOL == "gpu_inventory_list"
    assert MCP_ENDPOINT == "https://vm.massedcompute.com/api/mcp"
    names = {source.name for source in SOURCES}
    assert names <= {row.name for row in OBJECTIVES}
    assert names <= {row[0] for row in WATCHED}
    closed = {row.heuristic: row for row in evaluate(Snapshot(budget=0))}
    opened = {row.heuristic: row for row in evaluate(Snapshot(budget=0, workstation_allowed=True))}
    unlocked = {row.heuristic: row for row in evaluate(Snapshot(budget=2))}
    extra = {row.heuristic: row for row in evaluate(Snapshot(budget=2, workstation_allowed=True))}
    assert closed["workstation_step"].signature == "workstation:recommended"
    assert closed["workstation_step"].evidence["recommended"] is True
    assert closed["workstation_step"].evidence["published_cents"] == 0
    assert opened["workstation_step"].detail == workstation_detail(True, 0)
    assert opened["workstation_step"].evidence["mac_studio_max_cents"] == MAC_STUDIO_MAX_CENTS
    assert unlocked["workstation_step"].signature == "workstation:enterprise"
    assert extra["workstation_step"].signature == "workstation:extra"
    page = Path("workers/zcfg/src/index.js").read_text()
    for allowed, index in ((False, 0), (True, 0), (False, 2), (True, 2)):
        assert workstation_detail(allowed, index) in page
    assert "Workstation, recommended" in page
    assert "Summary" in page
    design = respond(5, workstation_allowed=True)
    assert design["workstation_allowed"] is True
    assert design["workstation_included"] is False
    assert design["hbom"]["allowed"][0]["name"] == "Workstation inference"
    assert parse_path("/5m/workstation")["workstation_allowed"] is True


def test_a_watched_small_inference_page_is_its_own_objective() -> None:
    report = {
        "json_catalog": False,
        "watched": [{"name": "small-rented-massed"}],
    }
    assert objectives_for(report) == ("small-rented-massed",)
