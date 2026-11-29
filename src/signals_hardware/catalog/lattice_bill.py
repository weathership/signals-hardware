"""Hardware bills as Lattice entities.

An entity is a bag of components, not a subclass
(https://developer.anduril.com/guides/entities/overview). A bill is a set of
asset entities. ``relationships.relationshipType.groupChild`` and
``groupParent`` say which entity is installed in which parent. A new Colfax
memory option, disk, GPU, ICC chassis, or Liqid system is another entity
with the same components. It does not add a field to this document.

``signalsHardware`` is the measurements Lattice does not carry: quantity,
price, watts, and rack units, each with a published flag. It does not repeat
``ontology``, ``provenance``, or ``milView``. A zero amount is not a
measurement.

A design has no site, so ``location`` is absent. Lattice requires that
component before it will accept a complete ``TEMPLATE_ASSET``. Catalog
entities use ``noExpiry`` and ``indicators.simulated`` because they are
reference data, not a fielded asset. Do not set ``expiryTime`` on those
entities.
"""

from __future__ import annotations

import re

from signals_hardware.catalog.massed_offers import OFFERS
from signals_hardware.catalog.prices import COLFAX_CX22865G_BASE_CENTS, liqid_msrp_cents

INTEGRATION = "signals-hardware"
TEMPLATE = "TEMPLATE_ASSET"
LIQID_URL = "https://www.liqid.com/products/ultrastack-amd-mi350p"
# Published 4-GPU system power. 10-GPU and 20-GPU power stay unpublished.
LIQID_4_GPU_W = 4950


def entity_id(vendor: str, sku: str) -> str:
    return f"signals-hardware:{vendor}:{sku}"


def entity(
    *,
    vendor: str,
    sku: str,
    name: str,
    platform_type: str,
    specific_type: str,
    data_type: str,
    source_id: str,
    source_update_time: str,
    description: str = "",
) -> dict:
    return {
        "entityId": entity_id(vendor, sku),
        "description": description or name,
        "isLive": True,
        "noExpiry": True,
        "aliases": {"name": name},
        "ontology": {
            "template": TEMPLATE,
            "platformType": platform_type,
            "specificType": specific_type,
        },
        "milView": {
            "disposition": "DISPOSITION_FRIENDLY",
            "environment": "ENVIRONMENT_LAND",
        },
        "provenance": {
            "integrationName": INTEGRATION,
            "dataType": data_type,
            "sourceId": source_id,
            "sourceUpdateTime": source_update_time,
        },
        "indicators": {"simulated": True},
        "relationships": {"relationships": []},
        "signalsHardware": {
            "quantity": 0,
            "quantityPublished": False,
            "priceCents": 0,
            "pricePublished": False,
            "priceMeter": "",
            "powerW": 0,
            "powerPublished": False,
            "rackU": 0,
            "rackPublished": False,
            "specs": [],
        },
    }


def measure(
    row: dict,
    *,
    quantity: int | None = None,
    price_cents: int | None = None,
    price_meter: str = "",
    power_w: int | None = None,
    rack_u: int | None = None,
    specs: list[dict] | None = None,
) -> dict:
    captured = row["signalsHardware"]
    if quantity is not None:
        captured["quantity"] = quantity
        captured["quantityPublished"] = True
    if price_cents is not None:
        captured["priceCents"] = price_cents
        captured["pricePublished"] = True
        captured["priceMeter"] = price_meter
    if power_w is not None:
        captured["powerW"] = power_w
        captured["powerPublished"] = True
    if rack_u is not None:
        captured["rackU"] = rack_u
        captured["rackPublished"] = True
    if specs:
        captured["specs"].extend(specs)
    return row


def relate(parent: dict, child: dict) -> None:
    """Parent lists the child. The child records the parent. One relationship each way."""
    _add(parent, "groupChild", child["entityId"])
    _add(child, "groupParent", parent["entityId"])


def _add(row: dict, kind: str, other: str) -> None:
    links = row["relationships"]["relationships"]
    if any(link.get("relatedEntityId") == other and kind in (link.get("relationshipType") or {}) for link in links):
        return
    links.append(
        {
            "relatedEntityId": other,
            "relationshipId": f"{kind}:{other}",
            "relationshipType": {kind: {}},
        }
    )


def children(row: dict) -> list[str]:
    return [
        link["relatedEntityId"]
        for link in row["relationships"]["relationships"]
        if "groupChild" in (link.get("relationshipType") or {})
    ]


def parents(row: dict) -> list[str]:
    return [
        link["relatedEntityId"]
        for link in row["relationships"]["relationships"]
        if "groupParent" in (link.get("relationshipType") or {})
    ]


def slug(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return cleaned[:48] or "part"


def three_rack_inference(captured_at: str) -> list[dict]:
    """One design: three racks, on-prem inference, and Massed scale-out.

    Rack 1 is the control rack. Rack 2 carries the Colfax chassis. Rack 3
    carries the Liqid system. Memory and disk stay on the chassis bill with
    unpublished prices until a configurator option is captured. The Massed
    GPU is a child of the deployment and of no rack.
    """
    deployment = entity(
        vendor="design",
        sku="3rack-inference",
        name="3-rack inference deployment",
        platform_type="deployment",
        specific_type="3rack-inference",
        data_type="design",
        source_id="signals-hardware:design:3rack-inference",
        source_update_time=captured_at,
        description="Three racks. On-prem inference in rack 3. Massed capacity is hourly and is not in a rack.",
    )
    racks = [
        entity(
            vendor="design",
            sku=f"rack-{index}",
            name=f"Rack {index}",
            platform_type="rack",
            specific_type=f"rack-{index}",
            data_type="design",
            source_id=deployment["entityId"],
            source_update_time=captured_at,
        )
        for index in (1, 2, 3)
    ]
    for rack in racks:
        relate(deployment, rack)
    chassis = entity(
        vendor="colfax",
        sku="CX22865g-X6",
        name="Colfax CX22865g-X6",
        platform_type="compute",
        specific_type="CX22865g-X6",
        data_type="colfax",
        source_id="https://www.colfax-intl.com/Servers/CX22865g-X6.aspx",
        source_update_time=captured_at,
    )
    measure(chassis, quantity=1, price_cents=COLFAX_CX22865G_BASE_CENTS, price_meter="capital", power_w=3000, rack_u=2)
    memory = entity(
        vendor="colfax",
        sku="CX22865g-X6:dimm-socket",
        name="DDR5 DIMM socket",
        platform_type="compute",
        specific_type="dimm-socket",
        data_type="colfax",
        source_id=chassis["provenance"]["sourceId"],
        source_update_time=captured_at,
        description="16 sockets per node are published. No memory option is selected, so this line has no price.",
    )
    measure(memory, quantity=16, specs=[{"label": "scope", "value": "per node"}])
    disk = entity(
        vendor="colfax",
        sku="CX22865g-X6:nvme-bay",
        name="2.5 inch Gen5 NVMe bay",
        platform_type="storage",
        specific_type="nvme-bay",
        data_type="colfax",
        source_id=chassis["provenance"]["sourceId"],
        source_update_time=captured_at,
        description="The bay count is published. No drive is selected, so this line has no price.",
    )
    measure(disk, quantity=8)
    relate(chassis, memory)
    relate(chassis, disk)
    relate(racks[1], chassis)
    liqid_price = liqid_msrp_cents(4)
    liqid = entity(
        vendor="liqid",
        sku="ultrastack-mi350p-4",
        name="Liqid UltraStack MI350P, 4 GPUs",
        platform_type="inference",
        specific_type="ultrastack-mi350p-4",
        data_type="liqid",
        source_id=LIQID_URL,
        source_update_time=captured_at,
    )
    measure(liqid, quantity=4, price_cents=liqid_price, price_meter="capital", power_w=LIQID_4_GPU_W, rack_u=6)
    relate(racks[2], liqid)
    offer = next(row for row in OFFERS if row["slug"] == "h100")
    massed = entity(
        vendor="massed",
        sku=offer["sku"],
        name=offer["label"],
        platform_type="inference",
        specific_type=offer["sku"],
        data_type="massed",
        source_id="https://vm.massedcompute.com/api/mcp",
        source_update_time=captured_at,
        description="Hourly scale-out. Capacity is not a promise. This GPU is not installed in a rack.",
    )
    measure(massed, price_cents=offer["cents_per_hour"], price_meter="hour", specs=[{"label": "vram_gb", "value": str(offer["vram_gb"])}])
    relate(deployment, massed)
    return [deployment, *racks, chassis, memory, disk, liqid, massed]
