"""CIQ Rocky Linux editions on the control surface.

List rates are USD per node per year from https://ciq.com/pricing on
2026-11-25. RLC+ is free. The paid editions publish a self-support,
standard, and premium column. This schedule does not choose a column and
does not multiply by a node count.

The gates match the phone controls. A lower stop still shows the edition
and leaves it disabled.
"""

from __future__ import annotations

EDITIONS: tuple[dict, ...] = (
    {"slug": "plus", "label": "RLC+", "cents_per_node_year": 0, "price_published": True},
    {"slug": "pro", "label": "RLC Pro", "cents_per_node_year": None, "price_published": False},
    {"slug": "ai", "label": "RLC Pro AI", "cents_per_node_year": None, "price_published": False},
    {"slug": "hardened", "label": "RLC Pro Hardened", "cents_per_node_year": None, "price_published": False},
)
SLUGS = tuple(row["slug"] for row in EDITIONS)

# Standard-support list, recorded for the catalog and not applied as a node total.
LIST_CENTS = {
    "pro": (350_00, 600_00, 825_00),
    "ai": (None, 775_00, 1_000_00),
    "hardened": (None, 775_00, 1_000_00),
}


def allowed(slug: str, *, millions: int, inference: bool) -> bool:
    if slug == "plus":
        return True
    if slug == "pro":
        return millions >= 1
    if slug == "ai":
        return bool(inference) and millions >= 1
    if slug == "hardened":
        return millions > 3
    return False
