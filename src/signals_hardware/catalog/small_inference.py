"""Small inference on self-support and the first million.

The Liqid card starts at the second million. These two stops use a
different track. Owned systems are whatever the vendor pages offer when
the catalog agent reads them. The agent may record GPU count and memory.
It does not record a price, and the opening label stays "small inference".
A rented GPU is read from the Massed Compute inventory. Nothing here
launches an instance.
"""

from __future__ import annotations

from dataclasses import dataclass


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

RENTED = Source(
    "small-rented-massed",
    "https://vm-docs.massedcompute.com/docs/mcp/tools",
    "gpu_inventory_list",
    "Read-only GPU inventory. The page must not launch an instance.",
    "Validate that gpu_inventory_list is still the read-only inventory tool. Do not bind a launch or terminate tool. Do not record a price.",
)

SOURCES: tuple[Source, ...] = OWNED + (RENTED,)

MCP_ENDPOINT = "https://vm.massedcompute.com/api/mcp"
READ_TOOL = "gpu_inventory_list"

DETAIL = (
    "Small inference is owned hardware or a rented GPU. "
    "Owned systems are validated from the vendor pages and are not in the published total. "
    "A rented GPU is read from Massed Compute with gpu_inventory_list. This page does not launch one."
)

LIQID_ABSENT = "This stop does not price a Liqid card."


def applies(index: int) -> bool:
    """Self-support and the first million. The Liqid stop is later."""
    return index in (0, 1)
