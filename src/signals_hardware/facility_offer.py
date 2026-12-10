"""Map marker for a facility the Ask harness created.

The model does not write this marker. The harness appends it after the
MCP server publishes a facility, and the admin page reads it back out.
"""

from __future__ import annotations

import json

MARKER = "[[facility]]"


def facility_suffix(created: dict) -> str:
    payload = {
        "name": created["name"],
        "latitude": created["latitude"],
        "longitude": created["longitude"],
    }
    return "\n" + MARKER + json.dumps(payload)


def split_facility(text: str) -> tuple[str, dict | None]:
    """Separate the operator-visible reply from the created facility."""
    if MARKER not in text:
        return text, None
    visible, raw = text.split(MARKER, 1)
    try:
        payload = json.loads(raw.strip() or "{}")
    except json.JSONDecodeError:
        return visible.strip(), None
    if not isinstance(payload, dict):
        return visible.strip(), None
    return visible.strip(), payload
