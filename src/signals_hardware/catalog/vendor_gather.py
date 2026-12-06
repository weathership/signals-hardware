"""Colfax and ICC bills, plus the MassedCompute inventory.

This gather runs on the tinybox. It reads the pages and the read-only MCP
tool that publish a bill, a spec, or a price. Each captured row is a Lattice
asset entity. A part is another entity related by groupChild and groupParent.
A missing figure stays unpublished. A zero amount is not recorded as free.
MassedCompute rows are hourly rentals. They are not capital lines.

The snapshot is the artifact a later catalog load can read. The phone
bundle does not contain it. Colfax option prices are a weekly slice:
eight configurator posts a day, GPU baseboards first, then dense
multi-node systems, then the rest.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from html import unescape
from pathlib import Path
from urllib.parse import urljoin

from signals_hardware.catalog.lattice_bill import Node, entity, measure, relate, slug
from signals_hardware.hwpb.signals.hardware.v1 import lattice_snapshot_pb2 as snap

SNAPSHOT = Path(__file__).resolve().parent / "inspections" / "vendor-gather-latest.pb"
PRICE_STATE = Path(__file__).resolve().parent / "inspections" / "colfax-option-prices.json"
# One daily run posts this many configurator changes. Seven runs cover the
# priority menu for the week; the next week starts the list again.
SLICE_POSTS = 8
ICC_ORIGIN = "https://www.icc-usa.com"
ICC_COLLECTION = "https://www.icc-usa.com/collections/high-density-servers"
ICC_CPU_URLS = (
    "https://www.icc-usa.com/products/g4101-01",
    "https://www.icc-usa.com/products/m-02414a-001-v10",
    "https://www.icc-usa.com/products/s-02124a-002-v10",
    "https://www.icc-usa.com/products/s-02123i-001-v10",
    "https://www.icc-usa.com/products/s1206-01",
    "https://www.icc-usa.com/products/s-02115a-001-v10",
)
COLFAX_PRODUCTS: tuple[tuple[str, str], ...] = (
    ("CX22865g-X6", "https://www.colfax-intl.com/Servers/CX22865g-X6.aspx"),
    ("CX21460s-NVMe4-E9", "https://www.colfax-intl.com/Servers/cx21460s-nvme4-e9"),
    ("CX2275s-NVMe4-S24-E9", "https://www.colfax-intl.com/Servers/cx2275s-nvme4-s24-e9"),
    ("CX10860s-E9B2", "https://www.colfax-intl.com/Servers/CX10860s-E9B2"),
    ("CX1150s-S4-X6", "https://www.colfax-intl.com/Servers/CX1150s-S4-X6"),
    ("CX31612s-E1-JBOD", "https://www.colfax-intl.com/servers/cx31612s-jbod.aspx"),
    ("CX46012s-P12-JBOD", "https://www.colfax-intl.com/servers/cx46012s-p12-jbod.aspx"),
)
_MONEY = re.compile(r"\$([0-9][0-9,]*)(?:\.(\d{2}))?")
_WATTS = re.compile(r"(\d[\d,]*)\s*W\b", re.IGNORECASE)
_COUNT_X = re.compile(r"(\d+)\s*x\b", re.IGNORECASE)
_COUNT = re.compile(r"(\d+)\b")
_ICC_PAIR = re.compile(
    r'<p class="text-gray-900">([^<]*)</p>\s*<p class="text-gray-500">([^<]*)</p>',
    re.IGNORECASE,
)
_ICC_SPEC = re.compile(
    r'<span class="text-gray-600">([^<]*)</span>\s*<span class="text-gray-900[^"]*">([^<]*)</span>',
    re.IGNORECASE,
)
_ICC_PRODUCT = re.compile(r'href="(/products/[a-z0-9-]*\d[a-z0-9-]*)', re.IGNORECASE)


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _text(value: str) -> str:
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", value))).strip()


def money_cents(text: str) -> int | None:
    """Published dollar amount. $0 is not a price."""
    match = _MONEY.search(text or "")
    if not match:
        return None
    dollars = int(match.group(1).replace(",", ""))
    cents = int(match.group(2) or "0")
    total = dollars * 100 + cents
    if total == 0:
        return None
    return total


def _watts(text: str) -> int | None:
    match = _WATTS.search(text or "")
    if not match:
        return None
    return int(match.group(1).replace(",", ""))


def _supply_watt_values(label: str, value: str) -> list[int]:
    """Nameplate watts from a redundant-supply line. Input-range limits stay in the spec."""
    del label
    if "redundant" not in value.lower():
        return []
    return [int(item.replace(",", "")) for item in _WATTS.findall(value)]


def _one_supply(specs: list[dict]) -> int | None:
    found = [watt for row in specs for watt in _supply_watt_values(row["label"], row["value"])]
    unique = set(found)
    if len(unique) == 1:
        return found[0]
    return None


def _skip_option(text: str) -> bool:
    """A placeholder row. An option value ending in |0 is not a price and is not a reason to drop a real part."""
    low = text.lower().strip()
    return not low or "no default" in low or low.startswith("none")


def _spec_pairs(text: str) -> list[dict]:
    """Cores, module size, and drive size printed on a configuration option.

    A CPU line that ends in 4TB is the processor's memory ceiling, not a drive.
    A node menu that does not open contributes nothing.
    """
    cores = re.search(r"(\d+)C/(\d+)T", text, re.IGNORECASE)
    if cores:
        specs = [{"label": "cores", "value": cores.group(1)}, {"label": "threads", "value": cores.group(2)}]
        if re.search(r"Xeon\s*6", text, re.IGNORECASE):
            specs.append({"label": "architecture", "value": "Xeon 6"})
        zen = re.search(r"Zen\s+5C?", text, re.IGNORECASE)
        if zen:
            specs.append({"label": "architecture", "value": zen.group(0)})
        codename = re.search(r"\(([^)]+)\)", text)
        if codename:
            specs.append({"label": "codename", "value": codename.group(1)})
        ghz = re.search(r"([\d.]+)\s*Ghz", text, re.IGNORECASE) or re.search(r"([\d.]+)\s*hz\b", text, re.IGNORECASE)
        if ghz:
            specs.append({"label": "ghz", "value": ghz.group(1)})
        cache = re.search(r"(\d+)\s*mb\b", text, re.IGNORECASE)
        if cache:
            specs.append({"label": "cache_mb", "value": cache.group(1)})
        speed = re.search(r"(\d+)\s*(?:Mhz|MT/s)", text, re.IGNORECASE)
        if speed:
            specs.append({"label": "memory_mhz", "value": speed.group(1)})
        tdp = re.search(r"(\d+)\s*W\b", text, re.IGNORECASE)
        if tdp:
            specs.append({"label": "tdp_w", "value": tdp.group(1)})
        ceiling = re.search(r"([\d.]+)\s*TB\b", text, re.IGNORECASE)
        if ceiling:
            specs.append({"label": "max_memory_tb", "value": ceiling.group(1)})
        if re.search(r"single socket", text, re.IGNORECASE):
            specs.append({"label": "sockets", "value": "1"})
        return specs
    if "dimm" in text.lower():
        size = re.search(r"(\d+)\s*GB\b", text, re.IGNORECASE)
        if not size:
            return []
        specs = [{"label": "capacity_gb", "value": size.group(1)}]
        speed = re.search(r"(\d+)\s*MT/s", text, re.IGNORECASE)
        if speed:
            specs.append({"label": "memory_mhz", "value": speed.group(1)})
        return specs
    low = text.lower()
    if not any(word in low for word in ("nvme", "sata", "ssd", "m.2")):
        return []
    terabytes = re.search(r"([\d.]+)\s*TB\b", text, re.IGNORECASE)
    gigabytes = re.search(r"([\d.]+)\s*GB\b", text, re.IGNORECASE)
    specs = []
    if terabytes:
        specs.append({"label": "capacity_tb", "value": terabytes.group(1)})
    elif gigabytes:
        specs.append({"label": "capacity_gb", "value": gigabytes.group(1)})
    else:
        return []
    if "m.2" in low:
        kind = "m.2"
    elif "nvme" in low:
        kind = "nvme"
    elif "sata" in low:
        kind = "sata"
    else:
        kind = ""
    if kind:
        specs.append({"label": "drive", "value": kind})
    return specs


def node_configuration(html: str, url: str, post=None) -> str:
    """Open the first node menu when the chassis page hides it.

    Some chassis list nodes and reveal CPU, memory, and drives only after
    that choice. A post that adds no categories leaves the original page.
    """
    name = re.search(r'name="([^"]*ddlElements)"', html or "")
    if not name:
        return html
    send = post or _post_config
    try:
        opened = send(url, html, name.group(1), "1")
    except Exception:
        return html
    if opened and opened.count("lblPCat_") > html.count("lblPCat_"):
        return opened
    return html


def _accelerator_for(text: str, page: str, source: str):
    from signals_hardware.catalog.lattice_bill import accelerator

    match = re.search(r"(\d+)\s*gb\s+(HBM3e)", text, re.IGNORECASE)
    if "B200" not in text.upper() or not match:
        return None
    architecture = "Blackwell" if re.search(r"Blackwell", page, re.IGNORECASE) else ""
    return accelerator(
        kind="gpu",
        product="NVIDIA B200",
        architecture=architecture,
        banks=((match.group(2), int(match.group(1)), None),),
        source=source,
    )


def _part(name: str, quantity: int | None, note: str = "", price_cents: int | None = None) -> dict:
    return {"name": name, "quantity": quantity, "note": note, "price_cents": price_cents}


def _spec_part(label: str, value: str) -> dict | None:
    counted = _COUNT_X.match(value)
    if counted:
        return _part(value, int(counted.group(1)), note=label)
    if _watts(value) and not _COUNT_X.search(value):
        return None
    if label.strip().lower() not in {"nodes", "cpu", "memory slots", "total drive bays", "nvme", "m.2"}:
        return None
    match = _COUNT.match(value)
    if not match:
        return None
    return _part(value, int(match.group(1)), note=label)


def _bill(parent: Node, parts: list[dict], captured_at: str) -> list[Node]:
    """One entity per part, related to the parent. Duplicate names stay distinct."""
    seen: dict[str, int] = {}
    children: list[Node] = []
    vendor = parent.entity.entity_id.split(":")[1]
    for part in parts:
        base = slug(part["name"])
        seen[base] = seen.get(base, 0) + 1
        suffix = base if seen[base] == 1 else f"{base}-{seen[base]}"
        child = entity(
            vendor=vendor,
            sku=f"{parent.entity.ontology.specific_type}:{suffix}",
            name=part["name"],
            platform_type=parent.entity.ontology.platform_type,
            specific_type=suffix,
            data_type=parent.entity.provenance.data_type,
            source_id=parent.entity.provenance.source_id,
            source_update_time=captured_at,
            description=part["note"],
        )
        measure(child, quantity=part["quantity"], price_cents=part["price_cents"], price_meter="capital" if part["price_cents"] is not None else "")
        relate(parent, child)
        children.append(child)
    return [parent, *children]


def _config_rows(html: str) -> list[dict]:
    """One select, its choices, and which value the page currently has selected."""
    rows = []
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", html, re.IGNORECASE | re.DOTALL):
        select = re.search(r"<select\b([^>]*)>(.*?)</select>", row, re.IGNORECASE | re.DOTALL)
        category = re.search(r'lblPCat_\d+"[^>]*>([^<]+)', row)
        if not select or not category:
            continue
        name = re.search(r'name="([^"]+)"', select.group(1))
        if not name:
            continue
        choices = []
        selected = ""
        for attrs, raw in re.findall(r"<option([^>]*)>([^<]*)</option>", select.group(2), re.IGNORECASE):
            value = re.search(r'value="([^"]*)"', attrs)
            text = _text(raw)
            if not value or not text:
                continue
            token = unescape_value(value.group(1))
            choices.append((token, text))
            if re.search(r"selected", attrs, re.IGNORECASE):
                selected = token
        if not selected and choices:
            selected = choices[0][0]
        rows.append({"name": unescape_value(name.group(1)), "label": _text(category.group(1)), "selected": selected, "choices": choices})
    return rows


def unescape_value(value: str):
    from html import unescape

    return unescape(value)


def _configured_cents(html: str) -> int | None:
    match = re.search(r"Cost As Configured \$([0-9,]+\.\d{2})", html or "")
    return money_cents(match.group(0)) if match else None


def _form_fields(html: str) -> dict[str, str]:
    from html import unescape

    found: dict[str, str] = {}
    for tag in re.findall(r"<input\b[^>]*>", html, re.IGNORECASE):
        name = re.search(r'name="([^"]*)"', tag)
        if not name:
            continue
        kind = re.search(r'type="([^"]*)"', tag)
        if kind and kind.group(1).lower() in {"submit", "button", "image", "checkbox", "radio"}:
            continue
        value = re.search(r'value="([^"]*)"', tag)
        found[unescape(name.group(1))] = unescape(value.group(1)) if value else ""
    for attrs, inner in re.findall(r"<select\b([^>]*)>(.*?)</select>", html, re.IGNORECASE | re.DOTALL):
        name = re.search(r'name="([^"]*)"', attrs)
        if not name:
            continue
        chosen = re.search(r'<option[^>]*selected[^>]*value="([^"]*)"', inner, re.IGNORECASE)
        if not chosen:
            chosen = re.search(r'<option[^>]*value="([^"]*)"', inner, re.IGNORECASE)
        found[unescape(name.group(1))] = unescape(chosen.group(1)) if chosen else ""
    return found


def _post_config(url: str, html: str, select_name: str, value: str) -> str:
    import urllib.parse
    import urllib.request

    payload = _form_fields(html)
    payload[select_name] = value
    payload["__EVENTTARGET"] = select_name
    payload["__EVENTARGUMENT"] = ""
    data = urllib.parse.urlencode(payload).encode()
    request = urllib.request.Request(
        url,
        data=data,
        headers={"User-Agent": "signals-hardware-catalog/1.0", "Content-Type": "application/x-www-form-urlencoded"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read().decode("utf-8", "replace")


def configurator_prices(html: str, url: str, post=None) -> dict[str, int]:
    """Price each real choice by the change in Cost As Configured.

    The number after the pipe in an option value is not a price. A menu is
    priced once, so twelve identical memory sockets do not repeat the posts.
    The empty choice is the baseline. A choice whose total does not move is
    left unpublished.
    """
    send = post or _post_config
    page_total = _configured_cents(html)
    if page_total is None:
        return {}
    prices: dict[str, int] = {}
    seen: set[tuple] = set()
    for slot in _config_rows(html):
        signature = tuple(token for token, _text in slot["choices"])
        if signature in seen:
            continue
        seen.add(signature)
        anchor = next((token for token, text in slot["choices"] if "no default" in text.lower()), "")
        if not anchor:
            continue
        anchor_total = page_total
        if slot["selected"] != anchor:
            try:
                anchor_total = _configured_cents(send(url, html, slot["name"], anchor))
            except Exception:
                continue
            if anchor_total is None:
                continue
        for token, text in slot["choices"]:
            if _skip_option(text) or token == anchor:
                continue
            if slot["selected"] == token and slot["selected"] != anchor:
                cents = page_total - anchor_total
            else:
                try:
                    changed = _configured_cents(send(url, html, slot["name"], token))
                except Exception:
                    continue
                if changed is None:
                    continue
                cents = changed - anchor_total
            if cents > 0:
                prices[text] = cents
    return prices


def system_rank(sku: str, html: str) -> int:
    """Lower is sooner. GPU baseboards, then dense multi-node, then the rest."""
    blob = f"{sku} {html[:8000]}".lower()
    if any(word in blob for word in ("mi350", "mi300", "epyc 9005")):
        return 0
    if any(word in blob for word in ("4-node", "4 node", "4 hot-swap nodes", "cx22865")):
        return 1
    if any(word in blob for word in ("b200", "h200", "hgx", "blackwell")):
        return 2
    if "jbod" in blob:
        return 3
    return 2


def choice_rank(label: str, text: str) -> int:
    blob = f"{label} {text}".lower()
    if any(word in blob for word in ("b200", "h200", "hbm", "baseboard", "gpu", "blackwell")):
        return 0
    if "epyc" in blob or "cpu" in label.lower():
        return 1
    if any(word in blob for word in ("ddr", "dimm", "socket")):
        return 2
    if any(word in blob for word in ("nvme", "nvm-e")):
        return 3
    if any(word in blob for word in ("infiniband", "ethernet", "hba")):
        return 4
    return 5


def _price_key(sku: str, text: str) -> str:
    return f"{sku}\n{text}"


def load_price_state(path: Path | None = None) -> dict:
    target = Path(path) if path is not None else PRICE_STATE
    if not target.is_file():
        return {"prices": {}, "tried": [], "anchors": {}}
    import json

    data = json.loads(target.read_text(encoding="utf-8"))
    data.setdefault("prices", {})
    data.setdefault("tried", [])
    data.setdefault("anchors", {})
    return data


def save_price_state(state: dict, path: Path | None = None) -> None:
    import json

    target = Path(path) if path is not None else PRICE_STATE
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")


def price_slice(pages: list[tuple[str, str, str]], state: dict, post=None, budget: int = SLICE_POSTS) -> int:
    """Post at most ``budget`` choice changes. Remembered prices stay in ``state``.

    ``pages`` is ``(sku, url, html)`` for systems already fetched. GPU
    baseboards come before dense multi-node systems, and those come before
    JBODs. When every priority choice has been tried, the tried set clears
    so the next run starts the week again.
    """
    send = post or _post_config
    jobs = []
    for sku, url, html in pages:
        page_total = _configured_cents(html)
        if page_total is None:
            continue
        rank = system_rank(sku, html)
        seen: set[tuple] = set()
        for slot in _config_rows(html):
            signature = tuple(token for token, _text in slot["choices"])
            if signature in seen:
                continue
            seen.add(signature)
            anchor = next((token for token, text in slot["choices"] if "no default" in text.lower()), "")
            if not anchor:
                continue
            for token, text in slot["choices"]:
                if _skip_option(text) or token == anchor:
                    continue
                key = _price_key(sku, text)
                if key in state["prices"] or key in state["tried"]:
                    continue
                jobs.append(
                    {
                        "sku": sku,
                        "url": url,
                        "html": html,
                        "select": slot["name"],
                        "token": token,
                        "text": text,
                        "selected": slot["selected"],
                        "anchor": anchor,
                        "signature": "|".join(signature),
                        "page_total": page_total,
                        "rank": rank,
                        "choice": choice_rank(slot["label"], text),
                    }
                )
    if not jobs:
        if state["tried"]:
            state["tried"] = []
        return 0
    jobs.sort(key=lambda job: (job["rank"], job["choice"], job["sku"], job["text"]))
    posts = 0
    for job in jobs:
        if posts >= budget:
            break
        anchor_key = f"{job['sku']}|{job['signature']}"
        if anchor_key not in state["anchors"]:
            if job["selected"] == job["anchor"]:
                state["anchors"][anchor_key] = job["page_total"]
            else:
                try:
                    measured = _configured_cents(send(job["url"], job["html"], job["select"], job["anchor"]))
                except Exception:
                    measured = None
                posts += 1
                if measured is None:
                    continue
                state["anchors"][anchor_key] = measured
                if posts >= budget:
                    break
        anchor_total = state["anchors"].get(anchor_key)
        if not isinstance(anchor_total, int):
            continue
        key = _price_key(job["sku"], job["text"])
        if job["selected"] == job["token"]:
            cents = job["page_total"] - anchor_total
        else:
            try:
                changed = _configured_cents(send(job["url"], job["html"], job["select"], job["token"]))
            except Exception:
                changed = None
            posts += 1
            if changed is None:
                state["tried"].append(key)
                continue
            cents = changed - anchor_total
        state["tried"].append(key)
        if cents > 0:
            state["prices"][key] = cents
    return posts


def prices_for(sku: str, state: dict) -> dict[str, int]:
    prefix = sku + "\n"
    return {key[len(prefix) :]: cents for key, cents in state["prices"].items() if key.startswith(prefix)}


def _option_space(parent: Node, slots: list[dict], page: str, captured_at: str, prices: dict[str, int] | None = None) -> list[Node]:
    """Each configurator row is a slot. Each real choice is one shared option entity."""
    vendor = parent.entity.entity_id.split(":")[1]
    sku = parent.entity.ontology.specific_type
    shared: dict[str, Node] = {}
    nodes: list[Node] = []
    for slot in slots:
        slot_node = entity(
            vendor=vendor,
            sku=f"{sku}:{slug(slot['name'])}",
            name=slot["name"],
            platform_type=parent.entity.ontology.platform_type,
            specific_type=slug(slot["name"]),
            data_type=parent.entity.provenance.data_type,
            source_id=parent.entity.provenance.source_id,
            source_update_time=captured_at,
        )
        measure(slot_node, quantity=slot["quantity"])
        relate(parent, slot_node)
        nodes.append(slot_node)
        for choice in slot["options"]:
            key = slug(choice)
            option = shared.get(key)
            if option is None:
                option = entity(
                    vendor=vendor,
                    sku=f"{sku}:opt:{key}",
                    name=choice,
                    platform_type="inference" if "B200" in choice.upper() else parent.entity.ontology.platform_type,
                    specific_type=key,
                    data_type=parent.entity.provenance.data_type,
                    source_id=parent.entity.provenance.source_id,
                    source_update_time=captured_at,
                )
                measure(option, specs=_spec_pairs(choice), price_cents=(prices or {}).get(choice), price_meter="capital" if (prices or {}).get(choice) else "")
                device = _accelerator_for(choice, page, parent.entity.provenance.source_id)
                if device is not None:
                    option.accelerator = device
                    count = re.search(r"(\d+)\s*x\s*B200", choice, re.IGNORECASE)
                    if count:
                        option.captured.specs.add(label="gpus", value=count.group(1))
                shared[key] = option
                nodes.append(option)
            relate(slot_node, option)
    return nodes


def parse_colfax_product(html: str, url: str, sku: str, captured_at: str = "", prices: dict[str, int] | None = None) -> list[Node]:
    """One Colfax product page. Option prices come from the configurator total, not from the option value."""
    title = ""
    heading = re.search(r"<h1[^>]*>(.*?)</h1>", html, re.IGNORECASE | re.DOTALL)
    if heading:
        title = _text(heading.group(1))
    if not title:
        titled = re.search(r"<title>(.*?)</title>", html, re.IGNORECASE | re.DOTALL)
        title = _text(titled.group(1)) if titled else sku
    cost = re.search(r"Cost As Configured \$([0-9][0-9,]*(?:\.\d{2})?)", html)
    price = money_cents(cost.group(0)) if cost else None
    specs: list[dict] = []
    parts: list[dict] = []
    slots: list[dict] = []
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", html, re.IGNORECASE | re.DOTALL):
        category = re.search(r'lblPCat_\d+"[^>]*>([^<]+)', row)
        quantity = re.search(r'name="[^"]*hfQTY[^"]*"[^>]*value="(\d+)"', row)
        if not category or not quantity:
            continue
        name = _text(category.group(1))
        if not name or name.isdigit():
            continue
        choices = []
        for raw in re.findall(r"<option[^>]*>([^<]*)", row):
            choice = _text(raw)
            if _skip_option(choice):
                continue
            if choice not in choices:
                choices.append(choice)
        slots.append({"name": name, "quantity": int(quantity.group(1)), "options": choices})
    for header, content in re.findall(
        r'class="techspecs-headers"[^>]*>(.*?)</td>\s*<td[^>]*class="techspecs-content"[^>]*>(.*?)</td>',
        html,
        re.IGNORECASE | re.DOTALL,
    ):
        label = _text(header)
        chunks = re.split(r"<br\s*/?>", content, flags=re.IGNORECASE)
        for chunk in chunks:
            value = _text(chunk).lstrip("•-* ").strip()
            if not value:
                continue
            specs.append({"label": label, "value": value})
            part = _spec_part(label, value)
            if part is not None:
                parts.append(part)
    power = _one_supply(specs)
    parent = entity(
        vendor="colfax",
        sku=sku,
        name=title or sku,
        platform_type="storage" if "JBOD" in sku else ("inference" if re.search(r"B200|HGX", html, re.IGNORECASE) else "compute"),
        specific_type=sku,
        data_type="colfax",
        source_id=url,
        source_update_time=captured_at or _now(),
    )
    measure(
        parent,
        quantity=1,
        price_cents=price,
        price_meter="capital" if price is not None else "",
        power_w=power,
        specs=specs + ([{"label": "price", "value": "Cost as configured. Component options do not publish a separate price."}] if slots else []),
    )
    stamp = captured_at or parent.entity.provenance.source_update_time.ToJsonString()
    return [*_bill(parent, parts, stamp), *_option_space(parent, slots, html, stamp, prices)]


def icc_product_urls(html: str, collection_url: str = ICC_COLLECTION) -> tuple[str, ...]:
    found: list[str] = []
    for path in _ICC_PRODUCT.findall(html):
        url = urljoin(collection_url, path)
        if url not in found:
            found.append(url)
    return tuple(found)


def parse_icc_product(html: str, url: str, captured_at: str = "") -> list[Node]:
    """One ICC product page. A quote request publishes no price."""
    titled = re.search(r"<title>(.*?)</title>", html, re.IGNORECASE | re.DOTALL)
    title = _text(titled.group(1)) if titled else url.rsplit("/", 1)[-1]
    sku_match = re.search(r"\(([A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+)\)", html)
    sku = sku_match.group(1) if sku_match else url.rstrip("/").rsplit("/", 1)[-1].split("?", 1)[0].upper()
    ordered: list[str] = []
    values: dict[str, str] = {}
    for label, value in [*_ICC_PAIR.findall(html), *_ICC_SPEC.findall(html)]:
        label_text = _text(label)
        value_text = _text(value)
        if not label_text or not value_text or value_text.lower() == "be":
            continue
        if label_text not in values:
            ordered.append(label_text)
        values[label_text] = value_text
    specs = [{"label": label, "value": values[label]} for label in ordered]
    parts = []
    for row in specs:
        part = _spec_part(row["label"], row["value"])
        if part is not None:
            parts.append(part)
    power = _one_supply(specs)
    price = None
    if "request a quote" not in html.lower():
        price = money_cents(html)
    parent = entity(
        vendor="icc",
        sku=sku,
        name=title,
        platform_type="compute",
        specific_type=sku,
        data_type="icc",
        source_id=url,
        source_update_time=captured_at or _now(),
    )
    measure(
        parent,
        quantity=1,
        price_cents=price,
        price_meter="capital" if price is not None else "",
        power_w=power,
        specs=specs,
    )
    return _bill(parent, parts, captured_at or parent.entity.provenance.source_update_time.ToJsonString())


def massed_lines(record: dict) -> list[Node]:
    """Hourly offers from a gpu_inventory_list result. No capital price."""
    payload = record.get("offers")
    rows: list = []
    if isinstance(payload, list):
        rows = payload
    elif isinstance(payload, dict):
        book = payload.get("gpu_inventory") if "gpu_inventory" in payload else payload
        if isinstance(book, dict):
            for sku, item in book.items():
                if isinstance(item, dict):
                    rows.append({"sku": sku, **item})
        elif isinstance(book, list):
            rows = book
    lines = []
    for item in rows:
        if not isinstance(item, dict):
            continue
        instance = item.get("instance_type") if isinstance(item.get("instance_type"), dict) else {}
        specs_in = instance.get("specs") if isinstance(instance.get("specs"), dict) else {}
        cents = instance.get("price_cents_per_hour", item.get("price_cents_per_hour"))
        try:
            hourly = int(cents) if cents is not None else None
        except (TypeError, ValueError):
            hourly = None
        if hourly == 0:
            hourly = None
        sku = str(item.get("sku") or instance.get("name") or "")
        specs = [{"label": str(key), "value": str(value)} for key, value in specs_in.items()]
        capacity = item.get("capacity_available", item.get("capacity"))
        row = entity(
            vendor="massed",
            sku=sku or "unknown",
            name=str(instance.get("description") or instance.get("name") or sku),
            platform_type="inference",
            specific_type=sku or "unknown",
            data_type="massed",
            source_id="https://vm.massedcompute.com/api/mcp",
            source_update_time=str(record.get("captured_at") or _now()),
            description="Hourly rental. Not a capital line.",
        )
        measure(row, price_cents=hourly, price_meter="hour" if hourly is not None else "", specs=specs)
        if capacity is not None:
            row.captured.specs.add(label="capacity_available", value=str(capacity))
        lines.append(row)
    return lines


def _fetch(url: str) -> tuple[int, str]:
    import urllib.request

    request = urllib.request.Request(url, headers={"User-Agent": "signals-hardware-catalog/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, response.read(2_000_000).decode("utf-8", "replace")
    except Exception:
        return 0, ""


def gather(fetch=None, massed_read=None) -> snap.VendorSnapshot:
    """Read Colfax product pages, ICC high-density products, and the MassedCompute inventory."""
    get = fetch or _fetch
    captured_at = _now()
    entities: list[Node] = []
    absent: list[str] = []
    pages: list[tuple[str, str, str]] = []
    for sku, url in COLFAX_PRODUCTS:
        status, html = get(url)
        if status != 200 or not html:
            absent.append(url)
            continue
        pages.append((sku, url, node_configuration(html, url)))
    state = load_price_state()
    price_slice(pages, state, budget=SLICE_POSTS)
    save_price_state(state)
    for sku, url, html in pages:
        entities.extend(parse_colfax_product(html, url, sku, captured_at, prices_for(sku, state)))
    icc_status, collection = get(ICC_COLLECTION)
    if icc_status == 200 and collection:
        for url in icc_product_urls(collection):
            status, html = get(url)
            if status != 200 or not html:
                absent.append(url)
                continue
            entities.extend(parse_icc_product(html, url, captured_at))
    for url in ICC_CPU_URLS:
        if any(url in item for item in (row.entity.provenance.source_id for row in entities)):
            continue
        status, html = get(url)
        if status != 200 or not html:
            absent.append(url)
            continue
        entities.extend(parse_icc_product(html, url, captured_at))
    else:
        absent.append(ICC_COLLECTION)
    try:
        reader = massed_read
        if reader is None:
            from signals_hardware.catalog.massed_inventory import read_inventory

            reader = read_inventory
        massed = reader()
        if str(massed.get("status") or "unavailable") == "ok":
            massed = {**massed, "captured_at": massed.get("captured_at") or captured_at}
            entities.extend(massed_lines(massed))
        else:
            absent.append("https://vm.massedcompute.com/api/mcp")
    except RuntimeError:
        absent.append("https://vm.massedcompute.com/api/mcp")
    snapshot = snap.VendorSnapshot(captured_at=captured_at, absent_url=absent)
    snapshot.assets.extend(node.pack() for node in entities)
    from signals_hardware.catalog.alignment import align_base_cluster

    snapshot.alignments.extend(align_base_cluster(entities))
    from signals_hardware.catalog.compose import stock

    stock(snapshot)
    return snapshot


def write_snapshot(record: snap.VendorSnapshot, path: Path | None = None) -> Path:
    target = Path(path) if path is not None else SNAPSHOT
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(record.SerializeToString())
    return target
