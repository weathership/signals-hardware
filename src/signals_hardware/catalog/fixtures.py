"""Four complete systems. Pick a builder and a size, as on the Liqid page.

Power is a planning figure for a Colfax CX4860r-X6 class server, 2.5 kW each,
not a quote. ICC integrates that same server. Every system runs Cloudera
Base and AWC.
"""

from __future__ import annotations

import json
from pathlib import Path

from signals_hardware.catalog.sources import Offer

SYSTEMS_PATH = Path(__file__).with_name("systems.json")
PLATFORM = "Cloudera Base + AWC"
NODE_KW = 2.5


def systems() -> list[dict]:
    return json.loads(SYSTEMS_PATH.read_text())


def _offers() -> tuple[Offer, ...]:
    rows = []
    for system in systems():
        who = system["integrator"] or system["builder"]
        rows.append(
            Offer(
                id=system["id"],
                kind="system",
                label=f"{who} · {system['nodes']} × {system['model']}",
                power_kw=float(system["power_kw"]),
                informs="rsl_request",
                attributes={
                    "builder": system["builder"],
                    "integrator": system["integrator"],
                    "model": system["model"],
                    "nodes": system["nodes"],
                    "base_nodes": system["base_nodes"],
                    "awc_nodes": system["awc_nodes"],
                    "platform": PLATFORM,
                    "planning_figure": True,
                    "source": system["source"],
                    "cdp_license_required": True,
                    "role": "evidence",
                },
            )
        )
    rows.append(
        Offer(
            id="margin-floor",
            kind="software",
            label="Internal margin floor",
            visibility="operator",
            attributes={"note": "Not part of a share."},
        )
    )
    return tuple(rows)


FIXTURES: tuple[Offer, ...] = _offers()


class FixtureSource:
    def offers(self) -> tuple[Offer, ...]:
        return FIXTURES


def by_id(offers: tuple[Offer, ...] | None = None) -> dict[str, Offer]:
    rows = offers if offers is not None else FIXTURES
    return {row.id: row for row in rows}
