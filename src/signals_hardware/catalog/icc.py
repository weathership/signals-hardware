"""ICC server facts stated on the product page.

A title such as ``12 Bay 4U SP5`` publishes the bay count and the height.
A captured spec publishes the redundant supply and, where the title and the
spec disagree, the spec's bay count. Core counts are the processor class
menu, not an installed part. A drive capacity is not on these pages, so it
stays missing. A cable, optic, PDU, switch, or rack is not a server.
"""

from __future__ import annotations

import re

_SKIP = re.compile(
    r"cable|transceiver|qsfp|osfp|netshelter|spectrum|arista|connectx|vertiv|raritan|cat6|pdu|outlet",
    re.IGNORECASE,
)
_SKU = re.compile(r"^(?:g\d|s\d|s-|m-|icc-)", re.IGNORECASE)
_BAYS = re.compile(r"(\d+)\s+(?:drive\s+)?bays?\b", re.IGNORECASE)
_HEIGHT = re.compile(r"(?<!\d)(\d{1,2})\s*U\b")
_WATTS = re.compile(r"(\d[\d,]*)\s*W\b", re.IGNORECASE)
_DENIED = {"high-density-servers"}

# Product pages fetched 2026-12-09. The spec labels win over the marketing title.
# s1102's title says 4 Bay; the page says 6 total drive bays.
# m-02215's title says 12 Bay; the page says 6. m-02414i's title says 12 Bay; the page says 3.
# s3066's title says LGA4710; the page says Xeon-E, which has no core menu here.
_PAGES = {
    "g4101-04": {"form": "4U", "power": "3000W Redundant", "drives": "12 Drive Bays", "cpu": "1x AMD EPYC 9005"},
    "g4101-05": {"form": "4U", "power": "3000W Redundant", "drives": "12 Drive Bays", "cpu": "1x AMD EPYC 9005"},
    "s1102-01": {"form": "1U", "power": "450W Redundant", "drives": "6 Total Drive Bays"},
    "s3066x271rau8": {"form": "2U", "power": "2400W Redundant", "drives": "8 Drive Bays", "cpu": "1x Intel Xeon-E"},
    "s4056x171rau12": {"form": "1U", "power": "1500W Redundant", "drives": "12 Drive Bays", "cpu": "1x AMD EPYC 9005"},
    "m-02215i-001-v10": {"form": "2U", "power": "2400W Redundant", "drives": "6 Drive Bays", "cpu": "1x Intel Xeon 6"},
    "m-02414i-001-v10": {"form": "2U", "power": "2700W Redundant", "drives": "3 Drive Bays", "cpu": "1x Intel Xeon 6"},
}


def is_server(sku: str, name: str = "") -> bool:
    """True for an ICC chassis. Accessories and the collection page are not."""
    ident = (sku or "").casefold()
    if ident in _DENIED:
        return False
    text = f"{sku} {name}"
    if _SKIP.search(text):
        return False
    if _SKU.match(sku or ""):
        return True
    return bool(_BAYS.search(text) and _HEIGHT.search(text))


def title_facts(text: str) -> dict:
    """Bay count and height printed in the listing title. A 52U cabinet is not a server height."""
    found: dict = {}
    bays = _BAYS.search(text or "")
    if bays:
        count = int(bays.group(1))
        if 1 <= count <= 120:
            found["bays"] = count
    for match in _HEIGHT.finditer(text or ""):
        height = int(match.group(1))
        if 1 <= height <= 8:
            found["rack_u"] = height
            break
    return found


def spec_facts(specs: dict[str, str]) -> dict:
    """Facts from a captured ICC spec. The spec wins over the marketing title."""
    found: dict = {}
    form = specs.get("form") or ""
    for match in _HEIGHT.finditer(form):
        height = int(match.group(1))
        if 1 <= height <= 8:
            found["rack_u"] = height
            break
    power = specs.get("power") or ""
    if "redundant" in power.casefold():
        watts = [int(item.replace(",", "")) for item in _WATTS.findall(power)]
        if len(set(watts)) == 1:
            found["supply_w"] = watts[0]
    drives = specs.get("drives") or ""
    bays = _BAYS.search(drives)
    if bays:
        count = int(bays.group(1))
        if 1 <= count <= 120:
            found["bays"] = count
    return found


def core_menu(text: str) -> list[int] | None:
    """Allowable core counts for a named socket or processor class."""
    from signals_hardware.catalog.socket_inference import classify_listing

    body = re.sub(r"LGA\s*4710", "LGA 4710", text or "", flags=re.IGNORECASE)
    low = body.casefold()
    if "sp5" in low and "epyc 9004" not in low and "epyc 9005" not in low:
        body = f"{body} EPYC 9004 EPYC 9005"
    found = classify_listing(body)
    cores = list(found.get("cores") or []) if found else []
    return cores or None


def icc_socket(sku: str, name: str, specs: dict[str, str]) -> dict | None:
    """The processor class an ICC page actually names, plus its socket count and TDP ceiling.

    LGA 7529 is the Xeon 6 6900 socket. LGA 4710 is the Xeon 6 6500 and 6700
    socket. SP5 with EPYC 9005 is Turin. AM5 is the 4004 parts. Xeon-E is neither.
    """
    cpu = specs.get("cpu") or ""
    blob = f"{sku} {name} {cpu}"
    low = blob.casefold()
    compact = re.sub(r"\s+", "", low)
    if "xeon-e" in low or "xeon e" in low:
        return None
    kind = ""
    if "lga7529" in compact:
        kind = "lga7529-xeon6"
    elif "lga4710" in compact or "xeon 6" in low:
        kind = "lga4710-xeon6"
    elif "epyc 9004" in low and "9005" not in low:
        kind = "sp5-9004"
    elif "epyc 9005" in low or "sp5" in low:
        kind = "sp5-9005"
    elif "am5" in low:
        kind = "am5-4004"
    if not kind:
        return None
    count = 1
    match = re.search(r"(\d+)\s*x\b", cpu or blob, re.IGNORECASE)
    if match:
        count = int(match.group(1))
    ceiling = re.search(r"(\d+)\s*W\b", specs.get("tdp") or "", re.IGNORECASE)
    return {
        "socket": kind,
        "sockets": count,
        "tdp_w": int(ceiling.group(1)) if ceiling else None,
    }


def captured_specs(sku: str) -> dict[str, str]:
    """The ICC spec captured for this SKU, if the profile has one."""
    from signals_hardware.catalog.profiles import hardware_profiles

    wanted = (sku or "").casefold()
    if wanted in _PAGES:
        return dict(_PAGES[wanted])
    for profile in hardware_profiles():
        for component in profile.components:
            for item in component.fulfillments:
                if item.vendor == "icc" and item.sku.casefold() == wanted:
                    return {spec.label: spec.value for spec in item.specs}
    return {}


def physical_line(fields: dict) -> str | None:
    """The line a person reads. Published numbers are in it. A missing drive size stays named."""

    def published(key: str):
        row = fields.get(key) or {}
        if row.get("status") == "published":
            return row.get("value")
        return None

    bits = []
    height = published("rack_u")
    if height:
        bits.append(f"{int(height)}U")
    bays = published("bays")
    if bays:
        bits.append(f"{int(bays)} bays")
    watts = published("supply_w")
    if watts:
        bits.append(f"{int(watts)} W")
    cores = (fields.get("cores") or {}).get("status")
    if cores == "inferred":
        bits.append("processor-class cores")
    elif cores == "missing":
        bits.append("cores not published")
    if (fields.get("drives_tb") or {}).get("status") == "missing":
        bits.append("drive size not published")
    if not bits:
        return None
    return " · ".join(bits)


def apply_server(row: dict) -> None:
    """Fill one ICC server from its title and its captured spec. Drop guessed chassis estimates."""
    if row.get("vendor") != "icc":
        return
    sku = str(row.get("sku") or "")
    name = str(row.get("name") or "")
    if not is_server(sku, name):
        return
    specs = captured_specs(sku)
    published = title_facts(f"{name} {sku}")
    published.update(spec_facts(specs))
    for key, value in published.items():
        if value and not row["published"].get(key):
            row["published"][key] = value
    # A captured CPU line wins. A stale title must not add a socket the page does not name.
    menu = core_menu(specs["cpu"] if specs.get("cpu") else f"{name} {sku}")
    if menu and not row["published"].get("cores"):
        row["inferred"]["cores"] = menu
    for key in list(row.get("inferred") or {}):
        if row["published"].get(key):
            row["inferred"].pop(key, None)
    row["estimates"] = {
        key: value
        for key, value in (row.get("estimates") or {}).items()
        if key not in {"supply_w", "cores", "bays", "drives_tb", "rack_u"}
    }
    bits = []
    if published.get("rack_u"):
        bits.append(f"{published['rack_u']}U")
    if published.get("bays"):
        bits.append(f"{published['bays']} bays")
    if published.get("supply_w"):
        bits.append(f"{published['supply_w']} W")
    if menu:
        bits.append("core counts follow the processor class")
    if bits:
        row["known"] = "ICC publishes " + ", ".join(bits) + ". A drive size is not on the page."
        row["basis"] = list(dict.fromkeys([*row.get("basis", []), *bits]))
