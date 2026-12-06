"""Vendors we already know, and which scheduled workflows read them.

A workflow covers a vendor only when its job is to read that vendor.
Catalog space composes the shelf it is given. It does not fetch a vendor
page, so it covers none of them. Liqid, Tenstorrent, and Cerebras are
known from published pages and are not read by a scheduled workflow.
"""

from __future__ import annotations

from signals_hardware.catalog.extensions import CEREBRAS_URL, GALAXY_LIST_CENTS, GALAXY_URL
from signals_hardware.catalog.lattice_bill import LIQID_4_GPU_W
from signals_hardware.catalog.prices import COLFAX_CX22865G_BASE_CENTS, liqid_msrp_cents, money
from signals_hardware.catalog.profiles import LIQID_URL
from signals_hardware.catalog.vendor_gather import COLFAX_PRODUCTS, ICC_COLLECTION, ICC_CPU_URLS

# Scheduled Airflow DAGs. Ad hoc runs are not coverage.
WORKFLOWS = (
    {
        "dag_id": "hardware_vendor_gather",
        "schedule": "daily",
        "reads": ("colfax", "icc", "massed"),
        "detail": "Reads Colfax product pages, the ICC collection, and the MassedCompute inventory.",
    },
    {
        "dag_id": "hardware_massed_inventory",
        "schedule": "hourly",
        "reads": ("massed",),
        "detail": "Reads the MassedCompute gpu_inventory_list. The call is read-only.",
    },
    {
        "dag_id": "hardware_catalog_space",
        "schedule": "weekly",
        "reads": (),
        "detail": "Checks that the stocked shelf composes one, two, and three racks. It does not fetch a vendor.",
    },
    {
        "dag_id": "hardware_discovery",
        "schedule": "weekly",
        "reads": ("colfax", "icc", "liqid", "tenstorrent", "cerebras"),
        "detail": "Crawls colfax, icc, liqid, tenstorrent, and cerebras. Estimates fill unpublished chassis specs and stay marked estimated. New hardware is stored hidden.",
    },
)


def _covered(vendor: str) -> tuple[dict, ...]:
    return tuple(row for row in WORKFLOWS if vendor in row["reads"])


VENDORS = (
    {
        "id": "colfax",
        "name": "Colfax",
        "source": "https://www.colfax-intl.com/",
        "known": (
            f"{len(COLFAX_PRODUCTS)} product pages, including CX22865g-X6. "
            f"The published base platform is {money(COLFAX_CX22865G_BASE_CENTS)}, before processors and memory. "
            "A daily run posts eight configurator prices."
        ),
    },
    {
        "id": "icc",
        "name": "ICC",
        "source": ICC_COLLECTION,
        "known": (
            f"The high-density collection plus {len(ICC_CPU_URLS)} CPU pages: "
            + ", ".join(url.rsplit("/", 1)[-1] for url in ICC_CPU_URLS)
            + "."
        ),
    },
    {
        "id": "liqid",
        "name": "Liqid",
        "source": LIQID_URL,
        "known": (
            "UltraStack AMD MI350P. The published 4-GPU card is 6U and "
            f"{LIQID_4_GPU_W:,} W, and the size-card MSRP is {money(liqid_msrp_cents(4))}. "
            "The page also publishes the rollup: base, per GPU, per chassis, and per memory bundle. "
            "The HBA and the EX-Series chassis are specific to Liqid."
        ),
    },
    {
        "id": "massed",
        "name": "MassedCompute",
        "source": "https://vm.massedcompute.com/api/mcp",
        "known": "Hourly GPU inventory from gpu_inventory_list. Capacity is hourly and is not installed in a rack.",
    },
    {
        "id": "tenstorrent",
        "name": "Tenstorrent",
        "source": GALAXY_URL,
        "known": (
            "Galaxy Blackhole. The page lists 6U, 6.2 GB SRAM, 1,024 GB GDDR6, "
            f"{money(GALAXY_LIST_CENTS)}, and 12 kW. The price stays off the published bill."
        ),
    },
    {
        "id": "cerebras",
        "name": "Cerebras",
        "source": CEREBRAS_URL,
        "known": (
            "Disaggregated inference: a CS-3 decodes and AMD Instinct GPUs prefill. "
            "The CS-3 count for the 1,061 GB checkpoint is not on that page. The allowance stays off the bill."
        ),
    },
)


def roster() -> list[dict]:
    """One row per vendor, with the scheduled workflows that read it."""
    rows = []
    for vendor in VENDORS:
        flows = _covered(vendor["id"])
        rows.append(
            {
                **vendor,
                "workflows": flows,
                "covered": bool(flows),
            }
        )
    return rows


def page(lines: list[dict] | None = None, notice: str = "") -> bytes:
    """Vendors present in the warehouse projection."""
    from html import escape

    from signals_hardware.shell import document

    known = {row["id"]: row for row in roster()}
    grouped: dict[str, list[dict]] = {}
    for line in lines or []:
        vendor = str(line.get("vendor") or "")
        if vendor == "profile" or not vendor:
            continue
        grouped.setdefault(vendor, []).append(line)
    rows = []
    for vendor, items in sorted(grouped.items()):
        meta = known.get(vendor, {})
        flows = meta.get("workflows") or []
        rows.append(
            {
                "name": items[0].get("vendor_name") or meta.get("name") or vendor,
                "known": meta.get("known") or items[0].get("known") or "",
                "source": items[0].get("source") or meta.get("source") or "",
                "workflows": flows,
                "covered": bool(flows),
                "listings": len(items),
            }
        )
    covered = sum(1 for row in rows if row["covered"])
    rail = []
    body = []
    for row in rows:
        mark = "covered" if row["covered"] else "not covered"
        names = ", ".join(f"{item['dag_id']} ({item['schedule']})" for item in row["workflows"]) or "none"
        rail.append(
            "<li class='cog-rail-item'>"
            f"<div class='cog-rail-title'>{escape(row['name'])}</div>"
            f"<div class='cog-rail-meta'><span>{mark}</span></div>"
            "</li>"
        )
        body.append(
            "<tr>"
            f"<td>{escape(row['name'])}</td>"
            f"<td>{escape(row['known'])}</td>"
            f"<td><a href='{escape(row['source'])}'>{escape(row['source'])}</a></td>"
            f"<td class='mono'>{escape(names)}</td>"
            f"<td>{mark}</td>"
            "</tr>"
        )
    flow_rows = "".join(
        "<tr>"
        f"<td class='mono'>{escape(item['dag_id'])}</td>"
        f"<td>{escape(item['schedule'])}</td>"
        f"<td>{escape(', '.join(item['reads']) or 'none')}</td>"
        f"<td>{escape(item['detail'])}</td>"
        "</tr>"
        for item in WORKFLOWS
    )
    note = f"<div class='cog-error'>{escape(notice)}</div>" if notice else ""
    inner = f"""
<div class="cog-page" id="cog-page">
  <aside class="cog-rail" aria-label="Vendors">
    <div class="cog-rail-head"><span class="cog-kicker">{len(rows)} VENDORS</span></div>
    <ul class="cog-rail-list">{''.join(rail)}</ul>
    <div class="cog-rail-foot mono">{covered} covered by a scheduled workflow</div>
  </aside>
  <section class="cog-main">
    {note}
    <div class="cog-stats" aria-label="Vendor coverage">
      <div class="landing-stat"><div class="landing-stat-label">Vendors</div><div class="landing-stat-value">{len(rows)}</div></div>
      <div class="landing-stat"><div class="landing-stat-label">Covered</div><div class="landing-stat-value">{covered}</div></div>
      <div class="landing-stat"><div class="landing-stat-label">Not covered</div><div class="landing-stat-value">{len(rows) - covered}</div></div>
    </div>
    <div class="cog-panel">
      <div class="cog-panel-head">
        <h2>Vendors</h2>
        <span class="muted">scheduled workflows</span>
      </div>
      <table>
        <thead><tr><th>Vendor</th><th>Known</th><th>Source</th><th>Workflow</th><th>Covered</th></tr></thead>
        <tbody>{''.join(body)}</tbody>
      </table>
    </div>
    <div class="cog-panel">
      <div class="cog-panel-head"><h2>Active workflows</h2></div>
      <table>
        <thead><tr><th>DAG</th><th>Schedule</th><th>Reads</th><th>What it does</th></tr></thead>
        <tbody>{flow_rows}</tbody>
      </table>
    </div>
  </section>
</div>
"""
    return document(title="Vendors", active="vendors", body=inner).encode()
