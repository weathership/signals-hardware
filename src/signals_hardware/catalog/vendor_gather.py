"""Colfax and ICC bills, plus the Massed Compute inventory.

This gather runs on the tinybox. It reads the pages and the read-only MCP
tool that publish a bill, a spec, or a price. A missing figure stays
unpublished. A zero amount is not recorded as free. Massed rows are hourly
rentals. They are not capital lines on the Colfax or ICC bill.

The snapshot is the artifact a later catalog load can read. The phone
bundle does not contain it.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from html import unescape
from pathlib import Path
from urllib.parse import urljoin

from signals_hardware.catalog.hbom import MFG_STRUCTURE, MFG_STRUCTURE_NOTATION

SNAPSHOT = Path(__file__).resolve().parent / "inspections" / "vendor-gather-latest.json"
ICC_ORIGIN = "https://www.icc-usa.com"
ICC_COLLECTION = "https://www.icc-usa.com/collections/high-density-servers"
COLFAX_PRODUCTS: tuple[tuple[str, str], ...] = (
    ("CX22865g-X6", "https://www.colfax-intl.com/Servers/CX22865g-X6.aspx"),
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


def _hbom(name: str, url: str, price_cents: int | None, parts: list[dict]) -> dict:
    assembly = {
        "role": "assembly",
        "name": name,
        "quantity": 1,
        "source": url,
        "price_cents": price_cents or 0,
        "price_published": price_cents is not None,
    }
    return {
        "concept": MFG_STRUCTURE,
        "notation": MFG_STRUCTURE_NOTATION,
        "pref_label": "Parts, Assemblies and Bills of Material",
        "assembly": assembly,
        "parts": parts,
    }


def _part(name: str, url: str, quantity: int | None, note: str = "", price_cents: int | None = None) -> dict:
    row = {
        "role": "part",
        "name": name,
        "quantity": quantity,
        "source": url,
        "price_cents": price_cents or 0,
        "price_published": price_cents is not None,
    }
    if note:
        row["note"] = note
    return row


def _spec_part(label: str, value: str, url: str) -> dict | None:
    counted = _COUNT_X.match(value)
    if counted:
        return _part(value, url, int(counted.group(1)), note=label)
    if _watts(value) and not _COUNT_X.search(value):
        return None
    if label.strip().lower() not in {"nodes", "cpu", "memory slots", "total drive bays", "nvme", "m.2"}:
        return None
    match = _COUNT.match(value)
    if not match:
        return None
    return _part(value, url, int(match.group(1)), note=label)


def parse_colfax_product(html: str, url: str, sku: str) -> dict:
    """One Colfax product page. The configured total is the only price unless a line publishes its own."""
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
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", html, re.IGNORECASE | re.DOTALL):
        category = re.search(r'lblPCat_\d+"[^>]*>([^<]+)', row)
        quantity = re.search(r'name="[^"]*hfQTY[^"]*"[^>]*value="(\d+)"', row)
        if not category or not quantity:
            continue
        name = _text(category.group(1))
        if not name or name.isdigit():
            continue
        option = re.search(r"<option[^>]*>([^<]+)", row)
        option_text = _text(option.group(1)) if option else ""
        line_price = money_cents(option_text)
        parts.append(_part(name, url, int(quantity.group(1)), note=option_text, price_cents=line_price))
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
            part = _spec_part(label, value, url)
            if part is not None:
                parts.append(part)
    power = _one_supply(specs)
    return {
        "vendor": "colfax",
        "sku": sku,
        "name": title,
        "url": url,
        "price_cents": price or 0,
        "price_published": price is not None,
        "price_meter": "capital" if price is not None else "",
        "power_w": power or 0,
        "power_published": power is not None,
        "specs": specs,
        "hbom": _hbom(title or sku, url, price, parts),
    }


def icc_product_urls(html: str, collection_url: str = ICC_COLLECTION) -> tuple[str, ...]:
    found: list[str] = []
    for path in _ICC_PRODUCT.findall(html):
        url = urljoin(collection_url, path)
        if url not in found:
            found.append(url)
    return tuple(found)


def parse_icc_product(html: str, url: str) -> dict:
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
        if not label_text or not value_text:
            continue
        if label_text not in values:
            ordered.append(label_text)
        values[label_text] = value_text
    specs = [{"label": label, "value": values[label]} for label in ordered]
    parts = []
    for row in specs:
        part = _spec_part(row["label"], row["value"], url)
        if part is not None:
            parts.append(part)
    power = _one_supply(specs)
    price = None
    if "request a quote" not in html.lower():
        price = money_cents(html)
    return {
        "vendor": "icc",
        "sku": sku,
        "name": title,
        "url": url,
        "price_cents": price or 0,
        "price_published": price is not None,
        "price_meter": "capital" if price is not None else "",
        "power_w": power or 0,
        "power_published": power is not None,
        "specs": specs,
        "hbom": _hbom(title, url, price, parts),
    }


def massed_lines(record: dict) -> list[dict]:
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
        lines.append(
            {
                "vendor": "massed",
                "sku": sku,
                "name": str(instance.get("description") or instance.get("name") or sku),
                "url": "https://vm.massedcompute.com/api/mcp",
                "price_cents": hourly or 0,
                "price_published": hourly is not None,
                "price_meter": "hour" if hourly is not None else "",
                "power_w": 0,
                "power_published": False,
                "capacity_available": capacity,
                "specs": specs,
                "hbom": None,
            }
        )
    return lines


def _fetch(url: str) -> tuple[int, str]:
    import urllib.request

    request = urllib.request.Request(url, headers={"User-Agent": "signals-hardware-catalog/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.status, response.read(2_000_000).decode("utf-8", "replace")
    except Exception:
        return 0, ""


def gather(fetch=None, massed_read=None) -> dict:
    """Read Colfax product pages, ICC high-density products, and the Massed inventory."""
    get = fetch or _fetch
    captured_at = _now()
    colfax = []
    for sku, url in COLFAX_PRODUCTS:
        status, html = get(url)
        if status != 200 or not html:
            colfax.append({"vendor": "colfax", "sku": sku, "url": url, "status": "unavailable"})
            continue
        system = parse_colfax_product(html, url, sku)
        system["status"] = "ok"
        colfax.append(system)
    icc_status, collection = get(ICC_COLLECTION)
    icc = []
    if icc_status == 200 and collection:
        for url in icc_product_urls(collection):
            status, html = get(url)
            if status != 200 or not html:
                icc.append({"vendor": "icc", "url": url, "status": "unavailable"})
                continue
            system = parse_icc_product(html, url)
            system["status"] = "ok"
            icc.append(system)
    icc_state = "ok" if any(row.get("status") == "ok" for row in icc) else "unavailable"
    massed_state = "unavailable"
    offers: list[dict] = []
    reason = ""
    try:
        reader = massed_read
        if reader is None:
            from signals_hardware.catalog.massed_inventory import read_inventory

            reader = read_inventory
        massed = reader()
        massed_state = str(massed.get("status") or "unavailable")
        reason = str(massed.get("reason") or "")
        offers = massed_lines(massed) if massed_state == "ok" else []
    except RuntimeError as exc:
        massed_state = "unavailable"
        reason = "inventory unavailable" if "failed" in str(exc).lower() else str(exc)
    vendors_ok = any(row.get("status") == "ok" for row in colfax) or icc_state == "ok" or massed_state == "ok"
    return {
        "captured_at": captured_at,
        "status": "ok" if vendors_ok else "unavailable",
        "vendors": {
            "colfax": {"status": "ok" if any(row.get("status") == "ok" for row in colfax) else "unavailable", "systems": colfax},
            "icc": {"status": icc_state, "systems": icc},
            "massed": {"status": massed_state, "reason": reason, "offers": offers},
        },
    }


def write_snapshot(record: dict, path: Path | None = None) -> Path:
    target = Path(path) if path is not None else SNAPSHOT
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return target
