"""Navigation targets for the summary.

A complete system has a store, an inference path, and, once software is
paid for, a Cloudera Data Engineering overview. The inference path is a
workstation until the user unlocks enterprise inference: seven figures of
software plus the inference card. After that, the Liqid card is the
system, and a workstation is an extra step only when it is allowed.

The links are the most informative published pages for those choices.
A configurator or a contact-sales overview is not a priced cart. The
catalog agent may propose a closer URL when it next reads the page.
"""

from __future__ import annotations

from dataclasses import dataclass

from signals_hardware.catalog.budget import step_for
from signals_hardware.catalog.extensions import CEREBRAS_LINK, CEREBRAS_URL, GALAXY_LINK, GALAXY_URL
from signals_hardware.catalog.hbom import LIQID_SOURCE
from signals_hardware.catalog.small_inference import Source, enterprise_unlocked
from signals_hardware.catalog.storage import VAST_SOURCE

TINYBOX_URL = "https://tinygrad.org/"
MAC_STUDIO_URL = "https://www.apple.com/mac-studio"
DATA_ENGINEERING_URL = "https://www.cloudera.com/products/data-engineering.html"
CLOUDERA_AI_URL = "https://www.cloudera.com/products/enterprise-ai/ai.html"
FLOW_URL = "https://www.cloudera.com/products/data-in-motion/dataflow.html"
PRICING_URL = "https://www.cloudera.com/products/pricing.html"
CEPH_16_URL = "https://www.colfax-intl.com/servers/cx31612s-jbod.aspx"
CEPH_60_URL = "https://www.colfax-intl.com/servers/cx46012s-p12-jbod.aspx"

_FOCUS = (
    "Acquire the most informative navigation target on this page for a buyer "
    "with the matching selection. Do not record a price. If the page cannot "
    "deep-link a configured system, record that it is an overview or a configurator."
)

NAV_SOURCES: tuple[Source, ...] = (
    Source("nav-mac-studio", MAC_STUDIO_URL, "Mac Studio", "Mac Studio product line.", _FOCUS),
    Source("nav-data-engineering", DATA_ENGINEERING_URL, "Data Engineering", "Data Engineering overview.", _FOCUS),
    Source("nav-cloudera-ai", CLOUDERA_AI_URL, "Cloudera AI", "Machine learning overview.", _FOCUS),
    Source("nav-flow", FLOW_URL, "Flow Management", "On-premises flow overview.", _FOCUS),
    Source("nav-pricing", PRICING_URL, "Pricing", "Cloudera pricing overview. Not a quote.", _FOCUS),
    Source("nav-liqid", LIQID_SOURCE, "UltraStack", "Published inference card.", _FOCUS),
    Source("nav-ceph-16", CEPH_16_URL, "CX31612", "16-bay Ceph shelf.", _FOCUS),
    Source("nav-ceph-60", CEPH_60_URL, "CX46012", "60-bay Ceph shelf.", _FOCUS),
)


@dataclass(frozen=True)
class NavLink:
    group: str
    label: str
    url: str
    note: str
    assumed: bool


def links_for(state: dict) -> tuple[NavLink, ...]:
    """Links for the active selections, plus the complete-system assumptions."""
    index = int(state.get("budget", 0))
    step = step_for(index)
    material = state.get("material") or "tb"
    enterprise = enterprise_unlocked(index)
    workstation = bool(state.get("workstation_allowed"))
    data_science = bool(state.get("data_science"))
    rows: list[NavLink] = []
    if step.millions > 0:
        rows.append(
            NavLink(
                "Software",
                "Cloudera pricing",
                PRICING_URL,
                "The stop is the street value. This page is not a priced quote.",
                False,
            )
        )
    if step.millions > 0 or data_science:
        if step.millions == 0:
            note = "Overview for the capability. Self-support does not buy this subscription."
            assumed = False
        elif data_science:
            note = "Aligned with data science. The page is an overview, not a cart."
            assumed = False
        else:
            note = "Assumed for a complete supported system. The page is an overview, not a cart."
            assumed = True
        rows.append(NavLink("Software", "Data Engineering", DATA_ENGINEERING_URL, note, assumed))
    if data_science:
        rows.append(
            NavLink(
                "Software",
                "Machine learning",
                CLOUDERA_AI_URL,
                "Machine learning overview. Not a priced subscription.",
                False,
            )
        )
    if material == "tb":
        rows.append(
            NavLink(
                "Cluster",
                "16-bay shelf",
                CEPH_16_URL,
                "The configure tab lists a Seagate Exos hard drive for each of the 16 bays. None is selected, and no drive price is published.",
                False,
            )
        )
    else:
        rows.append(
            NavLink(
                "Cluster",
                "60-bay shelf",
                CEPH_60_URL,
                "The priced Colfax shelf is the enclosure. Drives are not included, and the shelf is empty until the bays have disks.",
                False,
            )
        )
    if material in {"pb", "2pb"} and state.get("vast_allowed"):
        rows.append(
            NavLink(
                "Cluster",
                "VAST enclosure",
                VAST_SOURCE,
                "Allowance. The price is not in the schedule.",
                False,
            )
        )
    if enterprise:
        rows.append(
            NavLink(
                "Inference",
                "Inference system",
                LIQID_SOURCE,
                "Published card for this stop. Galaxy and Cerebras are separate allowances. TPUs are the same class and are not listed here.",
                False,
            )
        )
    if enterprise and state.get("cerebras_allowed"):
        rows.append(NavLink("Extensions", "Cerebras CS-3", CEREBRAS_URL, CEREBRAS_LINK, False))
    if enterprise and state.get("galaxy_allowed"):
        rows.append(NavLink("Extensions", "Tenstorrent Galaxy", GALAXY_URL, GALAXY_LINK, False))
    if not enterprise or workstation:
        if enterprise:
            tiny_note = "Additional step. The configurator does not publish a stable priced link."
            mac_note = "Additional step. The store does not keep this design as a cart."
        else:
            tiny_note = "Recommended configurator. A priced build is not a stable link."
            mac_note = "Recommended product line. The store does not keep this design as a cart."
        rows.append(NavLink("Inference", "Tinybox", TINYBOX_URL, tiny_note, not workstation))
        rows.append(NavLink("Inference", "Mac Studio", MAC_STUDIO_URL, mac_note, not workstation))
    if state.get("graph_analysis"):
        rows.append(
            NavLink(
                "Capabilities",
                "Graph analysis",
                "",
                "In the Cloudera ask. A separate overview is not published.",
                False,
            )
        )
    if state.get("flow") and step.millions > 0:
        rows.append(
            NavLink(
                "Capabilities",
                "Flow Management",
                FLOW_URL,
                "On-premises flow. This page is not a priced subscription.",
                False,
            )
        )
    if state.get("post_training"):
        rows.append(
            NavLink(
                "Capabilities",
                "Post-training",
                "",
                "Reuses the inference system above.",
                False,
            )
        )
    return tuple(rows)
