"""A procurement is a process. Time bounds sit on it.

The window is half-open, [start, end), the same containment Macrobase uses
for IntervalDouble. SDG records those bounds as hasStartTime and hasEndTime
on a process. A procurement governs one collection of manifests. on_hand is
not a field here: the process does not become stock when it starts.

Start, end, and cycle stay unset until a business cycle is named. An unset
bound means the procurement is not in force.
"""

from __future__ import annotations

from datetime import datetime

PROCUREMENT = {
    "id": "commissioning",
    "name": "Commissioning",
    "status": "pending",
    "start": None,
    "end": None,
    "cycle": None,
    "collection_id": "colfax-base",
}

COLLECTION = {
    "id": "colfax-base",
    "name": "Colfax Base",
    "manifests": ("base-ozone-3rack",),
}


def in_force(procurement: dict, instant: datetime) -> bool:
    """True when instant is inside [start, end). Unset bounds are not in force."""
    start = procurement.get("start")
    end = procurement.get("end")
    if start is None or end is None:
        return False
    return start <= instant < end


def view() -> dict:
    """The locked process, its collection, and the manifests that collection holds."""
    from signals_hardware.catalog.deployment import hardware_document

    document = hardware_document()
    manifests = [
        {
            "id": "base-ozone-3rack",
            "name": "Supported Base, three racks",
            "hosts": len(document["hosts"]),
            "captured_at": document["captured_at"],
        }
    ]
    return {
        "procurement": dict(PROCUREMENT),
        "collection": {"id": COLLECTION["id"], "name": COLLECTION["name"], "manifests": manifests},
        "in_force": in_force(PROCUREMENT, _now()),
    }


def _now() -> datetime:
    from datetime import timezone

    return datetime.now(timezone.utc)


def _shown(value) -> str:
    if value is None:
        return "unset"
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def page() -> bytes:
    """The procurement process in the cognition shell."""
    from html import escape

    from signals_hardware.shell import document

    payload = view()
    procurement = payload["procurement"]
    collection = payload["collection"]
    force = "yes" if payload["in_force"] else "no"
    rows = []
    rail = []
    for manifest in collection["manifests"]:
        rail.append(
            "<li class='cog-rail-item'>"
            f"<div class='cog-rail-title'>{escape(manifest['name'])}</div>"
            f"<div class='cog-rail-meta'><span>{escape(manifest['id'])}</span>"
            f"<span class='mono'>{manifest['hosts']} hosts</span></div>"
            "</li>"
        )
        rows.append(
            "<tr>"
            f"<td>{escape(manifest['id'])}</td>"
            f"<td>{escape(manifest['name'])}</td>"
            f"<td class='mono'>{manifest['hosts']}</td>"
            f"<td class='mono'>{escape(manifest['captured_at'])}</td>"
            "</tr>"
        )
    listed = "".join(rows) or "<tr><td colspan='4'>No manifests in this collection.</td></tr>"
    inner = f"""
<div class="cog-page" id="cog-page">
  <aside class="cog-rail" aria-label="Manifests">
    <div class="cog-rail-head"><span class="cog-kicker">{len(collection['manifests'])} MANIFESTS</span></div>
    <ul class="cog-rail-list">{''.join(rail)}</ul>
    <div class="cog-rail-foot mono">{escape(collection['name'])}</div>
  </aside>
  <section class="cog-main">
    <div class="cog-stats" aria-label="Procurement">
      <div class="landing-stat"><div class="landing-stat-label">Status</div><div class="landing-stat-value">{escape(procurement['status'])}</div></div>
      <div class="landing-stat"><div class="landing-stat-label">In force</div><div class="landing-stat-value">{force}</div></div>
      <div class="landing-stat"><div class="landing-stat-label">Manifests</div><div class="landing-stat-value">{len(collection['manifests'])}</div></div>
    </div>
    <div class="cog-panel">
      <div class="cog-panel-head">
        <h2>{escape(procurement['name'])}</h2>
        <span class="muted">process</span>
      </div>
      <p class="muted">A procurement governs one collection. The window is [hasStartTime, hasEndTime). The end is exclusive. An unset bound means the process is not in force.</p>
      <table>
        <thead><tr><th>Property</th><th>Value</th></tr></thead>
        <tbody>
          <tr><td>hasStartTime</td><td class="mono">{escape(_shown(procurement['start']))}</td></tr>
          <tr><td>hasEndTime</td><td class="mono">{escape(_shown(procurement['end']))}</td></tr>
          <tr><td>Cycle</td><td class="mono">{escape(_shown(procurement['cycle']))}</td></tr>
          <tr><td>Status</td><td>{escape(procurement['status'])}</td></tr>
          <tr><td>Governs</td><td>{escape(collection['name'])}</td></tr>
        </tbody>
      </table>
    </div>
    <div class="cog-panel">
      <div class="cog-panel-head">
        <h2>{escape(collection['name'])}</h2>
        <span class="muted">collection</span>
      </div>
      <p class="muted">Each manifest is one shipping container. A location deploys one or more manifests from this collection.</p>
      <table>
        <thead><tr><th>Manifest</th><th>Name</th><th>Hosts</th><th>Captured</th></tr></thead>
        <tbody>{listed}</tbody>
      </table>
    </div>
  </section>
</div>
"""
    return document(title="Procurement", active="procurement", body=inner).encode()
