"""Hardware bills as Lattice entity protobufs.

Field numbers match anduril.entitymanager.v1 from lattice-sdk-javascript
commit 5d703d12. ``Asset.entity`` is that message, serialized. ``sdg_iri``
is the SDG concept from https://signals.zndx.org/sdg, declared in
sdg-corpora/vocabulary/domain-concepts.ttl. Parts and the shipping
container use MFG_STRUCTURE. A capability uses MFG_REQUIREMENT.

Captured measurements use wrapper fields. An unset wrapper is not a
published zero. location (Entity field 6) and expiry_time (field 5) stay
unset until a site and a publish clock exist. This proto has no no_expiry
field, so one is not invented.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone

from google.protobuf.timestamp_pb2 import Timestamp

from signals_hardware.catalog.massed_offers import OFFERS
from signals_hardware.catalog.prices import COLFAX_CX22865G_BASE_CENTS, liqid_msrp_cents
from signals_hardware.hwpb.anduril.entitymanager.v1 import entity_pb2
from signals_hardware.hwpb.signals.hardware.v1 import lattice_snapshot_pb2 as snap

INTEGRATION = "signals-hardware"
SDG = "https://signals.zndx.org/sdg#"
MFG_STRUCTURE = SDG + "MFG_STRUCTURE"
MFG_REQUIREMENT = SDG + "MFG_REQUIREMENT"
LIQID_URL = "https://www.liqid.com/products/ultrastack-amd-mi350p"
LIQID_4_GPU_W = 4950
MASSED_URL = "https://vm.massedcompute.com/api/mcp"


@dataclass
class Node:
    entity: entity_pb2.Entity
    captured: snap.Captured = field(default_factory=snap.Captured)
    sdg_iri: str = MFG_STRUCTURE

    def pack(self) -> snap.Asset:
        asset = snap.Asset(sdg_iri=self.sdg_iri)
        asset.entity = self.entity.SerializeToString()
        asset.captured.CopyFrom(self.captured)
        return asset


def entity_id(vendor: str, sku: str) -> str:
    return f"signals-hardware:{vendor}:{sku}"


def _timestamp(iso: str) -> Timestamp:
    stamp = Timestamp()
    stamp.FromDatetime(datetime.fromisoformat(iso).astimezone(timezone.utc))
    return stamp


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
    sdg_iri: str = MFG_STRUCTURE,
) -> Node:
    row = entity_pb2.Entity()
    row.entity_id = entity_id(vendor, sku)
    row.description = description or name
    row.is_live = True
    row.created_time.CopyFrom(_timestamp(source_update_time))
    row.aliases.name = name
    row.ontology.template = entity_pb2.TEMPLATE_ASSET
    row.ontology.platform_type = platform_type
    row.ontology.specific_type = specific_type
    row.mil_view.disposition = entity_pb2.DISPOSITION_FRIENDLY
    row.mil_view.environment = entity_pb2.ENVIRONMENT_LAND
    row.provenance.integration_name = INTEGRATION
    row.provenance.data_type = data_type
    row.provenance.source_id = source_id
    row.provenance.source_update_time.CopyFrom(_timestamp(source_update_time))
    row.indicators.simulated.value = True
    return Node(entity=row, sdg_iri=sdg_iri)


def measure(
    node: Node,
    *,
    quantity: int | None = None,
    price_cents: int | None = None,
    price_meter: str = "",
    power_w: int | None = None,
    rack_u: int | None = None,
    specs: list[dict] | None = None,
) -> Node:
    captured = node.captured
    if quantity is not None:
        captured.quantity.value = quantity
    if price_cents is not None:
        captured.price_cents.value = price_cents
        captured.price_meter = price_meter
    if power_w is not None:
        captured.power_w.value = power_w
    if rack_u is not None:
        captured.rack_u.value = rack_u
    for spec in specs or []:
        captured.specs.add(label=spec["label"], value=spec["value"])
    return node


def relate(parent: Node, child: Node) -> None:
    _add(parent.entity, "group_child", child.entity.entity_id)
    _add(child.entity, "group_parent", parent.entity.entity_id)


def _add(row: entity_pb2.Entity, kind: str, other: str) -> None:
    for link in row.relationships.relationships:
        if link.related_entity_id == other and link.relationship_type.WhichOneof("type") == kind:
            return
    link = row.relationships.relationships.add()
    link.related_entity_id = other
    link.relationship_id = f"{kind}:{other}"
    getattr(link.relationship_type, kind).SetInParent()


def children(node: Node) -> list[str]:
    return [
        link.related_entity_id
        for link in node.entity.relationships.relationships
        if link.relationship_type.WhichOneof("type") == "group_child"
    ]


def parents(node: Node) -> list[str]:
    return [
        link.related_entity_id
        for link in node.entity.relationships.relationships
        if link.relationship_type.WhichOneof("type") == "group_parent"
    ]


def slug(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return cleaned[:48] or "part"


def decode_entity(payload: bytes) -> entity_pb2.Entity:
    row = entity_pb2.Entity()
    row.ParseFromString(payload)
    return row


def shipping_container(captured_at: str) -> snap.ShippingContainer:
    """One forward-deployed container: three racks, on-prem GPUs, Massed scale-out.

    Rack 1 is the control rack. Rack 2 carries the Colfax chassis. Rack 3
    carries the Liqid system. Memory and disk stay on the chassis bill with
    no price until a configurator option is captured. The Massed GPU is a
    child of the container and of no rack.
    """
    container = entity(
        vendor="design",
        sku="rsos",
        name="Forward-deployed shipping container",
        platform_type="Shipping Container",
        specific_type="rsos",
        data_type="design",
        source_id="https://docs.rollingstock.net/rsos/",
        source_update_time=captured_at,
        description="RSOS enclosure. Three racks. On-prem inference in rack 3. Massed capacity is hourly and is not in a rack.",
    )
    racks = [
        entity(
            vendor="design",
            sku=f"rack-{index}",
            name=f"Rack {index}",
            platform_type="rack",
            specific_type=f"rack-{index}",
            data_type="design",
            source_id=container.entity.entity_id,
            source_update_time=captured_at,
        )
        for index in (1, 2, 3)
    ]
    for rack in racks:
        relate(container, rack)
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
        source_id=chassis.entity.provenance.source_id,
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
        source_id=chassis.entity.provenance.source_id,
        source_update_time=captured_at,
        description="The bay count is published. No drive is selected, so this line has no price.",
    )
    measure(disk, quantity=8)
    relate(chassis, memory)
    relate(chassis, disk)
    relate(racks[1], chassis)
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
    measure(liqid, quantity=4, price_cents=liqid_msrp_cents(4), price_meter="capital", power_w=LIQID_4_GPU_W, rack_u=6)
    relate(racks[2], liqid)
    offer = next(row for row in OFFERS if row["slug"] == "h100")
    massed = entity(
        vendor="massed",
        sku=offer["sku"],
        name=offer["label"],
        platform_type="inference",
        specific_type=offer["sku"],
        data_type="massed",
        source_id=MASSED_URL,
        source_update_time=captured_at,
        description="Hourly scale-out. Capacity is not a promise. This GPU is not installed in a rack.",
    )
    measure(massed, price_cents=offer["cents_per_hour"], price_meter="hour", specs=[{"label": "vram_gb", "value": str(offer["vram_gb"])}])
    relate(container, massed)
    nodes = [container, *racks, chassis, memory, disk, liqid, massed]
    message = snap.ShippingContainer(sdg_iri=MFG_STRUCTURE)
    message.entity = container.entity.SerializeToString()
    message.capacity.racks.value = 3
    message.capacity.on_prem_gpus.value = 4
    message.capacity.power_w.value = 3000 + LIQID_4_GPU_W
    message.capacity.on_prem_source = LIQID_URL
    message.capacity.scale_out_sku = offer["sku"]
    message.capacity.scale_out_cents_per_hour.value = offer["cents_per_hour"]
    message.capacity.scale_out_source = MASSED_URL
    message.capabilities.add(name="on-prem inference", sdg_iri=MFG_REQUIREMENT)
    message.capabilities.add(name="hourly gpu scale-out", sdg_iri=MFG_REQUIREMENT)
    message.assets.extend(node.pack() for node in nodes)
    return message
