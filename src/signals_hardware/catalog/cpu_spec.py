"""A CPU is its own type. A server offers it; the spec is not a server field.

The published Colfax string carries the whole spec. A missing figure stays
absent. A series line such as ``Xeon 6, 6700E or 6500P`` is not a CPU.
"""

from __future__ import annotations

import re

_PROCESSOR = re.compile(r"\b(Xeon|EPYC)\b", re.IGNORECASE)
_PART = re.compile(r"(\d+)C/(\d+)T", re.IGNORECASE)
_MODEL = re.compile(r"\b(\d{4}[A-Za-z]*\+?)\s+\d+C/", re.IGNORECASE)
_GHZ = re.compile(r"([\d.]+)\s*Ghz\b", re.IGNORECASE)
_CACHE = re.compile(r"([\d.]+)\s*mb\b", re.IGNORECASE)
_MEMORY = re.compile(r"(\d+)\s*(?:Mhz|MT/s)\b", re.IGNORECASE)
_TDP = re.compile(r"(\d+)\s*W\b", re.IGNORECASE)
_CEILING = re.compile(r"([\d.]+)\s*TB\b", re.IGNORECASE)
_CODENAME = re.compile(r"\(([^)]+)\)")
_LEADING = re.compile(r"(\d+)\s*x\b", re.IGNORECASE)

FIELDS = (
    "id",
    "name",
    "family",
    "model",
    "architecture",
    "codename",
    "cores",
    "threads",
    "tdp_w",
    "base_mhz",
    "cache_mb",
    "memory_mhz",
    "max_memory_tb",
    "sockets",
)


def cpu_id(name: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")
    return cleaned[:96] or "cpu"


def clean_cpu_name(name: str) -> str:
    """Drop markup and a repeated family echo after the wattage."""
    text = str(name or "").split("<", 1)[0]
    text = " ".join(text.split()).strip(" ,.;")
    text = re.sub(r"(\d+\s*W)\s+(?:AMD|Intel)\b.*$", r"\1", text, flags=re.IGNORECASE)
    return text.strip()


def parse_cpu(name: str) -> dict | None:
    """One published processor. Every figure in the string is kept."""
    text = clean_cpu_name(name)
    if not text or not _PROCESSOR.search(text) or not _PART.search(text):
        return None
    model = _MODEL.search(text)
    if not model:
        return None
    low = text.casefold()
    if "xeon 6" in low or re.search(r"\bxeon\b", low):
        family = "Xeon 6" if "xeon 6" in low else "Xeon"
    elif "epyc" in low:
        family = "EPYC"
    else:
        return None
    cores, threads = _PART.search(text).groups()
    spec: dict = {
        "id": cpu_id(text),
        "name": text,
        "family": family,
        "model": model.group(1).upper(),
        "cores": int(cores),
        "threads": int(threads),
    }
    if "xeon 6" in low:
        spec["architecture"] = "Xeon 6"
    zen = re.search(r"Zen\s+5C?", text, re.IGNORECASE)
    if zen:
        spec["architecture"] = " ".join(zen.group(0).split())
    code = _CODENAME.search(text)
    if code:
        spec["codename"] = code.group(1).strip()
    ghz = _GHZ.search(text)
    if ghz:
        spec["base_mhz"] = int(round(float(ghz.group(1)) * 1000))
    cache = _CACHE.search(text)
    if cache:
        cached = float(cache.group(1))
        spec["cache_mb"] = int(cached) if cached == int(cached) else cached
    memory = _MEMORY.search(text)
    if memory:
        spec["memory_mhz"] = int(memory.group(1))
    tdp = _TDP.search(text)
    if tdp:
        spec["tdp_w"] = int(tdp.group(1))
    ceiling = _CEILING.search(text)
    if ceiling:
        tb = float(ceiling.group(1))
        if tb == int(tb):
            spec["max_memory_tb"] = int(tb)
    if re.search(r"single socket", text, re.IGNORECASE):
        spec["sockets"] = 1
    count = _LEADING.match(text)
    if count:
        spec["quantity"] = int(count.group(1))
    return spec


def spec_line(spec: dict) -> str:
    """One compact reading of a stored CPU."""
    family = str(spec.get("family") or "")
    model = str(spec.get("model") or "")
    bits = [f"{family} {model}".strip() or str(spec.get("name") or "")]
    cores = spec.get("cores")
    threads = spec.get("threads")
    if cores and threads:
        bits.append(f"{int(cores)}C/{int(threads)}T")
    elif cores:
        bits.append(f"{int(cores)}C")
    if spec.get("base_mhz"):
        ghz = int(spec["base_mhz"]) / 1000
        bits.append(f"{ghz:g} GHz")
    if spec.get("tdp_w"):
        bits.append(f"{int(spec['tdp_w'])} W")
    if spec.get("cache_mb"):
        cached = float(spec["cache_mb"])
        shown = str(int(cached)) if cached == int(cached) else f"{cached:g}"
        bits.append(f"{shown} MB")
    if spec.get("memory_mhz"):
        bits.append(f"{int(spec['memory_mhz'])} MT/s")
    if spec.get("max_memory_tb"):
        bits.append(f"{int(spec['max_memory_tb'])} TB")
    text = " · ".join(bit for bit in bits if bit)
    quantity = spec.get("quantity")
    if quantity:
        return f"{int(quantity)}× {text}"
    return text


def server_ids(line: dict) -> list[str]:
    """Ids a listing may be stored under. The warehouse id uses the SKU as written."""
    vendor = str(line.get("vendor") or "")
    sku = str(line.get("sku") or "")
    found = []
    for ident in (
        str(line.get("entity_id") or ""),
        f"signals-hardware:{vendor}:{sku}" if vendor and sku else "",
        f"signals-hardware:{vendor}:{sku.lower()}" if vendor and sku else "",
    ):
        if ident and ident not in found:
            found.append(ident)
    return found


def land_cpus(store, lines: list[dict]) -> dict:
    """Write each full CPU once, and associate it with the servers that offer it."""
    saved = 0
    links = 0
    for line in lines:
        chosen: dict[str, dict] = {}
        for part in line.get("cpus") or []:
            if not isinstance(part, dict) or not part.get("id") or not part.get("model"):
                continue
            chosen[str(part["id"])] = part
        if not chosen:
            continue
        for spec in chosen.values():
            store.save_cpu(spec)
            saved += 1
        pairs = [(spec["id"], spec.get("quantity")) for spec in chosen.values()]
        for server_id in server_ids(line):
            store.replace_server_cpus(server_id, pairs)
            links += 1
    return {"cpus": saved, "servers": links}
