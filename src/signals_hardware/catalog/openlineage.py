"""One OpenLineage run for a discovery mapping.

Atlas stores the event only after Signals accepts ``RecordLineage``.
This peer calls ``zndx.engine.v1.Engine/RecordLineage`` on the signals
lattice peer. It does not post to Atlas itself. Marquez-web reads
Atlas. A Metaflow artifact on the local datastore is not an Atlas
entity. The zcfg projection is the product a person uses at
zcfg.zndx.org. This run does not publish that projection. It names
the projection as the dataset the mapping feeds.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

PRODUCER = "https://signals.zndx.org/zcfg"
SCHEMA = "https://openlineage.io/spec/2-0-2/OpenLineage.json#/definitions/RunEvent"
NAMESPACE = "zcfg"
PROJECTION = "zcfg.projection"


def run_event(lineage: dict, *, run_id: str, data_uri: str = "", event_time: str | None = None) -> dict:
    """The candidates step: crawled texts and the ontology in, the mapping out."""
    when = event_time or datetime.now(timezone.utc).isoformat()
    ontology = lineage.get("ontology") or {}
    inputs = [
        _dataset(
            "ontology/hardware-socket.owl",
            {"sha256": ontology.get("sha256") or "", "sdg_git": ontology.get("sdg_git") or ""},
        )
    ]
    for row in lineage.get("mappings") or []:
        if not isinstance(row, dict) or not row.get("url"):
            continue
        inputs.append(
            _dataset(
                str(row["url"]),
                {
                    "text_sha256": row.get("text_sha256") or "",
                    "vendor": row.get("vendor") or "",
                    "elements": list(row.get("elements") or []),
                },
            )
        )
    output = _dataset(
        "zcfg.extraction.de_mapping",
        {
            "data_uri": data_uri,
            "tx_id": run_id,
            "feeds": PROJECTION,
            "projection_surface": "https://zcfg.zndx.org",
        },
    )
    return {
        "eventType": "COMPLETE",
        "eventTime": when,
        "producer": PRODUCER,
        "schemaURL": SCHEMA,
        "run": {"runId": run_id},
        "job": {"namespace": NAMESPACE, "name": "HardwareDiscoveryFlow.candidates"},
        "inputs": inputs,
        "outputs": [output],
    }


def signals_target(peers: list[tuple[str, str]]) -> str:
    """The lattice address of the Signals engine. Empty when it is not a peer."""
    for project, target in peers:
        if (project or "").strip().casefold() == "signals" and (target or "").strip():
            return target.strip()
    return ""


def post_run_event(event: dict, *, call=None, peers: list[tuple[str, str]] | None = None) -> dict:
    """Send the event through RecordLineage. A missing peer does not fail the flow."""
    import grpc

    from signals_engine.wire.zndx.engine.v1 import engine_pb2, engine_pb2_grpc

    request = engine_pb2.LineageRequest(
        event_json=json.dumps(event),
        event_type=str(event.get("eventType") or ""),
    )
    target = ""
    if call is None:
        target = signals_target(peers if peers is not None else _lattice_peers())
        if not target:
            return {"status": "unavailable", "reason": "Signals is not a lattice peer."}

        def call(payload):
            with grpc.insecure_channel(target) as channel:
                return engine_pb2_grpc.EngineStub(channel).RecordLineage(payload, timeout=15)

    try:
        response = call(request)
    except Exception as exc:
        return {"status": "unavailable", "reason": exc.__class__.__name__}
    if not getattr(response, "accepted", False):
        return {"status": "refused", "reason": "Signals did not accept the event."}
    return {"status": "ok", "runId": event["run"]["runId"], "target": target}


def _lattice_peers() -> list[tuple[str, str]]:
    from signals_engine.contract import configured_peers
    from signals_engine.types import PeerIdentity

    return configured_peers(PeerIdentity(project="signals-hardware"), None)


def _dataset(name: str, facts: dict) -> dict:
    return {
        "namespace": NAMESPACE,
        "name": name,
        "facets": {
            "zcfg_lineage": {
                "_producer": PRODUCER,
                "_schemaURL": SCHEMA,
                **facts,
            }
        },
    }
