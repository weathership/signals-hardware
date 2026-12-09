"""The first map focus includes the eight interior mountain states."""

import pytest

from signals_hardware.gis import (
    FOCUS_STATES,
    GIS_CACHE_ROOT,
    OSM_OBJECT_PREFIX,
    TILES_OBJECT_PREFIX,
    VALHALLA_OBJECT_PREFIX,
    focus_envelope,
    gis_cache,
)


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


def test_osm_and_tiles_use_the_zcfg_rustfs_prefix() -> None:
    assert OSM_OBJECT_PREFIX == "gis/osm"
    assert TILES_OBJECT_PREFIX == "gis/tiles"
    assert VALHALLA_OBJECT_PREFIX == "gis/valhalla"
    assert GIS_CACHE_ROOT == "/raid/signals/zcfg/gis"
    assert ".devenv" not in str(gis_cache("osm"))
    assert not str(gis_cache("tiles")).startswith("/home/")


def test_gis_cache_refuses_the_system_drive(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(
        "HARDWARE_GIS_CACHE",
        "/home/rch/local/src/wxs/signals-hardware/.devenv/state/valhalla",
    )
    with pytest.raises(ValueError):
        gis_cache("valhalla")
