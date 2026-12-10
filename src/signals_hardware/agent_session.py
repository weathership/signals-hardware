"""ACP-style dialog session for the admin Ask panel.

A session is a transcript plus one model call per turn. The engine serves
the turn on ``Engine/Complete``. The model is the Cerebras chat API. The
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

_SYSTEM = (
    "You are the Hardware Ask panel. The operator is looking at one page "
    "of the hardware admin. Answer from that page and from what they ask. "
    "Do not invent watts, prices, chassis, or inventory. Reply in concise markdown."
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
    from signals_hardware.facility_offer import offer_turn, split_facility

    offered = offer_turn(session, text)
    if offered is not None:
        visible, _created = split_facility(offered)
        with _lock:
            stored = _sessions.setdefault(session, [])
            stored.append({"role": "user", "content": text})
            stored.append({"role": "assistant", "content": visible})
            del stored[:-40]
        return Completion(
            text=offered,
            model="",
            latency_ms=(time.perf_counter() - started) * 1000,
            finish_reason="stop",
            fulfilled_by="signals-hardware",
        )
    with _lock:
        history = list(_sessions.get(session) or [])
    system = _SYSTEM
    if page:
        system = f"{_SYSTEM} The operator is looking at {page}."
    messages = [{"role": "system", "content": system}]
    messages.extend(history)
    messages.append({"role": "user", "content": text})
    body = json.dumps(
        {
            "model": _model(),
            "messages": messages,
            "max_tokens": 1024,
            "temperature": 0.2,
            "reasoning_effort": "low",
        }
    ).encode()
    request = Request(
        f"{_BASE}/chat/completions",
        data=body,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    with urlopen(request, timeout=60) as response:
        payload = json.loads(response.read().decode())
    choice = (payload.get("choices") or [{}])[0]
    message = choice.get("message") or {}
    reply = message.get("content") or ""
    usage = payload.get("usage") or {}
    with _lock:
        stored = _sessions.setdefault(session, [])
        stored.append({"role": "user", "content": text})
        stored.append({"role": "assistant", "content": reply})
        del stored[:-40]
    return Completion(
        text=reply,
        model=str(payload.get("model") or _model()),
        prompt_tokens=int(usage.get("prompt_tokens") or 0),
        completion_tokens=int(usage.get("completion_tokens") or 0),
        latency_ms=(time.perf_counter() - started) * 1000,
        finish_reason=str(choice.get("finish_reason") or "stop"),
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
