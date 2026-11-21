"""Cloudera Compute Units for the on-premises bill.

A CCU is cores divided by six, plus memory in gigabytes divided by 12.
https://www.cloudera.com/legal/commercial-terms-and-conditions/cloudera-licensed-metrics.html

Only a Colfax or ICC server with Cloudera installed enters the total.
A workstation does not. A Ceph shelf is a disk enclosure, not a server.
VAST is the partnership data platform, not a compute node.
https://www.cloudera.com/about/news-and-blogs/press-releases/2026-07-14-cloudera-and-vast-data-announce-strategic-partnership-to-deliver-ai-data-platform-anywhere.html

On-premises rates for a CCU are not published, so the software stop is
not adjusted. Public-cloud rates are a different meter and are not applied.
Processors and memory are not on the Colfax base platforms, so a server
CCU on this bill is not a published number.
"""

from __future__ import annotations

from dataclasses import dataclass

from signals_hardware.catalog.budget import racks_for, step_for
from signals_hardware.catalog.servers import EDGE, WORKER, bin_label
from signals_hardware.catalog.storage_rules import choose as choose_storage
from signals_hardware.catalog.small_inference import Source
from signals_hardware.catalog.storage import POLARIS_COMPUTE

METRICS_URL = (
    "https://www.cloudera.com/legal/commercial-terms-and-conditions/cloudera-licensed-metrics.html"
)
PARTNERSHIP_URL = (
    "https://www.cloudera.com/about/news-and-blogs/press-releases/"
    "2026-07-14-cloudera-and-vast-data-announce-strategic-partnership-to-deliver-ai-data-platform-anywhere.html"
)
_FOCUS = (
    "Record the published CCU definition or the VAST partnership statement. "
    "Do not record an on-premises price. Do not apply a public-cloud rate."
)
CCU_SOURCES: tuple[Source, ...] = (
    Source("ccu-metrics", METRICS_URL, "divided by six", "Published CCU definition.", _FOCUS),
    Source("ccu-vast-partnership", PARTNERSHIP_URL, "strategic partnership", "Cloudera and VAST partnership.", _FOCUS),
)

EXAMPLE = "For a published server, 24 cores and 48 GB is 24/6 + 48/12 = 8 CCU. No Colfax or ICC base platform on this bill publishes that configuration."
CLOUD_METER = "Public-cloud rates, such as $0.07 and $0.20 per CCU, are a different meter and are not applied."
VAST_NOTE = "VAST is a Cloudera partnership for the AI data platform. It does not add CCUs, and its price is not in this schedule."
ABSENT = (
    "Captured platforms share a physical bin only when sockets, DIMMs, cores, memory, and PCIe generation match. "
    "They do not publish a core count, so CCU pressure is absent. The stop is not adjusted."
)


@dataclass(frozen=True)
class CcuLine:
    name: str
    quantity: int
    counts: bool
    note: str


def ccu_units(cores: int, memory_gb: int) -> float:
    """Published identity. cores/6 + memory_GB/12."""
    return cores / 6 + memory_gb / 12


def lines_for(state: dict) -> tuple[CcuLine, ...]:
    """Who is in the CCU population for this selection. Counts is not a price."""
    step = step_for(int(state.get("budget", 0)))
    racks, _note = racks_for(step, int(state.get("racks") or 1))
    installed = step.millions > 0
    flow = bool(state.get("flow")) and installed
    rows = [
        CcuLine(
            "Masters",
            3,
            installed,
            "Three Colfax or ICC servers. Cloudera is not installed, so they are outside the CCU total."
            if not installed
            else "Three Colfax or ICC servers. No master platform publishes cores and memory, so this CCU is not published.",
        )
    ]
    if racks >= 2:
        rows.append(
            CcuLine(
                "Worker chassis",
                4,
                installed,
                f"{WORKER.sku}: {bin_label(WORKER)}. Cloudera is not installed, so these servers are outside the CCU total."
                if not installed
                else f"{WORKER.sku}: {bin_label(WORKER)}. Cores are not published, so this CCU is not published.",
            )
        )
    store = choose_storage(state)
    if store.rule == "ozone-ecs" and installed:
        rows.append(
            CcuLine(
                "Ozone DataNodes",
                9,
                True,
                "Nine DataNodes is the published minimum for erasure coding RS(6,3). Cores on the captured server are not published, so this CCU is not published.",
            )
        )
    elif store.adds_server and installed:
        rows.append(
            CcuLine(
                "Storage server",
                1,
                True,
                f"{store.sku} is the preferred store. Cores are not published, so this CCU is not published.",
            )
        )
    if flow:
        rows.append(
            CcuLine(
                "Flow hosts",
                3,
                True,
                f"{EDGE.sku}: {bin_label(EDGE)}. Not an HA master. Cores are not published.",
            )
        )
    if state.get("workstation_allowed"):
        rows.append(
            CcuLine(
                "Workstation",
                1,
                False,
                "A Tinybox or a Mac Studio. Workstations do not count toward the Cloudera CCU total.",
            )
        )
    rows.append(
        CcuLine(
            "Ceph shelf",
            1,
            False,
            "A disk shelf, not a server running Cloudera. The enclosure is empty until the bays have disks.",
        )
    )
    rows.append(
        CcuLine(
            "Polaris",
            0,
            False,
            POLARIS_COMPUTE + " The host count is not published, so nothing is added here.",
        )
    )
    if state.get("vast_allowed") and (state.get("material") or "tb") in {"pb", "2pb"}:
        rows.append(
            CcuLine(
                "VAST",
                1,
                False,
                "Partnership data platform, not a CCU node. The price is not in this schedule.",
            )
        )
    return tuple(rows)


def detail(state: dict) -> str:
    """One sentence for the dedicated page. It does not change the software stop."""
    step = step_for(int(state.get("budget", 0)))
    vast = bool(state.get("vast_allowed")) and (state.get("material") or "tb") in {"pb", "2pb"}
    if step.millions == 0:
        text = (
            "Cloudera is not installed on this stop, so the CCU total is 0. "
            "Only Colfax or ICC servers with Cloudera installed would enter it. "
            "Workstations stay outside that total."
        )
    else:
        hosts = sum(row.quantity for row in lines_for(state) if row.counts)
        rate = f"{hosts / step.millions:.2f}".rstrip("0").rstrip(".")
        text = f"This stop carries {hosts} server-grade machines, {rate} per million. {ABSENT}"
    if vast:
        text = f"{text} {VAST_NOTE}"
    return text


def adjustment_cents(state: dict) -> int:
    """On-premises CCU rates are not published. The stop is not adjusted."""
    del state
    return 0
