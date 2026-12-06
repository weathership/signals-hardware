"""Formal hardware inventory.

``signals_dataproducts.hardware_inventory`` is the core data product. Vendor
gather, the MassedCompute hourly read, the Cloudflare crawl, and the catalog
check all refresh it. A physical field is published, estimated, missing, or
not_applicable. An estimate is never stored as a published specification.

MassedCompute is an API inventory, not a crawl seed. A rental has no chassis,
so supply, bays, drives, and rack height are not_applicable. The physical
fact that API publishes for a card is the GPU memory. A chassis still needs
supply watts, cores, bays, drive sizes, and rack height.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from signals_hardware.catalog.lattice_bill import (
    LIQID_4_GPU_U,
    LIQID_4_GPU_W,
    LIQID_URL,
    MASSED_URL,
    decode_entity,
    entity_id,
    parents,
    slug,
)
from signals_hardware.catalog.power_envelope import accept_estimates, parse_envelope

PRODUCT_ID = "signals_dataproducts.hardware_inventory"
PRODUCT_PATH = Path(__file__).resolve().parent / "inspections" / "hardware-inventory.json"
VENDOR_NAMES = {
    "colfax": "Colfax",
    "icc": "ICC",
    "liqid": "Liqid",
    "massed": "MassedCompute",
    "tenstorrent": "Tenstorrent",
    "cerebras": "Cerebras",
}
CHASSIS_FIELDS = ("supply_w", "cores", "bays", "drives_tb", "rack_u")
RENTAL_FIELDS = ("vram_gb",)
_FLOW_ORDER = (
    "hardware_vendor_gather",
    "hardware_massed_inventory",
    "hardware_discovery",
    "hardware_catalog_space",
)
_GB = re.compile(r"(\d+)\s*GB\b", re.IGNORECASE)


def vendor_name(vendor_id: str) -> str:
    """The name a person reads. The wire id for MassedCompute stays ``massed``."""
    return VENDOR_NAMES.get(vendor_id, vendor_id)


def published_from_asset(asset) -> dict:
    """Measurements on one listing. An unset wrapper is not a published value."""
    facts: dict = {}
    captured = asset.captured
    if captured.HasField("power_w") and captured.power_w.value:
        facts["supply_w"] = int(captured.power_w.value)
    if captured.HasField("rack_u") and captured.rack_u.value:
        facts["rack_u"] = int(captured.rack_u.value)
    parsed = parse_envelope(" ".join(f"{spec.label} {spec.value}" for spec in captured.specs))
    for key in (*CHASSIS_FIELDS, *RENTAL_FIELDS):
        if key in parsed and key not in facts:
            facts[key] = parsed[key]
    if asset.HasField("accelerator"):
        for bank in asset.accelerator.memory:
            if bank.HasField("gibibytes") and bank.gibibytes.value:
                facts["vram_gb"] = int(bank.gibibytes.value)
                break
    return facts


def score_facts(published: dict, estimates: dict | None, *, rental: bool) -> tuple[dict, dict]:
    """Score applicable fields. Estimated values stay out of the published set."""
    published = published or {}
    estimates = dict(estimates or {})
    for key in list(estimates):
        if _present(published.get(key)):
            estimates.pop(key)
    applicable = RENTAL_FIELDS if rental else CHASSIS_FIELDS
    idle = CHASSIS_FIELDS if rental else RENTAL_FIELDS
    fields = {}
    for key in applicable:
        if _present(published.get(key)):
            fields[key] = {"status": "published", "value": published[key]}
        elif _present(estimates.get(key)):
            fields[key] = {"status": "estimated", "value": estimates[key]}
        else:
            fields[key] = {"status": "missing"}
    for key in idle:
        fields[key] = {"status": "not_applicable"}
    return fields, _quality(fields)


def physical_label(fields: dict, quality: dict) -> str:
    if quality["published_complete"]:
        return "published"
    if quality["complete"]:
        estimated = [key for key, row in fields.items() if row["status"] == "estimated"]
        return "estimated · " + ", ".join(estimated)
    missing = [key for key, row in fields.items() if row["status"] == "missing"]
    return "incomplete · missing " + ", ".join(missing)


def attach(line: dict, published: dict | None = None, estimates: dict | None = None) -> dict:
    """Add the formal name and the physical score onto a shelf listing."""
    envelope = line.get("envelope") if isinstance(line.get("envelope"), dict) else {}
    facts = dict(published or {})
    for key in (*CHASSIS_FIELDS, *RENTAL_FIELDS):
        if _present(envelope.get(key)) and not _present(facts.get(key)):
            facts[key] = envelope[key]
    kept = accept_estimates({"estimates": envelope.get("estimates")})
    if estimates:
        for key, value in estimates.items():
            if key not in kept and _present(value):
                kept[key] = value
    rental = line.get("vendor") == "massed" or line.get("kind") == "rental"
    fields, quality = score_facts(facts, kept, rental=rental)
    line["vendor_name"] = vendor_name(str(line.get("vendor") or ""))
    line["fields"] = fields
    line["physical"] = physical_label(fields, quality)
    line["complete"] = quality["complete"]
    line["published_complete"] = quality["published_complete"]
    line["offerable"] = bool(quality["complete"] and not line.get("hidden"))
    return line


def build_product(snapshot=None, stock=None, massed=None, discovery=None, previous=None) -> dict:
    """Union the shelf, the captured options, MassedCompute, and the crawl."""
    if snapshot is None:
        from signals_hardware.hwpb.signals.hardware.v1 import lattice_snapshot_pb2 as snap

        snapshot = snap.VendorSnapshot()
    held = stock or {}
    rows: dict[tuple[str, str], dict] = {}
    _add_catalog(rows)
    _add_snapshot(rows, snapshot)
    _add_known(rows)
    _add_liqid_card(rows)
    _add_massed(rows, massed)
    _add_discovery(rows, discovery, previous)
    _apply_stock(rows, held)
    from signals_hardware.catalog.inventory import role_assignments

    roles = role_assignments()
    lines = [_finish(row, snapshot.captured_at, held, roles) for row in rows.values()]
    lines.sort(key=lambda item: (item["vendor"], item["sku"].lower(), item["name"]))
    quality = _rollup(lines)
    return {
        "product": PRODUCT_ID,
        "captured_at": snapshot.captured_at,
        "rule": "An estimated value is not a published specification.",
        "vendors": [{"id": key, "name": VENDOR_NAMES[key]} for key in VENDOR_NAMES],
        "lines": lines,
        "quality": quality,
    }


def read_product(path: Path | None = None) -> dict | None:
    target = Path(path) if path is not None else PRODUCT_PATH
    if not target.exists():
        return None
    try:
        parsed = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return parsed if isinstance(parsed, dict) else None


def write_product(document: dict, path: Path | None = None) -> Path:
    target = Path(path) if path is not None else PRODUCT_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return target


def refresh(store=None, discovery=None, path: Path | None = None) -> dict:
    """Rebuild the product from the shelf and write it. No network calls."""
    from signals_hardware.catalog.compose import load_shelf

    held: dict = {}
    if store is not None:
        held = store.inventory_stock()
    else:
        try:
            from signals_hardware.store import open_store

            held = open_store().inventory_stock()
        except Exception:
            held = {}
    document = build_product(
        load_shelf(),
        held,
        _load_massed(),
        discovery,
        read_product(path),
    )
    write_product(document, path)
    return document


def view(snapshot, stock: dict | None = None) -> dict:
    """The product the inventory page reads. This does not write the file."""
    return build_product(snapshot, stock, _load_massed(), None, read_product())


def _add_catalog(rows: dict) -> None:
    from signals_hardware.catalog.power_envelope import catalog_envelopes
    from signals_hardware.catalog_space import captured_options

    envelopes = {row["sku"]: row for row in catalog_envelopes().get("options") or []}
    for option in captured_options():
        if option.vendor not in VENDOR_NAMES:
            continue
        row = _ensure(rows, option.vendor, option.sku, "catalog")
        row["workflows"].add("hardware_catalog_space")
        row["name"] = option.sku
        row["source"] = option.url or row["source"]
        row["known"] = option.note or row["known"]
        if option.power_published and option.power_w:
            row["published"]["supply_w"] = int(option.power_w)
        if option.rack_published and option.rack_u:
            row["published"]["rack_u"] = int(option.rack_u)
        extra = envelopes.get(option.sku) or {}
        _fill(row["published"], _envelope_facts(extra))


def _add_snapshot(rows: dict, snapshot) -> None:
    from signals_hardware.catalog.inventory import _known

    for asset in snapshot.assets:
        decoded = decode_entity(asset.entity)
        if parents(decoded):
            continue
        vendor = decoded.provenance.data_type
        sku = decoded.ontology.specific_type
        if vendor not in VENDOR_NAMES or not sku:
            continue
        row = _ensure(rows, vendor, sku, "gather")
        row["workflows"].add("hardware_vendor_gather")
        row["name"] = decoded.aliases.name or row["name"]
        row["source"] = decoded.provenance.source_id or row["source"]
        row["entity_id"] = decoded.entity_id or row["entity_id"]
        known = _known(asset)
        if known:
            row["known"] = known
        if vendor == "massed":
            row["rental"] = True
            row["origin"] = "massed"
            row["workflows"].add("hardware_massed_inventory")
        for key, value in published_from_asset(asset).items():
            if row["rental"] and key in CHASSIS_FIELDS:
                continue
            row["published"][key] = value


def _add_known(rows: dict) -> None:
    from signals_hardware.catalog.inventory import known_unassigned

    for extra in known_unassigned():
        if extra["vendor"] not in VENDOR_NAMES:
            continue
        row = _ensure(rows, extra["vendor"], extra["sku"], "known")
        row["name"] = extra.get("name") or row["name"]
        row["source"] = extra.get("source") or row["source"]
        row["known"] = extra.get("known") or row["known"]
        row["entity_id"] = extra.get("entity_id") or row["entity_id"]
        row["hidden"] = True


def _add_liqid_card(rows: dict) -> None:
    """The published 4-GPU UltraStack card. The unsized catalog row stays separate."""
    row = _ensure(rows, "liqid", "ultrastack-mi350p-4", "captured")
    row["name"] = "Liqid UltraStack MI350P, 4 GPUs"
    row["source"] = LIQID_URL
    row["known"] = f"{LIQID_4_GPU_U}U · {LIQID_4_GPU_W} W"
    row["workflows"].add("hardware_catalog_space")
    row["published"]["supply_w"] = LIQID_4_GPU_W
    row["published"]["rack_u"] = LIQID_4_GPU_U


def _add_massed(rows: dict, record: dict | None) -> None:
    from signals_hardware.catalog.massed_offers import OFFERS
    from signals_hardware.catalog.prices import money

    for offer in OFFERS:
        row = _ensure(rows, "massed", offer["sku"], "massed")
        row["rental"] = True
        row["name"] = offer["label"]
        row["source"] = MASSED_URL
        row["workflows"].add("hardware_massed_inventory")
        row["published"]["vram_gb"] = int(offer["vram_gb"])
        row["hourly_cents"] = int(offer["cents_per_hour"])
        row["known"] = f"{money(offer['cents_per_hour'])}/hour · {offer['vram_gb']} GB. Not installed in a rack."
    for item in _live_offers(record):
        sku = _offer_sku(item)
        if not sku:
            continue
        row = _ensure(rows, "massed", sku, "massed")
        row["rental"] = True
        row["source"] = MASSED_URL
        row["workflows"].add("hardware_massed_inventory")
        name = _offer_name(item)
        if name:
            row["name"] = name
        vram = _offer_vram(item)
        if vram and not _present(row["published"].get("vram_gb")):
            row["published"]["vram_gb"] = vram
        cents = _offer_cents(item)
        if cents:
            row["hourly_cents"] = cents
        bits = ["MassedCompute gpu_inventory_list. Not installed in a rack."]
        if row.get("hourly_cents"):
            bits.append(f"{money(row['hourly_cents'])}/hour")
        if _present(row["published"].get("vram_gb")):
            bits.append(f"{row['published']['vram_gb']} GB")
        row["known"] = " ".join(bits)


def _add_discovery(rows: dict, discovery, previous) -> None:
    if discovery is None:
        for line in (previous or {}).get("lines") or []:
            if line.get("origin") != "discovery":
                continue
            key = (line["vendor"], str(line["sku"]).lower())
            if key in rows:
                continue
            row = _ensure(rows, line["vendor"], line["sku"], "discovery")
            row["name"] = line.get("name") or row["name"]
            row["source"] = line.get("source") or row["source"]
            row["known"] = line.get("known") or row["known"]
            row["entity_id"] = line.get("entity_id") or row["entity_id"]
            row["hidden"] = True
            row["workflows"].add("hardware_discovery")
            _fill(row["published"], line.get("published") or {})
            _fill(row["estimates"], line.get("estimates") or {})
        return
    for line in discovery:
        vendor = str(line.get("vendor") or "")
        sku = str(line.get("sku") or "")
        if vendor not in VENDOR_NAMES or not sku:
            continue
        published, estimates = _split_envelope(line.get("envelope") or {})
        key = (vendor, sku.lower())
        if key in rows and rows[key]["origin"] != "discovery":
            _fill(rows[key]["published"], published)
            _fill(rows[key]["estimates"], estimates)
            rows[key]["workflows"].add("hardware_discovery")
            continue
        row = _ensure(rows, vendor, sku, "discovery")
        row["name"] = line.get("name") or row["name"]
        row["source"] = line.get("source") or row["source"]
        row["known"] = line.get("known") or "Discovered by the vendor crawl. Hidden until we choose to offer it."
        row["entity_id"] = line.get("entity_id") or row["entity_id"]
        row["hidden"] = True
        row["workflows"].add("hardware_discovery")
        _fill(row["published"], published)
        _fill(row["estimates"], estimates)


def _apply_stock(rows: dict, stock: dict) -> None:
    for row in rows.values():
        saved = _stock_row(row, stock)
        if not saved:
            continue
        published, estimates = _split_envelope(saved.get("envelope") or {})
        if row["rental"]:
            published = {key: value for key, value in published.items() if key in RENTAL_FIELDS}
            estimates = {}
        _fill(row["published"], published)
        _fill(row["estimates"], estimates)


def _finish(row: dict, verified: str, stock: dict, roles: set) -> dict:
    if row["rental"]:
        for key in CHASSIS_FIELDS:
            row["published"].pop(key, None)
        row["estimates"] = {key: value for key, value in row["estimates"].items() if key in RENTAL_FIELDS}
    else:
        row["estimates"] = {key: value for key, value in row["estimates"].items() if key in CHASSIS_FIELDS}
        row["estimates"] = accept_estimates({"estimates": row["estimates"]})
    for key in list(row["estimates"]):
        if _present(row["published"].get(key)):
            row["estimates"].pop(key, None)
    saved = _stock_row(row, stock)
    assigned = (row["vendor"], row["sku"]) in roles
    fields, quality = score_facts(row["published"], row["estimates"], rental=row["rental"])
    hidden = bool(row["hidden"])
    return {
        "entity_id": row["entity_id"],
        "vendor": row["vendor"],
        "vendor_name": vendor_name(row["vendor"]),
        "sku": row["sku"],
        "name": row["name"],
        "kind": "rental" if row["rental"] else "chassis",
        "origin": row["origin"],
        "source": row["source"],
        "known": row["known"],
        "available": True,
        "verified_at": verified,
        "on_hand": saved.get("on_hand"),
        "lead_time_days": saved.get("lead_time_days"),
        "assigned": assigned,
        "hidden": hidden,
        "workflow": ", ".join(flow for flow in _FLOW_ORDER if flow in row["workflows"]),
        "published": row["published"],
        "estimates": {key: value for key, value in row["estimates"].items() if key in (*CHASSIS_FIELDS, *RENTAL_FIELDS)},
        "fields": fields,
        "physical": physical_label(fields, quality),
        "complete": quality["complete"],
        "published_complete": quality["published_complete"],
        "offerable": bool(quality["complete"] and not hidden),
    }


def _ensure(rows: dict, vendor: str, sku: str, origin: str) -> dict:
    key = (vendor, sku.lower())
    row = rows.get(key)
    if row is None:
        row = {
            "vendor": vendor,
            "sku": sku,
            "name": sku,
            "entity_id": entity_id(vendor, sku),
            "source": "",
            "known": "",
            "origin": origin,
            "workflows": set(),
            "published": {},
            "estimates": {},
            "rental": vendor == "massed",
            "hidden": False,
            "hourly_cents": None,
        }
        rows[key] = row
    return row


def _fill(dst: dict, src: dict) -> None:
    for key, value in src.items():
        if _present(value) and not _present(dst.get(key)):
            dst[key] = value


def _envelope_facts(row: dict) -> dict:
    facts = {}
    if row.get("supply_w"):
        facts["supply_w"] = row["supply_w"]
    if row.get("bays"):
        facts["bays"] = row["bays"]
    if row.get("drives_tb"):
        facts["drives_tb"] = list(row["drives_tb"])
    cores = [item["cores"] for item in row.get("cpus") or [] if item.get("cores")]
    if cores:
        facts["cores"] = cores
    if row.get("rack_u"):
        facts["rack_u"] = row["rack_u"]
    return facts


def _split_envelope(envelope: dict) -> tuple[dict, dict]:
    if not isinstance(envelope, dict):
        return {}, {}
    published = {}
    for key in (*CHASSIS_FIELDS, *RENTAL_FIELDS):
        if _present(envelope.get(key)):
            published[key] = envelope[key]
    estimates = accept_estimates({"estimates": envelope.get("estimates")})
    for key in list(estimates):
        if key in published:
            estimates.pop(key)
    return published, estimates


def _stock_row(row: dict, stock: dict) -> dict:
    for ident in (row["entity_id"], f"signals-hardware:{row['vendor']}:{slug(row['sku'])}"):
        saved = stock.get(ident)
        if saved:
            return saved
    return {}


def _live_offers(record: dict | None) -> list:
    if not isinstance(record, dict) or str(record.get("status") or "") != "ok":
        return []
    offers = record.get("offers")
    return offers if isinstance(offers, list) else []


def _offer_sku(item: dict) -> str:
    instance = item.get("instance_type") if isinstance(item.get("instance_type"), dict) else {}
    return str(item.get("sku") or instance.get("name") or item.get("gpu") or "").strip()


def _offer_name(item: dict) -> str:
    instance = item.get("instance_type") if isinstance(item.get("instance_type"), dict) else {}
    return str(instance.get("description") or instance.get("name") or item.get("gpu") or item.get("name") or "").strip()


def _offer_vram(item: dict) -> int | None:
    for key in ("vram_gb", "vram", "gpu_memory_gb"):
        value = item.get(key)
        if isinstance(value, (int, float)) and int(value) > 0:
            return int(value)
    instance = item.get("instance_type") if isinstance(item.get("instance_type"), dict) else {}
    specs = instance.get("specs") if isinstance(instance.get("specs"), dict) else {}
    texts = [str(item.get("name") or ""), str(item.get("gpu") or ""), str(item.get("description") or "")]
    texts.extend(f"{key} {value}" for key, value in specs.items())
    match = _GB.search(" ".join(texts))
    if not match:
        return None
    return int(match.group(1))


def _offer_cents(item: dict) -> int | None:
    instance = item.get("instance_type") if isinstance(item.get("instance_type"), dict) else {}
    cents = instance.get("price_cents_per_hour", item.get("price_cents_per_hour", item.get("cents_per_hour")))
    try:
        hourly = int(cents)
    except (TypeError, ValueError):
        return None
    if hourly <= 0:
        return None
    return hourly


def _load_massed() -> dict | None:
    from signals_hardware.catalog.massed_inventory import SNAPSHOT

    if not SNAPSHOT.exists():
        return None
    try:
        parsed = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return parsed if isinstance(parsed, dict) else None


def _present(value) -> bool:
    if value is None or value == "" or value == [] or value == 0:
        return False
    return True


def _quality(fields: dict) -> dict:
    applicable = [row for row in fields.values() if row["status"] != "not_applicable"]
    missing = sum(row["status"] == "missing" for row in applicable)
    estimated = sum(row["status"] == "estimated" for row in applicable)
    published = sum(row["status"] == "published" for row in applicable)
    complete = bool(applicable) and missing == 0
    return {
        "applicable": len(applicable),
        "published": published,
        "estimated": estimated,
        "missing": missing,
        "complete": complete,
        "published_complete": complete and estimated == 0,
    }


def _rollup(lines: list[dict]) -> dict:
    return {
        "lines": len(lines),
        "complete": sum(1 for line in lines if line["complete"]),
        "published_complete": sum(1 for line in lines if line["published_complete"]),
        "incomplete": sum(1 for line in lines if not line["complete"]),
    }
