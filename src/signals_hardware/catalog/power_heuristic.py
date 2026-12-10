"""Power heuristics over the inventory a vendor gather has actually found.

The formula does not name a server. A discovered processor contributes its
published TDP and core count. A discovered DIMM contributes its published
watts and capacity. The estimate uses the median of each list. A new part
moves that median. An empty list leaves the meter unpublished.
"""

from __future__ import annotations

# Parts found in public specifications. A gather appends to this list.
FOUND = {
    "cpus": [
        {
            "name": "Xeon 6738P",
            "cores": 32,
            "tdp_w": 270,
            "channels": 8,
            "source": "https://www.intel.com/content/www/us/en/products/sku/242632/intel-xeon-6738p-processor-144m-cache-2-90-ghz/specifications.html",
        }
    ],
    "dimms": [
        {
            "name": "128GB DDR5 RDIMM",
            "gb": 128,
            "watts": 10,
            "source": "Micron 128GB DDR5 RDIMM product brief, 10 W at 4800 MT/s",
        }
    ],
}


def _median(rows: list[dict], key: str) -> dict | None:
    usable = [row for row in rows if row.get(key)]
    if not usable:
        return None
    usable.sort(key=lambda row: (row[key], row.get("name") or ""))
    return usable[len(usable) // 2]


def merge_parts(base: dict | None, extra: list[dict] | None) -> dict:
    """Discovered processors and DIMMs. A later row with the same name replaces the earlier one."""
    found = {"cpus": [dict(row) for row in (base or {}).get("cpus") or []], "dimms": [dict(row) for row in (base or {}).get("dimms") or []]}
    for line in extra or []:
        for kind in ("cpus", "dimms"):
            for row in line.get(kind) or []:
                name = row.get("name")
                if not name:
                    continue
                found[kind] = [item for item in found[kind] if item.get("name") != name]
                found[kind].append(dict(row))
    for kind in ("cpus", "dimms"):
        found[kind].sort(key=lambda row: row.get("name") or "")
    return found


def population(lines: list[dict]) -> dict:
    """Sockets and DIMM slots on the placed CPU hosts. A GPU chassis is not in this count."""
    sockets = 0
    dimms = 0
    for row in lines:
        if row.get("role") == "gpu" or row.get("role") == "appliance":
            continue
        sockets += int(row.get("quantity") or 0) * int(row.get("sockets") or 0)
        dimms += int(row.get("quantity") or 0) * int(row.get("dimm_slots") or 0)
    return {"sockets": sockets, "dimm_slots": dimms}


def draw(pop: dict, parts: dict | None = None) -> tuple[int, int]:
    """Estimated CPU and memory watts for one placed population.

    Each socket takes the median discovered processor. Each DIMM slot takes
    the median discovered module. The chassis supply is a separate figure.
    """
    book = parts if parts is not None else FOUND
    cpu = _median(book.get("cpus") or [], "cores")
    dimm = _median(book.get("dimms") or [], "gb")
    sockets = int(pop.get("sockets") or 0)
    slots = int(pop.get("dimm_slots") or 0)
    cpu_w = sockets * int(cpu["tdp_w"]) if cpu and cpu.get("tdp_w") else 0
    memory_w = slots * int(dimm["watts"]) if dimm and dimm.get("watts") else 0
    return cpu_w, memory_w
