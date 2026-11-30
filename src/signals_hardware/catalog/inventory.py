"""Vendor inventory the procurement view accepts.

Each top-level listing on the shelf is available. verified_at is the
workflow clock on the snapshot, not a clock read when the page renders.
on_hand and lead_time_days stay unset until a later count or quote fills them.
"""

from __future__ import annotations

from signals_hardware.catalog.lattice_bill import decode_entity
from signals_hardware.catalog.prices import money
from signals_hardware.hwpb.signals.hardware.v1 import lattice_snapshot_pb2 as snap


def accept(snapshot: snap.VendorSnapshot, stock: dict | None = None) -> dict:
    """Listings from the vendors, with any stored on-hand and lead time."""
    held = stock or {}
    verified = snapshot.captured_at
    lines = []
    for asset in snapshot.assets:
        row = decode_entity(asset.entity)
        if _parents(row):
            continue
        vendor = row.provenance.data_type
        sku = row.ontology.specific_type
        if not vendor or not sku:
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
                "source": row.provenance.source_id,
                "known": _known(asset),
            }
        )
    lines.sort(key=lambda item: (item["vendor"], item["sku"], item["name"]))
    return {"verified_at": verified, "lines": lines}


def _parents(row) -> list[str]:
    return [
        link.related_entity_id
        for link in row.relationships.relationships
        if link.relationship_type.WhichOneof("type") == "group_parent" and link.related_entity_id
    ]


def page(payload: dict, notice: str = "") -> bytes:
    """High-level inventory. On hand and lead time render blank while unset."""
    from html import escape

    from signals_hardware.shell import document

    lines = payload.get("lines") or []
    vendors: dict[str, int] = {}
    body = []
    for row in lines:
        vendors[row["vendor"]] = vendors.get(row["vendor"], 0) + 1
        on_hand = "" if row["on_hand"] is None else str(row["on_hand"])
        lead = "" if row["lead_time_days"] is None else str(row["lead_time_days"])
        body.append(
            "<tr>"
            f"<td>{escape(row['vendor'])}</td>"
            f"<td class='mono'>{escape(row['sku'])}</td>"
            f"<td>{escape(row['name'])}</td>"
            f"<td>{escape(row['known'])}</td>"
            f"<td>{'yes' if row['available'] else 'no'}</td>"
            f"<td class='mono'>{escape(row['verified_at'])}</td>"
            f"<td class='mono'>{escape(on_hand)}</td>"
            f"<td class='mono'>{escape(lead)}</td>"
            "</tr>"
        )
    rail_items = "".join(
        "<li class='cog-rail-item'>"
        f"<div class='cog-rail-title'>{escape(vendor)}</div>"
        f"<div class='cog-rail-meta'><span>{count}</span></div>"
        "</li>"
        for vendor, count in sorted(vendors.items())
    ) or "<div class='cog-rail-empty'>No vendor listings yet.</div>"
    listed = "".join(body) or "<tr><td colspan='8'>No vendor listings yet.</td></tr>"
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
    </div>
    <div class="cog-panel">
      <div class="cog-panel-head">
        <h2>Inventory</h2>
        <span class="muted mono">{verified}</span>
      </div>
      <p class="muted">What the vendors list. On hand and lead time stay empty until a count or a quoted lead time exists. Verified is the workflow clock.</p>
      <table>
        <thead><tr><th>Vendor</th><th>SKU</th><th>Name</th><th>Known</th><th>Available</th><th>Verified</th><th>On hand</th><th>Lead time</th></tr></thead>
        <tbody>{listed}</tbody>
      </table>
    </div>
  </section>
</div>
"""
    return document(title="Inventory", active="inventory", body=inner).encode()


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
