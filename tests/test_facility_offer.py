"""Ask follows MCP tool calls. A facility sentence is not handled first."""

import json

from signals_hardware.agent_session import clear_sessions, complete_turn
from signals_hardware.facility_mcp import FacilityMcp
from signals_hardware.facility_offer import split_facility
from signals_engine.types import CompletionRequest
from signals_hardware.store import MemoryStore


BOULDER = [
    {
        "ident": "KBDU",
        "name": "Boulder Municipal Airport",
        "municipality": "Boulder",
        "latitude": 40.0394,
        "longitude": -105.2258,
        "meters": 6400,
    }
]


class _Body:
    def __init__(self, payload: dict):
        self.payload = payload

    def read(self) -> bytes:
        return json.dumps(self.payload).encode()

    def __enter__(self):
        return self

    def __exit__(self, *args) -> bool:
        return False


def _reply(content: str, tool_calls: list | None = None) -> dict:
    message = {"content": content}
    if tool_calls:
        message["tool_calls"] = tool_calls
    return {
        "model": "qwen-3.8-27b",
        "choices": [{"message": message, "finish_reason": "tool_calls" if tool_calls else "stop"}],
        "usage": {"prompt_tokens": 1, "completion_tokens": 1},
    }


def test_a_facility_sentence_still_reaches_the_model(monkeypatch) -> None:
    called = {}

    def fake(request, timeout=60):
        del timeout
        called["body"] = json.loads(request.data.decode())
        return _Body(_reply("Noted."))

    monkeypatch.setenv("CEREBRAS_API_KEY", "test-key")
    monkeypatch.setattr("signals_hardware.agent_session.urlopen", fake)
    clear_sessions()
    result = complete_turn(
        CompletionRequest(
            capability="instruct",
            prompt="Please create a facility near Boulder, Colorado.",
            messages_json=json.dumps({"session": "phrase", "page": "/"}),
        )
    )
    assert called["body"]["messages"][-1]["content"] == "Please create a facility near Boulder, Colorado."
    names = {tool["function"]["name"] for tool in called["body"]["tools"]}
    assert names == {"list_facilities", "find_airports", "create_facility", "archive_facility"}
    assert result.text == "Noted."
    assert "[[facility]]" not in result.text


def test_the_harness_creates_from_the_tool_result(monkeypatch) -> None:
    store = MemoryStore()
    looked = {}

    def lookup(place):
        looked["place"] = place
        return "Boulder, Colorado, United States", [dict(row) for row in BOULDER]

    mcp = FacilityMcp(lookup=lookup, store=store)
    script = [
        _reply(
            "",
            [
                {
                    "id": "c1",
                    "type": "function",
                    "function": {
                        "name": "find_airports",
                        "arguments": json.dumps({"place": "Boulder"}),
                    },
                }
            ],
        ),
        _reply(
            "",
            [
                {
                    "id": "c2",
                    "type": "function",
                    "function": {
                        "name": "create_facility",
                        "arguments": json.dumps({"ident": "KBDU", "latitude": 1, "longitude": 2}),
                    },
                }
            ],
        ),
        _reply("Boulder Municipal is on the map."),
    ]
    seen = []

    def fake(request, timeout=60):
        del timeout
        seen.append(json.loads(request.data.decode()))
        return _Body(script.pop(0))

    monkeypatch.setenv("CEREBRAS_API_KEY", "test-key")
    monkeypatch.setattr("signals_hardware.agent_session.urlopen", fake)
    monkeypatch.setattr("signals_hardware.agent_session._facilities", lambda: mcp)
    clear_sessions()
    result = complete_turn(
        CompletionRequest(
            capability="instruct",
            prompt="Add a facility in Boulder.",
            messages_json=json.dumps({"session": "s", "page": "/"}),
        )
    )
    assert looked["place"] == "Boulder"
    assert [row["role"] for row in seen[0]["messages"] if row["role"] == "system"] == ["system"]
    assert "looking at /" in seen[0]["messages"][0]["content"]
    assert "Do not invent a latitude" in seen[0]["messages"][0]["content"]
    tool_messages = [row for row in seen[-1]["messages"] if row["role"] == "tool"]
    assert "KBDU" in tool_messages[0]["content"]
    assert "40.0394" in tool_messages[0]["content"]
    visible, payload = split_facility(result.text)
    assert visible == "Boulder Municipal is on the map."
    assert payload == {"name": "Boulder", "latitude": 40.0394, "longitude": -105.2258}
    assert store.list_facilities(0, 0, 0)[0]["longitude"] == -105.2258


def test_a_qwen_tool_block_runs_the_same_lookup(monkeypatch) -> None:
    store = MemoryStore()

    def lookup(place):
        return place, [dict(row) for row in BOULDER]

    mcp = FacilityMcp(lookup=lookup, store=store)
    script = [
        _reply(
            "<tool_call><function=find_airports><parameter=place>Boulder</parameter></function></tool_call>"
        ),
        _reply("KBDU is closest."),
    ]
    seen = []

    def fake(request, timeout=60):
        del timeout
        seen.append(json.loads(request.data.decode()))
        return _Body(script.pop(0))

    monkeypatch.setenv("CEREBRAS_API_KEY", "test-key")
    monkeypatch.setattr("signals_hardware.agent_session.urlopen", fake)
    monkeypatch.setattr("signals_hardware.agent_session._facilities", lambda: mcp)
    clear_sessions()
    result = complete_turn(
        CompletionRequest(
            capability="instruct",
            prompt="Airports in Boulder?",
            messages_json=json.dumps({"session": "qwen", "page": "/"}),
        )
    )
    assert result.text == "KBDU is closest."
    assert "tool_call" not in result.text
    assert any(row["role"] == "tool" and "KBDU" in row["content"] for row in seen[-1]["messages"])
