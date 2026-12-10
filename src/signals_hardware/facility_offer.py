"""Map marker for a facility the Ask harness created.

The model does not write this marker. The harness appends it after the
MCP server publishes a facility, and the admin page reads it back out.
"""

from __future__ import annotations

import json

MARKER = "[[facility]]"
ARCHIVED = "[[archived]]"


def facility_suffix(created: dict) -> str:
    payload = {
        "name": created["name"],
        "latitude": created["latitude"],
        "longitude": created["longitude"],
    }
    return "\n" + MARKER + json.dumps(payload)


def archived_suffix(archived: dict) -> str:
    return "\n" + ARCHIVED + json.dumps({"name": archived["name"]})


def _object(raw: str) -> dict | None:
    try:
        payload, _end = json.JSONDecoder().raw_decode(raw.strip() or "{}")
    except json.JSONDecodeError:
        return None
    if not isinstance(payload, dict):
        return None
    return payload


def split_facility(text: str) -> tuple[str, dict | None]:
    """Separate the operator-visible reply from the created facility."""
    return _peel(text, MARKER)


def split_archived(text: str) -> tuple[str, dict | None]:
    """Separate the operator-visible reply from an archived facility."""
    return _peel(text, ARCHIVED)


def _peel(text: str, marker: str) -> tuple[str, dict | None]:
    if marker not in text:
        return text, None
    visible, raw = text.split(marker, 1)
    payload = _object(raw)
    if payload is None:
        return visible.strip(), None
    _parsed, end = json.JSONDecoder().raw_decode(raw.strip() or "{}")
    tail = raw.strip()[end:]
    return (visible + tail).strip(), payload
