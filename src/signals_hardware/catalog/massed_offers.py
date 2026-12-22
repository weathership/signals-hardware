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
SLUGS = tuple(row["slug"] for row in OFFERS)


def hourly_label(row: dict) -> str:
    cents = int(row["cents_per_hour"])
    dollars, rem = divmod(cents, 100)
    return f"{row['label']} ${dollars}.{rem:02d}/h"
