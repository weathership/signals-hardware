"""A facility request looks up airports, then publishes the one the operator picks."""

import json

from signals_hardware.facility_offer import choose, clear_offers, offer_turn, place_asked, split_facility
from signals_hardware.store import MemoryStore


BOULDER = [
    {
        "ident": "KBDU",
        "name": "Boulder Municipal Airport",
        "municipality": "Boulder",
        "latitude": 40.0394,
        "longitude": -105.2258,
        "meters": 6400,
    },
    {
        "ident": "KBJC",
        "name": "Rocky Mountain Metropolitan Airport",
        "municipality": "Broomfield",
        "latitude": 39.9088,
        "longitude": -105.1172,
        "meters": 18000,
    },
]


def test_a_near_request_names_the_place() -> None:
    assert place_asked("Please create a facility near Boulder, Colorado.") == "Boulder, Colorado"
    assert place_asked("What is the supply?") == ""


def test_the_operator_can_pick_by_number_or_ident() -> None:
    assert choose("2", BOULDER)["ident"] == "KBJC"
    assert choose("Use KBDU", BOULDER)["ident"] == "KBDU"
    assert choose("the other town", BOULDER) is None


def test_suggest_then_create_uses_the_airport_point() -> None:
    clear_offers()
    store = MemoryStore()
    looked = {}

    def lookup(place):
        looked["place"] = place
        return "Boulder, Colorado, United States", [dict(row) for row in BOULDER]

    suggestion = offer_turn("s", "create a facility near Boulder, Colorado", lookup=lookup, store=store)
    assert looked["place"] == "Boulder, Colorado"
    assert "KBDU" in suggestion
    assert "KBJC" in suggestion
    created = offer_turn("s", "KBDU", lookup=lookup, store=store)
    visible, payload = split_facility(created)
    assert "Created Boulder" in visible
    assert payload == {"name": "Boulder", "latitude": 40.0394, "longitude": -105.2258}
    stored = store.list_facilities(0, 0, 0)
    assert stored[0]["name"] == "Boulder"
    assert stored[0]["latitude"] == 40.0394
    assert json.loads(created.split("[[facility]]", 1)[1])["longitude"] == -105.2258
