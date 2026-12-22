"""Which Colfax storage class fits this design.

JBODs are shelves with no CPU. Storage servers are Xeon machines with
bays, so they enter the CCU population. WD platforms are dense shelves:
Ultrastar for hard drives, OpenFlex for NVMe. The priced line stays the
JBOD whose dollar is published. A preferred class whose price is absent
stays off that total.

Rules are an ordered table. The first match wins. That is the whole
production system: a RETE network is not warranted for a list this short.
Each rule is checked for the same required fields, which is the shape
constraint. A missing field is rejected at import.
"""

from __future__ import annotations

from dataclasses import dataclass

from signals_hardware.catalog.budget import racks_for, step_for

JBODS = "https://www.colfax-intl.com/storage/jbods.aspx"
STORAGE_SERVERS = "https://www.colfax-intl.com/storage/storage-servers.aspx"
WD_PLATFORMS = "https://www.colfax-intl.com/storage/wd-data-center-platforms"


@dataclass(frozen=True)
class StorageRule:
    name: str
    prefer: str
    sku: str
    adds_server: bool
    priced: bool
    detail: str


@dataclass(frozen=True)
class StorageChoice:
    rule: str
    prefer: str
    sku: str
    adds_server: bool
    priced: bool
    detail: str


def _rule(name: str, prefer: str, sku: str, adds_server: bool, priced: bool, detail: str) -> StorageRule:
    if prefer not in {"jbod", "storage-server", "wd-hdd", "wd-flash"}:
        raise ValueError(f"{name} has no storage class")
    if not name or not sku or not detail:
        raise ValueError(f"{name} is missing a required field")
    return StorageRule(name, prefer, sku, adds_server, priced, detail)


# HBase region servers are co-located with their DataNode disks.
# https://docs.cloudera.com/cdp-private-cloud-base/7.3.2/cdp-private-cloud-base-installation/topics/cdpdc-hbase.html
# A region server needs at least 4 dedicated cores and 4 or more spindles.
HBASE_HARDWARE = (
    "https://docs.cloudera.com/cdp-private-cloud-base/7.3.2/cdp-private-cloud-base-installation/topics/cdpdc-hbase.html"
)

RULES: tuple[StorageRule, ...] = (
    _rule(
        "ozone-ecs",
        "storage-server",
        "CX4220LPs-S24-X9",
        True,
        False,
        "From the one million supported stop, Ozone is the object store for ECS and Data Services. "
        "The layout is 3 masters, each 1U with 2x20 cores, 256 GB, and 2x4 TB NVMe, plus at least 9 DataNodes. "
        "CX4220LPs-S24-X9 is the closest captured DataNode: dual Xeon, 24 bays. "
        "S3 gateways sit on the DataNodes. A JBOD is not a DataNode, and Ceph is the store only below this threshold. "
        "Nine DataNodes is the published minimum for erasure coding RS(6,3). "
        "Cores on the captured server are not published, so this CCU is not published. "
        "Their price is not in the schedule.",
    ),
    _rule(
        "ceph-capacity",
        "jbod",
        "CX46012s-P12-JBOD",
        False,
        True,
        "Self-support uses Ceph. The priced shelf is the 60-bay JBOD. It adds no CCU.",
    ),
    _rule(
        "hbase-terabytes",
        "storage-server",
        "CX2220LPs-S12-X9",
        True,
        False,
        "Operational tables follow the HBase layout: the region server sits on the same machine as its disks, "
        "with at least 4 dedicated cores and 4 or more spindles. A JBOD has no CPU, so it cannot be that region server. "
        "CX2220LPs-S12-X9 is a dual-Xeon storage server with 12 bays and optional NVMe. "
        "The density check is at least 4 dedicated cores and typically one core per spindle, which is 12 for this server. "
        "The core count is not published, so that check is open. It enters the CCU population. Its price is not in the schedule.",
    ),
    _rule(
        "hbase-capacity",
        "storage-server",
        "CX4220LPs-S24-X9",
        True,
        False,
        "Operational tables keep each region server on its own disks. "
        "A 60-bay shelf asks for more cores per machine than this layout uses. "
        "CX4220LPs-S24-X9 stays at 24 bays, inside the 12 to 24 spindle range, with at least 4 dedicated cores. "
        "Petabytes need more than one of these servers, and that count is not published. "
        "Each one enters the CCU population. The price is not in the schedule.",
    ),
    _rule(
        "flash-one-rack",
        "wd-flash",
        "OpenFlex-Data24",
        False,
        False,
        "One rack has no worker chassis, and the 16-bay configure list is hard drives only. "
        "OpenFlex Data24 is the flash platform: 24 NVMe drives in 2U. Its price is not in the schedule.",
    ),
    _rule(
        "jbod-and-flash",
        "jbod",
        "CX31612s-E1-JBOD",
        False,
        True,
        "Workers can host the 16-bay JBOD, which is the priced shelf. "
        "Data science or post-training also wants flash, and that list has no solid-state drive. "
        "OpenFlex Data24 is the flash platform, and its price is not in the schedule.",
    ),
    _rule(
        "server-terabytes",
        "storage-server",
        "CX2220LPs-S12-X9",
        True,
        False,
        "One rack would put the store on the masters. "
        "A storage server keeps that compute on CX2220LPs-S12-X9, dual Xeon, 12 bays. "
        "It would enter the CCU population. Its price is not in the schedule.",
    ),
    _rule(
        "jbod-one-rack",
        "jbod",
        "CX31612s-E1-JBOD",
        False,
        True,
        "Self-support at one rack uses the 16-bay JBOD, the priced shelf. It adds no CCU.",
    ),
    _rule(
        "jbod-terabytes",
        "jbod",
        "CX31612s-E1-JBOD",
        False,
        True,
        "The 16-bay JBOD is the priced shelf. Workers host it, and it adds no CCU.",
    ),
    _rule(
        "server-petabytes",
        "storage-server",
        "CX4110LPs-S60",
        True,
        False,
        "One rack would put a petabyte shelf on the masters. "
        "CX4110LPs-S60 is a storage server with up to 60 bays and its own Xeon. "
        "It would enter the CCU population. Its price is not in the schedule.",
    ),
    _rule(
        "jbod-petabytes",
        "jbod",
        "CX46012s-P12-JBOD",
        False,
        True,
        "The 60-bay JBOD is the priced shelf for petabytes. Workers host it, and it adds no CCU.",
    ),
    _rule(
        "wd-petabytes",
        "wd-hdd",
        "Ultrastar-Data60",
        False,
        False,
        "Self-support at one rack uses Ultrastar Data60: up to 60 drives in 4U, no server CPU. "
        "Its price is not in the schedule.",
    ),
    _rule(
        "server-two-pb",
        "storage-server",
        "CX4110LPs-S90",
        True,
        False,
        "One rack at 2 PB prefers CX4110LPs-S90, up to 90 bays with its own Xeon, so the masters are not the store. "
        "It would enter the CCU population. Its price is not in the schedule.",
    ),
    _rule(
        "wd-two-pb-flash",
        "wd-hdd",
        "Ultrastar-Data102",
        False,
        False,
        "Two petabytes prefer Ultrastar Data102: up to 102 drives in 4U, no server CPU. "
        "The priced line remains the 60-bay JBOD. Data science or post-training also wants OpenFlex Data24 for flash. "
        "Neither WD price is in the schedule.",
    ),
    _rule(
        "wd-two-pb",
        "wd-hdd",
        "Ultrastar-Data102",
        False,
        False,
        "Two petabytes prefer Ultrastar Data102: up to 102 drives in 4U, no server CPU. "
        "The priced line remains the 60-bay JBOD. The Data102 price is not in the schedule.",
    ),
)


def _flags(state: dict) -> dict:
    step = step_for(int(state.get("budget", 0)))
    racks, _note = racks_for(step, int(state.get("racks") or 1))
    material = state.get("material") or "tb"
    flash = bool(state.get("data_science") or state.get("post_training"))
    operational = bool(state.get("data_science") or state.get("graph_analysis"))
    return {
        "millions": step.millions,
        "racks": racks,
        "material": material,
        "flash": flash,
        "operational": operational,
        # The Base page says Ozone is typically available there. A selected VAST store is not that layout.
        "ozone": step.millions >= 1 and bool(state.get("base")) and not (bool(state.get("vast_allowed")) and material in {"pb", "2pb"}),
        "vast": bool(state.get("vast_allowed")) and material in {"pb", "2pb"},
    }


def _matches(rule: StorageRule, flags: dict) -> bool:
    racks, material, flash, millions = flags["racks"], flags["material"], flags["flash"], flags["millions"]
    operational = flags["operational"]
    if flags["ozone"]:
        return rule.name == "ozone-ecs"
    if rule.name == "ceph-capacity":
        return flags["millions"] == 0 and material in {"pb", "2pb"} and not operational
    if rule.name == "hbase-terabytes":
        return operational and material == "tb"
    if rule.name == "hbase-capacity":
        return operational and material in {"pb", "2pb"}
    if rule.name == "flash-one-rack":
        return (not operational) and flash and material == "tb" and racks == 1
    if rule.name == "jbod-and-flash":
        return (not operational) and flash and material == "tb" and racks >= 2
    if rule.name == "server-terabytes":
        return (not flash) and material == "tb" and racks == 1 and millions > 0
    if rule.name == "jbod-one-rack":
        return (not flash) and material == "tb" and racks == 1 and millions == 0
    if rule.name == "jbod-terabytes":
        return material == "tb" and racks >= 2
    if rule.name == "server-petabytes":
        return material == "pb" and racks == 1 and millions > 0
    if rule.name == "jbod-petabytes":
        return material == "pb" and racks >= 2
    if rule.name == "wd-petabytes":
        return material == "pb" and racks == 1
    if rule.name == "server-two-pb":
        return material == "2pb" and racks == 1 and millions > 0
    if rule.name == "wd-two-pb-flash":
        return material == "2pb" and flash
    if rule.name == "wd-two-pb":
        return material == "2pb"
    return False


def choose(state: dict) -> StorageChoice:
    """First matching rule. VAST stays an allowance beside the Colfax class."""
    flags = _flags(state)
    for rule in RULES:
        if not _matches(rule, flags):
            continue
        detail = rule.detail
        if flags["vast"]:
            detail = f"{detail} VAST remains an allowance and is not this Colfax choice."
        return StorageChoice(rule.name, rule.prefer, rule.sku, rule.adds_server, rule.priced, detail)
    raise RuntimeError("storage rules did not cover this selection")
