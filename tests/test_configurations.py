"""Configurations we author, and the empty user harvest."""

from signals_hardware.catalog.configurations import collect
from signals_hardware.config_api import ConfigApi
from signals_hardware.store import MemoryStore


def test_authored_configurations_are_ours_and_user_rows_stay_empty() -> None:
    held = collect([])
    assert held["user"] == 0
    assert held["ours"] == 6
    names = [row["name"] for row in held["rows"]]
    assert names == [
        "1 rack",
        "1 rack, inference",
        "2 racks",
        "2 racks, inference",
        "3 racks",
        "3 racks, inference",
    ]
    assert all(row["origin"] == "ours" for row in held["rows"])


def test_a_saved_profile_keeps_the_origin_we_set() -> None:
    store = MemoryStore()
    api = ConfigApi(store)
    saved = api.save_profile({"selected": ["colfax-5"], "origin": "ours", "summary": "Dock match"})
    assert saved["origin"] == "ours"
    listed = api.list_profiles()["profiles"]
    assert listed[0]["origin"] == "ours"
    held = collect(listed)
    assert held["user"] == 0
    assert any(row["name"] == "Dock match" and row["origin"] == "ours" for row in held["rows"])


def test_a_harvested_profile_is_user_initiated() -> None:
    store = MemoryStore()
    api = ConfigApi(store)
    api.save_profile({"selected": ["colfax-5"], "origin": "user", "summary": "Visitor rack"})
    held = collect(api.list_profiles()["profiles"])
    assert held["user"] == 1
    assert any(row["origin"] == "user" and row["name"] == "Visitor rack" for row in held["rows"])
