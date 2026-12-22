import json
from pathlib import Path

from signals_hardware.catalog.budget import design_path, parse_path
from signals_hardware.catalog_space import estimate


def test_ciq_stack_follows_the_edition_and_precedes_the_racks() -> None:
    assert design_path({"budget": 0, "fuzzball": True}) == "/self-support/fuzzball"
    assert parse_path("/self-support/fuzzball")["fuzzball"] is True
    assert design_path({"budget": 0, "rlc": "plus", "fuzzball": True, "ascender": True}) == "/self-support/rlc/plus/fuzzball/ascender"
    full = "/self-support/fuzzball/stratum/apptainer/warewulf/ascender/racks/2"
    assert design_path({
        "budget": 0,
        "fuzzball": True,
        "stratum": True,
        "apptainer": True,
        "warewulf": True,
        "ascender": True,
        "racks": 2,
    }) == full
    selected = parse_path("/1m/rlc/pro/stratum/warewulf")
    assert selected["rlc"] == "pro"
    assert selected["stratum"] is True
    assert selected["warewulf"] is True
    assert selected["fuzzball"] is False
    assert parse_path("/self-support/ascender/fuzzball") is None
    assert parse_path("/self-support/fuzzball/rlc/plus") is None
    assert parse_path(full)["racks"] == 2


def test_ciq_stack_stays_off_the_hardware_total() -> None:
    base = estimate({"racks": 1, "millions": 0})
    picked = estimate({
        "racks": 1,
        "millions": 0,
        "fuzzball": True,
        "stratum": True,
        "apptainer": True,
        "warewulf": True,
        "ascender": True,
    })
    wanted = {"FUZZBALL", "STRATUM-PRO", "APPTAINER-PRO", "WAREWULF-PRO", "ASCENDER-PRO"}
    chosen = {row["sku"]: row for row in picked["lines"]}
    assert wanted <= set(chosen)
    assert all(chosen[sku]["price_published"] is False for sku in wanted)
    assert picked["published_cents"] == base["published_cents"]
    assert picked["published_power_w"] == base["published_power_w"]


def test_a_selected_ciq_product_states_what_it_provides_and_why_it_is_kept() -> None:
    page = Path("workers/zcfg/src/index.js").read_text()
    catalog = json.loads(Path("workers/zcfg/src/software.json").read_text())
    assert "Selected. Prices are not published." not in page
    assert "agent-mediated reasoning can co-design the cluster and project that into the application." in page
    assert "software.products[slug]" in page
    for slug in ("fuzzball", "stratum", "apptainer", "warewulf", "ascender"):
        assert catalog["products"][slug]["value"]
