"""Vendor inventory the procurement view accepts.

Each top-level listing on the shelf is available. verified_at is the
workflow clock on the snapshot, not a clock read when the page renders.
on_hand and lead_time_days stay unset until a later count or quote fills them.
"""

from __future__ import annotations

from signals_hardware.catalog.cerebras import DATASHEET_URL, KNOWN
from signals_hardware.catalog.extensions import GALAXY_URL
from signals_hardware.catalog.formal_inventory import PRODUCT_ID, VENDOR_NAMES, attach, published_from_asset
from signals_hardware.catalog.lattice_bill import decode_entity, slug
from signals_hardware.catalog.prices import money
from signals_hardware.catalog.vendor_gather import COLFAX_PRODUCTS
from signals_hardware.hwpb.signals.hardware.v1 import lattice_snapshot_pb2 as snap


def accept(snapshot: snap.VendorSnapshot, stock: dict | None = None) -> dict:
    """Listings from the vendors, with any stored on-hand and lead time."""
    held = stock or {}
    roles = role_assignments()
    unoffered = {(item["vendor"], item["sku"]) for item in known_unassigned()}
    verified = snapshot.captured_at
    lines = []
    for asset in snapshot.assets:
        row = decode_entity(asset.entity)
        if _parents(row):
            continue
        vendor = row.provenance.data_type
        sku = row.ontology.specific_type
        # A hardware profile is a layout, not a company that sells a listing.
        if vendor not in VENDOR_NAMES or not sku:
            continue
        when = verified
        if not when and row.provenance.HasField("source_update_time"):
            when = row.provenance.source_update_time.ToJsonString()
        saved = held.get(row.entity_id) or {}
        lines.append(
            {
                "entity_id": row.entity_id,
                "vendor": vendor,
                "sku": sku,
                "name": row.aliases.name or sku,
                "available": True,
                "verified_at": when,
                "on_hand": saved.get("on_hand"),
                "lead_time_days": saved.get("lead_time_days"),
                "assigned": (vendor, sku) in roles,
                "hidden": (vendor, sku) in unoffered,
                "source": row.provenance.source_id,
                "known": _known(asset),
                "envelope": saved.get("envelope"),
            }
        )
        attach(lines[-1], published_from_asset(asset))
    present = {(line["vendor"], line["sku"]) for line in lines}
    for extra in known_unassigned():
        if (extra["vendor"], extra["sku"]) in present:
            continue
        lines.append({**extra, "available": True, "verified_at": verified, "on_hand": None, "lead_time_days": None})
        attach(lines[-1], {})
    lines.sort(key=lambda item: (item["vendor"], item["sku"], item["name"]))
    return {"verified_at": verified, "lines": lines}


def role_assignments() -> set[tuple[str, str]]:
    """Vendor and SKU pairs a hardware profile assigns to a role."""
    from signals_hardware.catalog.profiles import hardware_profiles

    found = set()
    for profile in hardware_profiles():
        for component in profile.components:
            for item in component.fulfillments:
                found.add((item.vendor, item.sku))
    return found


def known_unassigned() -> list[dict]:
    """Published hardware that no profile role assigns."""
    roles = role_assignments()
    rows = []
    for sku, url in COLFAX_PRODUCTS:
        if ("colfax", sku) in roles:
            continue
        rows.append(
            {
                "entity_id": f"signals-hardware:colfax:{slug(sku)}",
                "vendor": "colfax",
                "sku": sku,
                "name": sku,
                "assigned": False,
                "hidden": True,
                "source": url,
                "known": "Colfax lists this product. We do not offer it.",
            }
        )
    rows.append(
        {
            "entity_id": "signals-hardware:tenstorrent:galaxy-blackhole",
            "vendor": "tenstorrent",
            "sku": "galaxy-blackhole",
            "name": "Galaxy Blackhole",
            "assigned": False,
            "hidden": True,
            "source": GALAXY_URL,
            "known": "Published Galaxy page. The price stays off the bill. We do not offer it.",
        }
    )
    rows.append(
        {
            "entity_id": "signals-hardware:cerebras:cs-3",
            "vendor": "cerebras",
            "sku": "CS-3",
            "name": "CS-3",
            "assigned": False,
            "hidden": True,
            "source": DATASHEET_URL,
            "known": KNOWN,
        }
    )
    return rows


def _parents(row) -> list[str]:
    return [
        link.related_entity_id
        for link in row.relationships.relationships
        if link.relationship_type.WhichOneof("type") == "group_parent" and link.related_entity_id
    ]


def _envelope_text(envelope: dict | None) -> str:
    if not envelope:
        return ""
    parts = []
    if envelope.get("supply_w"):
        parts.append(f"{envelope['supply_w']} W")
    if envelope.get("cores"):
        parts.append("/".join(str(item) for item in envelope["cores"]) + " cores")
    if envelope.get("drives_tb"):
        parts.append("/".join(str(item) for item in envelope["drives_tb"]) + " TB")
    if envelope.get("bays"):
        parts.append(f"{envelope['bays']} bays")
    return ", ".join(parts)


def _vendor(row: dict) -> str:
    return str(row.get("vendor") or row.get("vendor_name") or "").lower()


_APP_ORDER = ("colfax", "icc", "liqid", "vast", "cerebras", "tenstorrent", "massed")


def _cpu_detail(row: dict) -> str:
    from html import escape

    from signals_hardware.catalog.cpu_spec import spec_line

    specs = row.get("cpu_specs")
    if not specs and isinstance(row.get("cpus"), list):
        specs = [item for item in row["cpus"] if isinstance(item, dict) and item.get("model")]
    if specs:
        lines = "<br>".join(escape(spec_line(item)) for item in specs)
        return f'<div class="text-sm text-kumo-subtle">{lines}</div>'
    cpus = _cpu_text(row.get("cpus"))
    if not cpus:
        return ""
    return f'<div class="text-sm text-kumo-subtle">{escape(cpus)}</div>'


def _attach_stored_cpus(lines: list[dict]) -> None:
    """Warehouse rows carry CPU names. The spec rows live in Postgres."""
    if any(isinstance(row.get("cpus"), list) for row in lines):
        return
    try:
        from signals_hardware.store import open_store

        store = open_store()
    except Exception:
        return
    for row in lines:
        vendor = str(row.get("vendor") or "")
        sku = str(row.get("sku") or "")
        specs = []
        for ident in (
            str(row.get("entity_id") or ""),
            f"signals-hardware:{vendor}:{sku}",
            f"signals-hardware:{vendor}:{sku.lower()}",
        ):
            if not ident:
                continue
            specs = store.cpus_for(ident)
            if specs:
                break
        if specs:
            row["cpu_specs"] = specs


def _chassis_detail(row: dict) -> str:
    from html import escape

    spec = row.get("chassis") if isinstance(row.get("chassis"), dict) else {}
    lines = [str(item) for item in (spec.get("lines") or []) if str(item).strip()]
    if not lines:
        return ""
    body = "<br>".join(escape(item) for item in lines)
    return f'<div class="text-sm text-kumo-subtle">{body}</div>'


def _attach_stored_chassis(lines: list[dict]) -> None:
    """Warehouse rows carry the short physical line. The sheet lives in Postgres."""
    if any(isinstance(row.get("cpus"), list) for row in lines):
        return
    try:
        from signals_hardware.store import open_store

        store = open_store()
    except Exception:
        return
    from signals_hardware.catalog.cpu_spec import server_ids

    for row in lines:
        if str(row.get("vendor") or "") != "colfax":
            continue
        spec = None
        for ident in server_ids(row):
            spec = store.chassis_for(ident)
            if spec:
                break
        if spec:
            row["chassis"] = spec


def _config_url(row: dict) -> str:
    """The Colfax configurator for this server. Other vendors stay unlabeled."""
    if str(row.get("vendor") or "").lower() != "colfax":
        return ""
    source = str(row.get("source") or "")
    if source.startswith("https://www.colfax-intl.com/") and ("/Servers/" in source or "/servers/" in source):
        return source
    sku = str(row.get("sku") or "").strip()
    if not sku:
        return ""
    return f"https://www.colfax-intl.com/Servers/{sku}"


def _lines(rows: list[dict]) -> str:
    from html import escape

    from signals_hardware.kumo import text

    if not rows:
        return text("None listed.", variant="secondary")
    body = []
    for row in sorted(rows, key=lambda item: str(item.get("sku") or "").lower()):
        detail = _cpu_detail(row)
        sku = escape(str(row.get("sku") or ""))
        url = _config_url(row)
        if url:
            sku = f'<a href="{escape(url)}" target="_blank" rel="noopener">{sku}</a>'
        body.append(
            "<tr>"
            f"<td class='mono'>{sku}</td>"
            f"<td>{escape(str(row.get('name') or ''))}{detail}</td>"
            f"<td>{escape(str(row.get('physical') or ''))}{_chassis_detail(row)}</td>"
            "</tr>"
        )
    return (
        "<table><thead><tr><th>SKU</th><th>Name</th><th>Physical</th></tr></thead>"
        f"<tbody>{''.join(body)}</tbody></table>"
    )


def _apps(lines: list[dict]) -> list[tuple[str, str, list[dict]]]:
    grouped: dict[str, list[dict]] = {}
    for row in lines:
        grouped.setdefault(_vendor(row), []).append(row)
    ordered = [key for key in _APP_ORDER if key in grouped]
    ordered.extend(key for key in grouped if key not in ordered)
    apps = []
    for key in ordered:
        rows = grouped[key]
        title = str(rows[0].get("vendor_name") or key)
        apps.append((key, title, rows))
    return apps


def page(payload: dict, notice: str = "") -> bytes:
    """One app row, one module. Colfax is the app that opens."""
    from signals_hardware.catalog.hardware_class import hardware_class
    from signals_hardware.kumo import text
    from signals_hardware.shell import app_page_body, document

    lines = list(payload.get("lines") or [])
    _attach_stored_cpus(lines)
    _attach_stored_chassis(lines)
    apps = []
    for key, title, rows in _apps(lines):
        spec = hardware_class(key)
        description = spec.label
        if key == "cerebras":
            from signals_hardware.catalog.cerebras import MODULE

            description = MODULE
        apps.append((key, title, len(rows), description, _lines(rows)))
    body = app_page_body(
        kicker="Inventory",
        summary="An inferred value is not an installed part. An estimate is not a published specification.",
        apps=apps,
        notice=notice,
        banner=text(PRODUCT_ID, variant="mono"),
    )
    return document(title="Inventory", active="inventory", body=body).encode()


def _cpu_text(cpus) -> str:
    if isinstance(cpus, str):
        return cpus
    names = []
    for item in cpus or []:
        if isinstance(item, dict) and item.get("name"):
            names.append(str(item["name"]))
        elif isinstance(item, str):
            names.append(item)
    return "; ".join(names)


def _known(asset) -> str:
    parts = []
    captured = asset.captured
    if captured.HasField("rack_u") and captured.rack_u.value:
        parts.append(f"{captured.rack_u.value}U")
    if captured.HasField("power_w") and captured.power_w.value:
        parts.append(f"{captured.power_w.value} W")
    if captured.HasField("price_cents") and captured.price_cents.value and captured.price_meter != "hour":
        parts.append(money(captured.price_cents.value))
    elif captured.price_meter == "hour" and captured.HasField("price_cents") and captured.price_cents.value:
        parts.append(f"{money(captured.price_cents.value)}/hour")
    return " · ".join(parts)
