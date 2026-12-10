"""Natural-language facility creation.

The operator asks for a facility near a place. This workflow looks up
airports, offers the ones it found, and publishes the one they choose.
The model does not invent the coordinates.
"""

from __future__ import annotations

import json
import re

from signals_hardware.airports import AirportLookupError, nearby_airports

_NEAR = re.compile(
    r"\bfacilit(?:y|ies)\b.{0,30}\b(?:near|around|in|at|by)\b\s+(.+)$",
    re.IGNORECASE,
)
_CHOICE = re.compile(r"\b(?:option|number|choice|#)\s*(\d+)\b", re.IGNORECASE)
_IDENT = re.compile(r"\b([A-Za-z0-9]{3,4})\b")
_MARKER = "[[facility]]"
_pending: dict[str, list[dict]] = {}


def place_asked(text: str) -> str:
    """The place in a request to create a facility, or empty."""
    match = _NEAR.search(text.strip())
    if not match:
        return ""
    place = match.group(1).strip().rstrip(".!?")
    return place


def choose(text: str, options: list[dict]) -> dict | None:
    """The airport the operator picked, if the reply names one option."""
    raw = text.strip()
    if raw.isdigit():
        index = int(raw)
        if 1 <= index <= len(options):
            return options[index - 1]
    numbered = _CHOICE.search(raw)
    if numbered:
        index = int(numbered.group(1))
        if 1 <= index <= len(options):
            return options[index - 1]
    folded = raw.casefold()
    for option in options:
        ident = (option.get("ident") or "").casefold()
        name = (option.get("name") or "").casefold()
        if ident and ident in folded:
            return option
        if name and name in folded:
            return option
    token = _IDENT.search(raw)
    if token:
        wanted = token.group(1).casefold()
        for option in options:
            if (option.get("ident") or "").casefold() == wanted:
                return option
    return None


def _miles(meters: int) -> str:
    return f"{meters / 1609.344:.1f} mi"


def offer_text(place: str, options: list[dict]) -> str:
    if not options:
        return f"I could not find an airport near {place}."
    lines = [f"I looked up airports near {place}. Which one should be the facility?"]
    for index, option in enumerate(options, start=1):
        ident = option.get("ident") or "no ident"
        lines.append(
            f"{index}. {ident} {option['name']} — {_miles(int(option['meters']))} "
            f"({option['latitude']:.4f}, {option['longitude']:.4f})"
        )
    lines.append("Reply with a number or an identifier.")
    return "\n".join(lines)


def _facility_name(option: dict, place: str) -> str:
    town = (option.get("municipality") or "").strip()
    if town:
        return town
    return place.split(",")[0].strip() or option["name"]


def create_facility(option: dict, place: str, store=None) -> dict:
    """Publish one facility at the chosen airport. Returns the stored point."""
    from signals_hardware.facilities import facility_entity, publish
    from signals_hardware.store import open_store

    target = store if store is not None else open_store()
    name = _facility_name(option, place)
    existing = {
        (row.get("name") or "").casefold()
        for row in target.list_facilities(0, 0, 0)
    }
    if name.casefold() in existing and option.get("ident"):
        name = f"{name} {option['ident']}"
    row = facility_entity(
        name=name,
        latitude=float(option["latitude"]),
        longitude=float(option["longitude"]),
    )
    airport = option.get("name") or name
    ident = option.get("ident") or ""
    row.description = (
        f"Procurement and commissioning facility co-located with {airport}"
        + (f" ({ident})" if ident else "")
        + f", from the request for a facility near {place}. "
        "The position is the OurAirports record."
    )
    if ident:
        row.provenance.source_id = f"https://ourairports.com/airports/{ident}"
    row.provenance.source_description = "OurAirports. The place was located with OpenStreetMap Nominatim."
    publish(target, row)
    return {
        "name": name,
        "latitude": float(option["latitude"]),
        "longitude": float(option["longitude"]),
        "ident": ident,
        "airport": airport,
    }


def split_facility(text: str) -> tuple[str, dict | None]:
    """Separate the operator-visible reply from the created facility."""
    if _MARKER not in text:
        return text, None
    visible, raw = text.split(_MARKER, 1)
    try:
        payload = json.loads(raw.strip() or "{}")
    except json.JSONDecodeError:
        return visible.strip(), None
    if not isinstance(payload, dict):
        return visible.strip(), None
    return visible.strip(), payload


def offer_turn(session: str, text: str, lookup=nearby_airports, store=None) -> str | None:
    """Handle one facility-creation turn. None means ordinary chat.

    A created facility is appended after ``[[facility]]`` as JSON.
    """
    pending = _pending.get(session) or []
    if pending:
        picked = choose(text, pending)
        if picked is None:
            return None
        created = create_facility(picked, pending[0].get("place") or "", store)
        _pending.pop(session, None)
        visible = (
            f"Created {created['name']} at {created['airport']}"
            + (f" ({created['ident']})" if created["ident"] else "")
            + f", {created['latitude']:.4f}, {created['longitude']:.4f}. "
            "It is on the facility list, and drive time uses that point."
        )
        return visible + "\n" + _MARKER + json.dumps(
            {
                "name": created["name"],
                "latitude": created["latitude"],
                "longitude": created["longitude"],
            }
        )
    place = place_asked(text)
    if not place:
        return None
    try:
        label, options = lookup(place)
    except AirportLookupError as exc:
        return str(exc)
    except Exception:
        return f"I could not look up airports near {place}."
    for option in options:
        option["place"] = place
    _pending[session] = options
    return offer_text(label, options)


def clear_offers() -> None:
    _pending.clear()
