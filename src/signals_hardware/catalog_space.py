"""Selection space for the optimizer.

Local recon on the tinybox writes this catalog. The Cloudflare container
serves estimates from the latest prototext, so a design session continues
when the tinybox is down. The phone does not carry the catalog.

A missing price, rack height, or wattage stays unpublished. A published zero
is a free line, which is how RLC+ is recorded.

Lattice entities carry ontology.template, platform_type, and specific_type
(https://developer.anduril.com/guides/entities/overview). Each option repeats
that triple and adds a hardware class so compute, inference, networking, and
storage can travel on our wire. Networking has no captured SKU yet.
"""

from __future__ import annotations

import os
from pathlib import Path

from google.protobuf import text_format

from signals_hardware.catalog.extensions import GALAXY_LIST_CENTS, GALAXY_MAX_KW, GALAXY_U, galaxy_units
from signals_hardware.catalog.prices import (
    COLFAX_CEPH_16_CENTS,
    COLFAX_CEPH_60_CENTS,
    COLFAX_CX22865G_BASE_CENTS,
    liqid_msrp_cents,
    money,
)
from signals_hardware.hwpb import catalog_pb2

CATALOG_PATH = Path(__file__).resolve().parents[2] / "catalog" / "selection.textproto"
TEMPLATE = "TEMPLATE_ASSET"
CLASSES_WITHOUT_CAPTURED_OPTIONS = ("networking",)


def _option(
    sku: str,
    vendor: str,
    hardware_class: int,
    specific: str,
    url: str,
    note: str,
    *,
    price_cents: int | None = None,
    rack_u: int | None = None,
    power_w: int | None = None,
    on_control_surface: bool = False,
) -> catalog_pb2.Option:
    return catalog_pb2.Option(
        sku=sku,
        vendor=vendor,
        hardware_class=hardware_class,
        ontology=catalog_pb2.OntologyExtension(
            template=TEMPLATE,
            platform_type=catalog_pb2.HardwareClass.Name(hardware_class).removeprefix("HARDWARE_CLASS_").lower(),
            specific_type=specific,
        ),
        url=url,
        price_cents=price_cents or 0,
        price_published=price_cents is not None,
        rack_u=rack_u or 0,
        rack_published=rack_u is not None,
        power_w=power_w or 0,
        power_published=power_w is not None,
        note=note,
        on_control_surface=on_control_surface,
    )


def _cloudera_options() -> list[catalog_pb2.Option]:
    from signals_hardware.catalog.cloudera import PRODUCTS

    return [
        _option(
            row["sku"],
            row["vendor"],
            catalog_pb2.HARDWARE_CLASS_UNSPECIFIED,
            row["slug"],
            row["url"],
            row["note"],
            on_control_surface=True,
        )
        for row in PRODUCTS
    ]


def _ciq_options() -> list[catalog_pb2.Option]:
    from signals_hardware.catalog.ciq import PRODUCTS

    return [
        _option(
            row["sku"],
            "ciq",
            catalog_pb2.HARDWARE_CLASS_UNSPECIFIED,
            row["slug"],
            row["url"],
            row["note"],
            on_control_surface=True,
        )
        for row in PRODUCTS
    ]


def _rlc_options() -> list[catalog_pb2.Option]:
    from signals_hardware.catalog.rlc import EDITIONS

    rows = []
    for edition in EDITIONS:
        free = edition["slug"] == "plus"
        rows.append(
            _option(
                f"RLC-{edition['slug'].upper()}",
                "ciq",
                catalog_pb2.HARDWARE_CLASS_UNSPECIFIED,
                edition["slug"],
                "https://ciq.com/pricing",
                "Free Rocky Linux from CIQ."
                if free
                else "Annual per node. The support column is not selected and the node count is not applied.",
                price_cents=0 if free else None,
                on_control_surface=True,
            )
        )
    return rows


def captured_options() -> list[catalog_pb2.Option]:
    """Rows whose numbers come from a page we already captured. No invented dollars."""
    compute = catalog_pb2.HARDWARE_CLASS_COMPUTE
    inference = catalog_pb2.HARDWARE_CLASS_INFERENCE
    storage = catalog_pb2.HARDWARE_CLASS_STORAGE
    return [
        _option(
            "CX22865g-X6",
            "colfax",
            compute,
            "worker-chassis",
            "https://www.colfax-intl.com/Servers/CX22865g-X6.aspx",
            "Base platform. Processors and memory are not included.",
            price_cents=COLFAX_CX22865G_BASE_CENTS,
            rack_u=2,
            power_w=3000,
            on_control_surface=True,
        ),
        _option(
            "CX22865g-NVMe4-X9",
            "colfax",
            compute,
            "worker-chassis",
            "https://www.colfax-intl.com/ServerList",
            "Same physical bin as CX22865g-X6. A separate price is not published.",
            rack_u=2,
        ),
        _option(
            "CX1150s-S4-X6",
            "colfax",
            compute,
            "edge",
            "https://www.colfax-intl.com/Servers/CX1150s-S4-X6",
            "1U single-socket page. Not an HA master. Supply price is not published.",
            rack_u=1,
            power_w=860,
            on_control_surface=True,
        ),
        _option(
            "ICC-2U-4N-LGA4710",
            "icc",
            compute,
            "worker-chassis",
            "https://www.icc-usa.com/collections/high-density-servers",
            "Different physical bin from the Colfax chassis. Price, cores, and watts are not on the card.",
            rack_u=2,
        ),
        _option(
            "CX31612s-E1-JBOD",
            "colfax",
            storage,
            "jbod-16",
            "https://www.colfax-intl.com/servers/cx31612s-jbod.aspx",
            "Enclosure only. Bay drives are listed and not priced.",
            price_cents=COLFAX_CEPH_16_CENTS,
            rack_u=3,
            on_control_surface=True,
        ),
        _option(
            "CX46012s-P12-JBOD",
            "colfax",
            storage,
            "jbod-60",
            "https://www.colfax-intl.com/servers/cx46012s-p12-jbod.aspx",
            "Enclosure only. Drives are not included.",
            price_cents=COLFAX_CEPH_60_CENTS,
            rack_u=4,
            on_control_surface=True,
        ),
        _option(
            "CX4220LPs-S24-X9",
            "colfax",
            storage,
            "storage-server",
            "https://www.colfax-intl.com/servers/CX4220LPs-S24-X9",
            "Ozone DataNode. 4U, 24 bays, 2x1200 W redundant. Price and cores are not published.",
            rack_u=4,
            power_w=1200,
        ),
        _option(
            "LIQID-ULTRASTACK-MI350P",
            "liqid",
            inference,
            "mi350p",
            "https://www.liqid.com/products/ultrastack-amd-mi350p",
            "Price is the published size-card formula, applied when a GPU count is selected.",
            on_control_surface=True,
        ),
        _option(
            "TENSTORRENT-GALAXY",
            "tenstorrent",
            inference,
            "galaxy",
            "https://tenstorrent.com/hardware/galaxy",
            "Galaxy Blackhole list. The control is named Tenstorrent.",
            price_cents=GALAXY_LIST_CENTS,
            rack_u=GALAXY_U,
            power_w=GALAXY_MAX_KW * 1000,
            on_control_surface=True,
        ),
        *_cloudera_options(),
        *_rlc_options(),
        *_ciq_options(),
        _option(
            "VAST-CERES",
            "vast",
            storage,
            "ceres",
            "https://docs.vastdata.com/reference/docs/dbox-df-3015v2df-3060v2-ceres-datasheet.md",
            "Allowance. The enclosure price is not in the schedule. Maximum draw is 850 W.",
            rack_u=1,
            power_w=850,
            on_control_surface=True,
        ),
    ]


def catalog_message() -> catalog_pb2.Catalog:
    return catalog_pb2.Catalog(generated_at="captured", option=captured_options())


def write_prototext(path: Path | None = None) -> Path:
    target = Path(path) if path is not None else CATALOG_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text_format.MessageToString(catalog_message()))
    return target


def load_prototext(path: Path | None = None) -> catalog_pb2.Catalog:
    override = os.environ.get("HARDWARE_CATALOG", "").strip()
    target = Path(path) if path is not None else (Path(override) if override else CATALOG_PATH)
    catalog = catalog_pb2.Catalog()
    text_format.Parse(target.read_text(), catalog)
    return catalog


def _line(option: catalog_pb2.Option, quantity: int, *, price_cents: int | None = None, price_published: bool | None = None) -> dict:
    published_price = option.price_published if price_published is None else price_published
    cents = option.price_cents if price_cents is None else price_cents
    return {
        "sku": option.sku,
        "quantity": quantity,
        "price_cents": cents if published_price else 0,
        "price_published": published_price,
        "rack_u": option.rack_u if option.rack_published else 0,
        "rack_published": option.rack_published,
        "power_w": option.power_w if option.power_published else 0,
        "power_published": option.power_published,
        "cpu_w": option.cpu_w if option.cpu_published else 0,
        "cpu_published": option.cpu_published,
        "memory_w": option.memory_w if option.memory_published else 0,
        "memory_published": option.memory_published,
        "gpu_w": option.gpu_w if option.gpu_published else 0,
        "gpu_published": option.gpu_published,
        "note": option.note,
        "on_control_surface": option.on_control_surface,
    }


def _power_graph(lines: list[dict]) -> list[dict]:
    """CPU, memory, GPU, and unsplit supply. A chassis wattage is not divided."""
    totals = {"CPU": 0, "Memory": 0, "GPU": 0, "Supply": 0}
    seen = {label: False for label in totals}
    for row in lines:
        quantity = row["quantity"]
        split = False
        for label, watts_key, flag_key in (
            ("CPU", "cpu_w", "cpu_published"),
            ("Memory", "memory_w", "memory_published"),
            ("GPU", "gpu_w", "gpu_published"),
        ):
            if row.get(flag_key):
                totals[label] += row[watts_key] * quantity
                seen[label] = True
                split = True
        if row.get("power_published") and not split:
            totals["Supply"] += row["power_w"] * quantity
            seen["Supply"] = True
    return [{"label": label, "watts": totals[label], "published": seen[label]} for label in totals]


# CX4220 publishes 24 3.5-inch bays. The Colfax 3.5-inch menu includes a 16 TB drive.
# Ozone RS(6,3) stores 9/6 of the logical bytes and needs at least 9 DataNodes.
OZONE_DATA_BAYS = 24
OZONE_DRIVE_TB = 16
OZONE_MIN_DATANODES = 9


def ozone_datanode_count(logical_tb: float, drive_tb: float = OZONE_DRIVE_TB) -> int:
    """How many published 24-bay DataNodes cover this logical size at RS(6,3)."""
    from signals_hardware.catalog.power_envelope import datanode_count

    return datanode_count(logical_tb, bays=OZONE_DATA_BAYS, drive_tb=drive_tb)


def _logical_tb(material: str) -> float:
    if material == "pb":
        return 1000
    if material == "2pb":
        return 2000
    return 1


def estimate(request: dict, catalog: catalog_pb2.Catalog | None = None) -> dict:
    """Price, rack space, and power for one configuration, plus the unused spectrum.

    ``extra_sku`` may name captured rows the phone controls do not select.
    Unknown SKUs are reported and not priced.
    """
    book = catalog if catalog is not None else load_prototext()
    by_sku = {row.sku: row for row in book.option}
    selected: list[tuple[catalog_pb2.Option, int, int | None, bool | None]] = []

    def add(sku: str, quantity: int, *, price_cents: int | None = None, price_published: bool | None = None) -> None:
        option = by_sku.get(sku)
        if option is None or quantity <= 0:
            return
        if any(row[0].sku == sku for row in selected):
            return
        selected.append((option, quantity, price_cents, price_published))

    racks = int(request.get("racks") or 1)
    material = str(request.get("material") or "tb")
    millions = int(request.get("millions") or 0)
    # One worker chassis in every rack once the layout has a worker column.
    if racks >= 2:
        add("CX22865g-X6", racks)
    drive_tb = float(request.get("drive_tb") or OZONE_DRIVE_TB)
    if millions >= 1:
        add("CX4220LPs-S24-X9", ozone_datanode_count(_logical_tb(material), drive_tb))
    if request.get("flow"):
        add("CX1150s-S4-X6", 3)
    if millions == 0 and material == "tb":
        add("CX31612s-E1-JBOD", 1)
    elif millions == 0 and material in {"pb", "2pb"}:
        add("CX46012s-P12-JBOD", 1)
    gpus = int(request.get("gpu_units") or 0)
    if request.get("inference"):
        cents = liqid_msrp_cents(gpus)
        if cents is not None:
            add("LIQID-ULTRASTACK-MI350P", 1, price_cents=cents, price_published=True)
    if request.get("tenstorrent"):
        units = int(request.get("tenstorrent_units") or galaxy_units())
        add("TENSTORRENT-GALAXY", units)
    if request.get("vast") and material in {"pb", "2pb"}:
        add("VAST-CERES", 1)
    unknown = []
    from signals_hardware.catalog.cloudera import ORDER, PRODUCTS, allowed

    inference_on = bool(request.get("inference"))
    covered = bool(request.get("base"))
    sku_for = {row["slug"]: row["sku"] for row in PRODUCTS}
    for slug in ORDER:
        sku = sku_for[slug]
        wanted = covered if slug == "base" else bool(request.get(slug))
        if not wanted:
            continue
        if sku in by_sku and allowed(slug, millions=millions, inference=inference_on, base=covered):
            add(sku, 1)
        else:
            unknown.append(sku)
    rlc = str(request.get("rlc") or "")
    if rlc:
        from signals_hardware.catalog.rlc import allowed

        sku = f"RLC-{rlc.upper()}"
        # The container applies the same budget gate as the phone. A disabled
        # edition stays off the estimate instead of becoming a node total.
        if sku in by_sku and allowed(rlc, millions=millions, inference=bool(request.get("inference"))):
            add(sku, 1)
        else:
            unknown.append(sku)
    from signals_hardware.catalog.ciq import ORDER as CIQ_ORDER, PRODUCTS as CIQ_PRODUCTS

    ciq_sku = {row["slug"]: row["sku"] for row in CIQ_PRODUCTS}
    for slug in CIQ_ORDER:
        sku = ciq_sku[slug]
        if not request.get(slug):
            continue
        if sku in by_sku:
            add(sku, 1)
        else:
            unknown.append(sku)
    for sku in request.get("extra_sku") or []:
        if sku not in by_sku:
            unknown.append(sku)
            continue
        add(str(sku), 1)

    lines = [_line(option, quantity, price_cents=cents, price_published=flag) for option, quantity, cents, flag in selected]
    published_cents = sum(row["price_cents"] * row["quantity"] for row in lines if row["price_published"])
    published_rack_u = sum(row["rack_u"] * row["quantity"] for row in lines if row["rack_published"])
    from signals_hardware.catalog.extensions import galaxy_units
    from signals_hardware.catalog.power_envelope import user_power

    power = user_power(
        {
            "racks": racks,
            "material": material,
            "millions": millions,
            "flow": bool(request.get("flow")),
            "drive_tb": drive_tb,
            "cores": request.get("cores"),
            "vast": bool(request.get("vast")),
            "tenstorrent": bool(request.get("tenstorrent")),
            "tenstorrent_units": int(request.get("tenstorrent_units") or galaxy_units()) if request.get("tenstorrent") else 0,
        }
    )
    published_power_w = power["watts"]
    power_graph = power["graph"]
    chosen = {row["sku"] for row in lines}
    spectrum = [row.sku for row in book.option if row.sku not in chosen]
    summary = (
        f"Published lines sum to {money(published_cents)}. "
        f"Published rack height sums to {published_rack_u}U. "
        f"Published power sums to {published_power_w} W."
    )
    if not lines:
        summary += " No captured row is selected for this configuration."
    elif any(not row["price_published"] for row in lines):
        summary += " Some selected rows have no published price."
    return {
        "available": True,
        "summary": summary,
        "published_cents": published_cents,
        "published_rack_u": published_rack_u,
        "published_power_w": published_power_w,
        "power_graph": power_graph,
        "price_complete": bool(lines) and all(row["price_published"] for row in lines),
        "rack_complete": bool(lines) and all(row["rack_published"] for row in lines),
        "power_complete": bool(lines) and all(row["power_published"] for row in lines),
        "lines": lines,
        "unknown_sku": unknown,
        "spectrum_sku": spectrum,
        "classes_without_captured_options": list(CLASSES_WITHOUT_CAPTURED_OPTIONS),
    }
