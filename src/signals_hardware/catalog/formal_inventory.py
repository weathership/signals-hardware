"""Formal hardware inventory.

``signals_dataproducts.hardware_inventory`` is the core data product. Vendor
gather, the MassedCompute hourly read, the Cloudflare crawl, and the catalog
check all refresh it. A physical field is published, inferred, estimated,
missing, or not_applicable. A named motherboard, processor class, or drive
class fills the allowable values it entails. Those stay inferred. An
estimate stays an estimate. Neither is stored as a published specification.

MassedCompute is an API inventory, not a crawl seed. A rental has no chassis,
so supply, bays, drives, rack height, and CPU parts are not_applicable. The
physical fact that API publishes for a card is the GPU memory. A chassis
still needs supply watts, cores, bays, drive sizes, and rack height. The
cores field is the count. Each system also keeps the CPU parts its spec names.
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from signals_hardware.catalog.lattice_bill import MASSED_URL, decode_entity, entity_id, slug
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
    "vast": "VAST",
    "rsl": "Rolling Stock",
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
_PROCESSOR = re.compile(r"\b(Xeon|EPYC|Threadripper|Ryzen)\b", re.IGNORECASE)
_CPU_HIT = re.compile(
    r"((?:\d+\s*x\s+)?(?:(?:Intel|AMD)\s+)?(?:Xeon|EPYC|Threadripper|Ryzen)"
    r"(?:\s+\S+){0,10}?\d+\s*C/\d+\s*T(?:\s+\S+){0,8})",
    re.IGNORECASE,
)
_LEADING_COUNT = re.compile(r"(\d+)\s*x\b", re.IGNORECASE)


def cpu_part(name: str) -> dict | None:
    """One published processor. A bare core count is not a part."""
    text = " ".join((name or "").split()).strip(" ,.;")
    if not text or not _PROCESSOR.search(text):
        return None
    part: dict = {"name": text, "status": "published"}
    count = _LEADING_COUNT.match(text)
    if count:
        part["quantity"] = int(count.group(1))
    from signals_hardware.catalog.cpu_spec import parse_cpu

    full = parse_cpu(text)
    if full:
        part.update(full)
        if count:
            part["quantity"] = int(count.group(1))
        return part
    from signals_hardware.catalog.vendor_gather import _spec_pairs

    specs = {row["label"]: row["value"] for row in _spec_pairs(text)}
    for key in ("cores", "threads", "tdp_w"):
        if str(specs.get(key) or "").isdigit():
            part[key] = int(specs[key])
    if specs.get("architecture"):
        part["architecture"] = specs["architecture"]
    elif re.search(r"\bEPYC\b", text, re.IGNORECASE):
        part["architecture"] = "EPYC"
    elif re.search(r"\bXeon\b", text, re.IGNORECASE):
        part["architecture"] = "Xeon"
    return part


def cpu_phrases(text: str) -> list[str]:
    """Processor names printed with a core/thread count. Series lines stay on the spec."""
    found = []
    seen = set()
    for match in _CPU_HIT.finditer(text or ""):
        part = cpu_part(match.group(1))
        if not part:
            continue
        key = part["name"].casefold()
        if key in seen:
            continue
        seen.add(key)
        found.append(part["name"])
    return found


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


def score_facts(
    published: dict,
    estimates: dict | None,
    *,
    rental: bool,
    inferred: dict | None = None,
    applicable: tuple[str, ...] | None = None,
) -> tuple[dict, dict]:
    """Score one class. Inferred and estimated values stay unpublished."""
    published = published or {}
    estimates = dict(estimates or {})
    inferred = dict(inferred or {})
    for bucket in (estimates, inferred):
        for key in list(bucket):
            if _present(published.get(key)):
                bucket.pop(key)
    for key in list(estimates):
        if _present(inferred.get(key)):
            estimates.pop(key)
    from signals_hardware.catalog.hardware_class import RENTAL, SERVER

    if applicable is None:
        applicable = RENTAL.fields if rental else SERVER.fields
    idle = tuple(
        key
        for key in (
            *CHASSIS_FIELDS,
            *RENTAL_FIELDS,
            "gpu_count",
            "system_count",
            "capacity_pb",
            "dram_gb",
            "wafer_count",
            "sram_gb",
        )
        if key not in applicable
    )
    fields = {}
    for key in applicable:
        if _present(published.get(key)):
            fields[key] = {"status": "published", "value": published[key]}
        elif _present(inferred.get(key)):
            fields[key] = {"status": "inferred", "value": inferred[key]}
        elif _present(estimates.get(key)):
            fields[key] = {"status": "estimated", "value": estimates[key]}
        else:
            fields[key] = {"status": "missing"}
    for key in idle:
        fields[key] = {"status": "not_applicable"}
    return fields, _quality(fields)


def physical_label(fields: dict, quality: dict) -> str:
    """The cores summary. Named CPU parts are recorded beside it."""
    scored = (
        *CHASSIS_FIELDS,
        *RENTAL_FIELDS,
        "gpu_count",
        "system_count",
        "capacity_pb",
        "dram_gb",
        "wafer_count",
        "sram_gb",
    )
    fields = {key: row for key, row in fields.items() if key in scored}
    if quality["published_complete"]:
        return "published"
    inferred = [key for key, row in fields.items() if row["status"] == "inferred"]
    estimated = [key for key, row in fields.items() if row["status"] == "estimated"]
    missing = [key for key, row in fields.items() if row["status"] == "missing"]
    parts = []
    if inferred:
        parts.append("inferred · " + ", ".join(inferred))
    if estimated:
        parts.append("estimated · " + ", ".join(estimated))
    if missing:
        parts.append("missing " + ", ".join(missing))
    if missing and not inferred and not estimated:
        return "incomplete · missing " + ", ".join(missing)
    return " · ".join(parts)


def chassis_line(fields: dict, *, bay_line: str = "", supply_line: str = "") -> str:
    """Height, bays, and supply with the numbers we hold. A missing supply stays named.

    A tech-spec sheet can name the bay split and the redundant bank beside those numbers.
    """

    def bit(key: str, render, missing: str) -> str:
        row = fields.get(key) or {}
        status = row.get("status")
        value = row.get("value")
        if status in {"published", "inferred"} and value not in (None, "", []):
            return render(value)
        if status == "estimated" and value not in (None, "", []):
            return "estimated " + render(value)
        return missing

    supply = bit("supply_w", lambda value: f"{int(value)} W", "supply not published")
    if supply_line and not supply.endswith("not published") and not supply.startswith("estimated"):
        supply = f"{supply} · {supply_line}"
    return " · ".join(
        [
            bit("rack_u", lambda value: f"{int(value)}U", "height not published"),
            bay_line or bit("bays", lambda value: f"{int(value)} bays", "bays not published"),
            supply,
        ]
    )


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
    _add_spec_cpus(rows)
    _add_configured_cpus(rows)
    _add_snapshot(rows, snapshot)
    _add_snapshot_cpus(rows, snapshot)
    _add_known(rows)
    _add_liqid_card(rows)
    _add_massed(rows, massed)
    _add_discovery(rows, discovery, previous)
    _restore_cpus(rows, previous)
    _apply_stock(rows, held)
    from signals_hardware.catalog.inventory import role_assignments

    roles = role_assignments()
    from signals_hardware.catalog.liqid import is_listing

    lines = [
        _finish(row, snapshot.captured_at, held, roles)
        for row in rows.values()
        if row["vendor"] != "liqid" or is_listing(row["sku"])
    ]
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
    opened = store
    if opened is not None:
        held = opened.inventory_stock()
    else:
        try:
            from signals_hardware.store import open_store

            opened = open_store()
            held = opened.inventory_stock()
        except Exception:
            opened = None
            held = {}
    document = build_product(
        load_shelf(),
        held,
        _load_massed(),
        discovery,
        read_product(path),
    )
    if opened is not None:
        from signals_hardware.catalog.cpu_spec import land_cpus

        try:
            document["cpus"] = land_cpus(opened, document["lines"])
        except Exception as exc:
            document["cpus"] = {"status": "unavailable", "reason": type(exc).__name__}
        try:
            from signals_hardware.catalog.chassis_spec import apply_stored

            document["chassis"] = apply_stored(opened, document["lines"])
        except Exception as exc:
            document["chassis"] = {"status": "unavailable", "reason": type(exc).__name__}
    write_product(document, path)
    from signals_hardware.catalog.inventory_warehouse import capture_rows, epoch_hour, land

    when = datetime.now(timezone.utc)
    document["warehouse"] = _land(capture_rows(document, epoch_hour=epoch_hour(when), ts_ns=int(when.timestamp() * 1_000_000_000)))
    return document


def _land(rows: list[dict]) -> dict:
    """Best-effort insert into Kudu. A missing table does not discard the product."""
    url = (os.environ.get("HARDWARE_DATABASE_URL") or "").strip()
    if not url or not rows:
        return {"status": "skipped", "rows": 0}
    try:
        import psycopg

        from signals_hardware.catalog.inventory_warehouse import land

        with psycopg.connect(url) as conn:
            written = land(conn, rows)
            conn.commit()
    except Exception as exc:
        return {"status": "unavailable", "reason": exc.__class__.__name__, "rows": 0}
    return {"status": "ok", "rows": written}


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
        if _parent_ids(decoded):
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
    _add_class_lines(rows)


def _add_class_lines(rows: dict) -> None:
    """Published facts for the classes that are not server chassis."""
    from signals_hardware.catalog.extensions import GALAXY_DRAM_GB, GALAXY_MAX_KW, GALAXY_U
    from signals_hardware.catalog.storage import VAST_CERES_MAX_KW, VAST_CERES_U, VAST_SOURCE

    vast = _ensure(rows, "vast", "ceres-v2", "captured")
    vast["name"] = "VAST Ceres V2 DBox"
    vast["source"] = VAST_SOURCE
    vast["known"] = "One enclosure, DF-3015V2 or DF-3060V2. The store fits at petabytes."
    vast["published"]["rack_u"] = VAST_CERES_U
    vast["published"]["supply_w"] = int(VAST_CERES_MAX_KW * 1000)
    vast["inferred"]["capacity_pb"] = [1, 2]
    galaxy = rows.get(("tenstorrent", "galaxy-blackhole"))
    if galaxy is not None:
        galaxy["published"]["rack_u"] = GALAXY_U
        galaxy["published"]["supply_w"] = int(GALAXY_MAX_KW * 1000)
        galaxy["published"]["dram_gb"] = GALAXY_DRAM_GB
    from signals_hardware.catalog.cerebras import DATASHEET_URL, KNOWN, PUBLISHED

    cerebras = rows.get(("cerebras", "cs-3"))
    if cerebras is not None:
        cerebras["name"] = "CS-3"
        cerebras["source"] = DATASHEET_URL
        cerebras["known"] = KNOWN
        cerebras["published"].update(PUBLISHED)


def _add_liqid_card(rows: dict) -> None:
    """UltraStack sizes and the CXL memory parts. None of these is a server."""
    from signals_hardware.catalog.liqid import CONFIGS, apply_config, apply_memory, memory_skus, sku_for

    for spec in CONFIGS:
        row = _ensure(rows, "liqid", sku_for(spec["gpus"]), "captured")
        row["workflows"].add("hardware_catalog_space")
        apply_config(row)
    for sku in memory_skus():
        row = _ensure(rows, "liqid", sku, "captured")
        row["workflows"].add("hardware_catalog_space")
        apply_memory(row)


def _add_massed(rows: dict, record: dict | None) -> None:
    from signals_hardware.catalog.massed_offers import OFFERS
    from signals_hardware.catalog.prices import money

    for offer in OFFERS:
        row = _ensure(rows, "massed", offer["sku"], "massed")
        row["rental"] = True
        row["name"] = offer["label"]
        row["source"] = MASSED_URL
        row["workflows"].add("hardware_massed_inventory")
        if offer.get("vram_gb") is not None:
            row["published"]["vram_gb"] = int(offer["vram_gb"])
        row["hourly_cents"] = int(offer["cents_per_hour"])
        vram = f" · {offer['vram_gb']} GB" if offer.get("vram_gb") is not None else ""
        row["known"] = f"{money(offer['cents_per_hour'])}/hour{vram}. Not installed in a rack."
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
            if not _keep_discovery(str(line.get("vendor") or ""), str(line.get("sku") or ""), str(line.get("name") or "")):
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
            for part in line.get("cpus") or []:
                if isinstance(part, dict):
                    _add_cpu(row, part)
        return
    for line in discovery:
        vendor = str(line.get("vendor") or "")
        sku = str(line.get("sku") or "")
        if vendor not in VENDOR_NAMES or not sku or not _keep_discovery(vendor, sku, str(line.get("name") or "")):
            continue
        published, estimates = _split_envelope(line.get("envelope") or {})
        named = _cpus_from_envelope(line.get("envelope") or {})
        key = (vendor, sku.lower())
        if key in rows and rows[key]["origin"] != "discovery":
            _fill(rows[key]["published"], published)
            _fill(rows[key]["estimates"], estimates)
            for part in named:
                _add_cpu(rows[key], part)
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
        for part in named:
            _add_cpu(row, part)


def _apply_stock(rows: dict, stock: dict) -> None:
    for row in rows.values():
        saved = _stock_row(row, stock)
        if not saved:
            continue
        published, estimates = _split_envelope(saved.get("envelope") or {})
        if row["rental"]:
            published = {key: value for key, value in published.items() if key in RENTAL_FIELDS}
            estimates = {}
        else:
            for part in _cpus_from_envelope(saved.get("envelope") or {}):
                _add_cpu(row, part)
        _fill(row["published"], published)
        _fill(row["estimates"], estimates)


def _keep_discovery(vendor: str, sku: str, name: str = "") -> bool:
    from signals_hardware.catalog.hardware_class import cerebras_system
    from signals_hardware.catalog.icc import is_server

    if vendor == "cerebras":
        return cerebras_system(sku)
    if vendor == "tenstorrent":
        return sku.casefold() == "galaxy-blackhole"
    if vendor == "rsl":
        return sku.casefold() in {"hosted", "onsite"}
    if vendor == "icc":
        return is_server(sku, name)
    if vendor == "liqid":
        from signals_hardware.catalog.liqid import is_listing

        return is_listing(sku)
    return True


def _implication(row: dict) -> dict:
    from signals_hardware.catalog.implication import imply

    text = " ".join(str(row.get(key) or "") for key in ("name", "sku", "known"))
    return imply(text)


def _finish(row: dict, verified: str, stock: dict, roles: set) -> dict:
    from signals_hardware.catalog.hardware_class import SERVER, hardware_class

    spec = hardware_class(row["vendor"], row["sku"])
    implied = _implication(row) if spec.id == "server" else {"fields": {}, "drive_class": "", "basis": []}
    row["basis"] = implied["basis"]
    row["drive_class"] = implied["drive_class"]
    if spec.id != "server":
        for key in CHASSIS_FIELDS:
            if key not in spec.fields:
                row["published"].pop(key, None)
        row["estimates"] = {key: value for key, value in row["estimates"].items() if key in spec.fields}
        row["inferred"] = {key: value for key, value in row["inferred"].items() if key in spec.fields}
        if spec.id == "rental":
            row["cpus"] = []
        if row["vendor"] == "liqid":
            from signals_hardware.catalog.liqid import apply_config, apply_memory

            apply_config(row)
            apply_memory(row)
    else:
        row["estimates"] = {key: value for key, value in row["estimates"].items() if key in CHASSIS_FIELDS}
        row["estimates"] = accept_estimates({"estimates": row["estimates"]})
        for key, value in implied["fields"].items():
            if not _present(row["published"].get(key)):
                row["inferred"][key] = value
        if row["vendor"] == "icc":
            from signals_hardware.catalog.icc import apply_server

            apply_server(row)
        elif row["vendor"] == "colfax":
            _apply_profile_chassis(row)
    for key in list(row["estimates"]):
        if _present(row["published"].get(key)):
            row["estimates"].pop(key, None)
    saved = _stock_row(row, stock)
    assigned = (row["vendor"], row["sku"]) in roles
    fields, quality = score_facts(
        row["published"],
        row["estimates"],
        rental=spec.id == "rental",
        inferred=row["inferred"],
        applicable=spec.fields,
    )
    cpus = sorted(row.get("cpus") or [], key=lambda item: item.get("name") or "")
    if spec.id != "server":
        fields["cpus"] = {"status": "not_applicable"}
        cpus = []
    elif cpus:
        fields["cpus"] = {"status": "published", "value": cpus}
    else:
        fields["cpus"] = {"status": "missing"}
    hidden = bool(row["hidden"])
    custom = None
    if spec.id == "disaggregated-inference":
        from signals_hardware.catalog.cerebras import physical_line

        custom = physical_line(row["published"])
    elif row["vendor"] == "liqid":
        from signals_hardware.catalog.liqid import physical_line

        custom = physical_line(row["sku"])
    elif row["vendor"] == "icc":
        from signals_hardware.catalog.icc import physical_line

        custom = physical_line(fields)
    elif spec.id == "server":
        custom = chassis_line(fields)
    if custom:
        physical = custom
    else:
        physical = physical_label(fields, quality)
        if spec.id != "server":
            if physical.startswith("incomplete · "):
                physical = physical.removeprefix("incomplete · ")
            physical = f"{spec.label} · {physical}"
    return {
        "entity_id": row["entity_id"],
        "vendor": row["vendor"],
        "vendor_name": vendor_name(row["vendor"]),
        "sku": row["sku"],
        "name": row["name"],
        "kind": spec.id,
        "hardware_class": spec.owl,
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
        "cpus": cpus,
        "estimates": {key: value for key, value in row["estimates"].items() if key in (*CHASSIS_FIELDS, *RENTAL_FIELDS)},
        "inferred": {key: value for key, value in row["inferred"].items() if key in CHASSIS_FIELDS},
        "basis": list(row.get("basis") or []),
        "drive_class": row.get("drive_class") or "",
        "fields": fields,
        "physical": physical,
        "complete": quality["complete"],
        "published_complete": quality["published_complete"],
        "offerable": bool(quality["complete"] and not hidden),
    }


def _add_spec_cpus(rows: dict) -> None:
    """The processor line on a captured system spec, plus its published core menu."""
    from signals_hardware.catalog.profiles import hardware_profiles

    for profile in hardware_profiles():
        for component in profile.components:
            for item in component.fulfillments:
                if item.vendor not in VENDOR_NAMES:
                    continue
                parts = []
                menu: list[int] = []
                for spec in item.specs:
                    if spec.label == "cpu" and spec.value:
                        part = cpu_part(spec.value)
                        if part:
                            parts.append(part)
                    elif spec.label == "cpu_cores" and spec.value:
                        menu.extend(_menu_cores(spec.value))
                if not parts and not menu:
                    continue
                row = _ensure(rows, item.vendor, item.sku, "spec")
                row["workflows"].add("hardware_catalog_space")
                if item.source and not row["source"]:
                    row["source"] = item.source
                for part in parts:
                    _add_cpu(row, part)
                    if part.get("cores"):
                        _note_cores(row, [part["cores"]])
                _note_cores(row, menu)


def _add_configured_cpus(rows: dict) -> None:
    """Processors selected on a configured chassis. The series line stays too."""
    from signals_hardware.catalog.deployment import hardware_document

    for host in hardware_document().get("hosts") or []:
        sku = str(host.get("sku") or "")
        if not sku:
            continue
        parts = []
        for item in host.get("parts") or []:
            if item.get("kind") != "cpu":
                continue
            part = cpu_part(str(item.get("name") or ""))
            if part:
                parts.append(part)
        if not parts and not host.get("power_w") and not host.get("rack_u"):
            continue
        row = _ensure(rows, "colfax", sku, "configured")
        row["workflows"].add("hardware_catalog_space")
        if host.get("power_w") and not _present(row["published"].get("supply_w")):
            row["published"]["supply_w"] = int(host["power_w"])
        if host.get("rack_u") and not _present(row["published"].get("rack_u")):
            row["published"]["rack_u"] = int(host["rack_u"])
        for part in parts:
            _add_cpu(row, part)
            if part.get("cores"):
                _note_cores(row, [part["cores"]])


def _add_snapshot_cpus(rows: dict, snapshot) -> None:
    """Configurator choices and other processor children belong to the system."""
    by_id = {}
    parent_of: dict[str, str] = {}
    for asset in snapshot.assets:
        decoded = decode_entity(asset.entity)
        by_id[decoded.entity_id] = (asset, decoded)
        for parent in _parent_ids(decoded):
            parent_of.setdefault(decoded.entity_id, parent)

    def top(ident: str) -> str:
        seen = set()
        while ident in parent_of and ident not in seen:
            seen.add(ident)
            ident = parent_of[ident]
        return ident

    for ident, (asset, decoded) in by_id.items():
        part = cpu_part(decoded.aliases.name)
        if part is None:
            continue
        specs = {spec.label: spec.value for spec in asset.captured.specs}
        for key in ("cores", "threads", "tdp_w"):
            if str(specs.get(key) or "").isdigit():
                part[key] = int(specs[key])
        if specs.get("architecture"):
            part["architecture"] = specs["architecture"]
        if asset.captured.HasField("quantity") and asset.captured.quantity.value:
            part["quantity"] = int(asset.captured.quantity.value)
        ancestor = by_id.get(top(ident))
        if ancestor is None:
            continue
        vendor = ancestor[1].provenance.data_type
        sku = ancestor[1].ontology.specific_type
        if vendor not in VENDOR_NAMES or not sku or top(ident) == ident:
            continue
        row = _ensure(rows, vendor, sku, "gather")
        row["workflows"].add("hardware_vendor_gather")
        _add_cpu(row, part)
        if part.get("cores"):
            _note_cores(row, [part["cores"]])


def _apply_profile_chassis(row: dict) -> None:
    """A captured Colfax spec publishes one height and one redundant supply."""
    from signals_hardware.catalog.icc import spec_facts
    from signals_hardware.catalog.profiles import hardware_profiles

    wanted = str(row.get("sku") or "").casefold()
    specs: dict[str, str] = {}
    for profile in hardware_profiles():
        for component in profile.components:
            for item in component.fulfillments:
                if item.vendor == "colfax" and item.sku.casefold() == wanted:
                    specs = {spec.label: spec.value for spec in item.specs}
    facts = spec_facts(specs)
    for key, value in facts.items():
        if not value or row["published"].get(key):
            continue
        row["published"][key] = value
        row["inferred"].pop(key, None)
        row["estimates"].pop(key, None)


def _restore_cpus(rows: dict, previous: dict | None) -> None:
    """CPU options already captured on a server stay with that server."""
    for line in (previous or {}).get("lines") or []:
        vendor = str(line.get("vendor") or "")
        sku = str(line.get("sku") or "")
        row = rows.get((vendor, sku.lower()))
        if row is None:
            continue
        for item in line.get("cpus") or []:
            raw = item.get("name") if isinstance(item, dict) else item
            part = cpu_part(str(raw or ""))
            if not part:
                continue
            if isinstance(item, dict) and item.get("quantity") and "quantity" not in part:
                part["quantity"] = item["quantity"]
            _add_cpu(row, part)


def _add_cpu(row: dict, part: dict) -> None:
    if not part or not part.get("name") or part.get("status") != "published":
        return
    kept = {key: value for key, value in part.items() if value not in (None, "")}
    name = str(kept.get("name") or "")
    if not _PROCESSOR.search(name):
        return
    current = {item["name"].casefold(): item for item in row["cpus"]}
    prior = current.get(name.casefold())
    if prior is None:
        row["cpus"].append(kept)
    else:
        for key, value in kept.items():
            if key not in prior:
                prior[key] = value
    if isinstance(kept.get("cores"), int):
        _note_cores(row, [kept["cores"]])


def _cpus_from_envelope(envelope: dict) -> list[dict]:
    """Named processors on a crawled page. An estimate cannot name a CPU."""
    if not isinstance(envelope, dict):
        return []
    found = []
    for item in envelope.get("cpus") or []:
        if isinstance(item, str):
            part = cpu_part(item)
        elif isinstance(item, dict):
            part = cpu_part(str(item.get("name") or ""))
        else:
            part = None
        if part:
            found.append(part)
    for phrase in cpu_phrases(" ".join(str(envelope.get(key) or "") for key in ("text", "markdown"))):
        part = cpu_part(phrase)
        if part:
            found.append(part)
    return found


def _note_cores(row: dict, values: list[int]) -> None:
    numbers = sorted({int(value) for value in values if isinstance(value, int) and value > 0})
    if not numbers:
        return
    current = [int(item) for item in row["published"].get("cores") or [] if isinstance(item, int)]
    row["published"]["cores"] = sorted(set(current) | set(numbers))


def _parent_ids(row) -> list[str]:
    return [
        link.related_entity_id
        for link in row.relationships.relationships
        if link.relationship_type.WhichOneof("type") == "group_parent" and link.related_entity_id
    ]


def _menu_cores(text: str) -> list[int]:
    tail = text.split(":", 1)[-1]
    return [int(item) for item in re.findall(r"\d+", tail)]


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
            "inferred": {},
            "cpus": [],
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
    for key in (*CHASSIS_FIELDS, *RENTAL_FIELDS, "wafer_count", "sram_gb"):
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
    inferred = sum(row["status"] == "inferred" for row in applicable)
    published = sum(row["status"] == "published" for row in applicable)
    complete = bool(applicable) and missing == 0
    return {
        "applicable": len(applicable),
        "published": published,
        "inferred": inferred,
        "estimated": estimated,
        "missing": missing,
        "complete": complete,
        "published_complete": complete and estimated == 0 and inferred == 0,
    }


def _rollup(lines: list[dict]) -> dict:
    return {
        "lines": len(lines),
        "complete": sum(1 for line in lines if line["complete"]),
        "published_complete": sum(1 for line in lines if line["published_complete"]),
        "incomplete": sum(1 for line in lines if not line["complete"]),
    }
