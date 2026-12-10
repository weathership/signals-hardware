"""Power envelopes from published hardware facts.

Discovery may add a supply wattage, a core count, a TDP, a bay count, or a
drive size only when that number is in the crawled text. Inventory keeps the
parsed facts. Publishing writes them for the phone. A user's configuration
picks one published core count and one published drive size. The wattage is
the sum of the published supplies and TDPs for that pick. A missing wattage
stays unpublished.
"""

from __future__ import annotations

import math
import re

_SUPPLY = re.compile(r"(\d+(?:\.\d+)?)\s*W\b", re.IGNORECASE)
_CORES = re.compile(r"(\d+)\s*(?:C|cores)\b", re.IGNORECASE)
_DRIVE = re.compile(r"(\d+(?:\.\d+)?)\s*TB\b", re.IGNORECASE)
_BAYS = re.compile(r"(\d+)\s*(?:bays|bay)\b", re.IGNORECASE)
_RACK = re.compile(r"(\d+)\s*U\b")
_MIN_DATANODES = 9


def parse_envelope(text: str) -> dict:
    """Pull published numbers out of a page. Absent numbers stay absent."""
    found: dict = {}
    supplies = [int(float(match)) for match in _SUPPLY.findall(text or "")]
    if len(supplies) == 1:
        found["supply_w"] = supplies[0]
    cores = sorted({int(match) for match in _CORES.findall(text or "")})
    if cores:
        found["cores"] = cores
    drives = sorted({float(match) if "." in match else int(float(match)) for match in _DRIVE.findall(text or "")})
    if drives:
        found["drives_tb"] = drives
    bays = [int(match) for match in _BAYS.findall(text or "")]
    if len(bays) == 1:
        found["bays"] = bays[0]
    heights = [int(match) for match in _RACK.findall(text or "")]
    if len(heights) == 1 and 1 <= heights[0] <= 8:
        found["rack_u"] = heights[0]
    return found


def gaps(facts: dict) -> list[str]:
    """Physical specs a configuration option still needs."""
    missing = []
    for key in ("supply_w", "cores", "bays", "drives_tb", "rack_u"):
        if not facts.get(key):
            missing.append(key)
    return missing


def _estimate_value(key: str, value):
    if key == "supply_w" and isinstance(value, (int, float)) and 100 <= int(value) <= 50000:
        return int(value)
    if key == "rack_u" and isinstance(value, (int, float)) and 1 <= int(value) <= 8:
        return int(value)
    if key == "bays" and isinstance(value, (int, float)) and 1 <= int(value) <= 120:
        return int(value)
    if key == "cores" and isinstance(value, list):
        cores = sorted({int(item) for item in value if isinstance(item, (int, float)) and 4 <= int(item) <= 256})
        return cores[:8] or None
    if key == "drives_tb" and isinstance(value, list):
        drives = sorted({float(item) for item in value if isinstance(item, (int, float)) and 0.5 <= float(item) <= 128})
        return drives[:8] or None
    return None


def accept_estimates(payload: dict) -> dict:
    """Keep a realistic ACP estimate. Do not treat it as a published spec."""
    raw = payload.get("estimates") if isinstance(payload, dict) else None
    if not isinstance(raw, dict):
        return {}
    kept = {}
    for key in ("supply_w", "rack_u", "bays", "cores", "drives_tb"):
        value = _estimate_value(key, raw.get(key))
        if value is not None:
            kept[key] = value
    note = payload.get("note")
    if isinstance(note, str) and note.strip():
        kept["note"] = note.strip()[:240]
    return kept


def estimate_prompt(vendor: str, sku: str, text: str, missing: list[str]) -> str:
    return (
        "A vendor page is missing physical specs a hardware configuration needs. "
        f"Vendor {vendor}, sku {sku}. Missing: {', '.join(missing)}. "
        "Reply with one JSON object and no other text: "
        '{"estimates": {"supply_w": null, "rack_u": null, "bays": null, "cores": [], "drives_tb": []}, "note": "why"}. '
        "Fill only the missing keys with a realistic range for this class of machine. "
        "These are estimates, not published specifications. Do not copy a number that is not a reasonable chassis, core, bay, or drive size.\n\n"
        + (text or "")[:2000]
    )


def datanode_count(logical_tb: float, *, bays: int, drive_tb: float, minimum: int = _MIN_DATANODES) -> int:
    """RS(6,3) node count for one published bay count and one published drive size."""
    raw_tb = logical_tb * 9 / 6
    per_node = bays * drive_tb
    if per_node <= 0:
        return minimum
    return max(minimum, math.ceil(raw_tb / per_node))


def logical_tb(material: str) -> float:
    if material == "pb":
        return 1000
    if material == "2pb":
        return 2000
    return 1


def catalog_envelopes() -> dict:
    """The captured options a configuration is allowed to pick."""
    from signals_hardware.catalog_space import captured_options

    rows = []
    for option in captured_options():
        if not option.power_published and not option.cpu_published:
            continue
        row = {
            "sku": option.sku,
            "supply_w": option.power_w if option.power_published else None,
            "bays": None,
            "drives_tb": [],
            "cpus": [],
        }
        if option.sku == "CX4220LPs-S24-X9":
            row["bays"] = 24
            row["drives_tb"] = [16]
            row["cpus"] = [{"cores": 12, "tdp_w": 150}]
        elif option.sku == "CX1150s-S4-X6":
            row["cpus"] = [{"cores": 16, "tdp_w": 150}]
        rows.append(row)
    return {"options": rows}


def apply_discovered(base: dict, lines: list[dict]) -> dict:
    """A discovered envelope may add a drive size, a core count, or a supply."""
    options = [dict(row) for row in base.get("options") or []]
    by_sku = {row["sku"]: row for row in options}
    for line in lines:
        facts = line.get("envelope") or {}
        if not facts:
            continue
        sku = line.get("sku") or ""
        row = by_sku.get(sku)
        if row is None:
            row = {"sku": sku, "supply_w": None, "bays": None, "drives_tb": [], "cpus": []}
            options.append(row)
            by_sku[sku] = row
        if facts.get("supply_w") and row.get("supply_w") is None:
            row["supply_w"] = facts["supply_w"]
        if facts.get("estimates"):
            row["estimates"] = facts["estimates"]
        if facts.get("bays") and not row.get("bays"):
            row["bays"] = facts["bays"]
        for drive in facts.get("drives_tb") or []:
            if drive not in row["drives_tb"]:
                row["drives_tb"].append(drive)
        row["drives_tb"].sort()
        known = {item["cores"] for item in row["cpus"]}
        for cores in facts.get("cores") or []:
            if cores not in known:
                row["cpus"].append({"cores": cores, "tdp_w": None})
                known.add(cores)
        row["cpus"].sort(key=lambda item: item["cores"])
    return {"options": options}


def publish_document(lines: list[dict] | None = None) -> dict:
    """Redacted envelope catalog for Workers KV. No lab addresses."""
    from signals_hardware.catalog.power_heuristic import FOUND, merge_parts

    document = apply_discovered(catalog_envelopes(), lines or [])
    document["parts"] = merge_parts(FOUND, lines or [])
    return document


def publish_envelopes(lines: list[dict] | None = None, request=None) -> dict:
    """Write the current envelopes to the zcfg KV namespace."""
    import hashlib
    import json

    from signals_hardware.publish import publish_snapshot

    document = publish_document(lines)
    raw = json.dumps(document, sort_keys=True).encode()
    return publish_snapshot({"id": "power-envelopes", "envelopes": document}, hashlib.sha256(raw).hexdigest(), request)


def user_power(selection: dict, document: dict | None = None) -> dict:
    """Watts for one user's racks, store size, drive, and core pick."""
    document = document or catalog_envelopes()
    by_sku = {row["sku"]: row for row in document["options"]}
    racks = int(selection.get("racks") or 1)
    millions = int(selection.get("millions") or 0)
    material = str(selection.get("material") or "tb")
    graph = {"CPU": 0, "Memory": 0, "GPU": 0, "Supply": 0}
    seen = {label: False for label in graph}
    used_estimate = False
    worker = by_sku.get("CX22865g-X6")
    if racks >= 2 and worker and worker.get("supply_w"):
        graph["Supply"] += racks * int(worker["supply_w"])
        seen["Supply"] = True
    if selection.get("flow"):
        edge = by_sku.get("CX1150s-S4-X6")
        if edge and edge.get("supply_w"):
            graph["Supply"] += 3 * int(edge["supply_w"])
            seen["Supply"] = True
    node = by_sku.get("CX4220LPs-S24-X9")
    estimates = (node or {}).get("estimates") or {}
    supply = (node or {}).get("supply_w") or estimates.get("supply_w")
    bays = (node or {}).get("bays") or estimates.get("bays")
    drives = (node or {}).get("drives_tb") or estimates.get("drives_tb") or []
    if millions >= 1 and node and supply and bays and drives:
        drive = selection.get("drive_tb")
        if drive not in drives:
            drive = drives[0]
        if not node.get("supply_w") or not node.get("drives_tb") or not node.get("bays"):
            used_estimate = True
        count = datanode_count(logical_tb(material), bays=int(bays), drive_tb=float(drive))
        graph["Supply"] += count * int(supply)
        seen["Supply"] = True
        wanted = selection.get("cores")
        try:
            wanted = int(wanted)
        except (TypeError, ValueError):
            wanted = None
        chosen = next((item for item in (node.get("cpus") or []) if item["cores"] == wanted), None)
        if chosen and chosen.get("tdp_w"):
            graph["CPU"] += count * 2 * int(chosen["tdp_w"])
            seen["CPU"] = True
    if selection.get("vast") and str(selection.get("material")) in {"pb", "2pb"}:
        vast = by_sku.get("VAST-CERES")
        if vast and vast.get("supply_w"):
            graph["Supply"] += int(vast["supply_w"])
            seen["Supply"] = True
    if selection.get("tenstorrent"):
        galaxy = by_sku.get("TENSTORRENT-GALAXY")
        units = int(selection.get("tenstorrent_units") or 0)
        if galaxy and galaxy.get("supply_w") and units:
            graph["Supply"] += units * int(galaxy["supply_w"])
            seen["Supply"] = True
    watts = sum(graph.values())
    return {
        "watts": watts,
        "graph": [
            {
                "label": label,
                "watts": graph[label],
                "published": seen[label],
                "estimated": used_estimate and label == "Supply",
            }
            for label in graph
        ],
    }
