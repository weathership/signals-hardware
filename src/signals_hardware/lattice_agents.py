"""Lattice capabilities and agents for the Ask harness.

Peers are read from the contract. A project name is the only handle the
model sees. Targets stay on this side of the tool call.
"""

from __future__ import annotations

import grpc

from signals_engine.client import channel, complete, server_query, status
from signals_engine.contract import configured_peers
from signals_engine.types import CompletionRequest
from signals_engine.wire.zndx.agent.v1 import agent_pb2, agent_pb2_grpc
from signals_engine.wire.zndx.engine.v1 import engine_pb2


class LatticeError(ValueError):
    """The lattice call cannot be made, or the peer refused it."""


def discover(peers, *, status_of=status, agents_of=None) -> dict:
    """Healthy capabilities and hosted agents, keyed by project."""
    found: dict[str, dict] = {}
    for project, target in peers:
        name = (project or "").strip()
        if not name or name.casefold() == "signals-hardware" or not (target or "").strip():
            continue
        try:
            face = status_of(target, timeout=2)
        except Exception:
            continue
        capabilities = []
        for endpoint in face.endpoints:
            if not endpoint.healthy or not (endpoint.capability or "").strip():
                continue
            capabilities.append(
                {
                    "name": endpoint.capability.strip(),
                    "model": (endpoint.model or "").strip(),
                }
            )
        try:
            agents = (agents_of or _agents_of)(target)
        except Exception:
            agents = []
        if not capabilities and not agents:
            continue
        found[name] = {"target": target.strip(), "capabilities": capabilities, "agents": agents}
    return found


def public_directory(found: dict) -> dict:
    """The directory without dial targets."""
    peers = []
    for project in sorted(found):
        row = found[project]
        peers.append(
            {
                "project": project,
                "capabilities": list(row["capabilities"]),
                "agents": [
                    {
                        "name": agent["name"],
                        "note": agent.get("note") or "",
                        "behaviours": list(agent.get("behaviours") or []),
                        "model_capabilities": list(agent.get("model_capabilities") or []),
                    }
                    for agent in row["agents"]
                ],
            }
        )
    return {"peers": peers}


def ask_capability(found: dict, project: str, capability: str, prompt: str, *, complete_of=None) -> str:
    row, capability = _capability(found, project, capability)
    text = " ".join((prompt or "").split())
    if not text:
        raise LatticeError("A prompt is required.")
    sender = complete_of or complete
    try:
        reply = sender(
            row["target"],
            CompletionRequest(capability=capability, prompt=text, max_tokens=1024, temperature=0.2),
            timeout=25,
        )
    except Exception as exc:
        raise LatticeError(_peer_failed(exc)) from exc
    return (reply.text or "").strip() or "The peer returned an empty answer."


def ask_agent(found: dict, project: str, agent: str, instruction: str, *, run_of=None) -> str:
    row, name = _agent(found, project, agent)
    text = " ".join((instruction or "").split())
    if not text:
        raise LatticeError("An instruction is required.")
    runner = run_of or _run
    try:
        answer = runner(row["target"], name, text)
    except LatticeError:
        raise
    except Exception as exc:
        raise LatticeError(_peer_failed(exc)) from exc
    return (answer or "").strip() or "The agent returned an empty answer."


def _capability(found: dict, project: str, capability: str) -> tuple[dict, str]:
    row = _project(found, project)
    wanted = (capability or "").strip()
    names = [item["name"] for item in row["capabilities"]]
    match = next((item for item in names if item.casefold() == wanted.casefold()), None)
    if match is None:
        raise LatticeError(f"{_project_name(found, project)} does not serve {wanted or 'that capability'}.")
    return row, match


def _agent(found: dict, project: str, agent: str) -> tuple[dict, str]:
    row = _project(found, project)
    wanted = (agent or "").strip()
    match = next((item["name"] for item in row["agents"] if item["name"].casefold() == wanted.casefold()), None)
    if match is None:
        raise LatticeError(f"{_project_name(found, project)} does not host {wanted or 'that agent'}.")
    return row, match


def _project(found: dict, project: str) -> dict:
    wanted = (project or "").strip()
    for name, row in found.items():
        if name.casefold() == wanted.casefold():
            return row
    raise LatticeError(f"No answering peer is named {wanted or 'that project'}.")


def _project_name(found: dict, project: str) -> str:
    wanted = (project or "").strip().casefold()
    for name in found:
        if name.casefold() == wanted:
            return name
    return project


def _agents_of(target: str) -> list[dict]:
    try:
        with channel(target) as ch:
            response = agent_pb2_grpc.AgentsStub(ch).ListAgents(agent_pb2.ListAgentsRequest(), timeout=2)
    except grpc.RpcError as exc:
        if exc.code() != grpc.StatusCode.UNIMPLEMENTED:
            raise
        response = None
    if response is not None:
        return [_offer(agent) for agent in response.agents]
    queried = server_query(target, engine_pb2.SERVER_QUERY_KIND_AGENTS, timeout=2)
    return [
        {
            "name": hint.name,
            "note": "",
            "behaviours": [],
            "model_capabilities": list(hint.model_capabilities),
        }
        for hint in queried.agents
        if (hint.name or "").strip()
    ]


def _offer(agent) -> dict:
    return {
        "name": agent.name,
        "note": agent.note or "",
        "behaviours": list(agent.behaviours),
        "model_capabilities": list(agent.model_capabilities),
    }


def _run(target: str, agent: str, instruction: str) -> str:
    request = agent_pb2.RunRequest(
        agent=agent,
        instruction=instruction,
        reason="hardware ask",
        budget=agent_pb2.RunBudget(max_turns=4, max_seconds=20),
    )
    texts: list[str] = []
    done = ""
    with channel(target) as ch:
        for event in agent_pb2_grpc.AgentsStub(ch).Run(request, timeout=22):
            kind = event.WhichOneof("event")
            if kind == "message" and event.message.role == "assistant" and event.message.text:
                texts.append(event.message.text)
            elif kind == "done":
                done = event.done.result_text or ""
                if event.done.error and event.done.state not in {
                    agent_pb2.RUN_COMPLETED,
                    agent_pb2.RUN_STATE_UNSPECIFIED,
                }:
                    raise LatticeError(event.done.error)
    return done or (texts[-1] if texts else "")


def _peer_failed(exc: Exception) -> str:
    if isinstance(exc, grpc.RpcError):
        return f"The peer did not answer ({exc.code().name})."
    return "The peer did not answer."


def live_peers():
    from signals_hardware.engine import peer_identity

    return list(configured_peers(peer_identity(), None))
