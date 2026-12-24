"""Push ACP decisions to Semantica over the lattice.

The Metaflow run talks to the Semantica peer with
``zndx.semantica.v1.Decisions/Record``. It does not call Semantica HTTP.
Caller identity is gRPC metadata. A missing peer does not fail the flow.
"""

from __future__ import annotations

import grpc

from signals_hardware.wire.zndx.semantica.v1 import decisions_pb2, decisions_pb2_grpc


def semantica_target(peers: list[tuple[str, str]]) -> str:
    """The lattice address of the Semantica engine. Empty when it is not a peer."""
    for project, target in peers:
        if (project or "").strip().casefold() == "semantica" and (target or "").strip():
            return target.strip()
    return ""


def record_decisions(
    decisions: list[dict],
    *,
    call=None,
    peers: list[tuple[str, str]] | None = None,
    run_id: str = "",
    tx_id: str = "",
) -> dict:
    """Record the session, then each mapping and Brave search it caused."""
    target = ""
    if call is None:
        target = semantica_target(peers if peers is not None else _lattice_peers())
        if not target:
            return {"status": "unavailable", "reason": "Semantica is not a lattice peer.", "decision_ids": []}

        def call(request, metadata):
            with grpc.insecure_channel(target) as channel:
                return decisions_pb2_grpc.DecisionsStub(channel).Record(
                    request, timeout=15, metadata=metadata
                )

    metadata = [("x-signals-project", "zcfg"), ("x-signals-agent", "signals-hardware-elements")]
    if run_id:
        metadata.append(("x-signals-run-id", run_id))
    if tx_id:
        metadata.append(("x-signals-tx-id", tx_id))
    ids: dict[str, str] = {}
    recorded: list[str] = []
    for item in decisions:
        caused = ids.get(item.get("caused_by") or "", "")
        request = decisions_pb2.RecordDecisionRequest(
            category=item.get("category") or "",
            scenario=item.get("scenario") or "",
            reasoning=item.get("reasoning") or "",
            outcome=item.get("outcome") or "",
            confidence=float(item.get("confidence") or 0.0),
            decision_maker="signals-hardware-elements",
            entities=list(item.get("entities") or []),
            caused_by=caused,
            relationship=item.get("relationship") or "",
            policy_result=decisions_pb2.POLICY_RESULT_CHECKED,
        )
        try:
            response = call(request, metadata)
        except Exception as exc:
            return {
                "status": "unavailable",
                "reason": exc.__class__.__name__,
                "decision_ids": recorded,
                "target": target,
            }
        server_id = str(getattr(response, "decision_id", "") or "")
        if not server_id:
            return {
                "status": "refused",
                "reason": "Semantica returned no decision id.",
                "decision_ids": recorded,
                "target": target,
            }
        ids[str(item.get("local_id") or "")] = server_id
        recorded.append(server_id)
    return {"status": "ok", "target": target, "decision_ids": recorded}


def _lattice_peers() -> list[tuple[str, str]]:
    from signals_engine.contract import configured_peers
    from signals_engine.types import PeerIdentity

    return configured_peers(PeerIdentity(project="signals-hardware"), None)
