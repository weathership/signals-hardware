"""A manufacturing point is a card only when it sits inside the drive-time ring."""

import json

from signals_hardware.industry import cards_inside, contains


def test_a_point_in_the_ring_is_inside_and_a_hole_is_not() -> None:
    square = [[[0, 0], [4, 0], [4, 4], [0, 4], [0, 0]]]
    holed = [
        [[0, 0], [4, 0], [4, 4], [0, 4], [0, 0]],
        [[1, 1], [2, 1], [2, 2], [1, 2], [1, 1]],
    ]
    assert contains([square], 1, 1)
    assert not contains([square], 5, 1)
    assert not contains([holed], 1.5, 1.5)
    assert contains([holed], 3, 3)


def test_only_the_plant_inside_the_polygon_is_a_card(monkeypatch) -> None:
    square = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [2, 0], [2, 2], [0, 2], [0, 0]]]},
                "properties": {"name": "Elko"},
            }
        ],
    }

    def rings(points, minutes):
        assert points[0]["name"] == "Elko"
        assert minutes == 30
        return 200, json.dumps(square).encode()

    monkeypatch.setattr("signals_hardware.gis_proxy.isochrone_collection", rings)
    monkeypatch.setattr(
        "signals_hardware.industry.candidates_for",
        lambda facility: [
            {
                "name": "Inside",
                "address": "1 Main",
                "county": "ELKO",
                "naics": "333131",
                "what": "MINING MACHINERY",
                "product": "MINING EQUIPMENT",
                "employees": 10,
                "longitude": 1,
                "latitude": 1,
            },
            {
                "name": "Outside",
                "address": "9 Main",
                "county": "OTHER",
                "naics": "1",
                "what": "OTHER",
                "product": "OTHER",
                "employees": 99,
                "longitude": 5,
                "latitude": 5,
            },
        ],
    )
    status, body = cards_inside([{"name": "Elko", "latitude": 1.0, "longitude": 1.0}], 30)
    assert status == 200
    payload = json.loads(body.decode())
    assert [row["name"] for row in payload["sites"]] == ["Inside"]
    assert payload["sites"][0]["within"] == ["Elko"]
    assert payload["minutes"] == 30


def test_no_selected_facility_is_an_empty_card_list() -> None:
    status, body = cards_inside([], 30)
    assert status == 200
    assert json.loads(body.decode()) == {"minutes": 30, "sites": []}
