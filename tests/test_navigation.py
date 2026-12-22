from pathlib import Path

from signals_hardware.catalog.acquire import OBJECTIVES
from signals_hardware.catalog.inspect import WATCHED
from signals_hardware.catalog.navigation import NAV_SOURCES, links_for


def test_summary_links_follow_the_selections_and_the_assumptions() -> None:
    names = {source.name for source in NAV_SOURCES}
    assert names <= {row.name for row in OBJECTIVES}
    assert names <= {row[0] for row in WATCHED}
    bare = links_for({"budget": 0})
    assert [row.label for row in bare] == ["16-bay shelf", "Tinybox", "Mac Studio"]
    assert all(row.assumed for row in bare if row.group == "Inference")
    supported = links_for({"budget": 1})
    engineering = next(row for row in supported if row.label == "Data Engineering")
    assert engineering.assumed
    assert engineering.url.endswith("/data-engineering.html")
    science = links_for({"budget": 0, "data_science": True})
    assert any(row.label == "Machine learning" and not row.assumed for row in science)
    assert any("Self-support does not buy" in row.note for row in science)
    enterprise = links_for({"budget": 2})
    assert any(row.label == "Inference system" for row in enterprise)
    assert all(row.label != "Tinybox" for row in enterprise)
    both = links_for(
        {
            "budget": 5,
            "workstation_allowed": True,
            "material": "2pb",
            "vast_allowed": True,
            "flow": True,
            "graph_analysis": True,
            "post_training": True,
            "data_science": True,
        }
    )
    assert any(row.label == "Tinybox" and not row.assumed for row in both)
    assert any(row.label == "VAST enclosure" for row in both)
    assert any(row.label == "Graph analysis" and row.url == "" for row in both)
    page = Path("workers/zcfg/src/index.js").read_text()
    for rows in (bare, supported, science, enterprise, both):
        for row in rows:
            assert row.note in page
            if row.url:
                assert row.url in page
    assert ">Summary<" not in page
