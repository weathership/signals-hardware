"""Exact Colfax and ICC platforms, binned by physical compute.

Two servers share a bin when the captured sockets, DIMM sockets, core
count, memory population, and PCIe generation match. The SKU string is
not an input to that comparison. A missing core count stays missing, so
two unpopulated platforms bin together only when the rest of the
signature matches. A use case names roles. Adding a case does not
require a new pricing rule. Workstations are not in this catalog.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Platform:
    sku: str
    vendor: str
    role: str
    url: str
    nodes: int
    sockets_per_node: int
    dimms_per_node: int
    cores_per_socket: int | None
    memory_gb_per_node: int | None
    pcie_gen: int | None
    note: str


# CX22865g-X6 product page, fetched 2026-11-19. Processors are a family, not a core count.
WORKER = Platform(
    "CX22865g-X6",
    "colfax",
    "worker",
    "https://www.colfax-intl.com/Servers/CX22865g-X6.aspx",
    4,
    2,
    16,
    None,
    None,
    5,
    "2U, 4 nodes, 2 Xeon 6 sockets and 16 DDR5 DIMMs per node, PCIe 5. 3000 W redundant.",
)
# Same family on the Colfax server list. Cores are still not a population.
WORKER_LIST = Platform(
    "CX22865g-NVMe4-X9",
    "colfax",
    "worker",
    "https://www.colfax-intl.com/ServerList",
    4,
    2,
    16,
    None,
    None,
    5,
    "2U, 4 nodes, 2 sockets and 16 DDR5 DIMMs per node, PCIe 5, on the Colfax server list.",
)
# CX1150s-S4-X6. One socket, eight DIMMs, 860 W. Not an HA master.
EDGE = Platform(
    "CX1150s-S4-X6",
    "colfax",
    "edge",
    "https://www.colfax-intl.com/Servers/CX1150s-S4-X6",
    1,
    1,
    8,
    None,
    None,
    5,
    "1U, one Xeon 6 socket, 8 DDR5 DIMMs, PCIe 5, 860 W redundant. Not an HA master.",
)
# ICC high-density collection card. The title mixes 256 GB with 16 DIMM sockets.
ICC_WORKER = Platform(
    "ICC-2U-4N-LGA4710",
    "icc",
    "worker",
    "https://www.icc-usa.com/collections/high-density-servers",
    4,
    1,
    16,
    None,
    None,
    None,
    "2U, 4 nodes, one Xeon 6 socket and 16 DIMMs per node. PCIe generation and cores are not on the card.",
)

PLATFORMS: tuple[Platform, ...] = (WORKER, WORKER_LIST, EDGE, ICC_WORKER)


@dataclass(frozen=True)
class UseCase:
    key: str
    label: str
    roles: tuple[str, ...]


# Order is the order a summary may show. A new case is a new row.
USE_CASES: tuple[UseCase, ...] = (
    UseCase("data-engineering", "Data engineering", ("worker",)),
    UseCase("data-science", "Data science", ("worker",)),
    UseCase("flow-management", "Flow management", ("edge",)),
)


def signature(platform: Platform) -> tuple:
    """Physical bin. Names are not part of it."""
    return (
        platform.nodes,
        platform.sockets_per_node,
        platform.dimms_per_node,
        platform.cores_per_socket,
        platform.memory_gb_per_node,
        platform.pcie_gen,
    )


def same_bin(left: Platform, right: Platform) -> bool:
    return signature(left) == signature(right)


def bin_label(platform: Platform) -> str:
    cores = (
        f"{platform.cores_per_socket} cores per socket"
        if platform.cores_per_socket is not None
        else "cores unpublished"
    )
    memory = (
        f"{platform.memory_gb_per_node} GB per node"
        if platform.memory_gb_per_node is not None
        else f"{platform.dimms_per_node} DIMMs per node"
    )
    pcie = f"PCIe {platform.pcie_gen}" if platform.pcie_gen is not None else "PCIe unpublished"
    nodes = "node" if platform.nodes == 1 else "nodes"
    sockets = "socket" if platform.sockets_per_node == 1 else "sockets"
    return f"{platform.nodes} {nodes}, {platform.sockets_per_node} {sockets}, {memory}, {cores}, {pcie}"


def bins_for_role(role: str) -> tuple[tuple[Platform, ...], ...]:
    """Platforms in one role, grouped by physical signature."""
    groups: list[list[Platform]] = []
    for platform in platforms_for_role(role):
        placed = False
        for group in groups:
            if same_bin(group[0], platform):
                group.append(platform)
                placed = True
                break
        if not placed:
            groups.append([platform])
    return tuple(tuple(group) for group in groups)


def platforms_for_role(role: str) -> tuple[Platform, ...]:
    return tuple(item for item in PLATFORMS if item.role == role)


def active_cases(state: dict) -> tuple[UseCase, ...]:
    """Data engineering is assumed once Cloudera is installed. The others are selections."""
    from signals_hardware.catalog.budget import step_for

    step = step_for(int(state.get("budget", 0)))
    chosen = []
    if step.millions > 0:
        chosen.append(USE_CASES[0])
    if state.get("data_science"):
        chosen.append(USE_CASES[1])
    if state.get("flow") and step.millions > 0:
        chosen.append(USE_CASES[2])
    return tuple(chosen)
