"""Lattice face for the hardware configuration peer.

``zndx.engine.v1.Engine`` and Open Inference Protocol share one port, with
server reflection. The process binds every interface and announces
``<advertise-host>:<port>``. Loopback is not that host, so a peer on the
local network or a Cloudflare WARP client can dial the published target.
"""

from __future__ import annotations

import logging
import os
import socket
from pathlib import Path
from urllib.parse import urlparse

import signals_engine
from signals_engine.advertise import rewrite_public_url
from signals_engine.types import EngineHooks, PeerIdentity, SurfaceSpec

from signals_hardware import __version__
from signals_hardware.advertise import choose_advertise_host

log = logging.getLogger("signals_hardware.engine")

PROJECT = "signals-hardware"
ENGINE_PORT = 50951


def engine_bind() -> str:
    return (os.environ.get("SIGNALS_ENGINE_BIND") or "0.0.0.0").strip() or "0.0.0.0"


def engine_port() -> int:
    raw = (os.environ.get("SIGNALS_ENGINE_PORT") or str(ENGINE_PORT)).strip()
    return int(raw or str(ENGINE_PORT))


def _flag(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() not in {"0", "false", "no"}


def primary_ui() -> str:
    return (os.environ.get("HARDWARE_PRIMARY_UI") or "http://127.0.0.1:9891/").strip()


def health_url() -> str:
    return (os.environ.get("HARDWARE_HEALTH_URL") or "http://127.0.0.1:9891/health").strip()


def peer_identity(
    *,
    port: int | None = None,
    bind_host: str | None = None,
    advertise_host: str | None = None,
    repo_root: Path | None = None,
) -> PeerIdentity:
    """Identity of this process. The project name is ``signals-hardware``."""
    if bind_host is None:
        bind_host = engine_bind()
    if port is None:
        port = engine_port()
    if advertise_host is None:
        advertise_host = choose_advertise_host()
    if repo_root is None:
        candidate = Path(__file__).resolve().parents[2]
        repo_root = candidate if (candidate / ".git").exists() else None
    return PeerIdentity(
        project=PROJECT,
        port=port,
        bind_host=bind_host,
        advertise_host=advertise_host,
        primary_ui=primary_ui(),
        health_url=health_url(),
        repo_root=repo_root,
        version=__version__,
    )


def _tcp_open(url: str) -> bool:
    parsed = urlparse(url)
    host = parsed.hostname or "127.0.0.1"
    if host in {"0.0.0.0", "::"}:
        host = "127.0.0.1"
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    sock = socket.socket()
    sock.settimeout(0.2)
    try:
        sock.connect((host, port))
        return True
    except OSError:
        return False
    finally:
        sock.close()


def surface_probe(identity: PeerIdentity) -> list[SurfaceSpec]:
    """Publish the configuration page on the advertise host. Health is a local dial."""
    rows: list[SurfaceSpec] = []
    if identity.primary_ui:
        rows.append(
            SurfaceSpec(
                kind="primary",
                url=rewrite_public_url(identity.primary_ui, identity),
                healthy=_tcp_open(identity.primary_ui),
            )
        )
    if identity.health_url:
        rows.append(
            SurfaceSpec(
                kind="health",
                url=rewrite_public_url(identity.health_url, identity),
                healthy=_tcp_open(identity.health_url),
            )
        )
    return rows


def build_engine(
    *,
    identity: PeerIdentity | None = None,
    announce: bool | None = None,
    directory: bool | None = None,
    contract_path: Path | None = None,
    directory_targets: tuple[str, ...] = (),
    native: tuple = (),
):
    """Construct the shared engine. Does not bind a port."""
    if identity is None:
        identity = peer_identity()
    if announce is None:
        announce = _flag("SIGNALS_ENGINE_ANNOUNCE", True)
    if directory is None:
        directory = _flag("SIGNALS_ENGINE_DIRECTORY", False)
    from signals_engine.wire.zndx.engine.v1 import engine_pb2
    from signals_hardware.agent_session import complete_turn
    from signals_hardware.facility_traces import bind_thoughts

    hooks = EngineHooks(
        surfaces=lambda: surface_probe(identity),
        complete=complete_turn,
        query={
            int(engine_pb2.SERVER_QUERY_KIND_THOUGHTS): bind_thoughts(identity, contract_path)
        },
        native=tuple(native),
    )
    return signals_engine.LatticeEngine(
        identity,
        hooks,
        directory=directory,
        announce_to_directory=announce,
        contract_path=contract_path,
        directory_targets=directory_targets,
    )


def _open_api():
    import time

    from signals_hardware.config_api import ConfigApi
    from signals_hardware.service import native_config
    from signals_hardware.store import PostgresStore, open_store

    url = (os.environ.get("HARDWARE_DATABASE_URL") or "").strip()
    if url:
        deadline = time.time() + 30
        last = ""
        while time.time() < deadline:
            try:
                PostgresStore(url)
                break
            except Exception as exc:
                last = str(exc)
                time.sleep(0.5)
        else:
            raise SystemExit(f"postgres not ready: {last}")
    store = open_store()
    api = ConfigApi(store)
    from signals_hardware.facility_exchange import native_facilities

    return api, (native_config(api), native_facilities(store))


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    identity = peer_identity()
    announce = _flag("SIGNALS_ENGINE_ANNOUNCE", True)
    _api, native = _open_api()
    engine = build_engine(identity=identity, announce=announce, native=native)
    log.info(
        "signals-hardware protocol %s bind %s:%s advertise %s seeds %s",
        signals_engine.PROTOCOL_SHA,
        identity.bind_host,
        identity.port,
        identity.advertise_host or "(none)",
        ", ".join(engine.seeds()) or "(none)",
    )
    if not identity.advertise_host:
        log.warning("no advertise host; Announce cannot publish a dialable target")
    elif announce and not engine.seeds():
        log.warning(
            "no directory seeds; set SIGNALS_ENGINE_TARGET to a directory "
            "reachable on the LAN or through Cloudflare WARP"
        )
    engine.serve(block=True)


if __name__ == "__main__":
    main()
