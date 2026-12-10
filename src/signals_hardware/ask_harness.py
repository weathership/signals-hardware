"""ACP-style client for one Ask turn.

The harness initializes the facility MCP server, reads its tool list, and
gives those descriptions to the dialog model. When the model calls a tool,
the harness executes ``tools/call`` and feeds the result back. Operator
text is not matched against a phrase list.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from signals_hardware.facility_offer import MARKER, archived_suffix, facility_suffix

_ROUNDS = 4
_TOOL_BLOCK = re.compile(r"<tool_call\b[^>]*>.*?</tool_call>", re.IGNORECASE | re.DOTALL)
_TOOL_UNCLOSED = re.compile(r"<tool_call\b[^>]*>.*\Z", re.IGNORECASE | re.DOTALL)
_FN_BLOCK = re.compile(r"<function=([^>]+)>(.*?)</function>", re.IGNORECASE | re.DOTALL)
_PARAM = re.compile(r"<parameter=([^>]+)>(.*?)</parameter>", re.IGNORECASE | re.DOTALL)
_TOOL_TAG = re.compile(r"</?(?:tool_call|function|parameter)\b[^>]*>", re.IGNORECASE)


@dataclass
class HarnessReply:
    text: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    finish_reason: str


def openai_tools(mcp_tools: list[dict]) -> list[dict]:
    converted = []
    for tool in mcp_tools:
        converted.append(
            {
                "type": "function",
                "function": {
                    "name": tool["name"],
                    "description": tool["description"],
                    "parameters": tool.get("inputSchema") or {"type": "object", "properties": {}},
                },
            }
        )
    return converted


def tool_calls_from(message: dict) -> list[dict]:
    """OpenAI tool_calls, or a Qwen tool block written into the content."""
    calls = message.get("tool_calls")
    if isinstance(calls, list) and calls:
        return [call for call in calls if isinstance(call, dict)]
    function = message.get("function_call")
    if isinstance(function, dict) and function.get("name"):
        return [{"id": "call_0", "type": "function", "function": function}]
    content = message.get("content")
    if not isinstance(content, str) or "<tool_call" not in content.lower():
        return []
    found = []
    blocks = _TOOL_BLOCK.findall(content)
    if not blocks:
        match = _TOOL_UNCLOSED.search(content)
        blocks = [match.group(0)] if match else []
    for block in blocks:
        for name, inner in _FN_BLOCK.findall(block):
            args = {key.strip(): value.strip() for key, value in _PARAM.findall(inner)}
            found.append(
                {
                    "id": f"call_text_{len(found)}",
                    "type": "function",
                    "function": {"name": name.strip(), "arguments": json.dumps(args)},
                }
            )
    return found


def run(session: str, messages: list[dict], *, model: str, mcp, post) -> HarnessReply:
    """Run one operator turn. ``post`` sends one chat-completions body."""
    transcript = [dict(row) for row in messages]
    initialized = mcp.handle(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "signals-hardware-ask", "version": "0.1.0"},
            },
        }
    )
    instructions = str(((initialized or {}).get("result") or {}).get("instructions") or "").strip()
    if instructions:
        _fold_system(transcript, instructions)
    mcp.handle({"jsonrpc": "2.0", "method": "notifications/initialized"})
    listed = mcp.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    tools = openai_tools(((listed or {}).get("result") or {}).get("tools") or [])
    prompt_tokens = 0
    completion_tokens = 0
    seen_model = model
    finish = "stop"
    reply = ""
    last_tool = ""
    for _round in range(_ROUNDS):
        payload = post(_body(seen_model, transcript, tools))
        seen_model, finish, message, used_prompt, used_completion = _choice(payload, seen_model)
        prompt_tokens += used_prompt
        completion_tokens += used_completion
        calls = tool_calls_from(message)
        if not calls:
            reply = _visible(message.get("content") or "")
            break
        transcript.append(_assistant_message(message, calls))
        for call in calls:
            last_tool = _invoke(mcp, session, call)
            transcript.append(
                {
                    "role": "tool",
                    "tool_call_id": str(call.get("id") or "call"),
                    "content": last_tool,
                }
            )
    if not reply.strip():
        transcript.append({"role": "user", "content": "Answer the operator from the tool results."})
        payload = post(_body(seen_model, transcript, None))
        seen_model, finish, message, used_prompt, used_completion = _choice(payload, seen_model)
        prompt_tokens += used_prompt
        completion_tokens += used_completion
        reply = _visible(message.get("content") or "")
    if not reply.strip():
        reply = last_tool
    created = mcp.take_created(session)
    archived = mcp.take_archived(session)
    if created is not None:
        shown = reply.split(MARKER, 1)[0].strip() or _created_sentence(created)
        reply = shown + facility_suffix(created)
    if archived is not None and archived.get("name"):
        shown = reply.split("[[archived]]", 1)[0].strip() or f"Archived {archived['name']}."
        reply = shown + archived_suffix(archived)
    return HarnessReply(
        text=reply,
        model=seen_model,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        finish_reason=finish or "stop",
    )


def _fold_system(messages: list[dict], instructions: str) -> None:
    if messages and messages[0].get("role") == "system":
        current = str(messages[0].get("content") or "").rstrip()
        messages[0]["content"] = f"{current} {instructions}".strip()
        return
    messages.insert(0, {"role": "system", "content": instructions})


def _body(model: str, messages: list[dict], tools: list[dict] | None) -> dict:
    body = {
        "model": model,
        "messages": messages,
        "max_tokens": 1024,
        "temperature": 0.2,
        "reasoning_effort": "low",
    }
    if tools:
        body["tools"] = tools
        body["tool_choice"] = "auto"
    return body


def _choice(payload: dict, model: str) -> tuple[str, str, dict, int, int]:
    choice = (payload.get("choices") or [{}])[0]
    message = choice.get("message") or {}
    usage = payload.get("usage") or {}
    return (
        str(payload.get("model") or model),
        str(choice.get("finish_reason") or "stop"),
        message,
        int(usage.get("prompt_tokens") or 0),
        int(usage.get("completion_tokens") or 0),
    )


def _assistant_message(message: dict, calls: list[dict]) -> dict:
    content = message.get("content")
    prose = content if isinstance(content, str) else ""
    if not (isinstance(message.get("tool_calls"), list) and message.get("tool_calls")):
        prose = _visible(prose)
    return {"role": "assistant", "content": prose, "tool_calls": _normalize_calls(calls)}


def _normalize_calls(calls: list[dict]) -> list[dict]:
    normalized = []
    for index, call in enumerate(calls):
        function = call.get("function") if isinstance(call.get("function"), dict) else {}
        raw = function.get("arguments")
        if isinstance(raw, dict):
            arguments = json.dumps(raw)
        elif isinstance(raw, str) and raw.strip():
            arguments = raw
        else:
            arguments = "{}"
        normalized.append(
            {
                "id": str(call.get("id") or f"call_{index}"),
                "type": "function",
                "function": {"name": str(function.get("name") or ""), "arguments": arguments},
            }
        )
    return normalized


def _invoke(mcp, session: str, call: dict) -> str:
    function = call.get("function") if isinstance(call.get("function"), dict) else {}
    name = str(function.get("name") or "")
    raw = function.get("arguments")
    if isinstance(raw, dict):
        arguments = raw
    elif isinstance(raw, str) and raw.strip():
        try:
            arguments = json.loads(raw)
        except json.JSONDecodeError:
            arguments = {}
    else:
        arguments = {}
    if not isinstance(arguments, dict):
        arguments = {}
    response = mcp.handle(
        {
            "jsonrpc": "2.0",
            "id": call.get("id") or name or 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        },
        session=session,
    )
    result = (response or {}).get("result") or {}
    content = result.get("content") or []
    text = ""
    if isinstance(content, list) and content and isinstance(content[0], dict):
        text = str(content[0].get("text") or "")
    if result.get("isError"):
        return text or "The tool failed."
    return text or "{}"


def _visible(content: str) -> str:
    if not isinstance(content, str):
        return ""
    if "<tool_call" not in content.lower() and "<function=" not in content.lower():
        return content.strip()
    cleaned = _TOOL_BLOCK.sub(" ", content)
    cleaned = _TOOL_UNCLOSED.sub(" ", cleaned)
    cleaned = _TOOL_TAG.sub(" ", cleaned)
    return cleaned.strip()


def _created_sentence(created: dict) -> str:
    ident = f" ({created['ident']})" if created.get("ident") else ""
    return (
        f"Created {created['name']} at {created['airport']}{ident}, "
        f"{created['latitude']:.4f}, {created['longitude']:.4f}."
    )
