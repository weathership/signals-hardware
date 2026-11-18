"""The hardware engine publishes a dialable target and reflects Engine."""

from __future__ import annotations

from pathlib import Path

import pytest
from grpc_reflection.v1alpha import reflection_pb2, reflection_pb2_grpc

from signals_engine.client import channel, status
from signals_hardware.app import serve
from signals_hardware.engine import PROJECT, build_engine, peer_identity


@pytest.fixture
def engine():
    running = []

    def _start(**kwargs):
        built = build_engine(**kwargs)
        built.serve(block=False)
        running.append(built)
        return built

    yield _start
    for item in running:
        item.stop()


def test_identity_binds_all_interfaces(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SIGNALS_ADVERTISE_HOST", "192.0.2.20")
    identity = peer_identity()
    assert identity.project == PROJECT
    assert identity.bind_host == "0.0.0.0"
    assert identity.port == 50951
    assert identity.advertise_host == "192.0.2.20"


def test_status_rewrites_the_configuration_page(monkeypatch: pytest.MonkeyPatch, engine) -> None:
    monkeypatch.setenv("SIGNALS_ADVERTISE_HOST", "192.0.2.20")
    monkeypatch.setenv("HARDWARE_PRIMARY_UI", "http://127.0.0.1:9/")
    monkeypatch.setenv("HARDWARE_HEALTH_URL", "http://127.0.0.1:9/health")
    identity = peer_identity(port=0)
    started = engine(
        identity=identity,
        announce=False,
        contract_path=Path("/no/such/signals-hardware-contract.json"),
    )
    target = f"127.0.0.1:{started.bound_port}"
    with channel(target) as ch:
        stub = reflection_pb2_grpc.ServerReflectionStub(ch)
        replies = list(
            stub.ServerReflectionInfo(iter([reflection_pb2.ServerReflectionRequest(list_services="")]))
        )
    names = {svc.name for reply in replies for svc in reply.list_services_response.service}
    assert "zndx.engine.v1.Engine" in names
    assert "grpc.reflection.v1alpha.ServerReflection" in names

    body = status(target)
    assert body.project == PROJECT
    by_kind = {row.kind: row for row in body.surfaces}
    assert by_kind["primary"].url == "http://192.0.2.20:9/"
    assert by_kind["primary"].healthy is False
    assert started.engine_target() == f"192.0.2.20:{started.bound_port}"


def test_surface_is_healthy_when_the_app_is_up(monkeypatch: pytest.MonkeyPatch, engine) -> None:
    httpd = serve("127.0.0.1", 0)
    port = httpd.server_address[1]
    monkeypatch.setenv("SIGNALS_ADVERTISE_HOST", "192.0.2.20")
    monkeypatch.setenv("HARDWARE_PRIMARY_UI", f"http://127.0.0.1:{port}/")
    monkeypatch.setenv("HARDWARE_HEALTH_URL", f"http://127.0.0.1:{port}/health")
    try:
        started = engine(
            identity=peer_identity(port=0),
            announce=False,
            contract_path=Path("/no/such/signals-hardware-contract.json"),
        )
        body = status(f"127.0.0.1:{started.bound_port}")
        by_kind = {row.kind: row for row in body.surfaces}
        assert by_kind["primary"].url == f"http://192.0.2.20:{port}/"
        assert by_kind["primary"].healthy is True
        assert by_kind["health"].healthy is True
    finally:
        httpd.shutdown()


def test_remote_directory_seed_is_not_rewritten(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SIGNALS_ADVERTISE_HOST", "192.0.2.20")
    monkeypatch.setenv("SIGNALS_ENGINE_TARGET", "100.96.0.9:50151")
    started = build_engine(
        identity=peer_identity(port=50951),
        announce=False,
        contract_path=Path("/no/such/signals-hardware-contract.json"),
    )
    assert started.seeds() == ["100.96.0.9:50151"]
