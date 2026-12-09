"""A Colfax technical-spec sheet is the chassis, not a configurator option.

The sheet publishes height, dimensions, sockets, memory ceilings, drive bays,
and the power supplies. A management product name is not a chassis fact.
A wattage range stays unpublished. A redundant bank such as 6× 5250 W (3+3)
publishes the working side, 3× 5250 W. Millimetre figures stay as printed.
"""

from __future__ import annotations

import re
from html import unescape

_BANK = re.compile(
    r"(\d+)\s*x\s*(\d[\d,]*)\s*W\s+Redundant\s*\(\s*(\d+)\s*\+\s*(\d+)\s*\)",
    re.IGNORECASE,
)
_WATTS = re.compile(r"(\d[\d,]*)\s*W\b", re.IGNORECASE)
_BAY = re.compile(
    r"(\d+)\s*x\s+(?:(\d+(?:\.\d+)?)\s*[\"″]\s*)?(?:hot-?swap(?:pable)?\s+)?(?:gen\s*\d+\s+)?([A-Za-z][\w/+]*)?",
    re.IGNORECASE,
)
_DRIVE_KIND = re.compile(r"(?:NVMe|SATA|SAS)(?:/(?:NVMe|SATA|SAS))*", re.IGNORECASE)
_SKIP = {
    "management",
    "server management",
    "health monitoring",
    "front panel",
    "front i/o",
    "chipset",
    "backplane",
    "video",
}
_SECTION = {
    "drive bays",
    "m.2",
    "m.2*",
    "front",
    "internal",
    "front hot-swap",
    "supported gpu",
    "cpu-gpu interconnect",
    "gpu-gpu interconnect",
    "max memory (1dpc)",
    "memory speed",
    "memory capacity (1dpc)",
    "memory type",
    "pcie",
    "cxl support",
}


def _plain(value: str) -> str:
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", value))).strip()


def _clean(value: str) -> str:
    text = value.replace("™", "").replace("®", "")
    return re.sub(r"\s+", " ", text).strip()


def techspec_pairs(html: str) -> list[dict]:
    """Label and value rows from a Colfax tech-spec table. Other markup contributes nothing."""
    pairs = []
    for header, content in re.findall(
        r'class="techspecs-headers"[^>]*>(.*?)</td>\s*<td[^>]*class="techspecs-content"[^>]*>(.*?)</td>',
        html or "",
        re.IGNORECASE | re.DOTALL,
    ):
        label = _plain(header)
        for chunk in re.split(r"<br\s*/?>", content, flags=re.IGNORECASE):
            value = _plain(chunk).lstrip("•-* ").strip()
            if label and value:
                pairs.append({"label": label, "value": value})
    return pairs


def supply_capacity(value: str) -> list[int]:
    """Redundant capacity on one line. A range, or a nameplate without a split, contributes nothing.

    ``6x 5250W Redundant (3+3)`` is 3× 5250 W. ``2x 3000W redundant`` states 3000 W.
    ``600W / 650W`` states two ratings.
    """
    if "redundant" not in (value or "").casefold():
        return []
    bank = _BANK.search(value)
    if bank:
        count = int(bank.group(1))
        watts = int(bank.group(2).replace(",", ""))
        left = int(bank.group(3))
        right = int(bank.group(4))
        if count == left + right and left > 0 and watts > 0:
            return [left * watts]
        return []
    found = list(dict.fromkeys(int(item.replace(",", "")) for item in _WATTS.findall(value)))
    if len(found) == 1:
        return found
    return []


def _label(raw: str) -> str:
    text = re.sub(r"\s*/\s*node\b", "", raw.casefold())
    text = re.sub(r"\s+", " ", text).strip(" /")
    if text.startswith("dimension"):
        return "chassis form factor"
    if text in {"storage bay", "storage bays", "drive bay"}:
        return "storage"
    if text == "system fans":
        return "system cooling"
    if text == "security support":
        return "security"
    return text


def _per_node(raw: str) -> bool:
    return bool(re.search(r"/\s*node\b", raw or "", re.IGNORECASE))


def _group(pairs: list[dict]) -> tuple[dict[str, list[str]], dict[str, bool]]:
    grouped: dict[str, list[str]] = {}
    nodes: dict[str, bool] = {}
    for row in pairs:
        raw = str(row.get("label") or "")
        label = _label(raw)
        if not label or label in _SKIP:
            continue
        grouped.setdefault(label, [])
        nodes[label] = nodes.get(label, False) or _per_node(raw)
        value = str(row.get("value") or "").strip()
        if value:
            grouped[label].append(value)
    return grouped, nodes


def _form(values: list[str]) -> dict:
    found: dict = {}
    heights = []
    measures: list[str] = []
    for value in values:
        height = re.match(r"(\d+)\s*U\b", value, re.IGNORECASE)
        if height:
            number = int(height.group(1))
            if 1 <= number <= 60:
                heights.append(number)
        nodes = re.search(r"(\d+)\s+nodes?\b", value, re.IGNORECASE)
        if nodes:
            found["nodes"] = int(nodes.group(1))
        if re.match(r"dimensions?\b", value, re.IGNORECASE):
            text = re.sub(r"^dimensions?\b[^0-9]*", "", value, count=1, flags=re.IGNORECASE).strip()
            if text:
                measures.append(text)
        elif re.search(r"\d", value) and re.search(r"\sx\s", value, re.IGNORECASE) and re.search(r'mm|["″]', value):
            measures.append(value.strip())
    if len(set(heights)) == 1:
        found["rack_u"] = heights[0]
    if measures:
        found["dimensions"] = " · ".join(measures)
    return found


def _sockets(values: list[str]) -> tuple[int | None, str, str]:
    count = None
    name = ""
    package = ""
    for value in values:
        match = re.search(
            r"(?:(Dual|Single)\s+)?Socket\s+([A-Z][A-Z0-9]*)(?:\s*\((?:(\d+)\s*x\s+)?([^)]+)\))?",
            value,
            re.IGNORECASE,
        )
        if match:
            token = match.group(2)
            name = token.upper() if token.upper() in {"SP5", "SP6", "AM5", "BR", "E", "E2"} else token
            if match.group(3):
                count = int(match.group(3))
            elif match.group(1) and count is None:
                count = 2 if match.group(1).casefold() == "dual" else 1
            if match.group(4):
                package = match.group(4).strip()
        lga = re.search(r"(\d+)\s*x\s+(LGA[\s-]*\d+)", value, re.IGNORECASE)
        if lga:
            if count is None:
                count = int(lga.group(1))
            package = package or lga.group(2).strip()
        if re.search(r"\bDual\b", value) and count is None:
            count = 2
        if re.search(r"\bSingle\b", value) and count is None:
            count = 1
        lead = re.match(r"(\d+)\s*x\b", _clean(value), re.IGNORECASE)
        if lead and count is None and re.search(r"EPYC|Xeon|processor", value, re.IGNORECASE):
            count = int(lead.group(1))
    return count, name, package


def _cpu_class(values: list[str]) -> str:
    text = _clean(" ".join(values))
    epyc = re.search(r"EPYC\s*((?:\d{4}\s*/\s*)*\d{4})", text, re.IGNORECASE)
    if epyc:
        return "EPYC " + re.sub(r"\s+", "", epyc.group(1))
    if re.search(r"Xeon\s*6\b", text, re.IGNORECASE):
        return "Xeon 6"
    xeon = re.search(r"Xeon\s+(\d{4})\b", text, re.IGNORECASE)
    if xeon:
        return f"Xeon {xeon.group(1)}"
    gen = re.search(r"(\d+(?:st|nd|rd|th))\s+Gen\s+Intel\s+Xeon", text, re.IGNORECASE)
    if gen:
        return f"{gen.group(1)} Gen Xeon"
    return ""


def _tdp(values: list[str]) -> int | None:
    found = [int(item) for item in re.findall(r"up to\s+(\d+)\s*W", " ".join(values), flags=re.IGNORECASE)]
    if len(set(found)) == 1:
        return found[0]
    return None


def _cpu_line(values: list[str], per_node: bool) -> str:
    count, name, package = _sockets(values)
    socket = ""
    if name and package:
        socket = f"{name} ({package})"
    else:
        socket = name or package
    bits = []
    if count and socket:
        bits.append(f"{count}× {socket}")
    elif socket:
        bits.append(socket)
    if per_node and bits:
        bits[0] += " per node"
    klass = _cpu_class(values)
    if klass:
        bits.append(klass)
    tdp = _tdp(values)
    if tdp:
        bits.append(f"TDP up to {tdp} W")
    return " · ".join(bits)


def _gpu(values: list[str]) -> str:
    board = ""
    cpu_gpu = ""
    gpu_gpu = ""
    head = ""
    for value in values:
        key = value.casefold().rstrip(":").strip()
        if key in {"supported gpu", "cpu-gpu interconnect", "gpu-gpu interconnect"}:
            head = key
            continue
        if head == "cpu-gpu interconnect":
            cpu_gpu = _link(value)
        elif head == "gpu-gpu interconnect":
            gpu_gpu = _link(value)
        elif re.search(r"HGX|GPU|baseboard", value, re.IGNORECASE):
            board = _clean(value)
    bits = [item for item in (board, cpu_gpu, gpu_gpu) if item]
    return " · ".join(bits)


def _link(value: str) -> str:
    text = _clean(value)
    text = re.sub(r"\s*CPU-to-GPU interconnect", "", text, flags=re.IGNORECASE).strip()
    if "nvlink" in text.casefold() and "nvswitch" in text.casefold():
        return "NVLink / NVSwitch"
    return text


def _ceilings(values: list[str]) -> list[str]:
    lines = []
    head = ""
    for value in values:
        raw = value.casefold().strip()
        key = raw.rstrip(":").strip()
        if key in _SECTION or (raw.endswith(":") and len(key) < 48):
            head = _clean(value).rstrip(":")
            continue
        capacity = re.search(r"up to\s+([\d,.]+)\s*(TB|GB)\b", value, re.IGNORECASE)
        speed = re.search(r"(\d+)\s*MT/s", value, re.IGNORECASE)
        if capacity:
            number = capacity.group(1).replace(",", "")
            unit = capacity.group(2).upper()
            text = f"up to {number} {unit}"
            if speed:
                text += f" {speed.group(1)} MT/s"
            proc = re.search(r"EPYC\s*(\d{4})|Xeon\s*(\d{4})", _clean(value), re.IGNORECASE)
            if proc:
                name = f"EPYC {proc.group(1)}" if proc.group(1) else f"Xeon {proc.group(2)}"
                text += f" ({name})"
            elif head and re.search(r"EPYC|Xeon", head, re.IGNORECASE):
                text += f" ({_cpu_class([head]) or head})"
            lines.append(re.sub(r"\s+", " ", text).strip())
            continue
        if speed and (head or re.search(r"RDIMM|MRDIMM|DDR", value, re.IGNORECASE)):
            kind = ""
            named = re.search(r"\b(RDIMM|MRDIMM)\b", value, re.IGNORECASE)
            if named:
                kind = named.group(1).upper() + " "
            who = _cpu_class([head]) if head else ""
            prefix = f"{who} " if who else kind
            lines.append(f"{prefix}up to {speed.group(1)} MT/s".strip())
    return list(dict.fromkeys(lines))


def _dimm(values: list[str], per_node: bool) -> str:
    counts = []
    for value in values:
        match = re.search(r"(\d+)\s*x?\s*(?:DDR\d\s+)?DIMM", value, re.IGNORECASE)
        if match:
            counts.append(int(match.group(1)))
    if len(set(counts)) != 1:
        dimm = ""
    else:
        dimm = f"{counts[0]} DIMM" + (" per node" if per_node else "")
    ceilings = _ceilings(values)
    return " · ".join(item for item in (dimm, *ceilings) if item)


def _pcie(values: list[str]) -> str:
    lines = []
    head = ""
    for value in values:
        key = value.casefold().rstrip(":").strip()
        if key in {"pcie", "cxl support", "m.2", "m.2*"}:
            head = key
            continue
        if head in {"m.2", "m.2*"}:
            continue
        if not re.search(r"PCIe|CXL|OCP", value, re.IGNORECASE):
            continue
        text = _clean(value)
        text = re.sub(r"^(\d+)\s*x\b", lambda match: f"{match.group(1)}×", text, count=1, flags=re.IGNORECASE)
        lines.append(text)
    return " · ".join(lines)


def _kind_label(kind: str) -> str:
    return re.sub(r"NVME", "NVMe", kind.upper(), flags=re.IGNORECASE)


def _bay_parts(line: str) -> list[tuple[int, str, str]]:
    if re.search(r"M\.2", line, re.IGNORECASE):
        return []
    clean = re.sub(r"\([^)]*\)", " ", line)
    found = []
    for match in _BAY.finditer(clean):
        count = int(match.group(1))
        size = match.group(2) or ""
        kind = match.group(3) or ""
        if kind.casefold() in {"drive", "bays", "bay", "hot", "swap"}:
            kind = ""
        elif kind and not _DRIVE_KIND.fullmatch(kind):
            words = re.findall(r"NVMe|SATA|SAS", line, re.IGNORECASE)
            if not words or "bay" not in line.casefold():
                continue
            kind = "/".join(dict.fromkeys(_kind_label(word) for word in words))
        elif not kind:
            words = re.findall(r"NVMe|SATA|SAS", line, re.IGNORECASE)
            if words and "bay" in line.casefold():
                kind = "/".join(dict.fromkeys(_kind_label(word) for word in words))
        if not 1 <= count <= 120:
            continue
        found.append((count, size, _kind_label(kind) if kind else ""))
    return found


def _bay_phrase(parts: list[tuple[int, str, str]], per_node: bool) -> tuple[int, str]:
    total = sum(count for count, _size, _kind in parts)
    bits = []
    for count, size, kind in parts:
        piece = f"{count}×"
        if size:
            piece += f' {size}"'
        if kind:
            piece += f" {kind}"
        bits.append(piece)
    phrase = " + ".join(bits)
    if per_node and phrase:
        phrase += " per node"
    return total, phrase


def _m2(values: list[str]) -> tuple[int, str]:
    total = 0
    note = ""
    previous = ""
    for value in values:
        key = value.casefold().rstrip(":").strip()
        match = re.search(r"(\d+)\s*x\s*M\.2", value, re.IGNORECASE)
        if match:
            total += int(match.group(1))
        elif previous in {"m.2", "m.2*"}:
            lead = re.match(r"(?:Interface:\s*)?(\d+)\s*x\b", value, re.IGNORECASE)
            if lead and not re.search(r"M\.2", value, re.IGNORECASE):
                total += int(lead.group(1))
        keying = re.search(r"M-key\s+[\d/]+", value, re.IGNORECASE)
        if keying and not note:
            note = keying.group(0)
        previous = key
    return total, note


def _storage(values: list[str], per_node: bool) -> dict:
    parts: list[tuple[int, str, str]] = []
    for value in values:
        key = value.casefold().rstrip(":").strip()
        if key in _SECTION:
            continue
        parts.extend(_bay_parts(value))
    found: dict = {}
    if parts:
        total, phrase = _bay_phrase(parts, per_node)
        found["bay_phrase"] = phrase
        if not per_node:
            found["bays"] = total
            found["bay_line"] = phrase
    count, note = _m2(values)
    if count:
        extra = f" ({note})" if note else ""
        suffix = " per node" if per_node else ""
        found["m2"] = count
        found["m2_line"] = f"{count}× M.2{extra}{suffix}"
    return found


def _port(value: str) -> dict | None:
    if value.casefold().rstrip(":") in _SECTION or value.casefold() in {"lan", "usb", "vga", "tpm", "network", "network controller", "video"}:
        return None
    if re.search(r"\bvia\b|provided via|header", value, re.IGNORECASE):
        return None
    role = "bmc" if re.search(r"BMC|IPMI|management", value, re.IGNORECASE) else "lan"
    dual = re.search(r"\bDual\s+(\d+)\s*G(?:bE|Base-T|b/s)", value, re.IGNORECASE)
    match = re.search(r"(\d+)\s*x\s+.*?\b(\d+(?:\.\d+)?)\s*(GbE|Gb/s|GBase-T)\b", value, re.IGNORECASE)
    if dual and role == "lan":
        count, speed, unit = 2, dual.group(1), "GBase-T" if "base" in dual.group(0).casefold() else "GbE"
    elif match:
        count, speed = int(match.group(1)), match.group(2)
        unit = match.group(3)
    else:
        return None
    if unit.casefold() == "gbase-t":
        text = f"{count}× {speed}GBase-T"
    elif unit.casefold() == "gb/s":
        text = f"{count}× {speed} Gb/s"
    else:
        text = f"{count}× {speed}GbE"
    controller = re.search(r"(?:Intel|Broadcom)\s+([A-Z0-9-]+)", _clean(value), re.IGNORECASE)
    if controller and role == "lan":
        text += f" ({controller.group(1)})"
    if role == "bmc":
        text += " BMC"
    return {"count": int(count), "speed": str(speed), "role": role, "text": text}


def _network(grouped: dict[str, list[str]]) -> str:
    ports = []
    seen = set()
    for label in ("onboard devices", "networking", "input / output", "rear i/o"):
        for value in grouped.get(label, []):
            parsed = _port(value)
            if not parsed:
                continue
            key = (parsed["count"], parsed["speed"], parsed["role"])
            if key in seen:
                continue
            seen.add(key)
            ports.append(parsed["text"])
    return " · ".join(ports[:4])


def _range_phrase(line: str, watts: list[int]) -> str:
    count = re.search(r"(\d+)\s*x\b", line, re.IGNORECASE)
    split = re.search(r"\((\d+\s*\+\s*\d+)\)", line)
    prefix = f"{count.group(1)}× " if count else ""
    suffix = f" ({re.sub(r'\s+', '', split.group(1))})" if split else ""
    if not count and split and len(watts) == 1:
        return f"{re.sub(r'\s+', '', split.group(1))} {watts[0]} W"
    return f"{prefix}{'/'.join(str(item) for item in watts)} W{suffix}"


def _supply(values: list[str]) -> dict:
    headlines = [value for value in values if "redundant" in value.casefold() and _WATTS.search(value)]
    if not headlines:
        stated = []
        for value in values:
            if re.search(r"\d+\s*A\b", value) and not _WATTS.search(value):
                continue
            stated.extend(int(item.replace(",", "")) for item in _WATTS.findall(value))
        unique = list(dict.fromkeys(stated))
        if len(unique) >= 2:
            return {"power_note": " or ".join(f"{item} W" for item in unique)}
        return {}
    if len(headlines) > 1:
        return {"power_note": " or ".join(_range_phrase(line, list(dict.fromkeys(int(item.replace(',', '')) for item in _WATTS.findall(line)))) for line in headlines)}
    line = headlines[0]
    bank = _BANK.search(line)
    if bank:
        count = int(bank.group(1))
        watts = int(bank.group(2).replace(",", ""))
        left = int(bank.group(3))
        right = int(bank.group(4))
        phrase = f"{count}× {watts} W ({left}+{right})"
        if count == left + right and left > 0:
            return {
                "supply_w": left * watts,
                "supply_line": phrase,
                "psu_count": count,
                "psu_w": watts,
                "redundancy": f"{left}+{right}",
            }
        return {"power_note": phrase}
    found = list(dict.fromkeys(int(item.replace(",", "")) for item in _WATTS.findall(line)))
    if len(found) != 1:
        return {"power_note": _range_phrase(line, found)}
    found_spec = {"supply_w": found[0], "psu_w": found[0]}
    derated = []
    for value in values:
        if value == line or "redundant" in value.casefold():
            continue
        if re.search(r"\d+\s*A\b", value) and not _WATTS.search(value):
            continue
        watts = [int(item.replace(",", "")) for item in _WATTS.findall(value)]
        if not watts:
            continue
        if len(set(watts)) == 1 and watts[0] == found[0] and re.search(r"V(?:ac|dc)?\b", value, re.IGNORECASE):
            continue
        derated.extend(watts)
    numbers = set(derated)
    numbers.add(found[0])
    if len(numbers) > 1:
        found_spec["power_note"] = f"output {min(numbers)} W to {max(numbers)} W by input"
    split = re.search(r"(\d+)\s*\+\s*(\d+)", line)
    if split:
        found_spec["redundancy"] = f"{split.group(1)}+{split.group(2)}"
    return found_spec


def _efficiency(values: list[str]) -> str:
    for value in values:
        match = re.search(r"(80\s*PLUS(?:\s+[A-Za-z]+)?)", value, re.IGNORECASE)
        if match:
            return re.sub(r"\s+", " ", match.group(1))
    return ""


def _fans(values: list[str]) -> list[str]:
    lines = []
    for value in values:
        if "optional" in value.casefold():
            continue
        match = re.match(r"(\d+)\s*x\s+(.+)", value, re.IGNORECASE)
        if not match or not re.search(r"fan|cm\b|mm\b", match.group(2), re.IGNORECASE):
            continue
        tail = match.group(2)
        box = re.search(r"(\d+)\s*x\s*(\d+)\s*x\s*(\d+)\s*mm", tail, re.IGNORECASE)
        size = re.search(r"(\d+(?:\.\d+)?)\s*cm\b", tail, re.IGNORECASE)
        rpm = re.search(r"([\d.]+)\s*K\s*RPM", tail, re.IGNORECASE)
        if box:
            lines.append(f"{match.group(1)}× {box.group(1)}×{box.group(2)}×{box.group(3)} mm")
        elif size and rpm:
            lines.append(f"{match.group(1)}× {rpm.group(1)}K RPM {size.group(1)} cm")
        elif size:
            lines.append(f"{match.group(1)}× {size.group(1)} cm")
        else:
            lines.append(f"{match.group(1)}× {_clean(tail)}")
    if lines:
        return lines
    for value in values:
        named = re.match(r"([A-Za-z]+|\d+)\s+(?:managed\s+)?(\d+)\s*mm\b", value, re.IGNORECASE)
        if named and re.search(r"\bfans?\b", value, re.IGNORECASE):
            lines.append(f"{named.group(1)} {named.group(2)} mm")
    return lines


def _identity(grouped: dict[str, list[str]]) -> str:
    tpm = ""
    for label in ("security", "tpm", "input / output"):
        for value in grouped.get(label, []):
            if re.search(r"TPM\)?\s*2\.0|trusted platform module(?:\s*\(TPM\))?\s*2\.0", value, re.IGNORECASE):
                tpm = "optional TPM 2.0" if re.search(r"optional|accessory", value, re.IGNORECASE) else "TPM 2.0"
                break
        if tpm:
            break
    bios = ""
    for value in grouped.get("bios", []):
        if re.search(r"AMI|UEFI|EEPROM|BIOS", value, re.IGNORECASE):
            bios = _clean(value)
            break
    return " · ".join(item for item in (tpm, bios) if item)


def _lines(spec: dict) -> list[str]:
    storage = " · ".join(item for item in (spec.get("bay_phrase") or spec.get("bay_line") or "", spec.get("m2_line") or "") if item)
    power_bits = [spec.get("supply_line") or spec.get("power_note") or ""]
    if spec.get("supply_w") and spec.get("redundancy") and not spec.get("supply_line"):
        power_bits.insert(0, spec["redundancy"])
    if spec.get("power_note") and spec.get("supply_line"):
        power_bits.append(spec["power_note"])
    power_bits.extend([spec.get("efficiency") or "", *(spec.get("fans") or [])])
    rows = [
        spec.get("dimensions") or "",
        spec.get("cpu_line") or "",
        spec.get("gpu") or "",
        spec.get("memory") or "",
        spec.get("pcie") or "",
        storage,
        spec.get("network") or "",
        " · ".join(item for item in power_bits if item),
        spec.get("identity") or "",
    ]
    if spec.get("nodes"):
        rows.insert(0, f"{spec['nodes']} nodes")
    return [row for row in rows if row]


def parse_sheet(pairs: list[dict]) -> dict | None:
    """Published chassis facts from one tech-spec sheet. An empty table contributes nothing."""
    grouped, nodes = _group(pairs)
    if not grouped:
        return None
    spec: dict = {}
    form_values = grouped.get("chassis form factor") or grouped.get("enclosure") or []
    spec.update(_form(form_values))
    cpu_values = grouped.get("cpu") or []
    cpu_line = _cpu_line(cpu_values, nodes.get("cpu", False))
    if cpu_line:
        spec["cpu_line"] = cpu_line
    tdp = _tdp(cpu_values)
    if tdp:
        spec["cpu_tdp_w"] = tdp
    gpu = _gpu(grouped.get("gpu") or [])
    if gpu:
        spec["gpu"] = gpu
    memory = _dimm(grouped.get("memory") or [], nodes.get("memory", False))
    if memory:
        spec["memory"] = memory
    pcie = _pcie((grouped.get("i/o expansion") or []) + (grouped.get("expansion slots") or []))
    if pcie:
        spec["pcie"] = pcie
    storage_values = (grouped.get("storage") or []) + (grouped.get("drive bays") or [])
    storage = _storage(storage_values, nodes.get("storage", False) or nodes.get("drive bays", False))
    if not storage.get("m2"):
        extra_count, extra_note = _m2((grouped.get("i/o expansion") or []) + (grouped.get("expansion slots") or []))
        if extra_count:
            per = nodes.get("expansion slots", False) or nodes.get("i/o expansion", False)
            suffix = " per node" if per else ""
            extra = f" ({extra_note})" if extra_note else ""
            storage["m2"] = extra_count
            storage["m2_line"] = f"{extra_count}× M.2{extra}{suffix}"
    spec.update(storage)
    network = _network(grouped)
    if network:
        spec["network"] = network
    power_values = grouped.get("power supply") or []
    spec.update(_supply(power_values))
    efficiency = _efficiency(power_values)
    if efficiency:
        spec["efficiency"] = efficiency
    fans = _fans(grouped.get("system cooling") or [])
    if fans:
        spec["fans"] = fans
    identity = _identity(grouped)
    if identity:
        spec["identity"] = identity
    spec["lines"] = _lines(spec)
    if not spec["lines"] and "rack_u" not in spec and "bays" not in spec and "supply_w" not in spec:
        return None
    return {key: value for key, value in spec.items() if value not in (None, "", [])}


def sheet_url(line: dict) -> str:
    """The configurator that publishes this server's tech-spec sheet."""
    source = str(line.get("source") or "")
    if source.startswith("https://www.colfax-intl.com/") and ("/Servers/" in source or "/servers/" in source):
        return source
    sku = str(line.get("sku") or "").strip()
    if sku.upper().startswith("CX"):
        return f"https://www.colfax-intl.com/Servers/{sku}"
    return ""


def apply_sheet(line: dict, spec: dict) -> None:
    """Published sheet figures replace an inference. A missing sheet figure stays as it was."""
    from signals_hardware.catalog.formal_inventory import chassis_line, score_facts
    from signals_hardware.catalog.hardware_class import hardware_class

    published = line.setdefault("published", {})
    inferred = line.setdefault("inferred", {})
    estimates = line.setdefault("estimates", {})
    for key in ("rack_u", "bays", "supply_w"):
        value = spec.get(key)
        if not isinstance(value, int):
            continue
        published[key] = value
        inferred.pop(key, None)
        estimates.pop(key, None)
    if spec.get("power_note") and not isinstance(spec.get("supply_w"), int):
        estimates.pop("supply_w", None)
        inferred.pop("supply_w", None)
    kind = hardware_class(str(line.get("vendor") or ""), str(line.get("sku") or ""))
    fields, quality = score_facts(
        published,
        estimates,
        rental=kind.id == "rental",
        inferred=inferred,
        applicable=kind.fields,
    )
    previous = line.get("fields") if isinstance(line.get("fields"), dict) else {}
    if "cpus" in previous:
        fields["cpus"] = previous["cpus"]
    line["fields"] = fields
    line["complete"] = quality["complete"]
    line["published_complete"] = quality["published_complete"]
    line["offerable"] = bool(quality["complete"] and not line.get("hidden"))
    line["chassis"] = spec
    line["physical"] = chassis_line(
        fields,
        bay_line=str(spec.get("bay_line") or ""),
        supply_line=str(spec.get("supply_line") or ""),
    )


def capture_sheets(lines: list[dict], fetch) -> dict:
    """Read each Colfax tech-spec sheet. A page without that table is skipped."""
    kept = 0
    missed = []
    for line in lines:
        if str(line.get("vendor") or "") != "colfax":
            continue
        url = sheet_url(line)
        if not url:
            continue
        status, html = fetch(url)
        if status != 200 or not html:
            missed.append(url)
            continue
        spec = parse_sheet(techspec_pairs(html))
        if not spec:
            missed.append(url)
            continue
        apply_sheet(line, spec)
        kept += 1
    return {"servers": kept, "missed": missed}


def remember_sheets(store, lines: list[dict]) -> int:
    """Save each captured sheet under the ids the inventory uses for that server."""
    from signals_hardware.catalog.cpu_spec import server_ids

    count = 0
    for line in lines:
        spec = line.get("chassis")
        if not isinstance(spec, dict) or not spec.get("lines"):
            continue
        for ident in server_ids(line):
            store.save_chassis(ident, spec)
        count += 1
    return count


def apply_stored(store, lines: list[dict]) -> int:
    """A sheet already stored publishes the same height, bays, and supply on a later build."""
    from signals_hardware.catalog.cpu_spec import server_ids

    count = 0
    for line in lines:
        if str(line.get("vendor") or "") != "colfax":
            continue
        spec = None
        for ident in server_ids(line):
            spec = store.chassis_for(ident)
            if spec:
                break
        if not spec:
            continue
        apply_sheet(line, spec)
        count += 1
    return count
