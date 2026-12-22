"""Vendors we already know, and which scheduled workflows read them.

A workflow covers a vendor only when its job is to read that vendor.
Catalog space composes the shelf it is given. It does not fetch a vendor
page, so it covers none of them. The discovery survey reads Tenstorrent's Galaxy page and the Rolling Stock
site with the other vendor pages. A figure is kept only when the
extraction model quotes a span that is on that page.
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
        "reads": ("colfax", "icc", "liqid", "tenstorrent", "cerebras", "rsl"),
        "detail": "Crawls colfax, icc, liqid, tenstorrent, cerebras, and rolling stock in one survey. Tenstorrent and Rolling Stock keep a span only when the page states it. Estimates fill unpublished chassis specs and stay marked estimated. New hardware is stored hidden.",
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
            "UltraStack AMD MI350P is a composable GPU pool, not a server. "
            "The size card is 4, 10, 20, or 30 GPUs. Rack space, HBM3E, and a 4-week lead time are stated. "
            f"The 4-GPU card estimates system power at {LIQID_4_GPU_W:,} W and lists {money(liqid_msrp_cents(4))}. "
            "SmartStack 10, 20, and 40 pool CXL memory through the EX-5410C chassis, the FX-5015C switch, and the HX-5160C-1C HBA."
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
        "id": "rsl",
        "name": "Rolling Stock",
        "source": "https://www.rollingstock.net/",
        "known": (
            "Two deployments. The homepage states hosting by the Rack Unit using power Rolling Stock sources, "
            "and Onsite. A span is kept only when that page states it."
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

    from signals_hardware.shell import app_page_body, document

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
    body = []
    for row in rows:
        mark = "covered" if row["covered"] else "not covered"
        names = ", ".join(f"{item['dag_id']} ({item['schedule']})" for item in row["workflows"]) or "none"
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
    vendors_table = (
        "<table><thead><tr><th>Vendor</th><th>Known</th><th>Source</th><th>Workflow</th><th>Covered</th></tr></thead>"
        f"<tbody>{''.join(body) or '<tr><td colspan=\"5\">No vendors in the projection.</td></tr>'}</tbody></table>"
    )
    flows_table = (
        "<table><thead><tr><th>DAG</th><th>Schedule</th><th>Reads</th><th>What it does</th></tr></thead>"
        f"<tbody>{flow_rows}</tbody></table>"
    )
    inner = app_page_body(
        kicker="Vendors",
        summary=f"{covered} covered by a scheduled workflow. {len(rows) - covered} are not.",
        apps=[
            ("vendors", "Vendors", len(rows), "Who is in the warehouse projection.", vendors_table),
            ("workflows", "Workflows", len(WORKFLOWS), "The scheduled reads.", flows_table),
        ],
        notice=notice,
    )
    return document(title="Vendors", active="vendors", body=inner).encode()
