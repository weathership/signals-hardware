from pathlib import Path

from signals_hardware.catalog.budget import ML4_FP8_GB, respond
from signals_hardware.catalog.extensions import (
    CEREBRAS_LINK,
    CEREBRAS_OPEN,
    GALAXY_LINK,
    GALAXY_LIST_CENTS,
    GALAXY_OPEN,
    active_bf4_gb,
    cerebras_detail,
    dram_units,
    galaxy_detail,
    galaxy_units,
    sram_units,
)
from signals_hardware.catalog.heuristics import Snapshot, evaluate
from signals_hardware.catalog.navigation import links_for


def test_galaxy_sizing_is_the_sram_fit_for_mistral_large_4() -> None:
    assert ML4_FP8_GB == 1061
    assert active_bf4_gb() == 26
    assert dram_units() == 2
    assert sram_units() == 5
    assert galaxy_units() == 5
    assert "gpt-oss-120b" in GALAXY_OPEN
    assert "not this size" in GALAXY_OPEN
    assert "$160,000" in GALAXY_OPEN
    assert "12 kW" in GALAXY_OPEN


def test_extensions_stay_off_the_bill_until_inference_is_unlocked() -> None:
    below = {row.heuristic: row for row in evaluate(Snapshot(budget=0, galaxy_allowed=True, cerebras_allowed=True))}
    assert below["galaxy_step"].signature == "galaxy:below"
    assert below["cerebras_step"].signature == "cerebras:below"
    assert below["galaxy_step"].evidence["published_cents"] == 0
    assert below["galaxy_step"].evidence["units"] == 0
    closed = {row.heuristic: row for row in evaluate(Snapshot(budget=2))}
    assert closed["galaxy_step"].signature == "galaxy:closed"
    assert closed["galaxy_step"].evidence["units"] == 0
    assert closed["galaxy_step"].evidence["u"] == 0
    assert closed["galaxy_step"].evidence["sram_units"] == 5
    assert closed["galaxy_step"].evidence["dram_units"] == 2
    assert closed["galaxy_step"].evidence["list_cents"] == GALAXY_LIST_CENTS
    assert closed["cerebras_step"].evidence["units"] == 0
    opened = {row.heuristic: row for row in evaluate(Snapshot(budget=6, galaxy_allowed=True, cerebras_allowed=True))}
    assert opened["galaxy_step"].signature == "galaxy:open"
    assert opened["galaxy_step"].detail == GALAXY_OPEN
    assert opened["cerebras_step"].detail == CEREBRAS_OPEN
    assert opened["cerebras_step"].evidence["published_cents"] == 0
    card = respond(6)
    assert all(line["name"] != "Tenstorrent Galaxy" for line in card["hbom"]["required"])
    assert "stays off this bill" in card["hbom"]["required"][-1]["note"]


def test_the_phone_page_uses_the_same_extension_sentences() -> None:
    page = Path("workers/zcfg/src/index.js").read_text()
    for index in (0, 2):
        for allowed in (False, True):
            assert galaxy_detail(allowed, index) in page
            assert cerebras_detail(allowed, index) in page
    assert "Allow Cerebras" in page
    assert "Allow Tenstorrent" in page
    assert 'heuristic: "galaxy_step"' in page
    assert 'heuristic: "cerebras_step"' in page
    rows = links_for({"budget": 2, "galaxy_allowed": True, "cerebras_allowed": True})
    assert any(row.label == "Tenstorrent" and row.note == GALAXY_LINK for row in rows)
    assert any(row.label == "Cerebras CS-3" and row.note == CEREBRAS_LINK for row in rows)
    for row in rows:
        if row.label in {"Tenstorrent", "Cerebras CS-3"}:
            assert row.note in page
            assert row.url in page
    assert all(row.label != "Tenstorrent" for row in links_for({"budget": 0, "galaxy_allowed": True}))
