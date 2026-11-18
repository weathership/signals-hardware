"""Keep lattice tests off the lab directory and the lab peer contract."""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _isolate_lattice(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SIGNALS_ENGINE_TARGET", raising=False)
    monkeypatch.setenv("SIGNALS_PEER_CONTRACT", "/no/such/signals-hardware-contract.json")
    monkeypatch.delenv("SIGNALS_ADVERTISE_HOST", raising=False)
    monkeypatch.delenv("SIGNALS_LATTICE_HOST", raising=False)
    monkeypatch.delenv("SIGNALS_KRB_HOST", raising=False)
    monkeypatch.delenv("HARDWARE_PRIMARY_UI", raising=False)
    monkeypatch.delenv("HARDWARE_HEALTH_URL", raising=False)
    monkeypatch.delenv("SIGNALS_ENGINE_BIND", raising=False)
    monkeypatch.delenv("SIGNALS_ENGINE_PORT", raising=False)
    monkeypatch.delenv("SIGNALS_ENGINE_ANNOUNCE", raising=False)
    monkeypatch.delenv("SIGNALS_ENGINE_DIRECTORY", raising=False)
    monkeypatch.delenv("HARDWARE_BIND", raising=False)
    monkeypatch.delenv("HARDWARE_HTTP_PORT", raising=False)
