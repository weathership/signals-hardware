"""The first map focus includes the eight interior mountain states."""

from signals_hardware.gis import FOCUS_STATES, focus_envelope


def test_the_focus_includes_arizona_nevada_and_wyoming() -> None:
    assert FOCUS_STATES == (
        "Arizona",
        "Colorado",
        "Idaho",
        "Montana",
        "Nevada",
        "New Mexico",
        "Utah",
        "Wyoming",
    )
    west, south, east, north = focus_envelope()
    assert west < -114 < east
    assert south < 33.4 < north
    assert west < -104.8 < east
    assert south < 41.1 < north
    assert -122.3 < west
