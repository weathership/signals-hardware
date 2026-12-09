"""Vendor inventory the procurement view accepts.

Each top-level listing on the shelf is available. verified_at is the
workflow clock on the snapshot, not a clock read when the page renders.
on_hand and lead_time_days stay unset until a later count or quote fills them.
"""

from __future__ import annotations

from signals_hardware.catalog.extensions import CEREBRAS_URL, GALAXY_URL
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
            "source": CEREBRAS_URL,
            "known": "Named on the disaggregated-inference page. The device count is not published. We do not offer it.",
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


def page(payload: dict, notice: str = "") -> bytes:
    """High-level inventory. On hand and lead time render blank while unset."""
    from html import escape

    from signals_hardware.shell import document

    lines = sorted(
        payload.get("lines") or [],
        key=lambda row: (
            0 if "inferred ·" in str(row.get("physical") or "") else 1 if str(row.get("physical") or "") in {"published"} or str(row.get("physical") or "").startswith("estimated") else 2,
            row.get("vendor_name") or row.get("vendor") or "",
            str(row.get("sku") or "").lower(),
        ),
    )
    vendors: dict[str, int] = {}
    body = []
    for row in lines:
        vendors[row.get("vendor_name") or row["vendor"]] = vendors.get(row.get("vendor_name") or row["vendor"], 0) + 1
        on_hand = "" if row["on_hand"] is None else str(row["on_hand"])
        lead = "" if row["lead_time_days"] is None else str(row["lead_time_days"])
        assigned = "yes" if row["assigned"] else "no"
        hidden = "yes" if row.get("hidden") else "no"
        envelope = _envelope_text(row.get("envelope"))
        physical = row.get("physical") or ""
        cpu_text = _cpu_text(row.get("cpus"))
        body.append(
            "<tr>"
            f"<td>{escape(row.get('kind') or '')}</td>"
            f"<td>{escape(row.get('vendor_name') or row['vendor'])}</td>"
            f"<td class='mono'>{escape(row['sku'])}</td>"
            f"<td>{escape(row['name'])}</td>"
            f"<td>{escape(row['known'])}</td>"
            f"<td>{'yes' if row['available'] else 'no'}</td>"
            f"<td class='mono'>{escape(row['verified_at'])}</td>"
            f"<td class='mono'>{escape(on_hand)}</td>"
            f"<td class='mono'>{escape(lead)}</td>"
            f"<td>{assigned}</td>"
            f"<td>{hidden}</td>"
            f"<td class='mono'>{escape(envelope)}</td>"
            f"<td>{escape(physical)}</td>"
            f"<td>{escape(cpu_text)}</td>"
            "</tr>"
        )
    rail_items = "".join(
        "<li class='cog-rail-item'>"
        f"<div class='cog-rail-title'>{escape(vendor)}</div>"
        f"<div class='cog-rail-meta'><span>{count}</span></div>"
        "</li>"
        for vendor, count in sorted(vendors.items())
    ) or "<div class='cog-rail-empty'>No vendor listings yet.</div>"
    unassigned = sum(1 for row in lines if not row["assigned"])
    concealed = sum(1 for row in lines if row.get("hidden"))
    incomplete = sum(1 for row in lines if "missing " in str(row.get("physical") or ""))
    inferred = sum(1 for row in lines if "inferred ·" in str(row.get("physical") or ""))
    listed = "".join(body) or "<tr><td colspan='14'>No vendor listings yet.</td></tr>"
    note = f"<div class='cog-error'>{escape(notice)}</div>" if notice else ""
    verified = escape(payload.get("verified_at") or "")
    inner = f"""
<div class="cog-page" id="cog-page">
  <aside class="cog-rail" aria-label="Vendors">
    <div class="cog-rail-head"><span class="cog-kicker">{len(vendors)} VENDORS</span></div>
    <ul class="cog-rail-list">{rail_items}</ul>
    <div class="cog-rail-foot mono">available from the vendor list</div>
  </aside>
  <section class="cog-main">
    {note}
    <div class="cog-stats" aria-label="Inventory totals">
      <div class="landing-stat"><div class="landing-stat-label">Listings</div><div class="landing-stat-value">{len(lines)}</div></div>
      <div class="landing-stat"><div class="landing-stat-label">Vendors</div><div class="landing-stat-value">{len(vendors)}</div></div>
      <div class="landing-stat"><div class="landing-stat-label">On hand</div><div class="landing-stat-value">—</div></div>
      <div class="landing-stat"><div class="landing-stat-label">Lead time</div><div class="landing-stat-value">—</div></div>
      <div class="landing-stat"><div class="landing-stat-label">Not assigned</div><div class="landing-stat-value">{unassigned}</div></div>
      <div class="landing-stat"><div class="landing-stat-label">Hidden</div><div class="landing-stat-value">{concealed}</div></div>
      <div class="landing-stat"><div class="landing-stat-label">Inferred</div><div class="landing-stat-value">{inferred}</div></div>
      <div class="landing-stat"><div class="landing-stat-label">Still missing</div><div class="landing-stat-value">{incomplete}</div></div>
    </div>
    <div class="cog-panel">
      <div class="cog-panel-head">
        <h2>Inventory</h2>
        <span class="muted mono">{escape(PRODUCT_ID)} {verified}</span>
      </div>
      <p class="muted">The current projection of hardware_inventory. A row is a discovered listing, plus the allowable values its motherboard, processor class, or drive class implies. An inferred value is not an installed part. An estimate is not a published specification. On hand and lead time stay empty until a count or a quoted lead time exists.</p>
      <table>
        <thead><tr><th>Class</th><th>Vendor</th><th>SKU</th><th>Name</th><th>Known</th><th>Available</th><th>Verified</th><th>On hand</th><th>Lead time</th><th>Assigned</th><th>Hidden</th><th>Envelope</th><th>Physical</th><th>CPUs</th></tr></thead>
        <tbody>{listed}</tbody>
      </table>
    </div>
  </section>
</div>
"""
    return document(title="Inventory", active="inventory", body=inner).encode()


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
