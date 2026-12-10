"""ACP-style dialog session for the admin Ask panel.

A session is a transcript. Each turn the harness shows the model the
facility MCP tools and runs the calls it chooses. The engine serves the
turn on ``Engine/Complete``. The model is the Cerebras chat API. The
browser never sees that address or the key.
"""

from __future__ import annotations

import json
import os
import threading
import time
import uuid
from urllib.request import Request, urlopen

from signals_engine.types import Completion, CompletionRequest

from signals_hardware.facility_mcp import FacilityMcp

_SYSTEM = (
    "You are the Hardware Ask panel. The operator is looking at one page "
    "of the hardware admin. Answer from that page and from what they ask. "
    "You have tools. Their descriptions say what they can do. "
    "Do not invent watts, prices, chassis, inventory, or coordinates. "
    "Reply in concise markdown."
)
_BASE = "https://api.cerebras.ai/v1"
_lock = threading.Lock()
_sessions: dict[str, list[dict]] = {}


def _key() -> str:
    return (os.environ.get("CEREBRAS_API_KEY") or "").strip()


def _model() -> str:
    # Same default the AgentRTC interactive session uses.
    return (os.environ.get("CEREBRAS_MODEL") or "qwen-3.8-27b").strip() or "qwen-3.8-27b"


def turn(session: str, text: str, page: str) -> Completion:
    """Append one operator turn and return the model reply."""
    started = time.perf_counter()
    key = _key()
    if not key:
        return Completion(
            text="The dialog model is not configured.",
            model="",
            finish_reason="error",
            fulfilled_by="signals-hardware",
        )
    from signals_hardware.ask_harness import run
    from signals_hardware.facility_offer import split_facility

    with _lock:
        history = list(_sessions.get(session) or [])
    system = _SYSTEM
    if page:
        system = f"{_SYSTEM} The operator is looking at {page}."
    messages = [{"role": "system", "content": system}]
    messages.extend(history)
    messages.append({"role": "user", "content": text})

    def post(body: dict) -> dict:
        request = Request(
            f"{_BASE}/chat/completions",
            data=json.dumps(body).encode(),
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        )
        with urlopen(request, timeout=60) as response:
            return json.loads(response.read().decode())

    reply = run(session, messages, model=_model(), mcp=_facilities(), post=post)
    visible, _created = split_facility(reply.text)
    with _lock:
        stored = _sessions.setdefault(session, [])
        stored.append({"role": "user", "content": text})
        stored.append({"role": "assistant", "content": visible})
        del stored[:-40]
    return Completion(
        text=reply.text,
        model=reply.model,
        prompt_tokens=reply.prompt_tokens,
        completion_tokens=reply.completion_tokens,
        latency_ms=(time.perf_counter() - started) * 1000,
        finish_reason=reply.finish_reason,
        fulfilled_by="signals-hardware",
    )


def complete_turn(request: CompletionRequest) -> Completion:
    """``Engine/Complete`` handler. ``messages_json`` carries the session id."""
    try:
        meta = json.loads(request.messages_json or "{}")
    except json.JSONDecodeError:
        meta = {}
    if not isinstance(meta, dict):
        meta = {}
    session = str(meta.get("session") or "").strip() or uuid.uuid4().hex
    page = str(meta.get("page") or "").strip()
    text = (request.prompt or "").strip()
    if not text:
        return Completion(text="", finish_reason="error", fulfilled_by="signals-hardware")
    return turn(session, text, page)


def clear_sessions() -> None:
    with _lock:
        _sessions.clear()


_mcp: FacilityMcp | None = None
_mcp_lock = threading.Lock()


def _facilities() -> FacilityMcp:
    global _mcp
    with _mcp_lock:
        if _mcp is None:
            _mcp = FacilityMcp()
        return _mcp
