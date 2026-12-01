"""The supported Base deployment, serialized as Lattice entities.

A host is one machine. Racks, hosts, parts, and Cloudera roles are
anduril.entitymanager.v1.Entity bytes inside a VendorSnapshot. The
official relationship oneof can say group member, tracked-by, merged-from,
or active-target. It has no field for a role on a host, a disk bay, or a
wattage. Roles and parts are group children. Measurements that the entity
cannot hold sit on Captured, and only when a page prints one figure.
The CX2275 supply is four published wattages, so its power stays unset.
Location and expiry stay unset: this mark is not a facility.
"""

from __future__ import annotations

from pathlib import Path

from signals_hardware.catalog.lattice_bill import entity, measure, relate
from signals_hardware.hwpb.signals.hardware.v1 import lattice_snapshot_pb2 as snap

MARK = Path(__file__).resolve().parents[3] / "catalog" / "base-ozone-3rack.pb"
WHEN = "2026-12-01T00:00:00+00:00"
CX2275 = "https://www.colfax-intl.com/Servers/cx2275s-nvme4-s24-e9"
CX4220 = "https://www.colfax-intl.com/servers/CX4220LPs-S24-JBOD-X9.aspx"
CX1150 = "https://www.colfax-intl.com/Servers/CX1150s-S4-X6"
CX2275_POWER = "1+1 redundant 1200/1600/2000/2600 W. The Configure tab does not select one."

ROLES = {
    "m1": ("NameNode", "FailoverController", "JournalNode", "ZooKeeper", "Kudu master", "HBase master", "YARN ResourceManager", "Ozone Manager", "Storage Container Manager"),
    "m2": ("NameNode", "FailoverController", "JournalNode", "ZooKeeper", "Kudu master", "HBase master", "YARN ResourceManager", "Ozone Manager", "Storage Container Manager"),
    "m3": ("JournalNode", "ZooKeeper", "Kudu master", "JobHistory Server", "Spark History Server", "Ozone Manager", "Storage Container Manager", "Recon"),
    "t1": ("DataNode", "NodeManager", "Impalad", "Kudu tablet server"),
    "t2": ("DataNode", "NodeManager", "Impalad", "Kudu tablet server"),
    "t3": ("DataNode", "NodeManager", "Impalad", "Kudu tablet server"),
    "w1": ("DataNode", "NodeManager", "HBase RegionServer"),
    "w2": ("DataNode", "NodeManager", "HBase RegionServer"),
    "w3": ("DataNode", "NodeManager", "HBase RegionServer"),
    "u1": ("Cloudera Manager", "Cloudera Manager Management Service", "Hive Metastore", "Impala Catalog Server", "Impala StateStore"),
    "u2": ("Hive Metastore",),
    "g1": ("Hue", "HiveServer2", "Gateway", "S3 Gateway"),
    "g2": ("S3 Gateway",),
    "d1": ("PostgreSQL",),
    "d2": ("PostgreSQL",),
}
for _index in range(1, 10):
    ROLES[f"o{_index}"] = ("Ozone DataNode",)

RACKS = {
    "rack-1": ("m1", "t1", "w1", "u1", "d1", "o1", "o2", "o3"),
    "rack-2": ("m2", "t2", "w2", "u2", "d2", "g2", "o4", "o5", "o6"),
    "rack-3": ("m3", "t3", "w3", "g1", "o7", "o8", "o9"),
}


def base_ozone() -> snap.VendorSnapshot:
    """The three-rack supported Base cluster as one VendorSnapshot."""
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
        "Cloudera Base with Kudu and Iceberg on Ozone. Ceph is not this deployment.",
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
        cores = "24" if name[0] == "m" else "16"
        cpu = "AMD EPYC 9255 24C/48T 200W" if name[0] == "m" else "AMD EPYC 9115 16C/32T 165W"
        made.append(_child(host, "cpu", "cpu", f"2x {cpu}", f"Two {cpu}. {cores} cores is the published count used here."))
        made.append(_child(host, "dimm", "memory", "24x DIMM 16GB 6400 MT/s", "Twenty-four 16 GB modules, 384 GB."))
        made.append(_child(host, "os-disk", "disk", "2x Micron 7450 Pro 960GB M.2", "RAID 1 system pair."))
        made.append(_child(host, "nic", "nic", "Supermicro AOC-A25G-B2SM", "Dual-port 25GbE SFP28."))
        made.append(_child(host, "os", "software", "Open Source Linux", "Configure tab operating-system choice."))
        if name[0] == "m":
            made.append(_child(host, "ozone-meta", "disk", "2x Solidigm D7-P5520 7.68TB", "Ozone metadata. Smallest published NVMe at or above 4 TB."))
            made.append(_child(host, "journal", "disk", "Solidigm D7-P5520 1.92TB", "JournalNode disk."))
            made.append(_child(host, "zookeeper", "disk", "Solidigm D7-P5520 1.92TB", "ZooKeeper disk."))
            made.append(_child(host, "kudu-master-data", "disk", "Solidigm D7-P5520 1.92TB", "Kudu master data."))
            made.append(_child(host, "kudu-master-wal", "disk", "Solidigm D7-P5520 1.92TB", "Kudu master write-ahead log."))
            if name != "m3":
                made.append(_child(host, "namenode", "disk", "2x Solidigm D7-P5520 1.92TB", "NameNode metadata, RAID 1."))
        else:
            made.append(_child(host, "kudu-wal", "disk", "Solidigm D7-P5520 1.92TB", "Kudu tablet write-ahead log."))
            made.append(_child(host, "data", "disk", "4x Solidigm D7-P5520 1.92TB", "HDFS data and Kudu tablet data, sibling directories."))
        made.extend(_roles(host, name))
        return made
    if name[0] == "o":
        made.append(_child(host, "cpu", "cpu", "2x Intel Xeon Silver 4510 12C/24T 150W", "The 12-core part on this Configure tab."))
        made.append(_child(host, "dimm", "memory", "16x DIMM 16GB 5600 MT/s", "Sixteen 16 GB modules, 256 GB."))
        made.append(_child(host, "os-disk", "disk", "2x Micron 7450 Pro 960GB M.2", "RAID 1 system pair. Rear bays empty."))
        made.append(_child(host, "data", "disk", "24x Seagate Exos X24 16TB SATA", "One 16 TB drive in each of the 24 bays. VROC unset."))
        made.append(_child(host, "nic", "nic", "Intel E835-XXVDA2", "Dual-port 10/25GbE."))
        made.append(_child(host, "os", "software", "Open Source Linux", "Configure tab operating-system choice."))
        made.extend(_roles(host, name))
        return made
    made.append(_child(host, "cpu", "cpu", "Intel Xeon 6 6511P 16C/32T 150W", "Smallest published CPU that covers four dedicated HBase cores."))
    made.append(_child(host, "dimm", "memory", "8x DIMM 16GB 6400 MT/s", "Eight 16 GB modules, 128 GB."))
    made.append(_child(host, "os-disk", "disk", "2x Micron 7450 Pro 960GB M.2", "RAID 1 system pair."))
    made.append(_child(host, "nic", "nic", "Intel E835-XXVDA2", "Dual-port 10/25GbE."))
    made.append(_child(host, "os", "software", "Open Source Linux", "Configure tab operating-system choice."))
    if name[0] == "w":
        made.append(_child(host, "data", "disk", "4x Seagate Exos 7E10 8TB SATA", "Smallest published spindle. HBase log is on the system pair."))
    if name[0] == "d":
        made.append(_child(host, "data", "disk", "4x Seagate Exos X24 16TB SATA", "RAID 10 database."))
    made.extend(_roles(host, name))
    return made


def _roles(host, name: str) -> list:
    return [_role(host, role_name) for role_name in ROLES[name]]


def _role(host, role_name: str):
    slug = role_name.lower().replace(" ", "-")
    sku = f"{_sku(host)}:{slug}"
    node = _node("cloudera", sku, role_name, "role", slug, "cloudera", host.entity.provenance.source_id, role_name)
    relate(host, node)
    return node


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


