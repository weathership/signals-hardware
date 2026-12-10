"""Local MCP server for facility actions.

The Ask harness calls ``initialize``, ``tools/list``, and ``tools/call``.
A stdio client can run the same server with ``python -m
signals_hardware.facility_mcp``. Coordinates are never an argument of
``create_facility``. They come from the airport lookup kept for that
session.
"""

from __future__ import annotations

import json
import sys
import threading
from typing import BinaryIO

_PROTOCOL = "2024-11-05"
_ACCEPTED = {_PROTOCOL, "2025-03-26", "2025-06-18"}
_INSTRUCTIONS = (
    "The tools list live facilities, look up airports for a place, create "
    "a facility at an airport that lookup returned, and archive a live facility "
    "by its name. create_facility takes an airport identifier and no coordinates. "
    "archive_facility takes the facility's display name. The record stays. "
    "Do not invent a latitude or a longitude. "
    "list_lattice names the peers that are answering, the capabilities they "
    "serve, and the agents they host. ask_capability and ask_agent take only "
    "a project, a capability or agent, and the question. Use them when the "
    "facility tools do not cover the question."
)
_TOOLS = (
    {
        "name": "list_facilities",
        "description": (
            "List the facilities currently on the map. Each row is a name and "
            "the coordinates already stored for that facility."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "find_airports",
        "description": (
            "Look up public airports near a place. The result is identifiers, "
            "names, municipalities, distances, and the coordinates published "
            "for those airports. create_facility can use only an identifier "
            "this call returned in the current session."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "place": {
                    "type": "string",
                    "description": "City, town, or other place name to search around.",
                }
            },
            "required": ["place"],
            "additionalProperties": False,
        },
    },
    {
        "name": "create_facility",
        "description": (
            "Publish a facility at an airport find_airports returned in this "
            "session. Pass that airport's identifier. Coordinates are taken "
            "from the lookup. An identifier that was not returned is rejected. "
            "This does not archive or remove a facility."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "ident": {
                    "type": "string",
                    "description": "Airport identifier from the latest find_airports result.",
                }
            },
            "required": ["ident"],
            "additionalProperties": False,
        },
    },
    {
        "name": "archive_facility",
        "description": (
            "Archive one facility that is on the map. Pass its display name. "
            "The facility leaves the map, the facility toggles, and the "
            "drive-time query. The stored record and its messages stay. "
            "This does not delete the record. Coordinates are not an argument."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "Display name of a live facility.",
                }
            },
            "required": ["name"],
            "additionalProperties": False,
        },
    },
    {
        "name": "list_lattice",
        "description": (
            "List lattice peers that are answering now. Each peer has the "
            "model capabilities it serves and the agents it hosts, with the "
            "note and behaviours those agents advertise. Use this to see "
            "where a question can be answered when the facility tools do not "
            "cover it."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "ask_capability",
        "description": (
            "Ask one peer to answer a prompt with a capability list_lattice "
            "returned for that project. Pass the project, the capability name, "
            "and the prompt. A project or capability that was not listed is rejected."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string", "description": "Peer project from list_lattice."},
                "capability": {"type": "string", "description": "Capability that project serves."},
                "prompt": {"type": "string", "description": "The question to send."},
            },
            "required": ["project", "capability", "prompt"],
            "additionalProperties": False,
        },
    },
    {
        "name": "ask_agent",
        "description": (
            "Run an agent list_lattice returned. Pass the project, the agent "
            "name, and the instruction. The agent uses its own tools and "
            "memory. A project or agent that was not listed is rejected."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string", "description": "Peer project from list_lattice."},
                "agent": {"type": "string", "description": "Agent name that project hosts."},
                "instruction": {"type": "string", "description": "The task for that agent."},
            },
            "required": ["project", "agent", "instruction"],
            "additionalProperties": False,
        },
    },
)


class FacilityToolError(ValueError):
    """The tool arguments do not match a result this server produced."""


def tool_list() -> list[dict]:
    return json.loads(json.dumps(_TOOLS))


def acp_server() -> dict:
    """ACP ``session/new`` mcpServers entry for this stdio server."""
    return {
        "name": "signals-hardware-facilities",
        "command": sys.executable,
        "args": ["-m", "signals_hardware.facility_mcp"],
        "env": [],
    }


def _error(ident, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": ident, "error": {"code": code, "message": message}}


def _tool_error(message: str) -> dict:
    return {"content": [{"type": "text", "text": message}], "isError": True}


class FacilityMcp:
    """One MCP session table. Airport options stay on the server."""

    def __init__(self, lookup=None, store=None, discover=None) -> None:
        self._lookup = lookup
        self._store = store
        self._discover = discover
        self._lock = threading.Lock()
        self._offers: dict[str, list[dict]] = {}
        self._created: dict[str, dict] = {}
        self._archived: dict[str, dict] = {}
        self._lattice: dict[str, dict] = {}

    def handle(self, message: dict, *, session: str = "") -> dict | None:
        if not isinstance(message, dict):
            return _error(None, -32600, "Invalid request")
        method = message.get("method")
        has_id = "id" in message
        if not isinstance(method, str):
            return _error(message.get("id"), -32600, "Invalid request") if has_id else None
        if not has_id or method.startswith("notifications/"):
            return None
        ident = message.get("id")
        params = message.get("params") if isinstance(message.get("params"), dict) else {}
        if message.get("params") is not None and not isinstance(message.get("params"), dict):
            return _error(ident, -32602, "Invalid params")
        if method == "initialize":
            version = str(params.get("protocolVersion") or _PROTOCOL)
            if version not in _ACCEPTED:
                version = _PROTOCOL
            return {
                "jsonrpc": "2.0",
                "id": ident,
                "result": {
                    "protocolVersion": version,
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": "signals-hardware-facilities", "version": "0.1.0"},
                    "instructions": _INSTRUCTIONS,
                },
            }
        if method == "ping":
            return {"jsonrpc": "2.0", "id": ident, "result": {}}
        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": ident, "result": {"tools": tool_list()}}
        if method == "tools/call":
            return {"jsonrpc": "2.0", "id": ident, "result": self._tools_call(params, session)}
        return _error(ident, -32601, "Method not found")

    def take_created(self, session: str) -> dict | None:
        with self._lock:
            return self._created.pop(session or "stdio", None)

    def take_archived(self, session: str) -> dict | None:
        with self._lock:
            return self._archived.pop(session or "stdio", None)

    def _tools_call(self, params: dict, session: str) -> dict:
        name = params.get("name")
        arguments = params.get("arguments") if isinstance(params.get("arguments"), dict) else None
        if arguments is None and params.get("arguments") not in (None, {}):
            return _tool_error("Tool arguments must be an object.")
        arguments = arguments or {}
        if not isinstance(name, str) or not name:
            return _tool_error("Tool name is required.")
        try:
            if name == "list_facilities":
                payload = self._list_facilities()
            elif name == "find_airports":
                payload = self._find_airports(session, arguments)
            elif name == "create_facility":
                payload = self._create_facility(session, arguments)
            elif name == "archive_facility":
                payload = self._archive_facility(session, arguments)
            elif name == "list_lattice":
                payload = self._list_lattice(session)
            elif name == "ask_capability":
                payload = self._ask_capability(session, arguments)
            elif name == "ask_agent":
                payload = self._ask_agent(session, arguments)
            else:
                return _tool_error(f"Unknown tool {name}.")
        except FacilityToolError as exc:
            return _tool_error(str(exc))
        except Exception as exc:
            print(f"facility tool {name} failed: {type(exc).__name__}", file=sys.stderr)
            return _tool_error("The tool failed.")
        return {
            "content": [{"type": "text", "text": json.dumps(payload)}],
            "isError": False,
        }

    def _list_facilities(self) -> dict:
        rows = self._open().list_facilities(0, 0, 0)
        facilities = []
        for row in rows:
            if row.get("latitude") is None or row.get("longitude") is None:
                continue
            facilities.append(
                {
                    "name": row["name"],
                    "latitude": row["latitude"],
                    "longitude": row["longitude"],
                }
            )
        return {"facilities": facilities}

    def _find_airports(self, session: str, arguments: dict) -> dict:
        place = arguments.get("place")
        if not isinstance(place, str) or not place.strip():
            raise FacilityToolError("A place name is required.")
        place = " ".join(place.split())
        if len(place) > 200:
            raise FacilityToolError("The place name is too long.")
        try:
            label, options = self._airports()(place)
        except FacilityToolError:
            raise
        except Exception as exc:
            from signals_hardware.airports import AirportLookupError

            if isinstance(exc, AirportLookupError):
                raise FacilityToolError(str(exc)) from exc
            raise FacilityToolError("The airport lookup failed.") from exc
        stored = []
        for option in options:
            stored.append(
                {
                    "ident": str(option.get("ident") or ""),
                    "name": option["name"],
                    "municipality": str(option.get("municipality") or ""),
                    "latitude": float(option["latitude"]),
                    "longitude": float(option["longitude"]),
                    "meters": int(option.get("meters") or 0),
                    "place": place,
                }
            )
        with self._lock:
            self._offers[session or "stdio"] = stored
        return {
            "place": label,
            "airports": [
                {
                    "ident": row["ident"],
                    "name": row["name"],
                    "municipality": row["municipality"],
                    "miles": round(row["meters"] / 1609.344, 1),
                    "latitude": row["latitude"],
                    "longitude": row["longitude"],
                }
                for row in stored
            ],
        }

    def _create_facility(self, session: str, arguments: dict) -> dict:
        # Latitude and longitude on the arguments are ignored. The point is
        # the airport this session already looked up.
        ident = arguments.get("ident")
        if not isinstance(ident, str) or not ident.strip():
            raise FacilityToolError("An airport identifier from find_airports is required.")
        wanted = ident.strip()
        with self._lock:
            options = list(self._offers.get(session or "stdio") or [])
        picked = next((row for row in options if row["ident"].casefold() == wanted.casefold()), None)
        if picked is None:
            raise FacilityToolError(
                "That airport identifier was not returned by find_airports in this session."
            )
        created = self._publish(picked)
        with self._lock:
            self._created[session or "stdio"] = created
        return {"created": True, **created}

    def _archive_facility(self, session: str, arguments: dict) -> dict:
        # A latitude or longitude on the arguments is ignored. The row archived
        # is the live facility with this display name.
        from signals_hardware.facilities import FacilityError, archive_named

        name = arguments.get("name")
        if not isinstance(name, str) or not name.strip():
            raise FacilityToolError("A facility name is required.")
        try:
            archived = archive_named(self._open(), name)
        except FacilityError as exc:
            raise FacilityToolError(str(exc)) from exc
        record = {"name": archived["name"]}
        with self._lock:
            self._archived[session or "stdio"] = record
        return {"archived": True, "name": archived["name"], "kept": True}

    def _list_lattice(self, session: str) -> dict:
        from signals_hardware.lattice_agents import public_directory

        return public_directory(self._lattice_for(session, refresh=True))

    def _ask_capability(self, session: str, arguments: dict) -> dict:
        from signals_hardware.lattice_agents import LatticeError, ask_capability

        try:
            text = ask_capability(
                self._lattice_for(session, refresh=False),
                str(arguments.get("project") or ""),
                str(arguments.get("capability") or ""),
                str(arguments.get("prompt") or ""),
            )
        except LatticeError as exc:
            raise FacilityToolError(str(exc)) from exc
        return {"project": arguments.get("project"), "capability": arguments.get("capability"), "text": text}

    def _ask_agent(self, session: str, arguments: dict) -> dict:
        from signals_hardware.lattice_agents import LatticeError, ask_agent

        try:
            text = ask_agent(
                self._lattice_for(session, refresh=False),
                str(arguments.get("project") or ""),
                str(arguments.get("agent") or ""),
                str(arguments.get("instruction") or ""),
            )
        except LatticeError as exc:
            raise FacilityToolError(str(exc)) from exc
        return {"project": arguments.get("project"), "agent": arguments.get("agent"), "text": text}

    def _lattice_for(self, session: str, *, refresh: bool) -> dict:
        key = session or "stdio"
        with self._lock:
            cached = self._lattice.get(key)
        if cached is not None and not refresh:
            return cached
        found = self._load_lattice()
        with self._lock:
            self._lattice[key] = found
        return found

    def _load_lattice(self) -> dict:
        from signals_hardware.lattice_agents import discover, live_peers

        if self._discover is not None:
            return self._discover()
        return discover(live_peers())

    def _publish(self, option: dict) -> dict:
        from signals_hardware.facilities import facility_entity, publish

        place = option.get("place") or ""
        name = (option.get("municipality") or "").strip() or place.split(",")[0].strip() or option["name"]
        target = self._open()
        existing = {(row.get("name") or "").casefold() for row in target.list_facilities(0, 0, 0)}
        ident = option.get("ident") or ""
        if name.casefold() in existing and ident:
            name = f"{name} {ident}"
        row = facility_entity(
            name=name,
            latitude=float(option["latitude"]),
            longitude=float(option["longitude"]),
        )
        airport = option.get("name") or name
        row.description = (
            f"Procurement and commissioning facility co-located with {airport}"
            + (f" ({ident})" if ident else "")
            + ". The position is the OurAirports record"
            + (f" for {place}." if place else ".")
        )
        if ident:
            row.provenance.source_id = f"https://ourairports.com/airports/{ident}"
        row.provenance.source_description = (
            "OurAirports. The place was located with OpenStreetMap Nominatim."
        )
        publish(target, row)
        return {
            "name": name,
            "latitude": float(option["latitude"]),
            "longitude": float(option["longitude"]),
            "ident": ident,
            "airport": airport,
        }

    def _airports(self):
        if self._lookup is not None:
            return self._lookup
        from signals_hardware.airports import nearby_airports

        return nearby_airports

    def _open(self):
        if self._store is not None:
            return self._store
        from signals_hardware.store import open_store

        return open_store()


def read_message(stream: BinaryIO) -> dict | None:
    """One JSON-RPC message. Content-Length framing, or one JSON line."""
    while True:
        line = stream.readline()
        if line == b"":
            return None
        if line in (b"\n", b"\r\n"):
            continue
        if line.lstrip().startswith(b"{"):
            return json.loads(line.decode())
        headers = [line]
        while True:
            nxt = stream.readline()
            if nxt == b"":
                return None
            if nxt in (b"\n", b"\r\n"):
                break
            headers.append(nxt)
        length = None
        for header in headers:
            decoded = header.decode().strip()
            if decoded.lower().startswith("content-length:"):
                length = int(decoded.split(":", 1)[1].strip())
        if length is None:
            continue
        body = stream.read(length)
        if len(body) < length:
            return None
        return json.loads(body.decode())


def write_message(stream: BinaryIO, payload: dict) -> None:
    body = json.dumps(payload).encode()
    stream.write(f"Content-Length: {len(body)}\r\n\r\n".encode() + body)
    stream.flush()


def serve_stdio(mcp: FacilityMcp, stdin: BinaryIO, stdout: BinaryIO) -> None:
    while True:
        try:
            message = read_message(stdin)
        except json.JSONDecodeError:
            write_message(stdout, _error(None, -32700, "Parse error"))
            continue
        if message is None:
            return
        response = mcp.handle(message)
        if response is not None:
            write_message(stdout, response)


def main() -> None:
    serve_stdio(FacilityMcp(), sys.stdin.buffer, sys.stdout.buffer)


if __name__ == "__main__":
    main()
