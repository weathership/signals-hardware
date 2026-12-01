"""Hardware inventory for the three-rack deployment, as Lattice entities.

The bytes on the wire are the machines Terraform deploys software into:
racks, hosts, and the parts installed in them. Ansible configures the
operating system and the Cloudera roles. Those are not entities.

Measurements the entity cannot hold sit on Captured, and only when a page
prints one figure. The CX2275 supply is four published wattages, so its
power stays unset. Location and expiry stay unset: this mark is not a facility.
"""

from __future__ import annotations

from pathlib import Path

from signals_hardware.catalog.lattice_bill import entity, measure, relate
from signals_hardware.hwpb.signals.hardware.v1 import lattice_snapshot_pb2 as snap

MARK = Path(__file__).resolve().parents[3] / "catalog" / "base-ozone-3rack.pb"
HOSTS = Path(__file__).resolve().parents[3] / "infra" / "hardware" / "base-ozone-3rack" / "hosts.json"
WHEN = "2026-12-01T00:00:00+00:00"
CX2275 = "https://www.colfax-intl.com/Servers/cx2275s-nvme4-s24-e9"
CX4220 = "https://www.colfax-intl.com/servers/CX4220LPs-S24-JBOD-X9.aspx"
CX1150 = "https://www.colfax-intl.com/Servers/CX1150s-S4-X6"
CX2275_POWER = "1+1 redundant 1200/1600/2000/2600 W. The Configure tab does not select one."

RACKS = {
    "rack-1": ("m1", "t1", "w1", "u1", "d1", "o1", "o2", "o3"),
    "rack-2": ("m2", "t2", "w2", "u2", "d2", "g2", "o4", "o5", "o6"),
    "rack-3": ("m3", "t3", "w3", "g1", "o7", "o8", "o9"),
}


def base_ozone() -> snap.VendorSnapshot:
    """The three-rack hardware inventory as one VendorSnapshot."""
    record = snap.VendorSnapshot(captured_at=WHEN)
    nodes = {}
    root = _node(
        "deployment",
        "base-ozone-3rack",
        "Supported Base, three racks",
        "deployment",
        "base-ozone-3rack",
        "deployment",
        CX2275,
        "Hardware inventory. Terraform deploys software onto these hosts.",
    )
    nodes[root.entity.entity_id] = root
    hosts = {}
    for rack_id, members in RACKS.items():
        rack = _node("deployment", rack_id, rack_id, "rack", rack_id, "deployment", CX2275, "One 42U rack.")
        relate(root, rack)
        nodes[rack.entity.entity_id] = rack
        for member in members:
            host = _host(member)
            relate(rack, host)
            hosts[member] = host
            nodes[host.entity.entity_id] = host
    for name, host in hosts.items():
        for part in _arm(name, host):
            nodes[part.entity.entity_id] = part
    for node in nodes.values():
        record.assets.add().CopyFrom(node.pack())
    return record


def hardware_document(record: snap.VendorSnapshot | None = None) -> dict:
    """Hosts and installed parts. No roles and no operating-system choice."""
    from signals_hardware.hwpb.anduril.entitymanager.v1 import entity_pb2

    record = record or base_ozone()
    decoded = []
    for asset in record.assets:
        row = entity_pb2.Entity()
        row.ParseFromString(asset.entity)
        decoded.append((row, asset))
    by_id = {row.entity_id: (row, asset) for row, asset in decoded}
    hosts = []
    for row, asset in decoded:
        if row.ontology.platform_type != "host":
            continue
        rack = next(
            link.related_entity_id.rsplit(":", 1)[-1]
            for link in row.relationships.relationships
            if link.relationship_type.WhichOneof("type") == "group_parent"
        )
        parts = []
        for link in row.relationships.relationships:
            if link.relationship_type.WhichOneof("type") != "group_child":
                continue
            child, _child_asset = by_id[link.related_entity_id]
            parts.append({"kind": child.ontology.platform_type, "name": child.aliases.name})
        parts.sort(key=lambda item: (item["kind"], item["name"]))
        hosts.append(
            {
                "name": row.aliases.name,
                "rack": rack,
                "sku": row.ontology.specific_type,
                "group": _group(row.aliases.name, row.ontology.specific_type),
                "rack_u": asset.captured.rack_u.value if asset.captured.HasField("rack_u") else None,
                "power_w": asset.captured.power_w.value if asset.captured.HasField("power_w") else None,
                "parts": parts,
            }
        )
    hosts.sort(key=lambda item: item["name"])
    return {"captured_at": record.captured_at, "hosts": hosts}


def write_hosts(record: snap.VendorSnapshot | None = None, path: Path | None = None) -> Path:
    import json

    target = path or HOSTS
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(hardware_document(record), indent=2) + "\n")
    return target


def _group(name: str, sku: str) -> str:
    if sku.startswith("CX2275") and name.startswith("m"):
        return "cx2275_24c"
    if sku.startswith("CX2275"):
        return "cx2275_16c"
    if sku.startswith("CX4220"):
        return "cx4220_s24"
    if name.startswith("w"):
        return "cx1150_8tb"
    if name.startswith("d"):
        return "cx1150_16tb"
    return "cx1150"


def write_mark(record: snap.VendorSnapshot | None = None, path: Path | None = None) -> Path:
    target = path or MARK
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes((record or base_ozone()).SerializeToString(deterministic=True))
    return target


def _host(name: str):
    if name.startswith(("m", "t")) and name[1:].isdigit():
        return _node(
            "colfax",
            name,
            name,
            "host",
            "CX2275s-NVMe4-S24-E9",
            "colfax",
            CX2275,
            f"{name} is one CX2275s-NVMe4-S24-E9. {CX2275_POWER}",
            specs=[{"label": "power", "value": CX2275_POWER}, {"label": "depth", "value": "31.74 in"}],
            rack_u=2,
        )
    if name.startswith("o"):
        return _node(
            "colfax",
            name,
            name,
            "host",
            "CX4220LPs-S24-JBOD-X9",
            "colfax",
            CX4220,
            f"{name} is one CX4220LPs-S24-JBOD-X9 with the Broadcom 3808 HBA.",
            specs=[{"label": "depth", "value": "26 in"}],
            power_w=1200,
            rack_u=4,
        )
    return _node(
        "colfax",
        name,
        name,
        "host",
        "CX1150s-S4-X6",
        "colfax",
        CX1150,
        f"{name} is one CX1150s-S4-X6.",
        power_w=860,
        rack_u=1,
    )


def _arm(name: str, host) -> list:
    made = []
    if name[0] in {"m", "t"} and name[1:].isdigit():
        cpu = "AMD EPYC 9255 24C/48T 200W" if name[0] == "m" else "AMD EPYC 9115 16C/32T 165W"
        narrow = "6x Solidigm D7-P5520 1.92TB" if name[0] == "m" else "5x Solidigm D7-P5520 1.92TB"
        made.append(_child(host, "cpu", "cpu", f"2x {cpu}", f"Two {cpu}."))
        made.append(_child(host, "dimm", "memory", "24x DIMM 16GB 6400 MT/s", "Twenty-four 16 GB modules, 384 GB."))
        made.append(_child(host, "m2", "disk", "2x Micron 7450 Pro 960GB M.2", "Two 960 GB M.2 devices."))
        made.append(_child(host, "nvme-1920", "disk", narrow, narrow + "."))
        made.append(_child(host, "nic", "nic", "Supermicro AOC-A25G-B2SM", "Dual-port 25GbE SFP28."))
        if name[0] == "m":
            made.append(_child(host, "nvme-7680", "disk", "2x Solidigm D7-P5520 7.68TB", "Two 7.68 TB NVMe devices."))
        return made
    if name[0] == "o":
        made.append(_child(host, "cpu", "cpu", "2x Intel Xeon Silver 4510 12C/24T 150W", "Two Intel Xeon Silver 4510."))
        made.append(_child(host, "dimm", "memory", "16x DIMM 16GB 5600 MT/s", "Sixteen 16 GB modules, 256 GB."))
        made.append(_child(host, "m2", "disk", "2x Micron 7450 Pro 960GB M.2", "Two 960 GB M.2 devices."))
        made.append(_child(host, "data", "disk", "24x Seagate Exos X24 16TB SATA", "Twenty-four 16 TB SATA drives, one in each bay."))
        made.append(_child(host, "nic", "nic", "Intel E835-XXVDA2", "Dual-port 10/25GbE."))
        return made
    made.append(_child(host, "cpu", "cpu", "Intel Xeon 6 6511P 16C/32T 150W", "One Intel Xeon 6 6511P."))
    made.append(_child(host, "dimm", "memory", "8x DIMM 16GB 6400 MT/s", "Eight 16 GB modules, 128 GB."))
    made.append(_child(host, "m2", "disk", "2x Micron 7450 Pro 960GB M.2", "Two 960 GB M.2 devices."))
    made.append(_child(host, "nic", "nic", "Intel E835-XXVDA2", "Dual-port 10/25GbE."))
    if name[0] == "w":
        made.append(_child(host, "data", "disk", "4x Seagate Exos 7E10 8TB SATA", "Four 8 TB SATA drives."))
    if name[0] == "d":
        made.append(_child(host, "data", "disk", "4x Seagate Exos X24 16TB SATA", "Four 16 TB SATA drives."))
    return made


def _child(host, sku_tail: str, platform: str, name: str, description: str):
    node = _node("colfax", f"{_sku(host)}:{sku_tail}", name, platform, sku_tail, "colfax", host.entity.provenance.source_id, description)
    relate(host, node)
    return node


def _sku(host) -> str:
    return host.entity.entity_id.rsplit(":", 1)[-1]


def _node(vendor, sku, name, platform, specific, data_type, source, description, specs=None, power_w=None, rack_u=None):
    node = entity(
        vendor=vendor,
        sku=sku,
        name=name,
        platform_type=platform,
        specific_type=specific,
        data_type=data_type,
        source_id=source,
        source_update_time=WHEN,
        description=description,
    )
    measure(node, quantity=1, power_w=power_w, rack_u=rack_u, specs=specs)
    return node


