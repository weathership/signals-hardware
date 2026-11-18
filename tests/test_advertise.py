"""Advertise host selection for a LAN server and a WARP-only server."""

from __future__ import annotations

import pytest

from signals_engine.advertise import is_loopback_host
from signals_hardware.advertise import choose_advertise_host, resolves_only_to_loopback

LAN = [
    ("lo", "127.0.0.1"),
    ("flannel.1", "10.42.0.0"),
    ("enp195s0f0", "192.0.2.55"),
    ("CloudflareWARP", "100.96.0.4"),
]
WARP_ONLY = [
    ("lo", "127.0.0.1"),
    ("CloudflareWARP", "100.96.0.4"),
]


def _resolve(mapping: dict[str, list[str]]):
    def resolve(host: str) -> list[str]:
        if host not in mapping:
            raise OSError(host)
        return mapping[host]

    return resolve


def test_route_source_is_the_lan_address() -> None:
    host = choose_advertise_host(
        LAN,
        route_source="192.0.2.55",
        resolve=_resolve({"hardware.example": ["203.0.113.8"]}),
    )
    # No env in this test: the route source is the LAN address.
    assert host == "192.0.2.55"


def test_env_host_beats_the_lan_address(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SIGNALS_ADVERTISE_HOST", "hardware.example")
    host = choose_advertise_host(
        LAN,
        route_source="192.0.2.55",
        resolve=_resolve({"hardware.example": ["203.0.113.8"]}),
    )
    assert host == "hardware.example"


def test_loopback_env_falls_through(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SIGNALS_ADVERTISE_HOST", "127.0.0.1")
    monkeypatch.setenv("SIGNALS_LATTICE_HOST", "hardware.example")
    host = choose_advertise_host(
        LAN,
        route_source="192.0.2.55",
        resolve=_resolve({"hardware.example": ["203.0.113.8"], "127.0.0.1": ["127.0.0.1"]}),
    )
    assert host == "hardware.example"


def test_name_that_resolves_only_to_loopback_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SIGNALS_ADVERTISE_HOST", "tinybox.dev.vista.zndx.org")
    host = choose_advertise_host(
        LAN,
        route_source="192.0.2.55",
        resolve=_resolve({"tinybox.dev.vista.zndx.org": ["127.0.0.1"]}),
    )
    assert host == "192.0.2.55"


def test_unresolvable_name_is_kept(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SIGNALS_ADVERTISE_HOST", "remote.warp.example")
    host = choose_advertise_host(LAN, route_source="192.0.2.55", resolve=_resolve({}))
    assert host == "remote.warp.example"


def test_lan_wins_when_warp_is_also_up() -> None:
    host = choose_advertise_host(LAN, route_source="", resolve=_resolve({}))
    assert host == "192.0.2.55"


def test_warp_cgnat_when_there_is_no_lan() -> None:
    host = choose_advertise_host(WARP_ONLY, route_source="100.96.0.4", resolve=_resolve({}))
    assert host == "100.96.0.4"


def test_overlay_address_is_not_the_target() -> None:
    host = choose_advertise_host(
        [("flannel.1", "10.42.0.0"), ("docker0", "172.17.0.1")],
        route_source="10.42.0.0",
        resolve=_resolve({}),
    )
    assert host == ""


def test_live_host_is_dialable() -> None:
    host = choose_advertise_host()
    assert host
    assert not is_loopback_host(host)
    assert not resolves_only_to_loopback(host)
