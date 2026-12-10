"""Facility actions are MCP tools. Coordinates come from the lookup."""

import json
from io import BytesIO

from signals_hardware.facility_mcp import FacilityMcp, acp_server, read_message, serve_stdio
from signals_hardware.facility_offer import facility_suffix, split_facility
from signals_hardware.store import MemoryStore


BOULDER = [
    {
        "ident": "KBDU",
        "name": "Boulder Municipal Airport",
        "municipality": "Boulder",
        "latitude": 40.0394,
        "longitude": -105.2258,
        "meters": 6400,
    },
    {
        "ident": "KBJC",
        "name": "Rocky Mountain Metropolitan Airport",
        "municipality": "Broomfield",
        "latitude": 39.9088,
        "longitude": -105.1172,
        "meters": 18000,
    },
]


def _mcp() -> tuple[FacilityMcp, MemoryStore]:
    store = MemoryStore()

    def lookup(place):
        assert place == "Boulder, Colorado"
        return "Boulder, Colorado, United States", [dict(row) for row in BOULDER]

    return FacilityMcp(lookup=lookup, store=store), store


def _call(mcp: FacilityMcp, name: str, arguments: dict, session: str = "s") -> dict:
    response = mcp.handle(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        },
        session=session,
    )
    result = response["result"]
    text = result["content"][0]["text"]
    return {"error": result.get("isError"), "text": text, "body": json.loads(text) if not result.get("isError") else None}


def test_the_tool_list_describes_actions_without_a_phrase_list() -> None:
    mcp, _store = _mcp()
    listed = mcp.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    tools = {tool["name"]: tool for tool in listed["result"]["tools"]}
    assert set(tools) == {
        "list_facilities",
        "find_airports",
        "create_facility",
        "archive_facility",
        "list_lattice",
        "ask_capability",
        "ask_agent",
    }
    create = tools["create_facility"]["inputSchema"]["properties"]
    assert set(create) == {"ident"}
    assert "latitude" not in create
    blob = json.dumps(listed["result"])
    assert "Reply with a number" not in blob
    initialized = mcp.handle(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"protocolVersion": "2024-11-05"},
        }
    )
    assert initialized["result"]["serverInfo"]["name"] == "signals-hardware-facilities"
    assert "Do not invent a latitude" in initialized["result"]["instructions"]


def test_create_uses_the_lookup_point_and_rejects_other_sessions() -> None:
    mcp, store = _mcp()
    found = _call(mcp, "find_airports", {"place": "Boulder, Colorado", "latitude": 1})
    assert found["body"]["airports"][0]["ident"] == "KBDU"
    refused = _call(
        mcp,
        "create_facility",
        {"ident": "KBDU", "latitude": 1, "longitude": 2},
        session="other",
    )
    assert refused["error"] is True
    assert store.list_facilities(0, 0, 0) == []
    created = _call(mcp, "create_facility", {"ident": "kbdu", "latitude": 1, "longitude": 2})
    assert created["error"] is False
    assert created["body"]["latitude"] == 40.0394
    assert created["body"]["longitude"] == -105.2258
    stored = store.list_facilities(0, 0, 0)
    assert stored[0]["name"] == "Boulder"
    assert stored[0]["latitude"] == 40.0394
    listed = _call(mcp, "list_facilities", {})
    assert listed["body"]["facilities"][0]["name"] == "Boulder"
    taken = mcp.take_created("s")
    visible, payload = split_facility("Created it." + facility_suffix(taken))
    assert payload == {"name": "Boulder", "latitude": 40.0394, "longitude": -105.2258}
    assert visible == "Created it."


def test_archive_keeps_the_record_and_drops_the_live_row() -> None:
    mcp, store = _mcp()
    _call(mcp, "find_airports", {"place": "Boulder, Colorado"})
    _call(mcp, "create_facility", {"ident": "KBDU"})
    entity_id = next(iter(store._facilities))
    store.save_message(entity_id, "note", b"kept")
    archived = _call(mcp, "archive_facility", {"name": "boulder", "latitude": 1, "longitude": 2})
    assert archived["error"] is False
    assert archived["body"] == {"archived": True, "name": "Boulder", "kept": True}
    assert store.list_facilities(0, 0, 0) == []
    assert store.kept_message(entity_id, "note") == b"kept"
    history = store.placement_history(entity_id)
    assert history[0]["ident"] == "KBDU"
    assert history[0]["latitude"] == 40.0394
    assert history[0]["longitude"] == -105.2258
    assert store._facilities[entity_id]["is_live"] is False
    missing = _call(mcp, "archive_facility", {"name": "Boulder"})
    assert missing["error"] is True


def test_create_without_a_lookup_does_not_publish() -> None:
    mcp, store = _mcp()
    refused = _call(mcp, "create_facility", {"ident": "KBDU"})
    assert refused["error"] is True
    assert "find_airports" in refused["text"]
    assert store.list_facilities(0, 0, 0) == []


def test_stdio_speaks_content_length() -> None:
    mcp, _store = _mcp()
    payload = {
        "jsonrpc": "2.0",
        "id": 7,
        "method": "initialize",
        "params": {"protocolVersion": "2024-11-05", "clientInfo": {"name": "test", "version": "0"}},
    }
    body = json.dumps(payload).encode()
    stdin = BytesIO(f"Content-Length: {len(body)}\r\n\r\n".encode() + body)
    stdout = BytesIO()
    serve_stdio(mcp, stdin, stdout)
    raw = stdout.getvalue()
    assert raw.startswith(b"Content-Length:")
    message = read_message(BytesIO(raw))
    assert message["id"] == 7
    assert message["result"]["capabilities"]["tools"]["listChanged"] is False


def test_an_acp_client_can_name_the_stdio_server() -> None:
    spec = acp_server()
    assert spec["args"] == ["-m", "signals_hardware.facility_mcp"]
    assert spec["env"] == []
    assert spec["name"] == "signals-hardware-facilities"
