"""Agent traces for one facility, read from Gaius over signals-protocol.

The admin asks this engine. This engine asks the Gaius peer. Thoughts
that do not name the facility are left out. A peer-local note path is
never returned.
"""

from __future__ import annotations

import json

import grpc

from signals_engine.contract import configured_peers
from signals_engine.types import PeerIdentity
from signals_engine.wire.zndx.engine.v1 import engine_pb2, engine_pb2_grpc


def mentions(thought: dict, facility: str) -> bool:
    """True when the trace text names the facility."""
    needle = facility.casefold().strip()
    if not needle:
        return False
    parts = [
        thought.get("title") or "",
        thought.get("summary") or "",
        thought.get("excerpt") or "",
        " ".join(thought.get("domains") or []),
    ]
    return needle in " ".join(parts).casefold()


# Gaius is running on this machine. Its traces do not name the town, so
# this peer sites them at the facility that is here.
SITED_FACILITY = "Buena Vista"


def gaius_target(peers: list[tuple[str, str]]) -> str:
    for project, target in peers:
        if (project or "").strip().casefold() == "gaius" and (target or "").strip():
            return target.strip()
    return ""


def _thought_dict(thought) -> dict:
    return {
        "id": thought.id,
        "at_ms": int(thought.at_ms or 0),
        "kind": thought.kind or "",
        "title": thought.title or "",
        "summary": thought.summary or "",
        "excerpt": thought.excerpt or "",
        "domains": list(thought.domains),
        "salience": float(thought.salience or 0),
    }


def public_trace(thought: dict, place: dict | None = None) -> dict:
    """The fields the details sidebar shows. No note path.

    ``place`` is this peer's geography for the trace. Gaius does not
    send coordinates.
    """
    row = {
        "id": thought.get("id") or "",
        "at_ms": int(thought.get("at_ms") or 0),
        "kind": thought.get("kind") or "",
        "title": thought.get("title") or "",
        "summary": thought.get("summary") or "",
        "excerpt": thought.get("excerpt") or "",
        "salience": float(thought.get("salience") or 0),
    }
    if place:
        row["facility"] = place.get("name") or ""
        row["latitude"] = place.get("latitude")
        row["longitude"] = place.get("longitude")
    return row


def peer_is_here(target: str, advertise_host: str) -> bool:
    """True when that peer is this machine. The contract uses the advertise host."""
    host = target.rsplit(":", 1)[0].strip().casefold()
    here = (advertise_host or "").strip().casefold()
    if not host:
        return False
    if host in {"127.0.0.1", "localhost", "::1"}:
        return True
    return bool(here) and host == here


def fill_thoughts(
    request,
    response,
    *,
    peers: list[tuple[str, str]],
    fetch,
    advertise_host: str = "",
) -> None:
    """Copy Gaius thoughts for ``request.query``.

    A trace that names the facility matches anywhere. Traces from the
    Gaius process on this machine match the facility sited here, and
    the caller adds that facility's coordinates.
    """
    facility = (request.query or "").strip()
    hint = response.thoughts_hint
    hint.project = "gaius"
    if not facility:
        hint.note = "Name the facility."
        return
    target = gaius_target(peers)
    if not target:
        hint.note = "Gaius is not a lattice peer."
        return
    try:
        remote = fetch(target)
    except Exception:
        hint.note = "Gaius did not return traces."
        return
    rows = [_thought_dict(thought) for thought in remote.thoughts_hint.thoughts]
    here = peer_is_here(target, advertise_host)
    sited = facility.casefold() == SITED_FACILITY.casefold() and here
    kept = rows if sited else [row for row in rows if mentions(row, facility)]
    hint.total_in_window = len(kept)
    hint.note = "" if kept else "No agent traces for this facility."
    for row in kept:
        item = hint.thoughts.add()
        item.id = row["id"]
        item.at_ms = row["at_ms"]
        item.kind = row["kind"]
        item.title = row["title"]
        item.summary = row["summary"]
        item.excerpt = row["excerpt"]
        item.salience = row["salience"]


def ask_gaius(target: str):
    request = engine_pb2.ServerQueryRequest(
        kind=engine_pb2.SERVER_QUERY_KIND_THOUGHTS,
        origin_project="signals-hardware",
        limit=12,
    )
    with grpc.insecure_channel(target) as channel:
        return engine_pb2_grpc.EngineStub(channel).ServerQuery(request, timeout=6)


def traces_for(facility: str, *, local_target: str) -> dict:
    """Ask this engine, which asks Gaius. Used by the admin."""
    request = engine_pb2.ServerQueryRequest(
        kind=engine_pb2.SERVER_QUERY_KIND_THOUGHTS,
        origin_project="signals-hardware",
        query=facility,
        limit=12,
    )
    try:
        with grpc.insecure_channel(local_target) as channel:
            response = engine_pb2_grpc.EngineStub(channel).ServerQuery(request, timeout=8)
    except Exception:
        return {"facility": facility, "traces": [], "note": "The engine did not answer."}
    hint = response.thoughts_hint
    place = _place(facility) if hint.thoughts else None
    traces = [public_trace(_thought_dict(thought), place) for thought in hint.thoughts]
    payload = {"facility": facility, "traces": traces, "note": hint.note or ""}
    if place:
        payload["latitude"] = place.get("latitude")
        payload["longitude"] = place.get("longitude")
    return payload


def _place(facility: str) -> dict | None:
    """Coordinates from the facility row. Missing coordinates stay absent."""
    try:
        from signals_hardware.client import HardwareClient

        rows = HardwareClient().list_facilities()
    except Exception:
        return None
    for row in rows:
        if (row.get("name") or "").casefold() == facility.casefold():
            if row.get("latitude") is None or row.get("longitude") is None:
                return None
            return {
                "name": row["name"],
                "latitude": row["latitude"],
                "longitude": row["longitude"],
            }
    return None


def bind_thoughts(identity: PeerIdentity, contract_path):
    """ServerQuery hook: kind THOUGHTS with a facility name in ``query``."""

    def fill(request, response) -> None:
        if int(request.kind or 0) != int(engine_pb2.SERVER_QUERY_KIND_THOUGHTS):
            return
        peers = list(configured_peers(identity, contract_path))
        fill_thoughts(
            request,
            response,
            peers=peers,
            fetch=ask_gaius,
            advertise_host=identity.advertise_host or "",
        )

    return fill


def traces_json(facility: str, *, local_target: str) -> bytes:
    return json.dumps(traces_for(facility, local_target=local_target)).encode()
