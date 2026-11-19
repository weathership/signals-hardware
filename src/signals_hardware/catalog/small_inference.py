"""Workstation inference on self-support and the first million.

It is an allowance, like VAST. The software stop and the published
cluster total do not include it. A Mac Studio has a published starting
price. A Tinybox is a configurator, so its price stays out of this
schedule until that page publishes one. A rented GPU is still read from
the Massed Compute inventory. Nothing here launches an instance.
"""

from __future__ import annotations

from dataclasses import dataclass

from signals_hardware.catalog.prices import money

# Apple newsroom, 22 September 2026. M5 Max up to 128 GB. M5 Ultra up to 512 GB.
MAC_STUDIO_SOURCE = (
    "https://www.apple.com/newsroom/2026/09/the-new-mac-mini-and-mac-studio-are-available-today/"
)
MAC_STUDIO_MAX_CENTS = 249_900
MAC_STUDIO_ULTRA_CENTS = 549_900
MAC_STUDIO_MAX_GB = 128
MAC_STUDIO_ULTRA_GB = 512


@dataclass(frozen=True)
class Source:
    name: str
    url: str
    needle: str
    informs: str
    focus: str


OWNED: tuple[Source, ...] = (
    Source(
        "small-owned-tinygrad",
        "https://tinygrad.org/",
        "deep learning",
        "Computer for deep learning. The page is a configurator, so the offered GPUs change.",
        "Validate the computer for deep learning. Record GPU count and GPU memory only when the page publishes them. Do not record a price. The opening label is small inference.",
    ),
    Source(
        "small-owned-system76",
        "https://system76.com/workstations",
        "Thelio Mira AI",
        "Linux workstations. Validate the lowest AI workstation the page still lists.",
        "Validate the workstation page. Record GPU memory only when the page publishes it. Do not record a price. The opening label is small inference.",
    ),
    Source(
        "small-owned-framework",
        "https://frame.work/desktop",
        "Framework Desktop",
        "Small desktop with unified memory. Validate the memory capacities the page lists.",
        "Validate the desktop page. Record unified memory capacities only when the page publishes them. Do not record a price. The opening label is small inference.",
    ),
)

MAC_STUDIO = Source(
    "workstation-mac-studio",
    MAC_STUDIO_SOURCE,
    "$2,499",
    "Mac Studio starting price. It is not part of the published cluster total.",
    "Validate that the Mac Studio page still publishes the M5 Max and M5 Ultra starting prices and the unified-memory ceilings. Do not add those prices to the cluster bill.",
)

RENTED = Source(
    "small-rented-massed",
    "https://vm-docs.massedcompute.com/docs/mcp/tools",
    "gpu_inventory_list",
    "Read-only GPU inventory. The page must not launch an instance.",
    "Validate that gpu_inventory_list is still the read-only inventory tool. Do not bind a launch or terminate tool. Do not record a price.",
)

SOURCES: tuple[Source, ...] = OWNED + (MAC_STUDIO, RENTED)

MCP_ENDPOINT = "https://vm.massedcompute.com/api/mcp"
READ_TOOL = "gpu_inventory_list"

LIQID_ABSENT = "This stop does not price a Liqid card."

_FIGURES = (
    f"A Mac Studio starts at {money(MAC_STUDIO_MAX_CENTS)} for M5 Max, up to {MAC_STUDIO_MAX_GB} GB, "
    f"or {money(MAC_STUDIO_ULTRA_CENTS)} for M5 Ultra, up to {MAC_STUDIO_ULTRA_GB} GB. "
    "A Tinybox is made to order from its configurator, so its price stays out of this schedule. "
    "Neither is added to the published total, and neither changes the software stop."
)


def applies(index: int) -> bool:
    """Workstation inference is available at every stop."""
    del index
    return True


def enterprise_unlocked(index: int) -> bool:
    """Seven figures of software, plus the inference card."""
    from signals_hardware.catalog.budget import step_for

    step = step_for(index)
    return bool(step.inference and step.millions >= 1)


def workstation_detail(allowed: bool, index: int) -> str:
    """One sentence. The page shows it and does not redo the arithmetic."""
    if enterprise_unlocked(index) and allowed:
        return (
            "Enterprise inference is unlocked. The Liqid card is that system. "
            "Workstation inference is an additional step, not part of the published total. "
            + _FIGURES
        )
    if enterprise_unlocked(index):
        return (
            "Enterprise inference is unlocked on this stop. "
            "Workstation inference remains an allowance and stays off the published total."
        )
    if allowed:
        return (
            "Workstation inference is the recommended path until enterprise inference is unlocked. "
            + _FIGURES
        )
    return (
        "Workstation inference is the recommended path on this stop. "
        "It stays off the published total until you allow it."
    )
