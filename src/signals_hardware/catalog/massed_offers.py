"""Hourly MassedCompute GPUs offered on the control surface.

The list is the last Metaflow inventory read, written to the worker catalog.
CPU machines are not included. The rate is cents per hour. Capacity moves,
so the page does not promise a count. The monthly total does not include
these hours yet.
"""

from __future__ import annotations

import json
from pathlib import Path

CATALOG = Path(__file__).resolve().parents[3] / "workers" / "zcfg" / "src" / "massed.json"


def load_offers(path: Path | None = None) -> tuple[dict, ...]:
    target = path or CATALOG
    if not target.is_file():
        return ()
    record = json.loads(target.read_text(encoding="utf-8"))
    return tuple(record.get("offers") or [])


OFFERS: tuple[dict, ...] = load_offers()


def available_architectures(offers: tuple[dict, ...] | None = None) -> tuple[str, ...]:
    """Architectures that have at least one GPU in the inventory, newest first."""
    from signals_hardware.catalog.massed_inventory import ARCHITECTURES

    present = {row.get("architecture") for row in (OFFERS if offers is None else offers)}
    return tuple(name for name in ARCHITECTURES if name in present)


def optimize_offer(architecture: str, offers: tuple[dict, ...] | None = None) -> dict | None:
    """The part the optimizer keeps for one architecture.

    The inventory order is newest chip, then the smaller GPU count. The
    configuration screen names the architecture. This is the part.
    """
    from signals_hardware.catalog.massed_inventory import _sort_offers

    rows = _sort_offers([row for row in (OFFERS if offers is None else offers) if row.get("architecture") == architecture])
    return rows[0] if rows else None


SLUGS = tuple(name.lower() for name in available_architectures())


def hourly_label(row: dict) -> str:
    cents = int(row["cents_per_hour"])
    dollars, rem = divmod(cents, 100)
    return f"{row['label']} ${dollars}.{rem:02d}/h"
