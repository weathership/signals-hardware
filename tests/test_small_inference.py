from pathlib import Path

from signals_hardware.catalog.acquire import OBJECTIVES, objectives_for
from signals_hardware.catalog.heuristics import Snapshot, evaluate
from signals_hardware.catalog.inspect import WATCHED
from signals_hardware.catalog.small_inference import DETAIL, MCP_ENDPOINT, READ_TOOL, SOURCES, applies


def test_small_inference_is_the_zero_and_first_million_track() -> None:
    assert applies(0) and applies(1)
    assert not applies(2)
    assert READ_TOOL == "gpu_inventory_list"
    assert MCP_ENDPOINT == "https://vm.massedcompute.com/api/mcp"
    names = {source.name for source in SOURCES}
    assert names == {row.name for row in OBJECTIVES} & names
    assert {source.name for source in SOURCES} <= {row[0] for row in WATCHED}
    low = {row.heuristic: row for row in evaluate(Snapshot(budget=0))}
    supported = {row.heuristic: row for row in evaluate(Snapshot(budget=1))}
    liqid = {row.heuristic: row for row in evaluate(Snapshot(budget=2))}
    assert low["small_inference"].detail == DETAIL
    assert supported["small_inference"].evidence == {
        "published_cents": 0,
        "read_tool": "gpu_inventory_list",
        "launches": False,
    }
    assert "small_inference" not in liqid
    assert "tinybox" not in DETAIL
    page = Path("workers/zcfg/src/index.js").read_text()
    assert DETAIL in page
    assert "tinybox" not in page
    assert "gpu_inventory_list" in page


def test_a_watched_small_inference_page_is_its_own_objective() -> None:
    report = {
        "json_catalog": False,
        "watched": [{"name": "small-rented-massed"}],
    }
    assert objectives_for(report) == ("small-rented-massed",)
