"""Pareto front for a Base cluster in one, two, or three racks.

A point stays only when no other point has the same or fewer racks, the same
or less equipment power, and a strictly larger bill. Colfax and ICC supply
the same bills. The 0.5 kW figure is the Rolling Stock Rack Unit component
on each rack, not the equipment.

Nameplate classes are taken from Colfax's public server list: an 800 W
redundant supply on a 1U node, and a 3000 W redundant supply on a 2U
four-node chassis. The 4-GPU accelerator is the published 4.95 kW system.
"""

from __future__ import annotations

from dataclasses import dataclass

RSL_COMPONENT_KW = 0.5


@dataclass(frozen=True)
class Point:
    racks: int
    hbom_kw: float
    lines: tuple[str, ...]

    @property
    def rsl_kw(self) -> float:
        return round(RSL_COMPONENT_KW * self.racks, 2)

    @property
    def hvac_kw(self) -> float:
        return round(self.hbom_kw + self.rsl_kw, 2)


FRONT: tuple[Point, ...] = (
    Point(1, 2.4, ("3 × 1U master, 800 W redundant supply",)),
    Point(
        2,
        5.4,
        (
            "3 × 1U master, 800 W redundant supply",
            "1 × 2U four-node chassis, 3000 W redundant supply",
        ),
    ),
    Point(
        3,
        10.35,
        (
            "3 × 1U master, 800 W redundant supply",
            "1 × 2U four-node chassis, 3000 W redundant supply",
            "4-GPU accelerator, 4.95 kW published system power",
        ),
    ),
)


def point(racks: int) -> Point:
    for item in FRONT:
        if item.racks == racks:
            return item
    return FRONT[1]


# EX-5410P is 4U. The host that Liqid includes in the published 6U small system is 2U.
LIQID_CHASSIS_U = 4
LIQID_HOST_U = 2
# HA masters are dual-socket 2U hosts. The 1U CX1150s is one socket and 8 DIMMs,
# under Cloudera's two-socket, 128 GB master floor, so it is not the master.
# Utility hosts carry Cloudera Manager, the Hive Metastore, Polaris, and the
# Impala catalog and statestore, off the NameNodes.
# Two CX22865g-class chassis give eight workers so a Kudu tablet server,
# an HBase region server, and an Impala daemon can share a node and still
# lose one under replication factor 3.
CPU_MASTER_U = 2
CPU_MASTER_COUNT = 3
CPU_UTILITY_U = 1
CPU_UTILITY_COUNT = 2
CPU_WORKER_CHASSIS_U = 2
CPU_WORKER_CHASSIS_COUNT = 2
# Cloudera Flow Management is NiFi. Three edge hosts keep its content
# repository off the Kudu tablet-server disks. It is optional.
FLOW_NODE_U = 1
FLOW_NODE_COUNT = 3
# Kudu tablet data stays on the workers. The write-ahead log prefers one
# dedicated NVMe or SSD. Iceberg is the table format.
# Standard storage is Ceph or Ozone on those disks (no extra rack units).
# VAST is the upgrade: one Ceres enclosure, counted in catalog/storage.py.
RACK_U = 42
# One yard, not one yard per rack. The product page and the docs both say a
# yard fits in 2RU or less. No smaller height is published, so a selected
# yard reserves that ceiling in one rack.
# https://www.rollingstock.net/products/yard/
# https://docs.rollingstock.net/
YARD_U = 2


def rack_capacities(racks: int, rsl: bool = False) -> list[int]:
    """Usable units in each rack, taken from the ontology's rack region.

    One selected yard occupies the first rack. Its size is the number of
    units HermiT says the yard fills, not a second copy of that count.
    """
    from signals_hardware.catalog.socket_inference import rack_region

    full = len(rack_region(False)["units"])
    capacities = [full] * max(0, racks)
    if rsl and capacities:
        capacities[0] = len(rack_region(True)["free"])
    return capacities


def liqid_u(gpus: int) -> int:
    chassis = 1 if gpus <= 10 else (2 if gpus <= 20 else 3)
    return chassis * LIQID_CHASSIS_U + LIQID_HOST_U


def cpu_complement_u(flow: bool = False) -> int:
    base = (
        CPU_MASTER_COUNT * CPU_MASTER_U
        + CPU_UTILITY_COUNT * CPU_UTILITY_U
        + CPU_WORKER_CHASSIS_COUNT * CPU_WORKER_CHASSIS_U
    )
    if flow:
        return base + FLOW_NODE_COUNT * FLOW_NODE_U
    return base


def shared_rack_u(gpus: int, flow: bool = False) -> int:
    return liqid_u(gpus) + cpu_complement_u(flow=flow)


def nondominated(front: tuple[Point, ...] = FRONT) -> bool:
    for left in front:
        for right in front:
            if left is right:
                continue
            if (
                right.racks <= left.racks
                and right.hbom_kw <= left.hbom_kw
                and len(right.lines) > len(left.lines)
            ):
                return False
    return True
